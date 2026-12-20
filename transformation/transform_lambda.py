"""FinPulse transform Lambda: raw NAVAll.txt (S3) -> clean Parquet (S3).

Flow:
  1. read  s3://<raw>/YYYY/MM/DD/nav.txt
  2. parse (nav_parser) - malformed / missing / negative NAV lines are rejected
  3. drop stale NAVs (dead schemes still listed with a 2018 NAV, etc.)
  4. run the 3 data quality checks (quality.py) - fail loudly if they don't pass
  5. write s3://<curated>/nav/dt=YYYY-MM-DD/nav.parquet  (same key per day = idempotent)
  6. write rejected lines to s3://<curated>/rejects/dt=YYYY-MM-DD/rejects.csv for debugging

pandas/pyarrow come from the AWS-managed "AWS SDK for pandas" Lambda layer.
"""

from __future__ import annotations

import io
import json
import logging
import os
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from nav_parser import parse_nav_text
from quality import DEFAULT_MIN_ROWS, run_quality_checks

logger = logging.getLogger()
logger.setLevel(logging.INFO)

RAW_BUCKET = os.environ.get("RAW_BUCKET", "")
CURATED_BUCKET = os.environ.get("CURATED_BUCKET", "")
MIN_ROWS = int(os.environ.get("MIN_ROWS", DEFAULT_MIN_ROWS))
STALE_DAYS = int(os.environ.get("STALE_DAYS", "30"))
IST = timezone(timedelta(hours=5, minutes=30))

# Fixed schema so every Parquet file matches the Athena table exactly.
SCHEMA = pa.schema(
    [
        ("scheme_code", pa.int64()),
        ("scheme_name", pa.string()),
        ("amc", pa.string()),
        ("scheme_type", pa.string()),
        ("scheme_category", pa.string()),
        ("plan_type", pa.string()),
        ("option_type", pa.string()),
        ("isin_growth", pa.string()),
        ("isin_reinvestment", pa.string()),
        ("nav", pa.float64()),
        ("nav_date", pa.date32()),
        ("ingested_at", pa.timestamp("ms")),
    ]
)
ROW_GROUP_SIZE = 2000  # small row groups + sorted scheme_code => Athena skips most of each file

_s3 = None


def s3_client():
    global _s3
    if _s3 is None:
        import boto3

        _s3 = boto3.client("s3")
    return _s3


def to_frame(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame.from_records(records, columns=[f.name for f in SCHEMA if f.name != "ingested_at"])
    df["ingested_at"] = pd.Timestamp.now(tz="UTC").tz_localize(None).floor("ms")
    return df.sort_values(["scheme_code", "nav_date"], kind="stable").reset_index(drop=True)


def drop_stale(df: pd.DataFrame, as_of: date, max_age_days: int = STALE_DAYS) -> tuple[pd.DataFrame, int]:
    cutoff = as_of - timedelta(days=max_age_days)
    fresh = df["nav_date"] >= cutoff
    return df[fresh].reset_index(drop=True), int((~fresh).sum())


def parquet_bytes(df: pd.DataFrame) -> bytes:
    table = pa.Table.from_pandas(df, schema=SCHEMA, preserve_index=False)
    buffer = io.BytesIO()
    pq.write_table(table, buffer, compression="snappy", row_group_size=ROW_GROUP_SIZE)
    return buffer.getvalue()


def curated_key(dt: str) -> str:
    return f"nav/dt={dt}/nav.parquet"


def write_curated(df: pd.DataFrame, bucket: str, dt: str, s3=None) -> str:
    key = curated_key(dt)
    (s3 or s3_client()).put_object(
        Bucket=bucket, Key=key, Body=parquet_bytes(df), ContentType="application/vnd.apache.parquet"
    )
    return key


def write_rejects(rejected: list[dict], bucket: str, dt: str, s3=None) -> str | None:
    if not rejected:
        return None
    key = f"rejects/dt={dt}/rejects.csv"
    body = pd.DataFrame(rejected).to_csv(index=False).encode("utf-8")
    (s3 or s3_client()).put_object(Bucket=bucket, Key=key, Body=body, ContentType="text/csv")
    return key


def lambda_handler(event, context):
    if not (RAW_BUCKET and CURATED_BUCKET):
        raise RuntimeError("RAW_BUCKET and CURATED_BUCKET environment variables must be set")

    event = event or {}
    run_date = event.get("run_date") or datetime.now(IST).strftime("%Y-%m-%d")
    as_of = datetime.strptime(run_date, "%Y-%m-%d").date()
    raw_key = event.get("key") or f"{run_date[:4]}/{run_date[5:7]}/{run_date[8:10]}/nav.txt"

    obj = s3_client().get_object(Bucket=RAW_BUCKET, Key=raw_key)
    text = obj["Body"].read().decode("utf-8", errors="replace")

    parsed = parse_nav_text(text)
    df, stale_rows = drop_stale(to_frame(parsed.records), as_of)
    checks = run_quality_checks(df, MIN_ROWS)  # raises DataQualityError -> Lambda fails -> alarm

    curated = write_curated(df, CURATED_BUCKET, run_date)
    rejects = write_rejects(parsed.rejected, CURATED_BUCKET, run_date)

    summary = {
        "run_date": run_date,
        "raw_key": raw_key,
        "curated_key": curated,
        "rejects_key": rejects,
        "stale_rows_dropped": stale_rows,
        **parsed.stats,
        "rows_written": len(df),
        "quality_checks": checks,
    }
    logger.info(json.dumps(summary, default=str))
    return summary

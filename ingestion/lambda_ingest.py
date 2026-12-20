"""FinPulse ingestion Lambda.

Downloads AMFI's daily NAVAll.txt and stores it, unchanged, in the raw S3 bucket
at YYYY/MM/DD/nav.txt. Re-running on the same day overwrites the same key, so the
job is idempotent: no duplicates however many times it runs.

Run locally without AWS (just downloads and saves a copy):
    python ingestion/lambda_ingest.py --dry-run
"""

from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

logger = logging.getLogger()
logger.setLevel(logging.INFO)

AMFI_URL = os.environ.get("AMFI_URL", "https://portal.amfiindia.com/spages/NAVAll.txt")
RAW_BUCKET = os.environ.get("RAW_BUCKET", "")
MAX_ATTEMPTS = int(os.environ.get("MAX_ATTEMPTS", "4"))
TIMEOUT_SECONDS = 30
MIN_BYTES = 100_000  # the real file is ~1.5 MB; anything tiny is an error page
IST = timezone(timedelta(hours=5, minutes=30))

_s3 = None


def s3_client():
    """Create the boto3 client once per Lambda container (reused on warm starts)."""
    global _s3
    if _s3 is None:
        import boto3

        _s3 = boto3.client("s3")
    return _s3


def run_date_ist(event: dict | None) -> str:
    """The business date for this run: event['run_date'] if given, else today in IST."""
    run_date = (event or {}).get("run_date")
    if run_date:
        datetime.strptime(run_date, "%Y-%m-%d")  # raises ValueError if malformed
        return run_date
    return datetime.now(IST).strftime("%Y-%m-%d")


def raw_key(run_date: str) -> str:
    """2026-12-20 -> 2026/12/20/nav.txt (one fixed key per day = idempotent)."""
    year, month, day = run_date.split("-")
    return f"{year}/{month}/{day}/nav.txt"


def validate(body: bytes) -> None:
    """Reject error pages and truncated downloads before they reach S3."""
    if len(body) < MIN_BYTES:
        raise ValueError(f"response too small ({len(body)} bytes)")
    first_line = body[:200].decode("utf-8", errors="replace").lstrip("﻿").strip()
    if not first_line.lower().startswith("scheme code"):
        raise ValueError(f"unexpected first line: {first_line[:80]!r}")


def download(url: str, attempts: int = MAX_ATTEMPTS, sleep=time.sleep) -> bytes:
    """GET the file with retries and exponential backoff (2s, 4s, 8s...)."""
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "finpulse-ingest/1.0"})
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                body = response.read()
            validate(body)
            logger.info("downloaded %d bytes from %s on attempt %d", len(body), url, attempt)
            return body
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last_error = exc
            logger.warning("attempt %d/%d failed: %s", attempt, attempts, exc)
            if attempt < attempts:
                sleep(2**attempt)
    raise RuntimeError(f"AMFI download failed after {attempts} attempts: {last_error}")


def lambda_handler(event, context):
    if not RAW_BUCKET:
        raise RuntimeError("RAW_BUCKET environment variable is not set")

    run_date = run_date_ist(event)
    key = raw_key(run_date)
    body = download(AMFI_URL)

    s3_client().put_object(
        Bucket=RAW_BUCKET,
        Key=key,
        Body=body,
        ContentType="text/plain; charset=utf-8",
        Metadata={"source-url": AMFI_URL, "run-date": run_date},
    )
    result = {"bucket": RAW_BUCKET, "key": key, "run_date": run_date, "bytes": len(body)}
    logger.info(json.dumps(result))
    return result


if __name__ == "__main__":
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Run the ingestion step locally")
    parser.add_argument("--dry-run", action="store_true", help="download only, save to ./data/")
    parser.add_argument("--run-date", help="YYYY-MM-DD (default: today IST)")
    args = parser.parse_args()

    event = {"run_date": args.run_date} if args.run_date else {}
    if args.dry_run:
        data = download(AMFI_URL)
        out = os.path.join("data", raw_key(run_date_ist(event)).replace("/", "_"))
        os.makedirs("data", exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(data)
        print(f"saved {len(data):,} bytes to {out}")
    else:
        print(lambda_handler(event, None))  # needs RAW_BUCKET and AWS credentials

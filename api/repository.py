"""Data access for the API: SQL on S3 Parquet via Athena (no database server).

Cost controls:
  * every query filters on the dt partition, so Athena reads only the days it needs
  * the 'finpulse' workgroup cancels any query scanning > 100 MB
  * results are cached in memory (fund list 15 min, history 1 h), so a page
    refresh doesn't trigger a new query
"""

from __future__ import annotations

import os
import time
from datetime import date, timedelta

import pandas as pd

REGION = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "ap-south-1"))
WORKGROUP = os.environ.get("ATHENA_WORKGROUP", "finpulse")
DATABASE = os.environ.get("ATHENA_DATABASE", "finpulse")
CURATED_BUCKET = os.environ.get("CURATED_BUCKET", "finpulse-naman-2026-curated")
QUERY_TIMEOUT_SECONDS = 60


class TTLCache:
    def __init__(self):
        self._data: dict = {}

    def get(self, key):
        hit = self._data.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        return None

    def set(self, key, value, ttl: int):
        self._data[key] = (time.monotonic() + ttl, value)


class AthenaRepository:
    def __init__(self, athena=None, s3=None):
        import boto3

        self.athena = athena or boto3.client("athena", region_name=REGION)
        self.s3 = s3 or boto3.client("s3", region_name=REGION)
        self.cache = TTLCache()

    # ---- helpers -----------------------------------------------------------

    def latest_dt(self) -> str:
        """Newest loaded partition, found by listing S3 prefixes (free-ish, no Athena scan)."""
        cached = self.cache.get("latest_dt")
        if cached:
            return cached
        prefixes: list[str] = []
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=CURATED_BUCKET, Prefix="nav/", Delimiter="/"):
            prefixes += [p["Prefix"] for p in page.get("CommonPrefixes", [])]
        if not prefixes:
            raise LookupError("no data loaded yet")
        latest = max(p.split("dt=")[1].rstrip("/") for p in prefixes)
        self.cache.set("latest_dt", latest, ttl=900)
        return latest

    def query(self, sql: str) -> pd.DataFrame:
        qid = self.athena.start_query_execution(
            QueryString=sql,
            WorkGroup=WORKGROUP,
            QueryExecutionContext={"Database": DATABASE},
        )["QueryExecutionId"]

        deadline = time.monotonic() + QUERY_TIMEOUT_SECONDS
        while True:
            status = self.athena.get_query_execution(QueryExecutionId=qid)["QueryExecution"]["Status"]
            if status["State"] == "SUCCEEDED":
                break
            if status["State"] in ("FAILED", "CANCELLED"):
                raise RuntimeError(f"Athena query {status['State']}: {status.get('StateChangeReason')}")
            if time.monotonic() > deadline:
                self.athena.stop_query_execution(QueryExecutionId=qid)
                raise TimeoutError("Athena query timed out")
            time.sleep(0.5)

        columns, rows = None, []
        for page in self.athena.get_paginator("get_query_results").paginate(QueryExecutionId=qid):
            result_rows = page["ResultSet"]["Rows"]
            if columns is None:
                info = page["ResultSet"]["ResultSetMetadata"]["ColumnInfo"]
                columns = [(c["Name"], c["Type"]) for c in info]
                result_rows = result_rows[1:]  # first row of first page = header
            rows += [[cell.get("VarCharValue") for cell in r["Data"]] for r in result_rows]

        df = pd.DataFrame(rows, columns=[name for name, _ in columns])
        for name, kind in columns:
            if kind in ("bigint", "integer", "smallint", "tinyint", "double", "float", "real", "decimal"):
                df[name] = pd.to_numeric(df[name], errors="coerce")
        return df

    # ---- queries used by the API --------------------------------------------

    def fund_snapshot(self) -> pd.DataFrame:
        """Latest NAV for every scheme + NAV ~1 year ago -> 1Y return. Cached 15 min."""
        cached = self.cache.get("snapshot")
        if cached is not None:
            return cached
        latest = date.fromisoformat(self.latest_dt())
        target = latest - timedelta(days=365)
        sql = f"""
        WITH latest AS (
          SELECT scheme_code,
                 max_by(scheme_name, nav_date)     AS scheme_name,
                 max_by(amc, nav_date)             AS amc,
                 max_by(scheme_category, nav_date) AS scheme_category,
                 max_by(plan_type, nav_date)       AS plan_type,
                 max_by(option_type, nav_date)     AS option_type,
                 max_by(nav, nav_date)             AS nav,
                 max(nav_date)                     AS nav_date
          FROM nav_daily WHERE dt = '{latest.isoformat()}'
          GROUP BY scheme_code
        ),
        year_ago AS (
          SELECT scheme_code, max_by(nav, nav_date) AS nav_1y, max(nav_date) AS nav_date_1y
          FROM nav_daily
          WHERE dt BETWEEN '{(target - timedelta(days=10)).isoformat()}' AND '{target.isoformat()}'
            AND nav_date <= DATE '{target.isoformat()}'
          GROUP BY scheme_code
        )
        SELECT l.*, y.nav_1y, y.nav_date_1y,
               round((l.nav / y.nav_1y - 1) * 100, 2) AS return_1y_pct
        FROM latest l LEFT JOIN year_ago y ON l.scheme_code = y.scheme_code
        """
        df = self.query(sql)
        self.cache.set("snapshot", df, ttl=900)
        return df

    def history(self, scheme_code: int, days: int = 365) -> pd.DataFrame:
        key = ("history", scheme_code, days)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        start = date.fromisoformat(self.latest_dt()) - timedelta(days=days)
        sql = f"""
        SELECT nav_date, max_by(nav, dt) AS nav
        FROM nav_daily
        WHERE dt >= '{start.isoformat()}' AND scheme_code = {int(scheme_code)}
        GROUP BY nav_date
        ORDER BY nav_date
        """
        df = self.query(sql)
        self.cache.set(key, df, ttl=3600)
        return df

    def anomalies(self, drop_pct: float = 2.0) -> pd.DataFrame:
        """Latest one-day change for every plan/option of funds where any variant fell > drop_pct."""
        key = ("anomalies", drop_pct)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        start = date.fromisoformat(self.latest_dt()) - timedelta(days=10)
        threshold = 1 - float(drop_pct) / 100
        sql = f"""
        WITH daily AS (
          SELECT scheme_code, nav_date,
                 max_by(nav, dt) AS nav,
                 max_by(scheme_name, dt) AS scheme_name,
                 max_by(amc, dt) AS amc,
                 max_by(scheme_category, dt) AS scheme_category,
                 max_by(plan_type, dt) AS plan_type,
                 max_by(option_type, dt) AS option_type
          FROM nav_daily WHERE dt >= '{start.isoformat()}'
          GROUP BY scheme_code, nav_date
        ),
        w AS (
          SELECT *,
                 lag(nav)      OVER (PARTITION BY scheme_code ORDER BY nav_date) AS prev_nav,
                 lag(nav_date) OVER (PARTITION BY scheme_code ORDER BY nav_date) AS prev_date,
                 row_number()  OVER (PARTITION BY scheme_code ORDER BY nav_date DESC) AS rn
          FROM daily
        ),
        latest AS (
          SELECT scheme_code, scheme_name, amc, scheme_category, plan_type, option_type,
                 prev_date, prev_nav, nav_date, nav,
                 round((nav / prev_nav - 1) * 100, 2) AS change_pct
          FROM w
          WHERE rn = 1 AND prev_nav IS NOT NULL AND date_diff('day', prev_date, nav_date) <= 4
        ),
        flagged AS (SELECT DISTINCT scheme_name FROM latest WHERE nav < prev_nav * {threshold})
        -- every plan/option of each flagged fund, so IDCW can be compared with Growth
        SELECT l.* FROM latest l JOIN flagged f ON l.scheme_name = f.scheme_name
        ORDER BY l.change_pct
        """
        df = self.query(sql)
        self.cache.set(key, df, ttl=900)
        return df

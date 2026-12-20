"""Data quality gate for curated NAV data.

Three checks; if any fails we raise DataQualityError, the Lambda/Airflow task
fails, and the CloudWatch alarm emails us. Bad data never reaches the curated
bucket silently.
"""

from __future__ import annotations

import pandas as pd

DEFAULT_MIN_ROWS = 4000


class DataQualityError(Exception):
    def __init__(self, failures: list[str], results: dict):
        super().__init__("; ".join(failures))
        self.failures = failures
        self.results = results


def run_quality_checks(df: pd.DataFrame, min_rows: int = DEFAULT_MIN_ROWS) -> dict:
    null_navs = int(df["nav"].isna().sum())
    negative_navs = int((df["nav"] < 0).sum())
    row_count = int(len(df))

    results = {
        "nav_not_null": {"passed": null_navs == 0, "failing_rows": null_navs},
        "nav_not_negative": {"passed": negative_navs == 0, "failing_rows": negative_navs},
        "row_count": {"passed": row_count > min_rows, "rows": row_count, "min_rows": min_rows},
    }
    failures = [
        f"{name} failed: {detail}" for name, detail in results.items() if not detail["passed"]
    ]
    if failures:
        raise DataQualityError(failures, results)
    return results

import io
from datetime import date

import pandas as pd
import pyarrow.parquet as pq
import pytest
import transform_lambda as tl
from nav_parser import parse_nav_text
from quality import DataQualityError, run_quality_checks
from sample_data import DAILY


def frame(n, nav=10.0):
    return pd.DataFrame({"nav": [nav] * n})


def test_quality_passes():
    assert run_quality_checks(frame(5), min_rows=4)["row_count"]["passed"]


@pytest.mark.parametrize(
    "df, failing",
    [
        (pd.concat([frame(5), pd.DataFrame({"nav": [None]})]), "nav_not_null"),
        (pd.concat([frame(5), frame(1, -1.0)]), "nav_not_negative"),
        (frame(3), "row_count"),
    ],
)
def test_quality_failures(df, failing):
    with pytest.raises(DataQualityError) as err:
        run_quality_checks(df, min_rows=4)
    assert not err.value.results[failing]["passed"]


def test_drop_stale_and_parquet_schema():
    df = tl.to_frame(parse_nav_text(DAILY).records)
    fresh, stale = tl.drop_stale(df, as_of=date(2026, 12, 20), max_age_days=30)
    assert stale == 1  # the 2018 FMP
    assert 100001 not in set(fresh["scheme_code"])

    table = pq.read_table(io.BytesIO(tl.parquet_bytes(fresh)))
    assert table.schema.equals(tl.SCHEMA, check_metadata=False)
    assert table.column("scheme_code").to_pylist() == sorted(table.column("scheme_code").to_pylist())


class FakeS3:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def put_object(self, Bucket, Key, Body, **_):
        self.objects[(Bucket, Key)] = Body


def test_handler_end_to_end(monkeypatch):
    s3 = FakeS3({("raw", "2026/12/20/nav.txt"): DAILY.encode()})
    monkeypatch.setattr(tl, "_s3", s3)
    monkeypatch.setattr(tl, "RAW_BUCKET", "raw")
    monkeypatch.setattr(tl, "CURATED_BUCKET", "curated")
    monkeypatch.setattr(tl, "MIN_ROWS", 1)

    summary = tl.lambda_handler({"run_date": "2026-12-20"}, None)

    assert summary["curated_key"] == "nav/dt=2026-12-20/nav.parquet"
    assert summary["rows_written"] == 2 and summary["stale_rows_dropped"] == 1
    assert ("curated", "rejects/dt=2026-12-20/rejects.csv") in s3.objects
    written = pd.read_parquet(io.BytesIO(s3.objects[("curated", summary["curated_key"])]))
    assert len(written) == 2


def test_handler_fails_when_row_count_too_low(monkeypatch):
    monkeypatch.setattr(tl, "_s3", FakeS3({("raw", "2026/12/20/nav.txt"): DAILY.encode()}))
    monkeypatch.setattr(tl, "RAW_BUCKET", "raw")
    monkeypatch.setattr(tl, "CURATED_BUCKET", "curated")
    monkeypatch.setattr(tl, "MIN_ROWS", 4000)
    with pytest.raises(DataQualityError):
        tl.lambda_handler({"run_date": "2026-12-20"}, None)

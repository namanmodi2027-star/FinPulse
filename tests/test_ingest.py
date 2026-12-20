import urllib.error

import lambda_ingest as li
import pytest

GOOD = b"Scheme Code;ISIN;...\r\n" + b"x" * 200_000


def test_raw_key_is_one_file_per_day():
    assert li.raw_key("2026-12-20") == "2026/12/20/nav.txt"


def test_run_date_validation():
    assert li.run_date_ist({"run_date": "2026-01-05"}) == "2026-01-05"
    with pytest.raises(ValueError):
        li.run_date_ist({"run_date": "05-01-2026"})


def test_validate_rejects_error_pages():
    with pytest.raises(ValueError):
        li.validate(b"<html>Object moved</html>" * 10_000)
    with pytest.raises(ValueError):
        li.validate(b"Scheme Code;tiny")
    li.validate(GOOD)


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_download_retries_then_succeeds(monkeypatch):
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(1)
        if len(calls) < 3:
            raise urllib.error.URLError("temporary failure")
        return FakeResponse(GOOD)

    sleeps = []
    monkeypatch.setattr(li.urllib.request, "urlopen", fake_urlopen)
    assert li.download("http://x", attempts=4, sleep=sleeps.append) == GOOD
    assert sleeps == [2, 4]  # exponential backoff


def test_download_gives_up(monkeypatch):
    def always_fail(request, timeout):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(li.urllib.request, "urlopen", always_fail)
    with pytest.raises(RuntimeError):
        li.download("http://x", attempts=2, sleep=lambda s: None)


def test_handler_overwrites_same_key(monkeypatch):
    puts = []

    class FakeS3:
        def put_object(self, **kwargs):
            puts.append(kwargs["Key"])

    monkeypatch.setattr(li, "_s3", FakeS3())
    monkeypatch.setattr(li, "RAW_BUCKET", "raw")
    monkeypatch.setattr(li, "download", lambda url: GOOD)
    li.lambda_handler({"run_date": "2026-12-20"}, None)
    li.lambda_handler({"run_date": "2026-12-20"}, None)
    assert puts == ["2026/12/20/nav.txt", "2026/12/20/nav.txt"]  # idempotent: same key

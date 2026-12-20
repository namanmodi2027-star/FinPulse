import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.main import app, get_repo


class FakeRepo:
    def fund_snapshot(self):
        return pd.DataFrame(
            {
                "scheme_code": [1, 2, 3],
                "scheme_name": ["Alpha Small Cap Fund", "Beta Large Cap Fund", "Gamma Liquid Fund"],
                "amc": ["Alpha MF", "Beta MF", "Gamma MF"],
                "scheme_category": ["Small Cap", "Large Cap", "Liquid"],
                "nav": [50.0, 20.0, 1000.0],
                "nav_date": ["2026-12-18"] * 3,
                "return_1y_pct": [30.5, 12.0, float("nan")],
            }
        )

    def history(self, scheme_code, days=365):
        if scheme_code == 404:
            return pd.DataFrame(columns=["nav_date", "nav"])
        return pd.DataFrame({"nav_date": ["2026-12-17", "2026-12-18"], "nav": [49.0, 50.0]})

    def anomalies(self, drop_pct=2.0):
        # Gamma: only IDCW fell (payout). Beta: both options fell (market move).
        return pd.DataFrame(
            {
                "scheme_code": [2, 22, 3, 33],
                "scheme_name": ["Beta Large Cap Fund", "Beta Large Cap Fund", "Gamma Fund", "Gamma Fund"],
                "scheme_category": ["Equity Scheme - Large Cap Fund"] * 2 + ["Equity Scheme - Value Fund"] * 2,
                "plan_type": ["Direct Plan"] * 4,
                "option_type": ["Growth", "IDCW", "IDCW Option", "Growth"],
                "change_pct": [-3.1, -3.1, -8.0, 0.2],
            }
        )


@pytest.fixture
def client():
    app.dependency_overrides[get_repo] = FakeRepo
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_funds_sorted_by_return_and_nan_is_null(client):
    funds = client.get("/funds").json()["funds"]
    assert [f["scheme_code"] for f in funds] == [1, 2, 3]
    assert funds[2]["return_1y_pct"] is None


def test_funds_search(client):
    funds = client.get("/funds", params={"q": "large"}).json()["funds"]
    assert [f["scheme_code"] for f in funds] == [2]


def test_history(client):
    body = client.get("/funds/1/history").json()
    assert body["points"] == 2
    assert client.get("/funds/404/history").status_code == 404


def test_anomalies_have_reasons_and_payout_flag(client):
    rows = client.get("/funds/anomalies").json()["anomalies"]
    by_code = {r["scheme_code"]: r for r in rows}
    assert set(by_code) == {2, 22, 3}  # Gamma Growth (+0.2%) is not an anomaly
    assert by_code[3]["likely_idcw_payout"] is True  # only IDCW fell
    assert by_code[22]["likely_idcw_payout"] is False  # IDCW fell *with* Growth -> market move
    assert by_code[2]["reason"].startswith("Equity market fall")
    assert by_code[3]["news_url"].startswith("https://news.google.com/search?q=")


def test_limit_capped_at_50(client):
    assert client.get("/funds", params={"limit": 51}).status_code == 422


def test_search_matches_all_words_in_any_order(client):
    names = lambda q: [f["scheme_name"] for f in client.get("/funds", params={"q": q}).json()["funds"]]
    assert names("alpha") and all("Alpha" in n for n in names("alpha"))
    assert names("cap small alpha") == ["Alpha Small Cap Fund"]  # words in any order
    assert names("alpha large") == []  # every word must match
    assert names("zzz-no-such-fund") == []

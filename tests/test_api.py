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
        return pd.DataFrame(
            {"scheme_code": [2, 3], "option_type": ["Growth", "IDCW Option"], "change_pct": [-3.1, -8.0]}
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


def test_anomalies_flags_idcw(client):
    rows = client.get("/funds/anomalies").json()["anomalies"]
    assert [r["likely_idcw_payout"] for r in rows] == [False, True]


def test_limit_capped_at_50(client):
    assert client.get("/funds", params={"limit": 51}).status_code == 422

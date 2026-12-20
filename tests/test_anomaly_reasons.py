import pandas as pd

from api.anomaly_reasons import explain


def rows(*items):
    cols = ["scheme_name", "scheme_category", "plan_type", "option_type", "change_pct"]
    return pd.DataFrame(items, columns=cols)


def test_taiwan_fund_all_options_fell_is_overseas_not_payout():
    df = explain(
        rows(
            ("Nippon India Taiwan Equity Fund", "Equity Schemes - Thematic Fund", "Direct Plan", "IDCW option", -2.36),
            ("Nippon India Taiwan Equity Fund", "Equity Schemes - Thematic Fund", "Direct Plan", "Growth Option", -2.36),
        ),
        drop_pct=2.0,
    )
    assert not df["likely_idcw_payout"].any()
    assert all(r.startswith("Overseas move: invests in Taiwan") for r in df["reason"])
    assert "Taiwan+stock+market" in df["news_url"][0]


def test_only_idcw_fell_is_payout():
    df = explain(
        rows(
            ("X Bluechip Fund", "Equity Scheme - Large Cap Fund", "Regular Plan", "IDCW", -6.0),
            ("X Bluechip Fund", "Equity Scheme - Large Cap Fund", "Regular Plan", "Growth", 0.1),
        ),
        drop_pct=2.0,
    )
    assert len(df) == 1 and bool(df["likely_idcw_payout"][0])
    assert df["reason"][0].startswith("Likely IDCW")


def test_sector_commodity_debt_and_market_wide():
    df = explain(
        rows(
            ("A Pharma Fund", "Equity Scheme - Sectoral/ Thematic", None, "Growth", -2.5),
            ("B Gold ETF FoF", "Other Scheme - FoF Domestic", None, "Growth", -3.0),
            ("C Credit Risk Fund", "Debt Scheme - Credit Risk Fund", None, "Growth", -4.0),
            ("D Small Cap Fund", "Equity Scheme - Small Cap Fund", None, "Growth", -2.1),
            ("E Small Cap Fund", "Equity Scheme - Small Cap Fund", None, "Growth", -2.2),
            ("F Small Cap Fund", "Equity Scheme - Small Cap Fund", None, "Growth", -2.3),
        ),
        drop_pct=2.0,
    )
    reason = dict(zip(df["scheme_name"], df["reason"]))
    assert reason["A Pharma Fund"].startswith("Sector move: pharma")
    assert reason["B Gold ETF FoF"].startswith("Commodity move: Gold")
    assert reason["C Credit Risk Fund"].startswith("Unusual for a debt fund")
    assert "3 funds in this category fell together" in reason["D Small Cap Fund"]


def test_empty_input():
    assert explain(rows(), drop_pct=2.0).empty

from datetime import date

import pytest
from nav_parser import parse_nav_text
from sample_data import DAILY, HISTORY


def test_valid_rows_and_section_headers():
    result = parse_nav_text(DAILY)
    by_code = {r["scheme_code"]: r for r in result.records}

    axis = by_code[120465]
    assert axis["nav"] == 61.23
    assert axis["nav_date"] == date(2026, 12, 18)
    assert axis["amc"] == "Axis Mutual Fund"
    assert axis["scheme_type"] == "Open Ended Schemes"
    assert axis["scheme_category"] == "Equity Scheme - Large Cap Fund"
    assert axis["isin_reinvestment"] is None  # "-" means missing

    fmp = by_code[100001]
    assert fmp["scheme_category"] == "Debt Scheme - FMP"  # spaces inside ( ) normalised
    assert fmp["amc"] == "HDFC Mutual Fund"
    assert fmp["nav"] == 1012.75  # thousands separator handled
    assert fmp["plan_type"] is None


def test_bad_lines_are_rejected_with_reasons():
    reasons = parse_nav_text(DAILY).stats["rejected_by_reason"]
    assert reasons == {
        "missing_nav": 1,
        "negative_nav": 1,
        "non_numeric_nav": 1,
        "wrong_field_count": 1,
        "bad_scheme_code": 1,
        "bad_date": 1,
    }


def test_duplicates_keep_latest_line():
    result = parse_nav_text(DAILY)
    hdfc = [r for r in result.records if r["scheme_code"] == 100002]
    assert len(hdfc) == 1 and hdfc[0]["nav"] == 1101.0
    assert result.duplicates == 1


def test_history_format_with_different_column_order():
    result = parse_nav_text(HISTORY)
    assert [r["nav"] for r in result.records] == [23.60, 23.46]
    assert result.records[0]["isin_growth"] == "INF209KB1Y49"
    assert result.records[0]["scheme_category"] == "Equity Scheme - Multi Cap Fund"


def test_not_an_amfi_file():
    with pytest.raises(ValueError):
        parse_nav_text("<html>Object moved</html>")

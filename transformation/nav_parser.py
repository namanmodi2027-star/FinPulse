"""Parse AMFI NAV text files into clean records.

Handles both AMFI formats with one parser, because columns are mapped from the
header row by name instead of by position:

  * daily   NAVAll.txt:  Scheme Code;ISIN...;ISIN...;Scheme Name;Plan;Option;Net Asset Value;Date
  * history report:      Scheme Code;Scheme Name;Plan;Option;ISIN...;ISIN...;Net Asset Value;Date

Lines without ';' are section headers: either a category such as
"Open Ended Schemes(Equity Scheme - Large Cap Fund)" or an AMC name such as
"Axis Mutual Fund". They apply to every data row below them.

Pure Python (no pandas) so it is easy to unit test and cheap to import.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime

# normalised header text -> our column name (None = ignore the column)
COLUMN_ALIASES = {
    "scheme code": "scheme_code",
    "scheme name": "scheme_name",
    "isin div payout/isin growth": "isin_growth",
    "isin div reinvestment": "isin_reinvestment",
    "plan": "plan_type",
    "option": "option_type",
    "net asset value": "nav",
    "date": "nav_date",
    "repurchase price": None,
    "sale price": None,
}
REQUIRED_COLUMNS = {"scheme_code", "scheme_name", "nav", "nav_date"}
MISSING_VALUES = {"", "-", "n.a.", "na", "n/a", "nil"}
CATEGORY_RE = re.compile(r"^(?P<type>.*?Schemes)\s*\((?P<category>.*)\)\s*$", re.IGNORECASE)
DATE_FORMAT = "%d-%b-%Y"  # 18-Dec-2026


@dataclass
class ParseResult:
    records: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)  # {"line_no", "reason", "line"}
    duplicates: int = 0

    @property
    def stats(self) -> dict:
        reasons: dict[str, int] = {}
        for r in self.rejected:
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
        return {
            "valid_rows": len(self.records),
            "rejected_rows": len(self.rejected),
            "duplicate_rows": self.duplicates,
            "rejected_by_reason": reasons,
        }


def _normalise_header(name: str) -> str:
    name = re.sub(r"\s+", " ", name.strip().lower())
    return re.sub(r"\s*/\s*", "/", name)


def _clean(value: str) -> str | None:
    value = value.strip()
    return None if value.lower() in MISSING_VALUES else value


def parse_header(line: str) -> list[str | None]:
    columns = [COLUMN_ALIASES.get(_normalise_header(h), None) for h in line.split(";")]
    missing = REQUIRED_COLUMNS - set(columns)
    if missing:
        raise ValueError(f"header is missing required columns: {sorted(missing)}")
    return columns


def parse_nav_text(text: str) -> ParseResult:
    lines = text.lstrip("﻿").splitlines()
    header_idx = next(
        (i for i, line in enumerate(lines) if ";" in line and "scheme code" in line.lower()), None
    )
    if header_idx is None:
        raise ValueError("no 'Scheme Code' header line found - not an AMFI NAV file?")
    columns = parse_header(lines[header_idx])

    result = ParseResult()
    seen: dict[tuple[int, date], int] = {}
    scheme_type = scheme_category = amc = None

    for line_no, raw in enumerate(lines[header_idx + 1 :], start=header_idx + 2):
        line = raw.strip()
        if not line:
            continue

        if ";" not in line:  # section header line
            match = CATEGORY_RE.match(line)
            if match:
                scheme_type = match.group("type").strip()
                scheme_category = re.sub(r"\s+", " ", match.group("category")).strip()
            else:
                amc = line
            continue

        def reject(reason: str) -> None:
            result.rejected.append({"line_no": line_no, "reason": reason, "line": line[:300]})

        parts = line.split(";")
        if len(parts) != len(columns):
            reject("wrong_field_count")
            continue
        row = {col: parts[i] for i, col in enumerate(columns) if col}

        try:
            scheme_code = int(row["scheme_code"].strip())
        except ValueError:
            reject("bad_scheme_code")
            continue

        scheme_name = _clean(row["scheme_name"])
        if not scheme_name:
            reject("missing_scheme_name")
            continue

        nav_text = _clean(row["nav"])
        if nav_text is None:
            reject("missing_nav")
            continue
        try:
            nav = float(nav_text.replace(",", ""))
        except ValueError:
            reject("non_numeric_nav")
            continue
        if nav < 0:
            reject("negative_nav")
            continue
        if nav == 0:
            reject("zero_nav")
            continue

        try:
            nav_date = datetime.strptime(row["nav_date"].strip(), DATE_FORMAT).date()
        except ValueError:
            reject("bad_date")
            continue

        record = {
            "scheme_code": scheme_code,
            "scheme_name": scheme_name,
            "amc": amc,
            "scheme_type": scheme_type,
            "scheme_category": scheme_category,
            "plan_type": _clean(row.get("plan_type", "")),
            "option_type": _clean(row.get("option_type", "")),
            "isin_growth": _clean(row.get("isin_growth", "")),
            "isin_reinvestment": _clean(row.get("isin_reinvestment", "")),
            "nav": nav,
            "nav_date": nav_date,
        }

        key = (scheme_code, nav_date)
        if key in seen:  # same scheme + date twice: keep the latest line
            result.records[seen[key]] = record
            result.duplicates += 1
        else:
            seen[key] = len(result.records)
            result.records.append(record)

    return result

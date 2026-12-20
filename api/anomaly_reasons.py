"""Explain *why* a fund's NAV probably fell, using simple, transparent rules.

No news API and no AI: the reason is inferred from the fund's own data
(name, category, and how its sibling plans/options moved), and every anomaly
gets a Google News search link so a human can confirm the real cause.

Rules, in order:
  1. IDCW payout  - the IDCW (dividend) option fell but the Growth option of the
                    same plan did not  -> money was paid out, not lost.
  2. Overseas     - fund invests abroad (name/category mentions a country/index)
                    -> that market fell or the rupee strengthened.
  3. Commodity    - gold / silver funds -> metal prices fell.
  4. Sector       - sectoral / thematic equity funds -> that sector fell.
  5. Debt         - a >2% one-day fall is unusual for debt -> investigate.
  6. Equity       - broad equity market fall.
Plus: if several different funds in the same category fell, say so (market-wide).
"""

from __future__ import annotations

import re
from urllib.parse import quote_plus

import pandas as pd

GROWTH_FLAT_PCT = -0.5  # a Growth sibling moving less than this = "didn't fall"

# regex (matched on whole words, case-insensitive) -> label
OVERSEAS = [
    (r"taiwan", "Taiwan"),
    (r"china|greater china", "China"),
    (r"hang seng", "Hong Kong"),
    (r"japan", "Japan"),
    (r"nasdaq", "US (Nasdaq)"),
    (r"nyse|fang\+?", "US tech"),
    (r"s&p 500|us|u\.s\.|america\w*", "US"),
    (r"europe\w*", "Europe"),
    (r"emerging", "emerging markets"),
    (r"asean", "South-East Asia"),
    (r"global|world|international|overseas", "global markets"),
]
# sector word stems (matched at the start of a word)
SECTORS = {
    "pharma": "pharma", "healthcare": "healthcare", "bank": "banking", "financial": "financial services",
    "psu": "PSU", "infra": "infrastructure", "technolog": "technology", "it": "IT", "digital": "digital/tech",
    "consumption": "consumption", "fmcg": "FMCG", "auto": "auto", "energy": "energy", "power": "power",
    "defence": "defence", "manufactur": "manufacturing", "realty": "real estate", "metal": "metals",
    "commodit": "commodities", "mnc": "MNC",
}


def is_idcw(option_type) -> bool:
    text = str(option_type or "").lower()
    return "idcw" in text or "dividend" in text


def _overseas_region(text: str) -> str | None:
    for pattern, label in OVERSEAS:
        if re.search(rf"(?<![a-z])(?:{pattern})(?![a-z])", text):
            return label
    return None


def _sector(text: str) -> str | None:
    for stem, label in SECTORS.items():
        tail = "" if len(stem) > 3 else "(?![a-z])"  # short words like "it" must be whole words
        if re.search(rf"(?<![a-z]){stem}{tail}", text):
            return label
    return None


def news_url(scheme_name: str, region: str | None = None) -> str:
    query = f"{region} stock market" if region else f"{scheme_name} NAV"
    return f"https://news.google.com/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"


def explain(rows: pd.DataFrame, drop_pct: float) -> pd.DataFrame:
    """rows: latest change for every plan/option of each flagged fund.

    Needs columns scheme_name, scheme_category, plan_type, option_type, change_pct.
    Returns only the rows that fell more than drop_pct, with likely_idcw_payout,
    reason and news_url added.
    """
    if rows.empty:
        return rows.assign(likely_idcw_payout=[], reason=[], news_url=[])

    rows = rows.copy()
    rows["_plan"] = rows["plan_type"].fillna("")
    fell = rows["change_pct"] <= -abs(drop_pct)
    flagged = rows[fell].copy()

    # how many *different* funds in each category fell -> market-wide signal
    funds_down_per_category = flagged.groupby("scheme_category")["scheme_name"].nunique()

    payouts, reasons, links = [], [], []
    for _, r in flagged.iterrows():
        name = str(r["scheme_name"] or "")
        category = str(r["scheme_category"] or "")
        text = f" {name} {category} ".lower()
        region = _overseas_region(text)

        siblings = rows[(rows["scheme_name"] == r["scheme_name"]) & (rows["_plan"] == r["_plan"])]
        growth = siblings[~siblings["option_type"].map(is_idcw)]
        payout = bool(
            is_idcw(r["option_type"]) and not growth.empty and (growth["change_pct"] > GROWTH_FLAT_PCT).all()
        )

        if payout:
            reason = "Likely IDCW (dividend) payout: only the dividend option fell; the Growth option didn't."
        elif region:
            reason = f"Overseas move: invests in {region}. A fall there, or a stronger rupee, lowers the NAV."
        elif "gold" in text or "silver" in text:
            metal = "Gold" if "gold" in text else "Silver"
            reason = f"Commodity move: {metal} prices likely fell."
        elif ("sectoral" in text or "thematic" in text) and _sector(text):
            reason = f"Sector move: {_sector(text)} stocks likely fell that day."
        elif "debt" in text or "liquid" in text or "gilt" in text:
            reason = "Unusual for a debt fund - possible credit event or rate shock. Worth investigating."
        elif "equity" in text or "elss" in text or "index" in text:
            reason = "Equity market fall."
        else:
            reason = "Large one-day fall - check the news."

        peers = int(funds_down_per_category.get(r["scheme_category"], 0))
        if not payout and peers >= 3:
            reason += f" {peers} funds in this category fell together (market-wide)."

        payouts.append(payout)
        reasons.append(reason)
        links.append(news_url(re.sub(r"\s+", " ", name), region))

    flagged["likely_idcw_payout"] = payouts
    flagged["reason"] = reasons
    flagged["news_url"] = links
    return flagged.drop(columns="_plan").sort_values("change_pct").reset_index(drop=True)

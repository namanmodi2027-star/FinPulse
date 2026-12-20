"""FinPulse API - 3 read-only endpoints over the curated NAV data.

Run locally:
    AWS_PROFILE=finpulse uvicorn api.main:app --reload
    open http://localhost:8000/docs
"""

from __future__ import annotations

import math
from functools import lru_cache

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import RedirectResponse

from api.anomaly_reasons import explain
from api.repository import AthenaRepository

app = FastAPI(
    title="FinPulse API",
    description="Indian mutual fund NAVs from AMFI, served from S3 Parquet via Athena.",
    version="1.0.0",
)


@lru_cache
def get_repo() -> AthenaRepository:
    return AthenaRepository()


def records(df: pd.DataFrame) -> list[dict]:
    """DataFrame -> JSON-safe list of dicts (NaN becomes null)."""
    out = df.astype(object).to_dict(orient="records")
    for row in out:
        for k, v in row.items():
            if isinstance(v, float) and math.isnan(v):
                row[k] = None
    return out


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/docs")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/funds")
def list_funds(
    q: str | None = Query(None, description="words to find in fund name, AMC or category (all must match)"),
    limit: int = Query(50, ge=1, le=50),
    repo: AthenaRepository = Depends(get_repo),
):
    """Top funds by 1-year return (falls back to name order when there's no 1Y history yet)."""
    try:
        df = repo.fund_snapshot()
    except LookupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if q:
        # every word must appear somewhere in name / AMC / category, in any order:
        # "nippon silver" finds "Nippon India Silver ETF"
        haystack = (
            df["scheme_name"].fillna("") + " " + df["amc"].fillna("") + " " + df["scheme_category"].fillna("")
        ).str.lower()
        for word in q.lower().split():
            df = df[haystack[df.index].str.contains(word, regex=False)]

    df = df.sort_values(["return_1y_pct", "scheme_name"], ascending=[False, True], na_position="last")
    return {"count": int(min(limit, len(df))), "funds": records(df.head(limit))}


# Declared before /funds/{scheme_code}/history so "anomalies" is never read as a scheme code.
@app.get("/funds/anomalies")
def fund_anomalies(
    drop_pct: float = Query(2.0, gt=0, le=50, description="minimum one-day fall, in %"),
    repo: AthenaRepository = Depends(get_repo),
):
    """Funds whose latest NAV fell more than drop_pct % versus their previous NAV.

    Each row has a rule-based `reason` (IDCW payout, overseas market, sector,
    commodity, debt, equity) and a `news_url` to check the real cause.
    """
    try:
        df = repo.anomalies(drop_pct)
    except LookupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    df = explain(df, drop_pct)
    return {"drop_pct": drop_pct, "count": len(df), "anomalies": records(df)}


@app.get("/funds/{scheme_code}/history")
def fund_history(scheme_code: int, repo: AthenaRepository = Depends(get_repo)):
    """Daily NAV for the last year."""
    try:
        df = repo.history(scheme_code, days=365)
    except LookupError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    if df.empty:
        raise HTTPException(status_code=404, detail=f"no NAV history for scheme {scheme_code}")
    return {"scheme_code": scheme_code, "points": len(df), "history": records(df)}

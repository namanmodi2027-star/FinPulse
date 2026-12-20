"""FinPulse dashboard - one page: search, NAV chart, fund table with 1Y return + alerts.

Run locally (API must be running):
    streamlit run dashboard/app.py
Set API_URL to point at a deployed API (e.g. on Render).
"""

import os

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

API_URL = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="FinPulse", page_icon="📈", layout="wide")


@st.cache_data(ttl=600)
def get(path: str, **params):
    response = requests.get(f"{API_URL}{path}", params=params, timeout=90)
    response.raise_for_status()
    return response.json()


st.title("📈 FinPulse")
st.caption("Every mutual fund in India, refreshed daily from AMFI. Data: S3 Parquet, queried with Athena.")

query = st.text_input("Search by fund name, AMC or category", placeholder="e.g. parag parikh, nippon silver, hdfc small cap")

try:
    funds = pd.DataFrame(get("/funds", q=query or None, limit=50)["funds"])
    anomalies = pd.DataFrame(get("/funds/anomalies")["anomalies"])
except requests.RequestException as exc:
    st.error(f"Could not reach the FinPulse API at {API_URL}: {exc}")
    st.stop()

if funds.empty:
    st.info("No funds match that search.")
    st.stop()

flagged = set(anomalies["scheme_code"]) if not anomalies.empty else set()
funds["alert"] = funds["scheme_code"].map(lambda c: "⚠️ NAV fell >2% in a day" if c in flagged else "")

def label(r) -> str:
    variant = " · ".join(str(x) for x in (r.plan_type, r.option_type) if isinstance(x, str) and x)
    return f"{r.scheme_name} - {variant} ({r.scheme_code})" if variant else f"{r.scheme_name} ({r.scheme_code})"


def on_row_click(table_key: str, codes: list[int]):
    """Callback for a table click: remember which fund to chart (runs before the next rerun)."""
    rows = st.session_state[table_key].selection.rows
    if rows:
        st.session_state["picked"] = codes[rows[0]]


# Funds the picker knows about: the search results, plus a fund clicked in the
# anomaly table even if it isn't in the top-50 list.
pool = funds
picked = st.session_state.pop("picked", None)
if picked is not None and picked not in set(funds["scheme_code"]):
    match = anomalies[anomalies["scheme_code"] == picked]
    if not match.empty:
        found = pd.DataFrame(get("/funds", q=match.iloc[0]["scheme_name"], limit=50)["funds"])
        pool = pd.concat([funds, found[found["scheme_code"] == picked]], ignore_index=True)

options = {label(r): r.scheme_code for r in pool.itertuples()}
by_code = {c: lbl for lbl, c in options.items()}
if picked in by_code:
    st.session_state["fund"] = by_code[picked]
    st.toast(f"Showing {by_code[picked]}")
elif st.session_state.get("fund") not in options:
    st.session_state.pop("fund", None)  # stale choice from an older search

choice = st.selectbox(
    f"Fund ({len(options)} matching the search above - type there to find others)", list(options), key="fund"
)
code = options[choice]

left, right = st.columns([3, 1])
with left:
    try:
        history = pd.DataFrame(get(f"/funds/{code}/history")["history"])
        fig = px.line(history, x="nav_date", y="nav", labels={"nav_date": "", "nav": "NAV (₹)"})
        fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=360)
        st.plotly_chart(fig, width="stretch")
    except requests.HTTPError:
        st.warning("No history for this fund yet.")
with right:
    row = pool[pool["scheme_code"] == code].iloc[0]
    st.metric("Latest NAV", f"₹{row['nav']:,.4f}", help=f"as of {row['nav_date']}")
    ret = row.get("return_1y_pct")
    st.metric("1Y return", "—" if pd.isna(ret) else f"{ret:+.2f}%")
    if row["alert"]:
        st.error(row["alert"])

st.subheader("Top funds by 1-year return")
st.caption("👆 Click a row to chart that fund above.")
table = funds.rename(
    columns={
        "scheme_name": "Fund",
        "amc": "AMC",
        "plan_type": "Plan",
        "option_type": "Option",
        "scheme_category": "Category",
        "nav": "NAV (₹)",
        "nav_date": "NAV date",
        "return_1y_pct": "1Y return %",
        "alert": "Anomaly alert",
    }
)[["Fund", "Plan", "Option", "AMC", "Category", "NAV (₹)", "NAV date", "1Y return %", "Anomaly alert"]]
st.dataframe(
    table,
    hide_index=True,
    width="stretch",
    key="funds_table",
    on_select=lambda codes=list(funds["scheme_code"]): on_row_click("funds_table", codes),
    selection_mode="single-row",
)

with st.expander(f"⚠️ Anomalies today ({len(anomalies)})", expanded=not anomalies.empty):
    if anomalies.empty:
        st.write("No fund fell more than 2% versus its previous NAV.")
    else:
        st.caption(
            "**Likely reason** is rule-based (fund type, region, sector, and whether only the dividend "
            "option fell) - not fetched news. Use **🔎 News** to check the real cause. "
            "Click a row to chart that fund."
        )
        view = anomalies.rename(
            columns={
                "scheme_name": "Fund",
                "plan_type": "Plan",
                "option_type": "Option",
                "prev_nav": "Prev NAV",
                "nav": "NAV",
                "nav_date": "NAV date",
                "change_pct": "Change %",
                "reason": "Likely reason",
                "news_url": "News",
            }
        )[["Fund", "Plan", "Option", "Prev NAV", "NAV", "NAV date", "Change %", "Likely reason", "News"]]
        st.dataframe(
            view,
            hide_index=True,
            width="stretch",
            column_config={
                "Likely reason": st.column_config.TextColumn(width="large"),
                "News": st.column_config.LinkColumn(display_text="🔎 News"),
                "Change %": st.column_config.NumberColumn(format="%.2f%%"),
            },
            key="anomaly_table",
            on_select=lambda codes=list(anomalies["scheme_code"]): on_row_click("anomaly_table", codes),
            selection_mode="single-row",
        )

st.caption("Expense ratio isn't in AMFI's daily NAV feed, so it's on the roadmap rather than shown here.")

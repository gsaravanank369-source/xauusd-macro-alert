"""XAUUSD Violet Desk (MYT). Run: streamlit run app.py"""
import html
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="XAUUSD Desk · Violet BI", page_icon="⚜️", layout="wide")

REFRESH = 4 * 3600
UP, DOWN, FLAT = "#34D399", "#FB7185", "#E879F9"
BULL = ("safe haven", "geopolitical", "strike", "attack", "tariff", "cut", "dovish", "war")
BEAR = ("hike", "hawkish", "hotter inflation", "losses", "dips", "yields rise", "stronger dollar")
FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "Investing": "https://www.investing.com/rss/news_11.rss",
}

st.markdown("""<style>
.stApp{background:linear-gradient(180deg,#100B1B,#0B0713);color:#F5F3FF}
[data-testid="stMetric"],.box{background:#161024;border:1.5px solid #7E3AF2;border-radius:10px;padding:10px 14px}
[data-testid="stMetricValue"]{color:#F472B6}
.box{margin-bottom:10px}
</style>""", unsafe_allow_html=True)


@st.cache_data(ttl=300, show_spinner=False)
def prices(symbols, period, interval):
    for symbol in symbols:
        try:
            s = yf.Ticker(symbol).history(period=period, interval=interval, timeout=8)["Close"].dropna()
            if len(s) > 1:
                return symbol, s
        except Exception:
            continue
    return symbols[0], pd.Series(dtype=float)


def side(title):
    """+1 positive for gold, -1 negative, 0 unclear. Whole words only."""
    low = title.lower()
    count = lambda words: sum(bool(re.search(rf"\b{w}s?\b", low)) for w in words)
    score = count(BULL) - count(BEAR)
    return (score > 0) - (score < 0)


@st.cache_data(ttl=300, show_spinner=False)
def news():
    rows, failed = [], []
    for source, url in FEEDS.items():
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=(3, 6))
            r.raise_for_status()
            for item in ET.fromstring(r.content).findall(".//item")[:12]:
                title = html.unescape(item.findtext("title", "")).strip()
                try:
                    when = pd.Timestamp(parsedate_to_datetime(item.findtext("pubDate", "")))
                    when = when.tz_localize("UTC") if when.tzinfo is None else when
                    when = when.tz_convert("Asia/Kuala_Lumpur")
                except Exception:
                    when = pd.NaT
                if title:
                    rows.append((when, source, title, item.findtext("link", "")))
        except Exception:
            failed.append(source)
    rows.sort(key=lambda x: x[0].timestamp() if pd.notna(x[0]) else 0, reverse=True)
    return rows, failed


@st.fragment(run_every=REFRESH)
def dashboard():
    now = pd.Timestamp.now(tz="Asia/Kuala_Lumpur")
    st.markdown(f'<div class="box"><b>⚜️ XAUUSD Desk</b> · MYT {now:%d %b %I:%M %p} · AUTO 4H</div>',
                unsafe_allow_html=True)
    if st.button("↻ Sync"):
        prices.clear()
        news.clear()

    rows, failed = news()
    today = [r for r in rows if pd.notna(r[0]) and r[0].date() == now.date()]
    pool = today or rows
    pos = sum(side(r[2]) == 1 for r in pool)
    neg = sum(side(r[2]) == -1 for r in pool)
    if not pool:
        verdict, tone = "NO DATA", FLAT
    elif pos > neg:
        verdict, tone = "POSITIVE 🟢", UP
    elif neg > pos:
        verdict, tone = "NEGATIVE 🔴", DOWN
    else:
        verdict, tone = "NEUTRAL ⚪", FLAT
    st.markdown(
        f'<div class="box" style="border-color:{tone}">'
        f'<div style="font-size:24px;font-weight:700;color:{tone}">XAUUSD conclusion: {verdict}</div>'
        f'{"Today" if today else "Recent"} headlines: {pos} positive · {neg} negative · '
        f'{len(pool) - pos - neg} unclear</div>', unsafe_allow_html=True)

    markets = [("Gold", ("GC=F", "XAUUSD=X", "GLD")), ("DXY", ("DX-Y.NYB",)),
               ("US 10Y %", ("^TNX",)), ("Oil", ("CL=F", "BZ=F", "USO"))]
    for col, (label, symbols) in zip(st.columns(4), markets):
        symbol, s = prices(symbols, "1mo", "1d")
        if s.empty:
            col.metric(label, "n/a")
        else:
            col.metric(f"{label} · {symbol}", f"{s.iloc[-1]:,.2f}", f"{(s.iloc[-1] / s.iloc[-2] - 1) * 100:+.2f}%")

    symbol, trend = prices(("GC=F", "XAUUSD=X", "GLD"), "5d", "1h")
    if not trend.empty:
        trend = trend.tail(24)
        fig = go.Figure(go.Scatter(x=trend.index.tz_convert("Asia/Kuala_Lumpur"), y=trend,
                                   mode="lines+markers", line=dict(color="#A855F7")))
        fig.update_layout(title=f"XAU Trend (MYT) · {symbol}", height=280, template="plotly_dark",
                          paper_bgcolor="#161024", plot_bgcolor="#161024",
                          margin=dict(l=40, r=10, t=40, b=30))
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

    st.subheader(f"Live News Matrix (MYT) · {len(rows)}")
    if failed:
        st.caption("Down: " + ", ".join(failed))
    label = {1: "🟢 Positive", -1: "🔴 Negative", 0: "⚪ Unclear"}
    if rows:
        table = pd.DataFrame(
            [(r[0].strftime("%d %b %I:%M %p") if pd.notna(r[0]) else "--", label[side(r[2])], r[1], r[2], r[3])
             for r in rows],
            columns=["MYT", "XAU", "Source", "Headline", "Link"])
        st.dataframe(table, hide_index=True, use_container_width=True, height=430,
                     column_config={"Link": st.column_config.LinkColumn(display_text="open")})


try:
    dashboard()
except Exception as exc:
    st.exception(exc)

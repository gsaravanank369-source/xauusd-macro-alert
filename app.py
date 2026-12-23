"""XAUUSD desk (MYT), lean rebuild. Run: streamlit run app.py"""
import html
import xml.etree.ElementTree as ET

import streamlit as st

st.set_page_config(page_title="XAUUSD Desk", page_icon="⚜️", layout="wide")
st.title("⚜️ XAUUSD Desk")
status = st.empty()
status.info("Loading...")

try:
    import pandas as pd
    import requests
    import yfinance as yf
except Exception as exc:
    st.exception(exc)
    st.stop()

REFRESH = 4 * 3600
BULL = ("safe haven", "geopolitical", "strike", "attack", "tariff", "cut", "dovish", "war")
BEAR = ("hike", "hawkish", "hotter inflation", "losses", "dips", "yields rise", "stronger dollar")
FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "Investing": "https://www.investing.com/rss/news_11.rss",
}


@st.cache_data(ttl=300, show_spinner=False)
def prices(symbol):
    try:
        df = yf.Ticker(symbol).history(period="1mo", interval="1d", timeout=8)
        return df["Close"].dropna()
    except Exception:
        return pd.Series(dtype=float)


@st.cache_data(ttl=600, show_spinner=False)
def news():
    rows = []
    for source, url in FEEDS.items():
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=(3, 6))
            r.raise_for_status()
            for item in ET.fromstring(r.content).findall(".//item")[:10]:
                title = html.unescape(item.findtext("title", "")).strip()
                if title:
                    rows.append((source, title, item.findtext("link", "")))
        except Exception:
            continue
    # alternate between sources so the AI does not only see the first feed
    rank = {}
    ordered = []
    for row in rows:
        rank[row[0]] = rank.get(row[0], 0) + 1
        ordered.append((rank[row[0]], row))
    return [row for _, row in sorted(ordered, key=lambda x: x[0])]


@st.fragment(run_every=REFRESH)
def dashboard():
    now = pd.Timestamp.now(tz="Asia/Kuala_Lumpur")
    st.caption(f"Updated {now:%d %b %I:%M %p} MYT · auto-refresh every 4h")
    if st.button("↻ Sync now"):
        prices.clear()
        news.clear()

    moves, gold = {}, pd.Series(dtype=float)
    markets = [("gold", "GC=F", "Gold futures"), ("dxy", "DX-Y.NYB", "DXY"),
               ("us10y", "^TNX", "US 10Y %"), ("oil", "CL=F", "WTI oil")]
    for col, (key, symbol, label) in zip(st.columns(4), markets):
        s = prices(symbol)
        if len(s) < 2:
            col.metric(label, "n/a")
            moves[key] = "n/a"
            continue
        moves[key] = f"{(s.iloc[-1] / s.iloc[-2] - 1) * 100:+.2f}%"
        col.metric(label, f"{s.iloc[-1]:,.2f}", moves[key])
        if key == "gold":
            gold = s

    if not gold.empty:
        st.subheader("Gold, last month")
        st.line_chart(gold, height=250)

    items = news()
    try:
        from ai_predict import render_ai_panel
        render_ai_panel(items, moves, BULL, BEAR)
    except Exception as exc:
        st.error("AI panel failed. Check that ai_predict.py is next to app.py.")
        st.exception(exc)

    st.subheader(f"News ({len(items)})")
    if items:
        st.dataframe(
            pd.DataFrame(items, columns=["Source", "Headline", "Link"]),
            column_config={"Link": st.column_config.LinkColumn(display_text="open")},
            hide_index=True, use_container_width=True,
        )
    else:
        st.warning("No news feed responded.")


try:
    dashboard()
    status.empty()
except Exception as exc:
    status.empty()
    st.exception(exc)

"""Simple Table Dashboard for XAUUSD Prediction & Conclusion (MYT).

Run: streamlit run simple_table_desk.py
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import html
import re
import time as pytime
import xml.etree.ElementTree as ET

import pandas as pd
import pytz
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="XAUUSD Table Desk", page_icon="📊", layout="wide")

MYT = pytz.timezone("Asia/Kuala_Lumpur")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126.0.0.0 Safari/537.36"}

RSS_FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "Investing": "https://www.investing.com/rss/news_11.rss",
}

BULL_RE = re.compile(r"\b(ticks?\s+higher|rises?|ris(?:ing|en)|gains?|climbs?|jumps?|surges?|safe\s+haven|rate\s+cut|dovish)\b", re.I)
BEAR_RE = re.compile(r"\b(drops?|falls?|fall(?:ing|en)|slides?|sinks?|plunges?|hawkish|rate\s+hike|stronger\s+dollar)\b", re.I)
HIGH_RE = re.compile(r"\b(fed|fomc|cpi|pce|inflation|nfp|payroll|tariff|war|strike|attack|yields?|treasury)\b", re.I)


@st.cache_data(ttl=120, show_spinner=False)
def get_quote(symbol: str):
    try:
        df = yf.Ticker(symbol).history(interval="1d", period="1mo", auto_adjust=False)
        if df is None or len(df) < 2:
            return None, None
        s = df["Close"].dropna()
        return float(s.iloc[-1]), float(s.iloc[-2])
    except Exception:
        return None, None


def _parse_date(raw: str):
    if not raw:
        return pd.NaT
    try:
        dt = parsedate_to_datetime(raw.strip())
        ts = pd.Timestamp(dt)
        return ts.tz_convert("UTC") if ts.tzinfo else ts.tz_localize("UTC")
    except Exception:
        return pd.to_datetime(raw, utc=True, errors="coerce")


def _fetch_rss(source: str, url: str):
    rows = []
    try:
        resp = requests.get(url, headers=UA, timeout=(3.0, 6.0))
        resp.raise_for_status()
        root = ET.fromstring(resp.content)
        for elem in root.iter():
            if elem.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
                continue
            title = link = pub = ""
            for ch in elem:
                tag = ch.tag.rsplit("}", 1)[-1]
                if tag == "title" and not title:
                    title = ch.text or ""
                elif tag == "link" and not link:
                    link = ch.attrib.get("href") or (ch.text or "")
                elif tag in ("pubDate", "updated", "published") and not pub:
                    pub = ch.text or ""
            clean_title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
            if clean_title:
                rows.append((_parse_date(pub), source, clean_title, link.strip()))
    except Exception:
        return []
    return rows[:15]


@st.cache_data(ttl=180, show_spinner=False)
def get_news():
    all_rows, seen = [], set()
    with ThreadPoolExecutor(max_workers=len(RSS_FEEDS)) as pool:
        futs = [pool.submit(_fetch_rss, s, u) for s, u in RSS_FEEDS.items()]
        for fut in as_completed(futs):
            for stamp, src, title, link in fut.result():
                key = re.sub(r"\W+", "", title.lower())
                if key and key not in seen:
                    seen.add(key)
                    all_rows.append((stamp, src, title, link))
    all_rows.sort(key=lambda r: r[0].timestamp() if pd.notna(r[0]) else 0.0, reverse=True)
    return all_rows[:30]


def pct_move(last, prev):
    if last is None or not prev:
        return None
    return (last / prev - 1.0) * 100.0


now_myt = pd.Timestamp.now(tz=MYT)
col_t, col_b = st.columns([5, 1])
with col_t:
    st.title("XAUUSD Simple Table Desk")
    st.caption(f"MYT: {now_myt:%d %b %Y %I:%M %p} · Prediction & Conclusion View")
with col_b:
    if st.button("Refresh", width="stretch"):
        get_quote.clear()
        get_news.clear()
        st.rerun()

gold_l, gold_p = get_quote("GC=F")
dxy_l, dxy_p = get_quote("DX-Y.NYB")
tnx_l, tnx_p = get_quote("^TNX")
vix_l, vix_p = get_quote("^VIX")
oil_l, oil_p = get_quote("CL=F")

g_pct = pct_move(gold_l, gold_p)
d_pct = pct_move(dxy_l, dxy_p)
y_diff = (tnx_l - tnx_p) if (tnx_l is not None and tnx_p is not None) else None
v_pct = pct_move(vix_l, vix_p)
o_pct = pct_move(oil_l, oil_p)

news_rows = get_news()
bull_n = sum(1 for _, _, t, _ in news_rows if BULL_RE.search(t))
bear_n = sum(1 for _, _, t, _ in news_rows if BEAR_RE.search(t))
high_n = sum(1 for _, _, t, _ in news_rows if HIGH_RE.search(t))

# Simple -8 to +8 score
score = 0.0
if d_pct is not None:
    score += -2.0 if d_pct >= 0.35 else (-1.0 if d_pct >= 0.15 else (2.0 if d_pct <= -0.35 else (1.0 if d_pct <= -0.15 else 0.0)))
if y_diff is not None:
    score += -2.0 if y_diff >= 0.05 else (-1.0 if y_diff >= 0.02 else (2.0 if y_diff <= -0.05 else (1.0 if y_diff <= -0.02 else 0.0)))
if vix_l is not None:
    score += 1.0 if vix_l >= 20 else (-0.5 if (v_pct is not None and v_pct <= -5.0 and vix_l < 16) else 0.0)
if o_pct is not None and o_pct >= 1.5:
    score += 0.5
news_diff = bull_n - bear_n
score += max(-1.5, min(1.5, news_diff * 0.5))
if g_pct is not None and abs(g_pct) >= 0.75:
    score += 0.5 if g_pct > 0 else -0.5

if score >= 4.0:
    prediction, scalp_plan = "STRONG BULLISH", "Favor 3m/5m buy pullbacks above 15m support"
elif score >= 1.5:
    prediction, scalp_plan = "BULLISH", "Look for longs on dips; avoid chasing top wicks"
elif score <= -4.0:
    prediction, scalp_plan = "STRONG BEARISH", "Favor 3m/5m sell rallies into 15m resistance"
elif score <= -1.5:
    prediction, scalp_plan = "BEARISH", "Look for shorts on rejections; watch USD/yields"
else:
    prediction, scalp_plan = "RANGE / NEUTRAL", "Scalp edges only; cut size & wait for sweep"

divergence = ""
if g_pct is not None and ((score > 0 and g_pct < 0) or (score < 0 and g_pct > 0)):
    divergence = " · DIVERGENCE (watch whipsaws)"

st.subheader("1. Today's Prediction & Conclusion")
st.table(
    pd.DataFrame(
        [
            {
                "Prediction": prediction,
                "Score": f"{score:+.1f} / 8.0",
                "Gold Daily": f"{g_pct:+.2f}%" if g_pct is not None else "n/a",
                "News Balance": f"+{bull_n} Bull / -{bear_n} Bear ({high_n} High)",
                "3m/5m/15m Action": scalp_plan + divergence,
            }
        ]
    )
)

st.subheader("2. Macro Drivers Table")
macro_df = pd.DataFrame(
    [
        {"Driver": "Gold (GC=F)", "Last": f"{gold_l:,.2f}" if gold_l else "n/a", "Change": f"{g_pct:+.2f}%" if g_pct is not None else "n/a", "XAU Effect": "Price tape"},
        {"Driver": "DXY Index", "Last": f"{dxy_l:.2f}" if dxy_l else "n/a", "Change": f"{d_pct:+.2f}%" if d_pct is not None else "n/a", "XAU Effect": "Inverse (usually)"},
        {"Driver": "US 10Y (^TNX)", "Last": f"{tnx_l:.3f}%" if tnx_l else "n/a", "Change": f"{y_diff:+.3f}%" if y_diff is not None else "n/a", "XAU Effect": "Inverse (rates)"},
        {"Driver": "VIX (^VIX)", "Last": f"{vix_l:.2f}" if vix_l else "n/a", "Change": f"{v_pct:+.2f}%" if v_pct is not None else "n/a", "XAU Effect": "Volatility / hedge"},
        {"Driver": "WTI Oil (CL=F)", "Last": f"{oil_l:.2f}" if oil_l else "n/a", "Change": f"{o_pct:+.2f}%" if o_pct is not None else "n/a", "XAU Effect": "Inflation / geo"},
    ]
)
st.dataframe(macro_df, width="stretch", hide_index=True)

st.subheader("3. Latest Headlines Table (MYT)")
formatted_news = []
for stamp, src, title, link in news_rows[:15]:
    t_str = stamp.tz_convert(MYT).strftime("%d %b %I:%M %p") if pd.notna(stamp) else "--"
    if BULL_RE.search(title) and not BEAR_RE.search(title):
        bias = "BULLISH"
    elif BEAR_RE.search(title) and not BULL_RE.search(title):
        bias = "BEARISH"
    else:
        bias = "MIXED/VOL"
    formatted_news.append({"MYT": t_str, "Source": src, "Bias": bias, "Headline": title, "Link": link})

st.dataframe(
    pd.DataFrame(formatted_news),
    width="stretch",
    hide_index=True,
    column_config={"Link": st.column_config.LinkColumn("URL")},
)

"""XAUUSD Violet-Cyber Desk (MYT) — fixed BI layout with Daily XAUUSD Impact Conclusions.

Run: streamlit run app.py
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import html
import re
import threading
import time as pytime
import xml.etree.ElementTree as ET

import pandas as pd
import plotly.graph_objects as go
import pytz
import requests
import json
import streamlit as st
import streamlit.components.v1 as components
import yfinance as yf

st.set_page_config(
    page_title="XAUUSD Desk · Violet BI",
    page_icon="⚜️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MYT = pytz.timezone("Asia/Kuala_Lumpur")
GOLD, CYAN, UP, DOWN, MUTE = (
    "#F59E0B",
    "#60A5FA",
    "#22C55E",
    "#EF4444",
    "#64748B",
)
UA = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}
DEFAULT_REFRESH = 10800  # 3 hours
REFRESH_OPTIONS = [30, 60, 120, 300, 600, 1800, 3600, 10800]


def _fmt_interval(sec: int) -> str:
    if sec >= 3600:
        return f"{sec // 3600}h"
    if sec >= 60:
        return f"{sec // 60}m"
    return f"{sec}s"
MIN_GAP = 60
RSS_MIN_GAP = 120

GOLD_TICKERS = [
    ("GC=F", "COMEX futures"),
    ("XAUUSD=X", "spot proxy"),
    ("GLD", "GLD ETF proxy"),
    ("IAU", "IAU ETF proxy"),
]

OIL_TICKERS = [
    ("CL=F", "WTI Crude"),
    ("BZ=F", "Brent Crude"),
    ("USO", "USO ETF proxy"),
]

RSS_FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "Investing": "https://www.investing.com/rss/news_11.rss",
}

SOURCE_COLORS = {
    "Google News": "#22C55E",
    "FXStreet": "#F59E0B",
    "Investing": "#60A5FA",
}

MACRO_TAGS = [
    ("RATE/FED", ("fed", "fomc", "rate", "rates", "yield", "yields", "treasury", "inflation", "cpi", "pce", "hike", "cut")),
    ("OIL/ENERGY", ("oil", "crude", "opec", "lng", "gas", "tanker")),
    ("DXY/FX", ("dxy", "dollar", "usd", "yen", "eur")),
    ("GEO", ("war", "strike", "attack", "tariff", "tariffs", "sanction", "sanctions", "gaza", "iraq", "libya", "demilitarisation")),
]

HIGH_IMPACT_WORDS = (
    "fed", "fomc", "cpi", "pce", "inflation", "rate hike", "rate cut", "payroll", "nfp",
    "tariff", "tariffs", "war", "strike", "attack", "tanker", "opec", "sanction", "sanctions",
    "yield", "yields", "treasury",
)
BULLISH_GOLD_WORDS = (
    "safe haven", "geopolitical", "strike", "attack", "tariff", "tariffs",
    "rate cut", "cut", "dovish", "war", "yields fall", "weaker dollar",
)
BEARISH_GOLD_WORDS = (
    "rate hike", "hike", "hawkish", "hotter inflation", "losses", "dips",
    "yields rise", "stronger dollar",
)
GOLD_FX_FILTER_WORDS = ("gold", "xau", "xauusd", "bullion", "silver")


def _compile_word_patterns(words):
    return [(w, re.compile(rf"\b{re.escape(w)}\b", re.I)) for w in words]


MACRO_TAG_PATTERNS = [
    (tag, re.compile(rf"\b(?:{'|'.join(re.escape(w) for w in words)})\b", re.I))
    for tag, words in MACRO_TAGS
]
HIGH_IMPACT_PATTERNS = _compile_word_patterns(HIGH_IMPACT_WORDS)
BULLISH_PATTERNS = _compile_word_patterns(BULLISH_GOLD_WORDS)
BEARISH_PATTERNS = _compile_word_patterns(BEARISH_GOLD_WORDS)
GOLD_FX_PATTERN = re.compile(
    rf"\b(?:{'|'.join(re.escape(w) for w in GOLD_FX_FILTER_WORDS)})\b",
    re.I,
)

TAG_EXPLAINER = {
    "RATE/FED": "Fed / rates & yields",
    "OIL/ENERGY": "Oil / energy inflation risk",
    "DXY/FX": "US dollar & FX flows",
    "GEO": "Geopolitical / safe-haven risk",
    "FLOW": "General market flow",
}

st.markdown(
    """<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=Inter:wght@400;500;600;700&display=swap');
:root{
  --rail:#090B0E;
  --bg:#060708;
  --card:#0D1014;
  --card-2:#13171C;
  --line:#1E242B;
  --line-soft:#1A2027;
  --ink:#F1F5F9;
  --muted:#8B95A5;
  --emerald:#22C55E;
  --amber:#F59E0B;
  --red:#EF4444;
}
.stApp{
  background:#060708;
  color:var(--ink);
  font-family:'Inter',system-ui,-apple-system,sans-serif;
}
.block-container{padding:.85rem .95rem 1.3rem;max-width:1780px}
header[data-testid="stHeader"]{background:transparent;height:1.8rem}
div[data-testid="stVerticalBlockBorderWrapper"]{
  background:var(--card)!important;
  border:1px solid var(--line)!important;
  border-radius:10px!important;
  padding:11px 13px!important;
  box-shadow:0 8px 24px rgba(0,0,0,.45)!important;
}
.bi-top{
  display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;
  background:var(--card);border:1px solid var(--line);border-radius:10px;
  padding:9px 14px;margin-bottom:10px;
}
.bi-title-wrap{display:flex;align-items:center;gap:10px;font-family:'Inter',sans-serif}
.bi-title{font-size:18px;font-weight:700;letter-spacing:-.01em;color:#F8FAFC}
.bi-pill{
  font-family:'IBM Plex Mono',monospace;font-size:10.5px;font-weight:600;padding:2px 8px;border-radius:999px;
  border:1px solid rgba(34,197,94,.38);color:#4ADE80;background:rgba(34,197,94,.12);
}
.bi-meta{font-family:'IBM Plex Mono',monospace;font-size:11px;color:var(--muted);font-variant-numeric:tabular-nums}
.impact-banner{
  background:linear-gradient(180deg,#111419 0%,#0D1014 100%);
  border:1px solid var(--line);border-radius:10px;
  padding:11px 14px;margin-bottom:10px;
  box-shadow:0 8px 24px rgba(0,0,0,.45);
}
.impact-head{
  display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;
  margin-bottom:9px;font-family:'IBM Plex Mono',monospace;font-size:11px;
}
.impact-title{font-weight:600;letter-spacing:.05em;color:#E2E8F0;text-transform:uppercase}
.impact-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px}
.impact-card{
  background:#12161B;border:1px solid #222933;border-radius:8px;
  padding:9px 11px;min-width:0;
}
.impact-card.high{border-color:rgba(245,158,11,.48);background:linear-gradient(180deg,rgba(245,158,11,.07),#12161B)}
.impact-card.bull{border-color:rgba(34,197,94,.45);background:linear-gradient(180deg,rgba(34,197,94,.06),#12161B)}
.impact-meta{display:flex;align-items:center;justify-content:space-between;gap:6px;margin-bottom:5px;font-family:'IBM Plex Mono',monospace;font-size:10px}
.impact-badge{padding:1px 6px;border-radius:4px;font-weight:700;letter-spacing:.04em}
.impact-hl{font-size:12.5px;font-weight:600;color:#F8FAFC;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.impact-why{font-size:10.5px;color:#8B95A5;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.conclusion-box{
  background:linear-gradient(180deg,#11151B 0%,#0D1014 100%);
  border:1px solid #252D37;border-radius:10px;
  padding:12px 14px;margin-bottom:10px;
  box-shadow:0 8px 24px rgba(0,0,0,.45);
}
.conc-head{
  display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;
  margin-bottom:7px;
}
.conc-title{
  font-family:'Inter',sans-serif;font-size:13px;font-weight:600;
  letter-spacing:.01em;color:#F1F5F9;
}
.conc-verdict{
  font-family:'IBM Plex Mono',monospace;font-size:10.5px;font-weight:700;
  padding:2px 10px;border-radius:999px;letter-spacing:.04em;
}
.conc-summary{font-size:13px;line-height:1.5;color:#CBD5E1;margin-bottom:9px}
.conc-factors{display:flex;flex-wrap:wrap;gap:6px}
.conc-chip{
  font-family:'IBM Plex Mono',monospace;font-size:10.5px;
  padding:3px 8px;border-radius:6px;border:1px solid #262E38;
  background:#12161B;white-space:nowrap;
}
.bi-panel-title{
  font-size:13px;font-weight:600;color:#F1F5F9;margin-bottom:4px;
  display:flex;align-items:center;justify-content:space-between;gap:8px;
}
.kpi-quad{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));height:218px}
.kpi-cell{
  padding:8px 10px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;
  border-right:1px solid var(--line);border-bottom:1px solid var(--line);
}
.kpi-cell:nth-child(2n){border-right:none}
.kpi-cell:nth-last-child(-n+2){border-bottom:none}
.kpi-icon{font-size:16px;color:#4ADE80;margin-bottom:2px;line-height:1}
.kpi-num{font-family:'IBM Plex Mono',monospace;font-size:20px;font-weight:700;color:#F8FAFC;font-variant-numeric:tabular-nums;line-height:1.15}
.kpi-lbl{font-size:11px;color:#CBD5E1;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.kpi-sub{font-family:'IBM Plex Mono',monospace;font-size:10px;color:var(--muted);margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%}
.bi-table-wrap{
  background:var(--card);border:1px solid var(--line);border-radius:10px;overflow:hidden;
  box-shadow:0 8px 24px rgba(0,0,0,.45);margin-bottom:10px;
}
.bi-table-head{
  display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;
  padding:9px 14px;background:var(--card-2);border-bottom:1px solid var(--line);
  font-size:13px;font-weight:600;color:#F8FAFC;
}
.bi-table-scroll{max-height:420px;overflow-y:auto}
table.bi-grid{width:100%;border-collapse:collapse;font-size:12.5px}
table.bi-grid thead th{
  position:sticky;top:0;z-index:2;
  background:#11151A;color:#8B95A5;
  font-family:'IBM Plex Mono',monospace;font-size:10px;text-transform:uppercase;letter-spacing:.05em;
  text-align:left;padding:8px 12px;border-bottom:1px solid var(--line);
}
table.bi-grid tbody tr{border-bottom:1px solid #181D24}
table.bi-grid tbody tr.row-high{background:rgba(239,68,68,.07);box-shadow:inset 3px 0 0 #EF4444}
table.bi-grid tbody tr.row-med{background:rgba(245,158,11,.06);box-shadow:inset 3px 0 0 #F59E0B}
table.bi-grid tbody tr.row-bull{background:rgba(34,197,94,.07);box-shadow:inset 3px 0 0 #22C55E}
table.bi-grid tbody tr:nth-child(even):not(.row-high):not(.row-med):not(.row-bull){background:rgba(255,255,255,.015)}
table.bi-grid tbody tr:hover{background:#161B22}
table.bi-grid tbody td{padding:7px 12px;vertical-align:middle;color:#CBD5E1}
.col-time{width:136px;font-family:'IBM Plex Mono',monospace;font-size:11px;color:#8B95A5;white-space:nowrap}
.col-imp{width:128px;white-space:nowrap}
.col-src{width:104px;white-space:nowrap}
.col-tag{width:98px;white-space:nowrap}
.col-day{width:110px;font-family:'IBM Plex Mono',monospace;font-size:11px;color:#F1F5F9;white-space:nowrap}
.col-cnt{width:88px;font-family:'IBM Plex Mono',monospace;font-size:11px;color:#94A3B8;white-space:nowrap}
.imp-pill{
  display:inline-block;text-align:center;min-width:104px;padding:2px 7px;border-radius:4px;
  font-family:'IBM Plex Mono',monospace;font-size:9.5px;font-weight:700;letter-spacing:.03em;
}
.src-badge{
  display:inline-block;text-align:center;min-width:84px;padding:2px 7px;border-radius:4px;
  font-family:'IBM Plex Mono',monospace;font-size:10px;font-weight:600;
  border:1px solid var(--sc-b);color:var(--sc);background:var(--sc-bg);
}
.tag-badge{
  display:inline-block;text-align:center;min-width:76px;padding:2px 6px;border-radius:4px;
  font-family:'IBM Plex Mono',monospace;font-size:9.5px;font-weight:600;
  border:1px solid #2A323D;color:#CBD5E1;background:#161B22;
}
table.bi-grid-news{table-layout:fixed;width:100%}
.col-title{overflow:hidden}
.col-title a,.col-title span{display:block;width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
a{color:#E2E8F0!important;text-decoration:none}
a:hover{color:#4ADE80!important;text-decoration:underline;text-underline-offset:2px}
.guard-strip{
  display:flex;align-items:center;flex-wrap:wrap;gap:6px;
  background:var(--card);border:1px solid var(--line);border-radius:8px;
  padding:6px 10px;margin-bottom:10px;
}
.pill{
  display:inline-flex;align-items:center;gap:5px;
  border:1px solid #262E38;border-radius:5px;padding:2px 7px;
  font-family:'IBM Plex Mono',monospace;font-size:10.5px;background:#12161B;white-space:nowrap;
}
.pill-dot{width:6px;height:6px;border-radius:50%;flex-shrink:0}
[data-testid="stExpander"]{background:var(--card)!important;border:1px solid var(--line)!important;border-radius:10px!important;margin-bottom:9px!important}
div.stButton > button{
  background:#14191F!important;color:#E2E8F0!important;border:1px solid #2A333E!important;
  border-radius:7px!important;font-family:'IBM Plex Mono',monospace!important;font-size:11.5px!important;
}
div.stButton > button:hover{border-color:#22C55E!important;color:#4ADE80!important}
@media(max-width:960px){
  .impact-grid{grid-template-columns:1fr}
}
@media(max-width:760px){
  th.col-tag,td.col-tag{display:none}
  .col-time{width:118px;font-size:10px}
}
</style>""",
    unsafe_allow_html=True,
)


def _fmt_myt_ampm(stamp: pd.Timestamp) -> str:
    return stamp.tz_convert(MYT).strftime("%d %b %I:%M %p") if pd.notna(stamp) else "-- -- --:-- --"


@st.cache_resource
def guard_store():
    return {}


@st.cache_resource
def guard_lock():
    return threading.Lock()


def guarded(key, fetch, min_gap=MIN_GAP):
    lock = guard_lock()
    with lock:
        store = guard_store()
        entry = store.setdefault(
            key,
            {"data": None, "tried": 0.0, "fails": 0, "until": 0.0, "min_gap": float(min_gap), "last_err": ""},
        )
        entry["min_gap"] = float(min_gap)
        now = pytime.time()
        if now < entry["until"] or (entry["tried"] and now - entry["tried"] < entry["min_gap"]):
            return entry["data"]
        entry["tried"] = now

    try:
        data = fetch()
        if data is None or len(data) == 0:
            raise ValueError("empty response")
        with lock:
            entry.update(data=data, fails=0, until=0.0, last_err="")
    except Exception as exc:
        with lock:
            entry["fails"] += 1
            wait = min(3600, 300 * (2 ** min(entry["fails"] - 1, 4)))
            response = getattr(exc, "response", None)
            retry_hdr = response.headers.get("Retry-After", "") if response is not None else ""
            retry_sec = int(retry_hdr) if retry_hdr.isdigit() else 0
            entry["until"] = pytime.time() + max(wait, retry_sec)
            entry["last_err"] = type(exc).__name__
    return entry["data"]


def guard_snapshot(prefixes=None):
    now = pytime.time()
    rows = []
    with guard_lock():
        snapshot_items = sorted(guard_store().items())
    for key, entry in snapshot_items:
        if prefixes and not any(key.startswith(p) for p in prefixes):
            continue
        rem_wait = max(0.0, entry.get("until", 0.0) - now)
        min_gap = entry.get("min_gap", float(MIN_GAP))
        tried = entry.get("tried", 0.0)
        rem_gap = max(0.0, min_gap - (now - tried)) if tried else 0.0
        fails = entry.get("fails", 0)
        data = entry.get("data")
        has_data = data is not None and len(data) > 0
        if rem_wait > 0:
            state, tone = f"backoff {int(rem_wait // 60)}m {int(rem_wait % 60)}s", DOWN
        elif fails > 0:
            state, tone = f"retry (x{fails})", GOLD
        elif rem_gap > 0 and not has_data:
            state, tone = f"gap {int(rem_gap)}s", MUTE
        elif has_data:
            state, tone = "ok", UP
        else:
            state, tone = "idle", MUTE
        rows.append((key, state, tone, fails, entry.get("last_err", "")))
    return rows


def _extract_close(df):
    if df is None or df.empty:
        return pd.DataFrame()
    close = df["Close"] if "Close" in df else df.iloc[:, 0]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    out = close.dropna().to_frame(name="Close")
    out.index = pd.to_datetime(out.index, utc=True)
    return out


@st.cache_data(ttl=60, show_spinner=False)
def history(symbol, interval, period, cache_bucket=0):
    def fetch():
        raw_df = yf.Ticker(symbol).history(interval=interval, period=period, auto_adjust=False)
        return _extract_close(raw_df)

    data = guarded(f"yf:{symbol}|{interval}|{period}", fetch, min_gap=MIN_GAP)
    return data if isinstance(data, pd.DataFrame) else pd.DataFrame()


def quote(symbol, cache_bucket=0):
    df = history(symbol, "1d", "1mo", cache_bucket=cache_bucket)
    if len(df) < 2:
        return None, None
    return float(df["Close"].iloc[-1]), float(df["Close"].iloc[-2])


def intraday_quote(symbol, cache_bucket=0):
    """Return (last, prev_daily_close, bar_note) using latest 5m bar with 1d fallback."""
    last, prev = quote(symbol, cache_bucket=cache_bucket)
    live = history(symbol, "5m", "5d", cache_bucket=cache_bucket)
    note = "1d"
    if not live.empty:
        last = float(live["Close"].iloc[-1])
        note = "5m " + live.index[-1].tz_convert(MYT).strftime("%I:%M %p")
    return last, prev, note


def _vix_regime(vix_val):
    if vix_val is None:
        return "n/a", MUTE
    if vix_val < 15:
        return "CALM", UP
    if vix_val < 20:
        return "NORMAL", CYAN
    if vix_val < 30:
        return "ELEVATED", GOLD
    return "PANIC", DOWN


def gold_quote_with_fallback(cache_bucket=0):
    primary_sym = GOLD_TICKERS[0][0]
    for idx, (sym, label) in enumerate(GOLD_TICKERS):
        last, prev = quote(sym, cache_bucket=cache_bucket)
        if last is None:
            continue
        live = history(sym, "5m", "5d", cache_bucket=cache_bucket)
        note = "spot proxy (not QNDA)" if sym == "XAUUSD=X" else f"{label} · proxy"
        if not live.empty:
            last = float(live["Close"].iloc[-1])
            bar_myt = live.index[-1].tz_convert(MYT).strftime("%d %b %I:%M %p")
            note += f" · {bar_myt} MYT"
        fallback_note = "" if idx == 0 else f" ←{primary_sym}"
        return f"GOLD · {sym}{fallback_note}", last, prev, note, sym
    return f"GOLD · {primary_sym}", None, None, "all gold proxies unavailable", primary_sym


def oil_quote_with_fallback(cache_bucket=0):
    primary_sym, primary_lbl = OIL_TICKERS[0]
    for idx, (sym, label) in enumerate(OIL_TICKERS):
        last, prev = quote(sym, cache_bucket=cache_bucket)
        if last is None:
            continue
        live = history(sym, "5m", "5d", cache_bucket=cache_bucket)
        note = label
        if not live.empty:
            last = float(live["Close"].iloc[-1])
            bar_myt = live.index[-1].tz_convert(MYT).strftime("%d %b %I:%M %p")
            note += f" · {bar_myt}"
        fallback_note = "" if idx == 0 else f" ←{primary_sym}"
        return f"OIL · {sym}{fallback_note}", last, prev, note
    return f"OIL · {primary_sym}", None, None, f"{primary_lbl} unavailable"


def fetch_feed_bytes(url):
    resp = requests.get(url, headers=UA, timeout=(3.0, 6.0))
    resp.raise_for_status()
    return resp.content


def _parse_pub_date(raw_date: str):
    if not raw_date:
        return pd.NaT
    cleaned = raw_date.strip()
    try:
        dt = parsedate_to_datetime(cleaned)
        ts = pd.Timestamp(dt)
        return ts.tz_convert("UTC") if ts.tzinfo else ts.tz_localize("UTC")
    except Exception:
        return pd.to_datetime(cleaned, utc=True, errors="coerce")


def _parse_rss_items(raw_bytes):
    try:
        root = ET.fromstring(raw_bytes)
        items = []
        for elem in root.iter():
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag in ("item", "entry"):
                title = link = when = ""
                for child in elem:
                    ctag = child.tag.rsplit("}", 1)[-1]
                    if ctag == "title" and not title:
                        title = child.text or ""
                    elif ctag == "link":
                        href = child.attrib.get("href", "")
                        rel = child.attrib.get("rel", "alternate")
                        if href and rel in ("alternate", ""):
                            link = link or href
                        elif child.text and not link:
                            link = child.text
                    elif ctag == "guid" and not link:
                        link = child.text or ""
                    elif ctag in ("pubDate", "updated", "published") and not when:
                        when = child.text or ""
                items.append((title, link, when))
        if items:
            return items
    except ET.ParseError:
        pass
    text = raw_bytes.decode("utf-8", "ignore").replace("<![CDATA[", "").replace("]]>", "")
    return [
        (title, link, "")
        for title, link in re.findall(r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", text, re.S)
    ]


def _fetch_single_feed(source: str, url: str):
    raw = guarded(f"rss:{source}", lambda u=url: fetch_feed_bytes(u), min_gap=RSS_MIN_GAP)
    if not raw:
        return source, []
    try:
        items = _parse_rss_items(raw)
        parsed = []
        for title, link, when in items[:18]:
            clean_title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
            clean_link = html.unescape(link).strip()
            norm_title = re.sub(r"\s+-\s+[^-]{2,40}$", "", clean_title).strip().lower()
            dedupe_key = re.sub(r"\W+", "", norm_title) or clean_link
            stamp = _parse_pub_date(when)
            parsed.append((dedupe_key, stamp, clean_title, clean_link, source))
        return source, parsed
    except Exception:
        return source, []


@st.cache_data(ttl=60, show_spinner=False)
def headlines(cache_bucket=0):
    out, seen, failed = [], set(), []
    with ThreadPoolExecutor(max_workers=len(RSS_FEEDS)) as pool:
        futures = [pool.submit(_fetch_single_feed, src, url) for src, url in RSS_FEEDS.items()]
        results = {}
        for fut in as_completed(futures):
            src, rows = fut.result()
            results[src] = rows
    for source in RSS_FEEDS:
        rows = results.get(source, [])
        if not rows:
            failed.append(source)
            continue
        for dedupe_key, stamp, clean_title, clean_link, src in rows:
            if dedupe_key and dedupe_key not in seen:
                seen.add(dedupe_key)
                out.append((stamp, clean_title, clean_link, src))
    out.sort(key=lambda row: row[0].timestamp() if pd.notna(row[0]) else 0.0, reverse=True)
    return out[:36], failed


def session_myt(now_myt: pd.Timestamp) -> str:
    h = now_myt.hour
    if 7 <= h < 15:
        return "Asia (MYT)"
    if 15 <= h < 20:
        return "London (MYT)"
    if 20 <= h <= 23:
        return "LDN/NY Overlap"
    return "NY / Late (MYT)"


def _matched_words(text: str, patterns):
    return [word for word, pat in patterns if pat.search(text)]


def _headline_tag(title: str) -> str:
    for tag, pat in MACRO_TAG_PATTERNS:
        if pat.search(title):
            return tag
    return "FLOW"


NEGATION_PREFIX_RE = re.compile(
    r"(?:no|not|never|unlikely|rules?\s+out|avoids?|averts?|halts?|pauses?|delays?|cancels?|drops?|snaps?)\b(?:\s+\w+){0,3}\s+$",
    re.I,
)
DEESCALATION_RE = re.compile(
    r"\b(?:ceasefire|peace\s+talks?|de-?escalat\w*|truce|no\s+(?:immediate\s+)?plan\s+to\s+(?:attack|strike))\b",
    re.I,
)


def _matched_words_unnegated(text: str, patterns):
    hits = []
    for word, pat in patterns:
        m = pat.search(text)
        if not m:
            continue
        prefix = text[max(0, m.start() - 36):m.start()]
        if NEGATION_PREFIX_RE.search(prefix):
            continue
        hits.append(word)
    return hits


def _news_impact(title: str, stamp: pd.Timestamp, now_myt: pd.Timestamp):
    is_today = pd.notna(stamp) and stamp.tz_convert(MYT).date() == now_myt.date()
    hits = _matched_words(title, HIGH_IMPACT_PATTERNS)
    bull_words = _matched_words_unnegated(title, BULLISH_PATTERNS)
    bear_words = _matched_words_unnegated(title, BEARISH_PATTERNS)
    bull_hits = len(bull_words)
    bear_hits = len(bear_words)
    if DEESCALATION_RE.search(title):
        bear_hits += 1

    if len(hits) >= 2 or (is_today and len(hits) >= 1):
        level, color, bg = "HIGH", DOWN, "rgba(239,68,68,.2)"
    elif hits or _headline_tag(title) in ("RATE/FED", "OIL/ENERGY", "GEO"):
        level, color, bg = "MED", GOLD, "rgba(245,158,11,.18)"
    else:
        level, color, bg = "LOW", MUTE, "rgba(124,111,155,.16)"

    if bull_hits > bear_hits:
        bias, bias_col = "XAU TAILWIND", UP
    elif bear_hits > bull_hits:
        bias, bias_col = "XAU HEADWIND", DOWN
    else:
        bias, bias_col = "VOLATILITY", CYAN

    reason = f"Matches: {', '.join(hits[:3])}" if hits else ("Today's session flow" if is_today else "General tape")
    return level, color, bg, bias, bias_col, reason, is_today, hits


def _build_daily_conclusions(items, now_myt: pd.Timestamp):
    """Aggregate RSS headlines per MYT calendar day with bias & one-line XAUUSD conclusion."""
    buckets = {}
    for stamp, title, _, _ in items:
        if pd.notna(stamp):
            day_key = stamp.tz_convert(MYT).date()
        else:
            day_key = None
        entry = buckets.setdefault(
            day_key,
            {
                "total": 0,
                "high": 0,
                "bull": 0,
                "bear": 0,
                "vol": 0,
                "tags": Counter(),
                "drivers": Counter(),
                "sample_high": "",
            },
        )
        level, _, _, bias, _, _, _, hits = _news_impact(title, stamp, now_myt)
        tag = _headline_tag(title)
        entry["total"] += 1
        entry["tags"][tag] += 1
        for h in hits:
            entry["drivers"][h.lower()] += 1
        if level == "HIGH":
            entry["high"] += 1
            if not entry["sample_high"]:
                entry["sample_high"] = title
        if bias == "XAU TAILWIND":
            entry["bull"] += 1
        elif bias == "XAU HEADWIND":
            entry["bear"] += 1
        else:
            entry["vol"] += 1

    dated_keys = sorted([k for k in buckets if k is not None], reverse=True)
    if None in buckets:
        dated_keys.append(None)

    today_date = now_myt.date()
    rows = []
    for dk in dated_keys:
        b = buckets[dk]
        if dk is None:
            label = "Undated"
        elif dk == today_date:
            label = f"Today ({dk.strftime('%d %b')})"
        elif (today_date - dk).days == 1:
            label = f"Yesterday ({dk.strftime('%d %b')})"
        else:
            label = dk.strftime("%a %d %b")

        non_flow = [(t, c) for t, c in b["tags"].most_common() if t != "FLOW"]
        dom_tag = non_flow[0][0] if non_flow else "FLOW"
        top_drivers = [w for w, _ in b["drivers"].most_common(3)]
        driver_str = ", ".join(top_drivers) if top_drivers else "broad headlines"
        dom_desc = TAG_EXPLAINER.get(dom_tag, dom_tag)

        net = b["bull"] - b["bear"]
        if net >= 3 or (net >= 2 and b["high"] >= 2):
            verdict, v_col, v_bg, row_cls = "STRONG BULLISH", UP, "rgba(34,197,94,.24)", "row-bull"
            stance = "Strong bullish news day for XAUUSD — buyers favored."
        elif net > 0:
            verdict, v_col, v_bg, row_cls = "BULLISH", UP, "rgba(34,197,94,.16)", "row-bull"
            stance = "Bullish news lean for XAUUSD — supportive backdrop."
        elif net <= -3 or (net <= -2 and b["high"] >= 2):
            verdict, v_col, v_bg, row_cls = "STRONG BEARISH", DOWN, "rgba(239,68,68,.24)", "row-high"
            stance = "Strong bearish news day for XAUUSD — sellers favored."
        elif net < 0:
            verdict, v_col, v_bg, row_cls = "BEARISH", DOWN, "rgba(239,68,68,.16)", "row-high"
            stance = "Bearish news lean for XAUUSD — rallies face pressure."
        elif b["high"] > 0:
            verdict, v_col, v_bg, row_cls = "VOLATILE", GOLD, "rgba(245,158,11,.18)", "row-med"
            stance = "Mixed high-impact news — expect two-way swings."
        else:
            verdict, v_col, v_bg, row_cls = "NEUTRAL", MUTE, "rgba(124,111,155,.16)", ""
            stance = "Quiet news day — gold mainly follows DXY and US 10Y yields."

        summary = (
            f"{dom_desc} led ({b['high']} high-impact; keys: {driver_str}). "
            f"{stance}"
        )
        rows.append(
            {
                "date_key": dk,
                "label": label,
                "total": b["total"],
                "high": b["high"],
                "bull": b["bull"],
                "bear": b["bear"],
                "vol": b["vol"],
                "dom_tag": dom_tag,
                "drivers": driver_str,
                "verdict": verdict,
                "v_col": v_col,
                "v_bg": v_bg,
                "row_cls": row_cls,
                "summary": summary,
            }
        )
    return rows


def _build_today_conclusion(
    gold, gold_prev, dxy, dxy_prev, tn, tn_prev, oil, oil_prev, vix, vix_prev, daily_rows, now_myt
):
    """Daily XAUUSD conclusion using daily (1d) macro bars + today's RSS news balance."""
    score = 0.0
    max_score = 8.0
    factors = []
    reasons = []

    def pct(last, prev):
        if last is None or not prev:
            return None
        return (last / prev - 1.0) * 100.0

    g_pct = pct(gold, gold_prev)
    d_pct = pct(dxy, dxy_prev)
    y_diff = (tn - tn_prev) if (tn is not None and tn_prev is not None) else None
    o_pct = pct(oil, oil_prev)
    v_pct = pct(vix, vix_prev)

    # DXY (daily, up to ±2.0)
    if d_pct is not None:
        if d_pct <= -0.35:
            score += 2.0
            factors.append((f"DXY {d_pct:+.2f}% · +2.0", UP))
            reasons.append(f"USD dropped {abs(d_pct):.2f}% today, giving gold strong upside support")
        elif d_pct <= -0.15:
            score += 1.0
            factors.append((f"DXY {d_pct:+.2f}% · +1.0", UP))
            reasons.append(f"USD softened {abs(d_pct):.2f}% today, helping gold")
        elif d_pct >= 0.35:
            score -= 2.0
            factors.append((f"DXY {d_pct:+.2f}% · −2.0", DOWN))
            reasons.append(f"USD surged {d_pct:+.2f}% today, putting heavy pressure on gold")
        elif d_pct >= 0.15:
            score -= 1.0
            factors.append((f"DXY {d_pct:+.2f}% · −1.0", DOWN))
            reasons.append(f"USD firmed {d_pct:+.2f}% today, capping gold upside")
        else:
            factors.append((f"DXY {d_pct:+.2f}% · 0.0", MUTE))

    # US 10Y Yield (daily, up to ±2.0)
    if y_diff is not None:
        if y_diff <= -0.05:
            score += 2.0
            factors.append((f"10Y {y_diff:+.3f}% · +2.0", UP))
            reasons.append(f"US 10Y yield fell {abs(y_diff):.3f}%, strongly supporting gold")
        elif y_diff <= -0.02:
            score += 1.0
            factors.append((f"10Y {y_diff:+.3f}% · +1.0", UP))
            reasons.append(f"US 10Y yield dipped {abs(y_diff):.3f}%, modestly supporting gold")
        elif y_diff >= 0.05:
            score -= 2.0
            factors.append((f"10Y {y_diff:+.3f}% · −2.0", DOWN))
            reasons.append(f"US 10Y yield jumped {y_diff:+.3f}%, weighing heavily on gold")
        elif y_diff >= 0.02:
            score -= 1.0
            factors.append((f"10Y {y_diff:+.3f}% · −1.0", DOWN))
            reasons.append(f"US 10Y yield edged up {y_diff:+.3f}%, adding pressure to gold")
        else:
            factors.append((f"10Y {y_diff:+.3f}% · 0.0", MUTE))

    # VIX Fear Gauge (daily)
    if vix is not None:
        regime, r_col = _vix_regime(vix)
        if vix >= 30:
            score += 1.5
            factors.append((f"VIX {vix:.1f} {regime} · +1.5", DOWN))
            reasons.append(f"VIX is in panic mode ({vix:.1f}), boosting safe-haven demand")
        elif vix >= 20 or (v_pct is not None and v_pct >= 6.0):
            score += 1.0
            factors.append((f"VIX {vix:.1f} {regime} · +1.0", GOLD))
            reasons.append(f"elevated VIX ({vix:.1f}) supports safe-haven gold demand")
        elif v_pct is not None and v_pct <= -5.0 and vix < 16:
            score -= 0.5
            factors.append((f"VIX {vix:.1f} {regime} · −0.5", MUTE))
            reasons.append(f"calm, falling VIX ({vix:.1f}) reduces safe-haven demand")
        else:
            factors.append((f"VIX {vix:.1f} {regime} · 0.0", r_col))

    # Oil (daily inflation / geo watch)
    if o_pct is not None:
        if abs(o_pct) >= 1.5:
            score += 0.5 if o_pct > 0 else 0.0
            tag_w = "+0.5" if o_pct > 0 else "0.0"
            factors.append((f"Oil {o_pct:+.2f}% · {tag_w}", GOLD))
            reasons.append(f"oil moved {o_pct:+.2f}% today, affecting inflation/geopolitical risk")
        else:
            factors.append((f"Oil {o_pct:+.2f}% · 0.0", CYAN))

    # Today's Daily News Balance (up to ±2.0)
    today_row = next((r for r in daily_rows if r["date_key"] == now_myt.date()), None)
    if today_row:
        w = 2.0 if today_row["high"] >= 2 else 1.5
        if today_row["verdict"] in ("TAILWIND", "BULLISH", "STRONG BULLISH"):
            score += w
            factors.append((f"News +{today_row['bull']}/−{today_row['bear']} · +{w:.1f}", UP))
            reasons.append(f"today's {today_row['dom_tag']} headlines lean bullish ({today_row['drivers']})")
        elif today_row["verdict"] in ("HEADWIND", "BEARISH", "STRONG BEARISH"):
            score -= w
            factors.append((f"News +{today_row['bull']}/−{today_row['bear']} · −{w:.1f}", DOWN))
            reasons.append(f"today's {today_row['dom_tag']} headlines lean bearish ({today_row['drivers']})")
        else:
            factors.append((f"News +{today_row['bull']}/−{today_row['bear']} · 0.0", CYAN))
            if today_row["high"] > 0:
                reasons.append(f"{today_row['high']} high-impact {today_row['dom_tag']} news item(s) keep the day two-way")
    else:
        factors.append(("News · None today", MUTE))

    if score >= 4.0:
        verdict, v_col, v_bg = "STRONG BULLISH", UP, "rgba(34,197,94,.24)"
        headline = "Today XAUUSD is rising strongly — Strong Bullish."
    elif score >= 1.5:
        verdict, v_col, v_bg = "BULLISH", UP, "rgba(34,197,94,.16)"
        headline = "Today XAUUSD leans higher — Bullish."
    elif score <= -4.0:
        verdict, v_col, v_bg = "STRONG BEARISH", DOWN, "rgba(239,68,68,.24)"
        headline = "Today XAUUSD is falling strongly — Strong Bearish."
    elif score <= -1.5:
        verdict, v_col, v_bg = "BEARISH", DOWN, "rgba(239,68,68,.16)"
        headline = "Today XAUUSD leans lower — Bearish."
    else:
        verdict, v_col, v_bg = "RANGE / NEUTRAL", GOLD, "rgba(245,158,11,.18)"
        headline = "Today XAUUSD is mixed — Range / Neutral."

    gold_txt = (
        f"Gold daily move is {g_pct:+.2f}%." if g_pct is not None else "Daily gold price proxy unavailable."
    )
    reason_txt = "; ".join(reasons) if reasons else "daily macro drivers and news flow are mostly flat"
    summary = f"{headline} {gold_txt} Why: {reason_txt}. (Daily score: {score:+.1f} / {max_score:.0f})"
    return verdict, v_col, v_bg, summary, factors


def _source_badge(src):
    base = SOURCE_COLORS.get(src, "#22C55E")
    return (
        f'<span class="src-badge" style="--sc:{base};--sc-b:{base}66;--sc-bg:{base}1F">'
        f"{html.escape(src)}</span>"
    )


def _fmt_pct(last, prev):
    if last is None or not prev:
        return "n/a", MUTE
    pct = (last / prev - 1) * 100
    arrow = "▲" if pct > 0 else ("▼" if pct < 0 else "■")
    tone = UP if pct > 0 else (DOWN if pct < 0 else MUTE)
    return f"{arrow} {abs(pct):.2f}%", tone


def _donut_chart(gold, gold_prev, dxy, dxy_prev, tn, tn_prev, oil, oil_prev, vix, vix_prev):
    vals = [
        max(0.05, abs((gold / gold_prev - 1) * 100)) if (gold and gold_prev) else 1.0,
        max(0.05, abs((dxy / dxy_prev - 1) * 100)) if (dxy and dxy_prev) else 1.0,
        max(0.05, abs(tn - tn_prev)) if (tn is not None and tn_prev is not None) else 1.0,
        max(0.05, abs((oil / oil_prev - 1) * 100)) if (oil and oil_prev) else 1.0,
        max(0.05, abs((vix / vix_prev - 1) * 100)) if (vix and vix_prev) else 1.0,
    ]
    fig = go.Figure(
        go.Pie(
            labels=["XAU", "DXY", "10Y", "Oil", "VIX"],
            values=vals,
            hole=0.68,
            marker=dict(colors=["#22C55E", "#60A5FA", "#475569", "#F59E0B", "#EF4444"], line=dict(color="#0D1014", width=2)),
            text=[f"{(v / sum(vals)) * 100:.0f}%" if sum(vals) and (v / sum(vals)) >= 0.05 else "" for v in vals],
            textinfo="text",
            textposition="inside",
            textfont=dict(color="#F5F3FF", size=11, family="IBM Plex Mono"),
            hovertemplate="%{label}: %{percent} (%{value:.3f})<extra></extra>",
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=8, t=4, b=4),
        height=195,
        showlegend=True,
        legend=dict(orientation="h", y=-0.16, x=0.5, xanchor="center", font=dict(color="#CBD5E1", size=10)),
        annotations=[dict(text="Macro Mix", x=0.5, y=0.5, font=dict(size=12, color="#CBD5E1"), showarrow=False)],
    )
    return fig


def _lollipop_trend(df_5m: pd.DataFrame, mode: str):
    if df_5m.empty:
        fig = go.Figure()
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=175)
        return fig
    s = df_5m["Close"].copy()
    s.index = s.index.tz_convert(MYT)
    if mode == "H":
        grp = s.resample("1h").last().dropna().tail(24)
    elif mode == "D":
        grp = s.resample("1d").last().dropna().tail(14)
    else:
        grp = s.tail(24)
    x_lbl = [ts.strftime("%d %I:%M %p") if mode != "D" else ts.strftime("%d %b") for ts in grp.index]
    y_val = [float(v) for v in grp.values]
    base = min(y_val) * 0.999 if y_val else 0

    stem_x, stem_y = [], []
    for x, y in zip(x_lbl, y_val):
        stem_x.extend([x, x, None])
        stem_y.extend([base, y, None])

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=stem_x,
            y=stem_y,
            mode="lines",
            line=dict(color="#16A34A", width=2),
            hoverinfo="skip",
            showlegend=False,
        )
    )
    fig.add_trace(
        go.Scatter(
            x=x_lbl,
            y=y_val,
            mode="markers",
            marker=dict(color="#4ADE80", size=8, line=dict(color="#0D1014", width=1)),
            hovertemplate="%{x} MYT<br>%{y:,.2f}<extra></extra>",
            showlegend=False,
        )
    )
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=46, r=12, t=6, b=26),
        height=175,
        xaxis=dict(showgrid=False, nticks=8, color="#8B95A5", tickfont=dict(size=10, family="IBM Plex Mono")),
        yaxis=dict(showgrid=True, gridcolor="rgba(148,163,184,.12)", color="#8B95A5", tickfont=dict(size=10, family="IBM Plex Mono")),
    )
    return fig


def _hbar_chart(items_pairs, title_x, color_hex, ref_val=None):
    labels = [p[0] for p in items_pairs][::-1]
    vals = [p[1] for p in items_pairs][::-1]
    fig = go.Figure(
        go.Bar(
            x=vals,
            y=labels,
            orientation="h",
            marker=dict(color=vals, colorscale=[[0, "#14532D"], [0.55, "#16A34A"], [1, color_hex]], line=dict(width=0)),
            hovertemplate="%{y}: %{x}<extra></extra>",
        )
    )
    if ref_val is not None:
        fig.add_vline(x=ref_val, line_dash="solid", line_color="#F59E0B", line_width=1.4)
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=12, t=6, b=26),
        height=230,
        xaxis=dict(title=title_x, showgrid=False, color="#8B95A5", tickfont=dict(size=10, family="IBM Plex Mono")),
        yaxis=dict(showgrid=False, color="#F5F3FF", tickfont=dict(size=11)),
    )
    return fig


def _daily_sentiment_chart(daily_rows):
    dated = [r for r in daily_rows if r["date_key"] is not None][:7][::-1]
    if not dated:
        fig = go.Figure()
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=210)
        return fig
    labels = [r["label"] for r in dated]
    fig = go.Figure()
    fig.add_trace(go.Bar(name="Tailwind", x=labels, y=[r["bull"] for r in dated], marker_color=UP))
    fig.add_trace(go.Bar(name="Volatility", x=labels, y=[r["vol"] for r in dated], marker_color=CYAN))
    fig.add_trace(go.Bar(name="Headwind", x=labels, y=[r["bear"] for r in dated], marker_color=DOWN))
    fig.update_layout(
        barmode="stack",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=30, r=10, t=8, b=28),
        height=210,
        legend=dict(orientation="h", y=1.16, x=0.5, xanchor="center", font=dict(color="#CBD5E1", size=10)),
        xaxis=dict(showgrid=False, color="#CBD5E1", tickfont=dict(size=10, family="IBM Plex Mono")),
        yaxis=dict(showgrid=True, gridcolor="rgba(148,163,184,.12)", color="#8B95A5", tickfont=dict(size=10, family="IBM Plex Mono")),
    )
    return fig


def _reset_guards_and_caches():
    st.session_state["force_tick"] = st.session_state.get("force_tick", 0) + 1
    with guard_lock():
        for entry in guard_store().values():
            entry["tried"] = entry["until"] = 0.0
            entry["fails"] = 0
            entry["last_err"] = ""
    history.clear()
    headlines.clear()


def _tv_widget_html(symbol: str, interval: str, container_id: str, height: int = 460) -> str:
    cfg = {
        "autosize": True,
        "symbol": symbol,
        "interval": interval,
        "timezone": "Asia/Kuala_Lumpur",
        "theme": "dark",
        "style": "1",
        "locale": "en",
        "backgroundColor": "#0D1014",
        "gridColor": "rgba(148,163,184,0.08)",
        "hide_top_toolbar": False,
        "hide_legend": False,
        "allow_symbol_change": False,
        "save_image": False,
        "calendar": False,
        "support_host": "https://www.tradingview.com",
    }
    cfg_json = json.dumps(cfg)
    return (
        f"<!doctype html><html><head><style>"
        f"html,body{{margin:0;padding:0;height:{height}px;width:100%;overflow:hidden;background:#0D1014;}}"
        f"</style></head><body>"
        f'<div class="tradingview-widget-container" style="height:{height}px;width:100%">'
        f'<div id="{container_id}" style="height:{height}px;width:100%"></div>'
        f'<script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>'
        f"{cfg_json}"
        f"</script></div></body></html>"
    )


def _calc_rsi(series: pd.Series, period: int = 14):
    if len(series) < period + 2:
        return None
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, adjust=False).mean()
    last_loss = float(loss.iloc[-1])
    if last_loss == 0:
        return 100.0
    rs = float(gain.iloc[-1]) / last_loss
    return 100.0 - (100.0 / (1.0 + rs))


def _ema_bias(df: pd.DataFrame):
    if df is None or len(df) < 25:
        return "N/A", MUTE, None, None
    close = df["Close"]
    e9 = float(close.ewm(span=9, adjust=False).mean().iloc[-1])
    e21 = float(close.ewm(span=21, adjust=False).mean().iloc[-1])
    diff_pct = (e9 / e21 - 1.0) * 100.0 if e21 else 0.0
    if diff_pct >= 0.02:
        return "BULLISH", UP, e9, e21
    if diff_pct <= -0.02:
        return "BEARISH", DOWN, e9, e21
    return "FLAT", MUTE, e9, e21


def _analyze_chart_and_news(gold_1h: pd.DataFrame, gold_4h: pd.DataFrame, daily_verdict: str):
    """Combine proxy 4H/1H technicals (EMA 9/21, RSI-14, range pos) with daily news/macro verdict."""
    b4, c4, _, _ = _ema_bias(gold_4h)
    b1, c1, _, _ = _ema_bias(gold_1h)
    rsi4 = _calc_rsi(gold_4h["Close"], 14) if not gold_4h.empty else None

    rng_pos = None
    if gold_4h is not None and len(gold_4h) >= 12:
        recent = gold_4h["Close"].tail(24)
        lo, hi = float(recent.min()), float(recent.max())
        last = float(recent.iloc[-1])
        if hi > lo:
            rng_pos = (last - lo) / (hi - lo) * 100.0

    news_dir = (
        "BULLISH" if "BULLISH" in daily_verdict
        else ("BEARISH" if "BEARISH" in daily_verdict else "NEUTRAL")
    )

    if news_dir == "BULLISH" and b4 == "BULLISH":
        verdict, v_col, v_bg = "ALIGNED BULLISH", UP, "rgba(34,197,94,.20)"
        summary = "Daily macro/news AND 4H chart trend both lean bullish — favor buy setups on 1H pullbacks into support."
    elif news_dir == "BEARISH" and b4 == "BEARISH":
        verdict, v_col, v_bg = "ALIGNED BEARISH", DOWN, "rgba(239,68,68,.20)"
        summary = "Daily macro/news AND 4H chart trend both lean bearish — favor sell setups on 1H rallies into resistance."
    elif news_dir in ("BULLISH", "BEARISH") and b4 in ("BULLISH", "BEARISH") and news_dir != b4:
        verdict, v_col, v_bg = "CONFLICT / WAIT", GOLD, "rgba(245,158,11,.18)"
        summary = f"Daily news/macro is {news_dir}, but the 4H chart trend is {b4}. Wait for 4H/1H confirmation before committing."
    else:
        verdict, v_col, v_bg = "MIXED / RANGE", CYAN, "rgba(96,165,250,.16)"
        summary = "Macro/news or 4H trend is flat right now. Watch 4H/1H range extremes on the Pepperstone charts."

    if rsi4 is not None:
        if rsi4 >= 70:
            rsi_lbl, rsi_col = f"4H RSI {rsi4:.0f} (Overbought)", GOLD
        elif rsi4 <= 30:
            rsi_lbl, rsi_col = f"4H RSI {rsi4:.0f} (Oversold)", GOLD
        elif rsi4 >= 55:
            rsi_lbl, rsi_col = f"4H RSI {rsi4:.0f} (Bullish)", UP
        elif rsi4 <= 45:
            rsi_lbl, rsi_col = f"4H RSI {rsi4:.0f} (Bearish)", DOWN
        else:
            rsi_lbl, rsi_col = f"4H RSI {rsi4:.0f} (Neutral)", MUTE
    else:
        rsi_lbl, rsi_col = "4H RSI n/a", MUTE

    chips = [
        (f"4H EMA9/21 · {b4}", c4),
        (f"1H Proxy · {b1}", c1),
        (rsi_lbl, rsi_col),
    ]
    if rng_pos is not None:
        chips.append((f"24-bar 4H Pos · {rng_pos:.0f}%", CYAN if 25 <= rng_pos <= 75 else GOLD))
    chips.append((f"Daily News · {news_dir}", UP if news_dir == "BULLISH" else (DOWN if news_dir == "BEARISH" else MUTE)))
    return verdict, v_col, v_bg, summary, chips


def _render_dashboard(refresh_sec: int, auto_refresh: bool, force_tick: int, show_guards: bool, source_filter: str):
    now_myt = pd.Timestamp.now(tz=MYT)
    cache_bucket = int(pytime.time() // max(refresh_sec, 30)) + force_tick
    sess_lbl = session_myt(now_myt)

    t_l, t_m, t_r = st.columns([3.4, 2.6, 1.0])
    with t_l:
        st.markdown(
            f'<div class="bi-top">'
            f'<div class="bi-title-wrap"><span class="bi-title">Performance</span>'
            f'<span class="bi-pill">XAUUSD · DAILY VIEW</span></div>'
            f'<div class="bi-meta">DATE: {now_myt:%d %b %Y} · {"AUTO " + _fmt_interval(refresh_sec) if auto_refresh else "MANUAL SYNC"}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
    with t_m:
        topic_filter = st.radio(
            "Lens",
            ["All", "Macro/Rates", "Oil/Geo", "Gold/FX"],
            horizontal=True,
            label_visibility="collapsed",
            key="topic_filter",
        )
    with t_r:
        if st.button("↻ Sync", use_container_width=True):
            _reset_guards_and_caches()
            st.rerun()

    _, gold, gold_prev, _, gold_sym = gold_quote_with_fallback(cache_bucket=cache_bucket)
    gold_title = f"GOLD · {gold_sym}" + ("" if gold_sym == GOLD_TICKERS[0][0] else f" ←{GOLD_TICKERS[0][0]}")
    dxy_last, dxy_prev = quote("DX-Y.NYB", cache_bucket=cache_bucket)
    tn_last, tn_prev = quote("^TNX", cache_bucket=cache_bucket)
    vix_last, vix_prev = quote("^VIX", cache_bucket=cache_bucket)
    oil_title, oil_last, oil_prev, oil_note = oil_quote_with_fallback(cache_bucket=cache_bucket)
    dxy_note = tn_note = "Daily (1d)"

    g_pct, g_col = _fmt_pct(gold, gold_prev)
    d_pct, d_col = _fmt_pct(dxy_last, dxy_prev)
    y_pct, y_col = _fmt_pct(tn_last, tn_prev)
    v_pct, v_col_pct = _fmt_pct(vix_last, vix_prev)
    vix_regime_lbl, vix_regime_col = _vix_regime(vix_last)
    o_pct, o_col = _fmt_pct(oil_last, oil_prev)

    gold_5m = history(gold_sym, "5m", "5d", cache_bucket=cache_bucket)
    gold_1h = history(gold_sym, "1h", "1mo", cache_bucket=cache_bucket)
    gold_4h = (
        gold_1h["Close"].resample("4h").last().dropna().to_frame(name="Close")
        if not gold_1h.empty else pd.DataFrame()
    )
    items, failed = headlines(cache_bucket=cache_bucket)

    daily_rows = _build_daily_conclusions(items, now_myt)
    verdict, v_col, v_bg, conc_summary, conc_factors = _build_today_conclusion(
        gold, gold_prev, dxy_last, dxy_prev, tn_last, tn_prev, oil_last, oil_prev,
        vix_last, vix_prev, daily_rows, now_myt
    )

    today_scored = []
    for stamp, title, link, src in items:
        level, col, bg, bias, bias_col, reason, is_today, _ = _news_impact(title, stamp, now_myt)
        rank = (1 if is_today else 0, {"HIGH": 3, "MED": 2, "LOW": 1}[level], stamp.timestamp() if pd.notna(stamp) else 0.0)
        today_scored.append((rank, stamp, title, link, src, level, col, bg, bias, bias_col, reason, is_today))
    today_scored.sort(key=lambda r: r[0], reverse=True)
    top_3 = today_scored[:3]
    high_cnt = sum(1 for r in today_scored if r[11] and r[5] == "HIGH")
    today_cnt = sum(1 for r in today_scored if r[11])

    cards_html = []
    for _, stamp, title, link, src, level, col, bg, bias, bias_col, reason, _ in top_3:
        when_str = _fmt_myt_ampm(stamp)
        card_cls = "impact-card high" if level == "HIGH" else ("impact-card bull" if bias == "XAU TAILWIND" else "impact-card")
        safe_title = html.escape(title)
        hl_html = f'<a href="{html.escape(link)}" target="_blank" rel="noopener noreferrer">{safe_title}</a>' if link.startswith("http") else safe_title
        cards_html.append(
            f'<div class="{card_cls}">'
            f'<div class="impact-meta">'
            f'<span class="impact-badge" style="color:{col};background:{bg};border:1px solid {col}66">{level} IMPACT</span>'
            f'<span style="color:{bias_col};font-weight:700">{bias}</span>'
            f'<span style="color:#A79BC6">{when_str} · {html.escape(src)}</span>'
            f"</div>"
            f'<div class="impact-hl" title="{safe_title}">{hl_html}</div>'
            f'<div class="impact-why">{html.escape(reason)}</div>'
            f"</div>"
        )
    st.markdown(
        f'<div class="impact-banner">'
        f'<div class="impact-head">'
        f'<span class="impact-title">⚡ Today\'s News Impact Highlight (MYT {now_myt:%d %b})</span>'
        f'<span class="bi-meta">TODAY ITEMS: <strong style="color:#4ADE80">{today_cnt}</strong> · HIGH IMPACT: <strong style="color:{DOWN}">{high_cnt}</strong></span>'
        f"</div>"
        f'<div class="impact-grid">{"".join(cards_html)}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )

    chips_html = "".join(
        f'<span class="conc-chip" style="color:{c};border-color:{c}55">{html.escape(txt)}</span>'
        for txt, c in conc_factors
    )
    st.markdown(
        f'<div class="conclusion-box">'
        f'<div class="conc-head">'
        f'<span class="conc-title">🧭 Today\'s Daily XAUUSD Conclusion (Strong Bullish / Strong Bearish)</span>'
        f'<span class="conc-verdict" style="color:{v_col};background:{v_bg};border:1px solid {v_col}66">{verdict}</span>'
        f"</div>"
        f'<div class="conc-summary">{html.escape(conc_summary)}</div>'
        f'<div class="conc-factors">{chips_html}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )

    top_l, top_c, top_r = st.columns([1.15, 1.05, 1.45])
    with top_l:
        with st.container(border=True):
            st.markdown(
                '<div class="kpi-quad">'
                f'<div class="kpi-cell"><div class="kpi-icon">⚜️</div><div class="kpi-num">{f"{gold:,.2f}" if gold else "n/a"}</div><div class="kpi-lbl">{html.escape(gold_title)}</div><div class="kpi-sub" style="color:{g_col}">{g_pct}</div></div>'
                f'<div class="kpi-cell"><div class="kpi-icon">💵</div><div class="kpi-num">{f"{dxy_last:.2f}" if dxy_last else "n/a"}</div><div class="kpi-lbl">DXY Index</div><div class="kpi-sub" style="color:{d_col}">{d_pct} · {html.escape(dxy_note)}</div></div>'
                f'<div class="kpi-cell"><div class="kpi-icon">📉</div><div class="kpi-num">{f"{tn_last:.3f}%" if tn_last else "n/a"}</div><div class="kpi-lbl">US 10Y Yield</div><div class="kpi-sub" style="color:{y_col}">{y_pct} · {html.escape(tn_note)}</div></div>'
                f'<div class="kpi-cell"><div class="kpi-icon">⚡</div><div class="kpi-num" style="color:{vix_regime_col}">{f"{vix_last:.2f}" if vix_last else "n/a"}</div><div class="kpi-lbl">VIX · {vix_regime_lbl}</div><div class="kpi-sub" style="color:{v_col_pct}">{v_pct} · Oil {o_pct}</div></div>'
                "</div>",
                unsafe_allow_html=True,
            )
    with top_c:
        with st.container(border=True):
            st.markdown('<div class="bi-panel-title">Macro Volatility Mix</div>', unsafe_allow_html=True)
            st.plotly_chart(
                _donut_chart(gold, gold_prev, dxy_last, dxy_prev, tn_last, tn_prev, oil_last, oil_prev, vix_last, vix_prev),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with top_r:
        with st.container(border=True):
            hdr_l, hdr_r = st.columns([2.2, 1.2])
            with hdr_l:
                st.markdown('<div class="bi-panel-title">XAU Trend (MYT)</div>', unsafe_allow_html=True)
            with hdr_r:
                if hasattr(st, "segmented_control"):
                    trend_mode = st.segmented_control(
                        "Res", ["D", "H", "M"], default="D", label_visibility="collapsed", key="trend_mode"
                    )
                else:
                    trend_mode = st.radio(
                        "Res", ["D", "H", "M"], index=0, horizontal=True, label_visibility="collapsed", key="trend_mode"
                    )
            st.plotly_chart(
                _lollipop_trend(gold_5m, trend_mode or "D"),
                use_container_width=True,
                config={"displayModeBar": False},
            )

    # Live TradingView Pepperstone XAUUSD Charts (4H & 1H) + Combined Chart/News Analysis
    tv_4h, tv_1h = st.columns(2)
    with tv_4h:
        with st.container(border=True):
            st.markdown('<div class="bi-panel-title">PEPPERSTONE:XAUUSD · 4H (TradingView Live)</div>', unsafe_allow_html=True)
            components.html(_tv_widget_html("PEPPERSTONE:XAUUSD", "240", "tv_xau_4h", height=460), height=470)
    with tv_1h:
        with st.container(border=True):
            st.markdown('<div class="bi-panel-title">PEPPERSTONE:XAUUSD · 1H (TradingView Live)</div>', unsafe_allow_html=True)
            components.html(_tv_widget_html("PEPPERSTONE:XAUUSD", "60", "tv_xau_1h", height=460), height=470)

    cn_verdict, cn_col, cn_bg, cn_summary, cn_chips = _analyze_chart_and_news(gold_1h, gold_4h, verdict)
    cn_chips_html = "".join(
        f'<span class="conc-chip" style="color:{c};border-color:{c}55">{html.escape(txt)}</span>'
        for txt, c in cn_chips
    )
    st.markdown(
        f'<div class="conclusion-box">'
        f'<div class="conc-head">'
        f'<span class="conc-title">📊 Chart + News Analysis (4H/1H Proxy Technicals vs Daily Verdict)</span>'
        f'<span class="conc-verdict" style="color:{cn_col};background:{cn_bg};border:1px solid {cn_col}66">{cn_verdict}</span>'
        f"</div>"
        f'<div class="conc-summary">{html.escape(cn_summary)}</div>'
        f'<div class="conc-factors">{cn_chips_html}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )

    # Per-Day XAUUSD Impact Conclusion Matrix + Daily Sentiment Chart
    d_l, d_r = st.columns([2.2, 1.1])
    with d_l:
        daily_html = []
        for r in daily_rows:
            rcls = f' class="{r["row_cls"]}"' if r["row_cls"] else ""
            daily_html.append(
                f"<tr{rcls}>"
                f'<td class="col-day">{html.escape(r["label"])}</td>'
                f'<td class="col-imp"><span class="imp-pill" style="color:{r["v_col"]};background:{r["v_bg"]};border:1px solid {r["v_col"]}66">{r["verdict"]}</span></td>'
                f'<td class="col-cnt">{r["total"]} / <span style="color:{DOWN}">{r["high"]}H</span></td>'
                f'<td class="col-cnt"><span style="color:{UP}">+{r["bull"]}</span> · <span style="color:{DOWN}">−{r["bear"]}</span> · <span style="color:{CYAN}">{r["vol"]}V</span></td>'
                f'<td class="col-tag"><span class="tag-badge">{html.escape(r["dom_tag"])}</span></td>'
                f"<td>{html.escape(r['summary'])}</td>"
                f"</tr>"
            )
        empty_daily = '<tr><td class="col-day">--</td><td colspan="5">No dated headlines yet to build daily conclusions.</td></tr>'
        st.markdown(
            f'<div class="bi-table-wrap"><div class="bi-table-head"><span>📅 Daily XAUUSD Impact Conclusion (MYT) · {len(daily_rows)} day(s)</span>'
            f'<span class="bi-meta">Items / High-Impact · +Bull / −Bear / Vol</span></div>'
            f'<div class="bi-table-scroll"><table class="bi-grid"><thead><tr>'
            f'<th class="col-day">Day</th><th class="col-imp">Bias</th><th class="col-cnt">Feed</th><th class="col-cnt">Balance</th><th class="col-tag">Driver</th><th>Daily Conclusion (Rates / News / Macro)</th>'
            f'</tr></thead><tbody>{"".join(daily_html) or empty_daily}</tbody></table></div></div>',
            unsafe_allow_html=True,
        )
    with d_r:
        with st.container(border=True):
            st.markdown('<div class="bi-panel-title">Daily News Balance (MYT)</div>', unsafe_allow_html=True)
            st.plotly_chart(_daily_sentiment_chart(daily_rows), use_container_width=True, config={"displayModeBar": False})

    snapshot = guard_snapshot()
    degraded = [row for row in snapshot if row[1] not in ("ok", "idle")]
    if show_guards or degraded:
        pills = "".join(
            f'<span class="pill" style="border-color:{tone}66;color:{tone}">'
            f'<span class="pill-dot" style="background:{tone}"></span>'
            f"{html.escape(key.replace('yf:', '').replace('rss:', ''))}: {html.escape(state)}</span>"
            for key, state, tone, _, _ in snapshot
        )
        st.markdown(f'<div class="guard-strip">{pills}</div>', unsafe_allow_html=True)

    s_col, q_col = st.columns([1.4, 2.6])
    with s_col:
        top_n = st.slider("Top N Headlines / Tags", min_value=4, max_value=14, value=7)
    with q_col:
        query_txt = st.text_input("Filter", placeholder="Filter tape (Fed, CPI, oil, gold)...", label_visibility="collapsed").strip().lower()

    filtered = list(items)
    if source_filter != "All":
        filtered = [r for r in filtered if r[3] == source_filter]
    if topic_filter == "Macro/Rates":
        filtered = [r for r in filtered if _headline_tag(r[1]) in ("RATE/FED", "DXY/FX")]
    elif topic_filter == "Oil/Geo":
        filtered = [r for r in filtered if _headline_tag(r[1]) in ("OIL/ENERGY", "GEO")]
    elif topic_filter == "Gold/FX":
        filtered = [r for r in filtered if GOLD_FX_PATTERN.search(r[1])]
    if query_txt:
        filtered = [r for r in filtered if query_txt in r[1].lower() or query_txt in r[3].lower()]

    tag_counts, src_counts = {}, {}
    for _, title, _, src in filtered:
        t = _headline_tag(title)
        tag_counts[t] = tag_counts.get(t, 0) + 1
        src_counts[src] = src_counts.get(src, 0) + 1
    top_tags = sorted(tag_counts.items(), key=lambda x: x[1], reverse=True)[:top_n] or [("FLOW", 0)]
    top_srcs = sorted(src_counts.items(), key=lambda x: x[1], reverse=True)[:top_n] or [("RSS", 0)]

    b_l, b_c, b_r = st.columns([1.05, 1.05, 1.5])
    with b_l:
        with st.container(border=True):
            st.markdown('<div class="bi-panel-title">Macro Tag Volume</div>', unsafe_allow_html=True)
            st.plotly_chart(
                _hbar_chart(top_tags, "Headlines", "#22C55E", ref_val=max(1, top_tags[0][1] * 0.7)),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with b_c:
        with st.container(border=True):
            st.markdown('<div class="bi-panel-title">Feed Share</div>', unsafe_allow_html=True)
            st.plotly_chart(
                _hbar_chart(top_srcs, "Items", "#4ADE80", ref_val=max(1, top_srcs[0][1] * 0.7)),
                use_container_width=True,
                config={"displayModeBar": False},
            )
    with b_r:
        down_txt = f" · <span style='color:{DOWN}'>DOWN: {html.escape(', '.join(failed))}</span>" if failed else ""
        rows_html = []
        for stamp, title, link, src in filtered[:24]:
            level, col, bg, bias, _, _, _, _ = _news_impact(title, stamp, now_myt)
            when_str = _fmt_myt_ampm(stamp)
            safe_title = html.escape(title)
            tag = _headline_tag(title)
            row_cls = ' class="row-high"' if level == "HIGH" else (' class="row-med"' if level == "MED" else "")
            link_html = (
                f'<a href="{html.escape(link)}" target="_blank" rel="noopener noreferrer" title="{safe_title}">{safe_title}</a>'
                if link.startswith("http")
                else f'<span title="{safe_title}">{safe_title}</span>'
            )
            rows_html.append(
                f"<tr{row_cls}>"
                f'<td class="col-time">{when_str}</td>'
                f'<td class="col-imp"><span class="imp-pill" style="color:{col};background:{bg};border:1px solid {col}66" title="{html.escape(bias)}">{level}</span></td>'
                f'<td class="col-src">{_source_badge(src)}</td>'
                f'<td class="col-tag"><span class="tag-badge">{html.escape(tag)}</span></td>'
                f'<td class="col-title">{link_html}</td>'
                f"</tr>"
            )
        empty = '<tr><td class="col-time">--</td><td class="col-imp">-</td><td class="col-src">-</td><td class="col-tag">-</td><td class="col-title">No headlines match filter.</td></tr>'
        st.markdown(
            f'<div class="bi-table-wrap"><div class="bi-table-head"><span>Live News Matrix (MYT) · {len(filtered)}</span><span>{down_txt}</span></div>'
            f'<div class="bi-table-scroll"><table class="bi-grid bi-grid-news"><thead><tr>'
            f'<th class="col-time">MYT</th><th class="col-imp">Impact</th><th class="col-src">Source</th><th class="col-tag">Tag</th><th>Headline</th>'
            f'</tr></thead><tbody>{"".join(rows_html) or empty}</tbody></table></div></div>',
            unsafe_allow_html=True,
        )


def main():
    with st.expander("Controls & Auto-refresh", expanded=False):
        c1, c2, c3, c4 = st.columns([1.2, 2, 1.4, 1.2])
        with c1:
            auto_refresh = st.toggle("Auto-refresh", value=False)
        with c2:
            refresh_sec = st.select_slider("Interval", options=REFRESH_OPTIONS, value=DEFAULT_REFRESH, format_func=_fmt_interval)
        with c3:
            source_filter = st.selectbox("Source", ["All", *RSS_FEEDS.keys()], index=0)
        with c4:
            show_guards = st.toggle("Guard pills", value=False)

    force_tick = st.session_state.get("force_tick", 0)
    interval = refresh_sec if auto_refresh else None

    @st.fragment(run_every=interval)
    def live_dashboard():
        _render_dashboard(refresh_sec, auto_refresh, force_tick, show_guards, source_filter)

    live_dashboard()


main()

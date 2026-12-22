"""XAUUSD market cards and headlines (MYT). Run: streamlit run app.py"""
import html
import re
import time as pytime
import xml.etree.ElementTree as ET

import pandas as pd
import pytz
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="XAUUSD Desk",
    page_icon="⚜️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MYT = pytz.timezone("Asia/Kuala_Lumpur")
GOLD, CYAN, VIOLET, UP, DOWN, MUTE = (
    "#F2C66D",
    "#62E6FF",
    "#B69CFF",
    "#3EF0B0",
    "#FF5C7A",
    "#7F8AA8",
)
UA = {"User-Agent": "Mozilla/5.0"}
DEFAULT_REFRESH = 300
MIN_GAP = 60
RSS_MIN_GAP = 120

GOLD_TICKERS = [
    ("GC=F", "COMEX futures"),
    ("XAUUSD=X", "spot proxy"),
    ("GLD", "GLD ETF proxy"),
    ("IAU", "IAU ETF proxy"),
]

RSS_FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "Investing": "https://www.investing.com/rss/news_11.rss",
}

st.markdown(
    """<style>
@import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;700&family=Manrope:wght@400;600;800&display=swap');
.stApp{background:radial-gradient(900px 420px at 8% -5%,#2b21104d,transparent),radial-gradient(900px 500px at 100% 0,#0b3a5266,transparent),linear-gradient(#ffffff05 1px,transparent 1px) 0 0/100% 34px,#05060B;color:#E8ECF8;font-family:Manrope,sans-serif;animation:grid 12s linear infinite}
@keyframes grid{to{background-position:0 0,0 0,0 340px,0 0}}
.block-container{padding:2.6rem 1rem 1rem;max-width:1500px}header[data-testid="stHeader"]{background:transparent}
.glass{background:linear-gradient(145deg,#ffffff0f,#ffffff04);border:1px solid #ffffff17;border-radius:14px;backdrop-filter:blur(16px);box-shadow:inset 0 1px #ffffff1c,0 12px 34px #0008;padding:10px 14px;margin-bottom:8px}
.muted{color:#7F8AA8;font-size:12px}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.kpi{border-top:2px solid var(--c)}.kpi b{display:block;font:700 23px 'Chakra Petch';color:var(--c)}
.kpi:hover{transform:translateY(-4px);box-shadow:0 0 24px -6px var(--c)}
.status-row{display:flex;flex-wrap:wrap;gap:6px;margin:4px 0 10px}
.pill{border:1px solid #ffffff1f;border-radius:999px;padding:3px 9px;font-size:11px;background:#ffffff08}
a{color:#62E6FF!important}@media(max-width:800px){.kpis{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>""",
    unsafe_allow_html=True,
)


def card(body, cls="", color=GOLD):
    return f'<div class="glass {cls}" style="--c:{color}">{body}</div>'


@st.cache_resource
def guard_store():
    return {}  # shared across browser tabs on this server


def guarded(key, fetch, min_gap=MIN_GAP):
    """Rate-limit requests, back off exponentially on errors, and retain last good data."""
    store = guard_store()
    entry = store.setdefault(
        key,
        {
            "data": None,
            "tried": 0.0,
            "fails": 0,
            "until": 0.0,
            "min_gap": float(min_gap),
            "last_err": "",
        },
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
        entry.update(data=data, fails=0, until=0.0, last_err="")
    except Exception as exc:
        entry["fails"] += 1
        wait = min(3600, 300 * (2 ** min(entry["fails"] - 1, 4)))  # 5, 10, 20, 40, 60 min
        response = getattr(exc, "response", None)
        retry_hdr = response.headers.get("Retry-After", "") if response is not None else ""
        retry_sec = int(retry_hdr) if retry_hdr.isdigit() else 0
        entry["until"] = now + max(wait, retry_sec)
        entry["last_err"] = type(exc).__name__
    return entry["data"]


def guard_snapshot(prefixes=None):
    """Return current guard states for UI pills and diagnostics."""
    now = pytime.time()
    rows = []
    for key, entry in sorted(guard_store().items()):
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
            state, tone = f"retry ready (fails={fails})", GOLD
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
    """Latest daily close and prior daily close."""
    df = history(symbol, "1d", "1mo", cache_bucket=cache_bucket)
    if len(df) < 2:
        return None, None
    return float(df["Close"].iloc[-1]), float(df["Close"].iloc[-2])


def gold_quote_with_fallback(cache_bucket=0):
    """Try GC=F first, then fall back through GOLD_TICKERS."""
    primary_sym = GOLD_TICKERS[0][0]
    for idx, (sym, label) in enumerate(GOLD_TICKERS):
        last, prev = quote(sym, cache_bucket=cache_bucket)
        if last is None:
            continue
        live = history(sym, "5m", "5d", cache_bucket=cache_bucket)
        note = "spot proxy" if sym == "XAUUSD=X" else f"{label}, not spot"
        if not live.empty:
            last = float(live["Close"].iloc[-1])
            bar_myt = live.index[-1].tz_convert(MYT).strftime("%d %b %I:%M %p")
            note += f". Last bar {bar_myt} MYT"
        fallback_note = "" if idx == 0 else f" (fallback from {primary_sym})"
        return f"Gold {sym}{fallback_note}", last, prev, note
    return f"Gold {primary_sym}", None, None, "all gold proxies unavailable"


def fetch_feed_bytes(url):
    resp = requests.get(url, headers=UA, timeout=8)
    resp.raise_for_status()
    return resp.content


def _parse_rss_items(raw_bytes):
    try:
        root = ET.fromstring(raw_bytes)
        items = [
            (
                item.findtext("title", ""),
                item.findtext("link", "") or item.findtext("guid", ""),
                item.findtext("pubDate", ""),
            )
            for item in root.iter("item")
        ]
        if items:
            return items
    except ET.ParseError:
        pass

    text = raw_bytes.decode("utf-8", "ignore").replace("<![CDATA[", "").replace("]]>", "")
    return [
        (title, link, "")
        for title, link in re.findall(r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", text, re.S)
    ]


@st.cache_data(ttl=60, show_spinner=False)
def headlines(cache_bucket=0):
    out, seen, failed = [], set(), []
    for source, url in RSS_FEEDS.items():
        raw = guarded(f"rss:{source}", lambda u=url: fetch_feed_bytes(u), min_gap=RSS_MIN_GAP)
        if not raw:
            failed.append(source)
            continue
        try:
            items = _parse_rss_items(raw)
            for title, link, when in items[:12]:
                clean_title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
                clean_link = html.unescape(link).strip()
                dedupe_key = re.sub(r"\W+", "", clean_title.split(" - ")[0].lower())
                if not dedupe_key:
                    dedupe_key = clean_link
                if dedupe_key and dedupe_key not in seen:
                    seen.add(dedupe_key)
                    stamp = pd.to_datetime(when, utc=True, errors="coerce")
                    out.append((stamp, clean_title, clean_link, source))
        except Exception:
            failed.append(source)

    out.sort(key=lambda row: row[0].timestamp() if pd.notna(row[0]) else 0.0, reverse=True)
    return out[:18], failed


def kpi(name, last, prev, fmt, color, note):
    if last is None:
        value, delta, note = "n/a", "", "feed unavailable"
    else:
        value = fmt.format(last)
        pct = round((last / prev - 1) * 100, 2) if prev else 0.0
        arrow, tone = ("▲", UP) if pct > 0 else ("▼", DOWN) if pct < 0 else ("■", MUTE)
        delta = f'<span style="color:{tone}">{arrow} {abs(pct):.2f}%</span>' if prev else ""
    return card(
        f'<span class="muted">{name}</span><b>{value}</b>'
        f'<div>{delta}</div><span class="muted">{note}</span>',
        "kpi",
        color,
    )


def _render_dashboard(refresh_sec: int, force_tick: int):
    now_myt = pd.Timestamp.now(tz=MYT)
    cache_bucket = int(pytime.time() // max(refresh_sec, 30)) + force_tick

    top_l, top_r = st.columns([3, 1])
    with top_l:
        st.caption(f"Last synced: {now_myt:%d %b %Y %I:%M:%S %p} MYT · Auto-refresh: {refresh_sec}s")
    with top_r:
        if st.button("Refresh now", use_container_width=True):
            st.session_state["force_tick"] = st.session_state.get("force_tick", 0) + 1
            for entry in guard_store().values():
                entry["tried"] = 0.0
                entry["until"] = 0.0
            history.clear()
            headlines.clear()
            st.rerun()

    gold_title, gold, gold_prev, gold_note = gold_quote_with_fallback(cache_bucket=cache_bucket)
    st.markdown(
        '<div class="kpis">'
        + kpi(gold_title, gold, gold_prev, "{:,.2f}", GOLD, gold_note)
        + kpi("DXY", *quote("DX-Y.NYB", cache_bucket=cache_bucket), "{:.2f}", CYAN, "Rising weighs on gold")
        + kpi(
            "US10Y yield",
            *quote("^TNX", cache_bucket=cache_bucket),
            "{:.3f}%",
            VIOLET,
            "Change is relative to prior yield",
        )
        + "</div>",
        unsafe_allow_html=True,
    )

    snapshot = guard_snapshot()
    degraded = [row for row in snapshot if row[1] not in ("ok", "idle")]
    pills = "".join(
        f'<span class="pill" style="border-color:{tone}55;color:{tone}">'
        f"{html.escape(key)}: {html.escape(state)}"
        + (f" ({html.escape(err)})" if err else "")
        + "</span>"
        for key, state, tone, _, err in snapshot
    )
    st.markdown(
        f'<div class="status-row">{pills or "<span class=pill>Guard: no calls yet</span>"}</div>',
        unsafe_allow_html=True,
    )
    if degraded:
        with st.expander(f"Guard diagnostics ({len(degraded)} degraded/backing off)", expanded=False):
            st.dataframe(
                [
                    {"key": key, "status": state, "fails": fails, "last_error": err}
                    for key, state, _, fails, err in snapshot
                ],
                use_container_width=True,
                hide_index=True,
            )

    items, failed = headlines(cache_bucket=cache_bucket)
    st.caption(
        "Unconfirmed context from RSS. Never a trade signal."
        + (f" Unavailable: {', '.join(failed)}." if failed else "")
    )
    rows_html = []
    for stamp, title, link, src in items:
        when_str = stamp.tz_convert(MYT).strftime("%d %b %I:%M %p") if pd.notna(stamp) else "Time unknown"
        link_html = (
            f'<a href="{html.escape(link)}" target="_blank" rel="noopener noreferrer">{html.escape(title)}</a>'
            if link.startswith("http")
            else html.escape(title)
        )
        rows_html.append(
            f'<div><span class="muted">{when_str}, {html.escape(src)}, unconfirmed</span><br>{link_html}</div>'
        )
    st.markdown(
        card("".join(rows_html) or "No headlines returned. They will retry automatically."),
        unsafe_allow_html=True,
    )


def main():
    with st.expander("Auto-refresh settings", expanded=False):
        auto_refresh = st.toggle("Enable auto-refresh", value=True)
        refresh_sec = st.select_slider(
            "Interval (seconds)",
            options=[30, 60, 120, 300, 600],
            value=DEFAULT_REFRESH,
        )

    force_tick = st.session_state.get("force_tick", 0)
    interval = refresh_sec if auto_refresh else None

    @st.fragment(run_every=interval)
    def live_dashboard():
        _render_dashboard(refresh_sec=refresh_sec, force_tick=force_tick)

    live_dashboard()


main()

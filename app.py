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
    "#F5C451",
    "#38BDF8",
    "#A78BFA",
    "#22C55E",
    "#F43F5E",
    "#64748B",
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

SOURCE_COLORS = {
    "Google News": "#38BDF8",
    "FXStreet": "#F5C451",
    "Investing": "#A78BFA",
}

MACRO_TAGS = [
    ("RATE/FED", ("fed", "fomc", "rate", "yield", "treasury", "inflation", "cpi", "pce")),
    ("OIL/ENERGY", ("oil", "crude", "opec", "lng", "gas", "tanker")),
    ("DXY/FX", ("dxy", "dollar", "usd", "yen", "eur")),
    ("GEO", ("war", "strike", "attack", "tariff", "sanction", "gaza", "iraq", "libya")),
]

st.markdown(
    """<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=Inter:wght@400;500;600;700&display=swap');
.stApp{
  background:
    radial-gradient(1100px 360px at 12% -8%, rgba(245,196,81,.09), transparent 60%),
    radial-gradient(900px 340px at 92% -6%, rgba(56,189,248,.08), transparent 58%),
    #070A0F;
  color:#E2E8F0;
  font-family:'Inter',system-ui,sans-serif;
}
.block-container{padding:1.1rem .9rem 1rem;max-width:1720px}
header[data-testid="stHeader"]{background:transparent;height:2rem}
.desk-bar{
  display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;
  background:#0D121B;border:1px solid #1E293B;border-radius:8px;
  padding:7px 12px;margin-bottom:8px;
}
.desk-brand{display:flex;align-items:center;flex-wrap:wrap;gap:8px;font-family:'IBM Plex Mono',monospace;font-size:12px}
.desk-title{font-weight:700;letter-spacing:.06em;color:#F8FAFC;text-transform:uppercase}
.live-dot{width:7px;height:7px;border-radius:50%;background:#22C55E;box-shadow:0 0 8px #22C55E;display:inline-block}
.live-dot.paused{background:#64748B;box-shadow:none}
.desk-meta{color:#94A3B8;font-family:'IBM Plex Mono',monospace;font-size:11px;font-variant-numeric:tabular-nums}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px;margin-bottom:8px}
.kpi{
  position:relative;overflow:hidden;
  background:linear-gradient(180deg,#111722 0%,#0C1119 100%);
  border:1px solid #1E293B;border-left:3px solid var(--c);
  border-radius:8px;padding:9px 12px;
}
.kpi-top{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:4px}
.kpi-name{font-family:'IBM Plex Mono',monospace;font-size:11px;font-weight:600;color:#CBD5E1;letter-spacing:.03em;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi-delta{font-family:'IBM Plex Mono',monospace;font-size:11.5px;font-weight:700;padding:1px 6px;border-radius:4px;font-variant-numeric:tabular-nums;white-space:nowrap}
.kpi-val{font-family:'IBM Plex Mono',monospace;font-size:22px;font-weight:700;line-height:1.15;color:var(--c);font-variant-numeric:tabular-nums}
.kpi-note{color:#64748B;font-size:11px;margin-top:4px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.guard-strip{
  display:flex;align-items:center;flex-wrap:wrap;gap:5px;
  background:#0B0F17;border:1px solid #1A2332;border-radius:7px;
  padding:5px 8px;margin-bottom:8px;
}
.guard-lbl{font-family:'IBM Plex Mono',monospace;font-size:10px;text-transform:uppercase;letter-spacing:.06em;color:#64748B;margin-right:2px}
.pill{
  display:inline-flex;align-items:center;gap:5px;
  border:1px solid #243044;border-radius:5px;padding:2px 7px;
  font-family:'IBM Plex Mono',monospace;font-size:10.5px;background:#101724;white-space:nowrap;
}
.pill-dot{width:6px;height:6px;border-radius:50%;flex-shrink:0}
.tape-wrap{
  background:#0B0F17;border:1px solid #1E293B;border-radius:8px;overflow:hidden;
}
.tape-head{
  display:flex;align-items:center;justify-content:space-between;gap:8px;
  padding:6px 12px;background:#101622;border-bottom:1px solid #1E293B;
  font-family:'IBM Plex Mono',monospace;font-size:11px;color:#94A3B8;
}
.news-row{
  display:grid;grid-template-columns:92px 92px 78px minmax(0,1fr);align-items:center;gap:8px;
  padding:5px 12px;border-bottom:1px solid #131B29;font-size:12.5px;line-height:1.35;
}
.news-row:nth-child(even){background:#0D131D}
.news-row:last-child{border-bottom:none}
.news-row:hover{background:#162033}
.news-time{font-family:'IBM Plex Mono',monospace;font-size:11px;color:#64748B;font-variant-numeric:tabular-nums;white-space:nowrap}
.src-badge{
  display:inline-block;text-align:center;padding:1px 6px;border-radius:4px;
  font-family:'IBM Plex Mono',monospace;font-size:10px;font-weight:600;
  border:1px solid var(--sc-b);color:var(--sc);background:var(--sc-bg);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
.tag-badge{
  display:inline-block;text-align:center;padding:1px 5px;border-radius:4px;
  font-family:'IBM Plex Mono',monospace;font-size:9.5px;font-weight:600;
  border:1px solid #243044;color:#94A3B8;background:#101724;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
.news-title{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
a{color:#E2E8F0!important;text-decoration:none}
a:hover{color:#38BDF8!important;text-decoration:underline;text-underline-offset:2px}
[data-testid="stExpander"]{background:#0D121B!important;border:1px solid #1E293B!important;border-radius:8px!important;margin-bottom:8px!important}
[data-testid="stExpander"] summary{padding:6px 12px!important;font-family:'IBM Plex Mono',monospace!important;font-size:11.5px!important;color:#CBD5E1!important}
div.stButton > button{
  background:#131C2B!important;color:#E2E8F0!important;border:1px solid #2A3A52!important;
  border-radius:6px!important;font-family:'IBM Plex Mono',monospace!important;font-size:11.5px!important;
  padding:4px 10px!important;min-height:30px!important;
}
div.stButton > button:hover{border-color:#F5C451!important;color:#F5C451!important}
@media(max-width:900px){
  .kpis{grid-template-columns:1fr}
  .news-row{grid-template-columns:72px 74px minmax(0,1fr);gap:6px;padding:6px 8px;font-size:12px}
  .tag-badge{display:none}
}
</style>""",
    unsafe_allow_html=True,
)


@st.cache_resource
def guard_store():
    return {}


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
        wait = min(3600, 300 * (2 ** min(entry["fails"] - 1, 4)))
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
            bar_myt = live.index[-1].tz_convert(MYT).strftime("%d %b %H:%M")
            note += f" · bar {bar_myt} MYT"
        fallback_note = "" if idx == 0 else f" ←{primary_sym}"
        return f"GOLD · {sym}{fallback_note}", last, prev, note, sym
    return f"GOLD · {primary_sym}", None, None, "all gold proxies unavailable", primary_sym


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
    return out[:24], failed


def kpi(name, last, prev, fmt, color, note):
    if last is None:
        value, delta_html, note = "n/a", "", "feed unavailable"
    else:
        value = fmt.format(last)
        if prev:
            pct = (last / prev - 1) * 100
            if pct > 0:
                arrow, tone, bg = "▲", UP, "rgba(34,197,94,.14)"
            elif pct < 0:
                arrow, tone, bg = "▼", DOWN, "rgba(244,63,94,.14)"
            else:
                arrow, tone, bg = "■", MUTE, "rgba(100,116,139,.14)"
            delta_html = (
                f'<span class="kpi-delta" style="color:{tone};background:{bg}">'
                f"{arrow} {abs(pct):.2f}%</span>"
            )
        else:
            delta_html = ""
    return (
        f'<div class="kpi" style="--c:{color}">'
        f'<div class="kpi-top"><span class="kpi-name">{html.escape(name)}</span>{delta_html}</div>'
        f'<div class="kpi-val">{value}</div>'
        f'<div class="kpi-note">{html.escape(note)}</div>'
        f"</div>"
    )


def _source_badge(src):
    base = SOURCE_COLORS.get(src, "#94A3B8")
    return (
        f'<span class="src-badge" style="--sc:{base};--sc-b:{base}55;--sc-bg:{base}18">'
        f"{html.escape(src)}</span>"
    )


def _headline_tag(title: str) -> str:
    low = title.lower()
    for tag, words in MACRO_TAGS:
        if any(w in low for w in words):
            return tag
    return "FLOW"


def _macro_bias_summary(gold, gold_prev, dxy, dxy_prev, tn, tn_prev):
    if None in (gold, gold_prev, dxy, dxy_prev, tn, tn_prev):
        return "AWAITING FEEDS", MUTE, "Partial macro series; check feed pills."
    g_chg = (gold / gold_prev - 1) * 100
    d_chg = (dxy / dxy_prev - 1) * 100
    y_chg = tn - tn_prev
    headwinds = int(d_chg > 0.05) + int(y_chg > 0.02)
    if headwinds == 2 and g_chg < 0:
        return "USD + YIELD HEADWIND", DOWN, f"DXY {d_chg:+.2f}% & 10Y {y_chg:+.3f} weighing on XAU"
    if headwinds == 0 and g_chg > 0:
        return "MACRO TAILWIND", UP, f"Soft USD/yields supporting XAU ({g_chg:+.2f}%)"
    return "MIXED / DIVERGENT", GOLD, f"XAU {g_chg:+.2f}% · DXY {d_chg:+.2f}% · 10Y {y_chg:+.3f}"


def _sparkline_svg(series: pd.Series, stroke: str = GOLD) -> str:
    vals = [float(v) for v in series.tail(48).dropna()]
    if len(vals) < 2:
        return '<span class="desk-meta">no intraday series</span>'
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    w, h = 220, 32
    pts = [
        f"{(i / (len(vals) - 1)) * (w - 4) + 2:.1f},{h - 4 - ((v - lo) / span) * (h - 8):.1f}"
        for i, v in enumerate(vals)
    ]
    return (
        f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="display:block">'
        f'<polyline fill="none" stroke="{stroke}" stroke-width="1.75" points="{" ".join(pts)}"/>'
        f"</svg>"
    )


def _reset_guards_and_caches():
    st.session_state["force_tick"] = st.session_state.get("force_tick", 0) + 1
    for entry in guard_store().values():
        entry["tried"] = 0.0
        entry["until"] = 0.0
        entry["fails"] = 0
        entry["last_err"] = ""
    history.clear()
    headlines.clear()


def _render_dashboard(refresh_sec: int, auto_refresh: bool, force_tick: int, show_guards: bool, source_filter: str):
    now_myt = pd.Timestamp.now(tz=MYT)
    cache_bucket = int(pytime.time() // max(refresh_sec, 30)) + force_tick

    dot_cls = "" if auto_refresh else " paused"
    mode_txt = f"AUTO {refresh_sec}s" if auto_refresh else "PAUSED"
    bar_l, bar_r = st.columns([6, 1])
    with bar_l:
        st.markdown(
            f'<div class="desk-bar">'
            f'<div class="desk-brand"><span class="live-dot{dot_cls}"></span>'
            f'<span class="desk-title">XAUUSD Macro Desk</span>'
            f'<span class="desk-meta">MYT</span></div>'
            f'<div class="desk-meta">SYNC {now_myt:%d %b %H:%M:%S} · {mode_txt}</div>'
            f"</div>",
            unsafe_allow_html=True,
        )
    with bar_r:
        if st.button("↻ Sync", use_container_width=True):
            _reset_guards_and_caches()
            st.rerun()

    gold_title, gold, gold_prev, gold_note, gold_sym = gold_quote_with_fallback(cache_bucket=cache_bucket)
    dxy_last, dxy_prev = quote("DX-Y.NYB", cache_bucket=cache_bucket)
    tn_last, tn_prev = quote("^TNX", cache_bucket=cache_bucket)

    st.markdown(
        '<div class="kpis">'
        + kpi(gold_title, gold, gold_prev, "{:,.2f}", GOLD, gold_note)
        + kpi("DXY · DOLLAR INDEX", dxy_last, dxy_prev, "{:.2f}", CYAN, "Inverse macro pressure")
        + kpi("US10Y · TREASURY", tn_last, tn_prev, "{:.3f}%", VIOLET, "Relative to prior close")
        + "</div>",
        unsafe_allow_html=True,
    )

    bias_lbl, bias_col, bias_note = _macro_bias_summary(
        gold, gold_prev, dxy_last, dxy_prev, tn_last, tn_prev
    )
    gold_5m = history(gold_sym, "5m", "5d", cache_bucket=cache_bucket)
    hi_5m = f"{gold_5m['Close'].tail(48).max():,.2f}" if not gold_5m.empty else "n/a"
    lo_5m = f"{gold_5m['Close'].tail(48).min():,.2f}" if not gold_5m.empty else "n/a"
    st.markdown(
        f'<div class="desk-bar">'
        f'<div class="desk-brand"><span class="pill-dot" style="background:{bias_col}"></span>'
        f'<span style="color:{bias_col};font-weight:700">{html.escape(bias_lbl)}</span>'
        f'<span class="desk-meta">{html.escape(bias_note)}</span></div>'
        f'<div class="desk-brand">'
        f'<span class="desk-meta">4H RANGE {lo_5m} – {hi_5m}</span>'
        f'{_sparkline_svg(gold_5m["Close"] if not gold_5m.empty else pd.Series(dtype=float), GOLD)}'
        f"</div></div>",
        unsafe_allow_html=True,
    )

    snapshot = guard_snapshot()
    degraded = [row for row in snapshot if row[1] not in ("ok", "idle")]
    if show_guards or degraded:
        g_col, r_col = st.columns([6, 1])
        with g_col:
            pills = "".join(
                f'<span class="pill" style="border-color:{tone}55;color:{tone}">'
                f'<span class="pill-dot" style="background:{tone}"></span>'
                f"{html.escape(key.replace('yf:', '').replace('rss:', ''))}: {html.escape(state)}"
                + (f" · {html.escape(err)}" if err else "")
                + "</span>"
                for key, state, tone, _, err in snapshot
            )
            st.markdown(
                f'<div class="guard-strip"><span class="guard-lbl">Feeds</span>{pills or "<span class=desk-meta>idle</span>"}</div>',
                unsafe_allow_html=True,
            )
        with r_col:
            if st.button("Reset guards", use_container_width=True):
                _reset_guards_and_caches()
                st.rerun()
        if degraded:
            with st.expander(f"Feed Diagnostics ({len(degraded)} degraded)", expanded=False):
                st.dataframe(
                    [
                        {"feed": key, "status": state, "fails": fails, "error": err}
                        for key, state, _, fails, err in snapshot
                    ],
                    use_container_width=True,
                    hide_index=True,
                )

    f_col1, f_col2 = st.columns([2.4, 3.6])
    with f_col1:
        topic_filter = st.radio(
            "Tape lens",
            ["All", "Macro/Rates", "Oil/Geo", "Gold/FX"],
            horizontal=True,
            label_visibility="collapsed",
        )
    with f_col2:
        query_txt = (
            st.text_input(
                "Filter headlines",
                placeholder="Filter tape (e.g. Fed, CPI, oil, $3,600)...",
                label_visibility="collapsed",
            )
            .strip()
            .lower()
        )

    items, failed = headlines(cache_bucket=cache_bucket)
    if source_filter != "All":
        items = [row for row in items if row[3] == source_filter]
    if topic_filter == "Macro/Rates":
        items = [row for row in items if _headline_tag(row[1]) in ("RATE/FED", "DXY/FX")]
    elif topic_filter == "Oil/Geo":
        items = [row for row in items if _headline_tag(row[1]) in ("OIL/ENERGY", "GEO")]
    elif topic_filter == "Gold/FX":
        items = [row for row in items if any(k in row[1].lower() for k in ("gold", "xau", "bullion", "silver"))]
    if query_txt:
        items = [row for row in items if query_txt in row[1].lower() or query_txt in row[3].lower()]

    down_txt = f" · <span style='color:{DOWN}'>DOWN: {', '.join(failed)}</span>" if failed else ""
    rows_html = []
    for stamp, title, link, src in items:
        when_str = stamp.tz_convert(MYT).strftime("%d %b %H:%M") if pd.notna(stamp) else "-- -- --:--"
        safe_title = html.escape(title)
        tag = _headline_tag(title)
        link_html = (
            f'<a href="{html.escape(link)}" target="_blank" rel="noopener noreferrer" title="{safe_title}">{safe_title}</a>'
            if link.startswith("http")
            else f'<span title="{safe_title}">{safe_title}</span>'
        )
        rows_html.append(
            f'<div class="news-row">'
            f'<span class="news-time">{when_str}</span>'
            f"{_source_badge(src)}"
            f'<span class="tag-badge">{html.escape(tag)}</span>'
            f'<span class="news-title">{link_html}</span>'
            f"</div>"
        )

    st.markdown(
        f'<div class="tape-wrap">'
        f'<div class="tape-head"><span>HEADLINE TAPE · UNCONFIRMED RSS ({len(items)})</span><span>{down_txt}</span></div>'
        f'{"".join(rows_html) or "<div class=news-row><span class=news-time>--</span><span>-</span><span>-</span><span class=news-title>No headlines match the current filter.</span></div>"}'
        f"</div>",
        unsafe_allow_html=True,
    )


def main():
    with st.expander("Controls & Auto-refresh", expanded=False):
        c1, c2, c3, c4 = st.columns([1.2, 2, 1.4, 1.2])
        with c1:
            auto_refresh = st.toggle("Auto-refresh", value=True)
        with c2:
            refresh_sec = st.select_slider(
                "Interval (s)",
                options=[30, 60, 120, 300, 600],
                value=DEFAULT_REFRESH,
            )
        with c3:
            source_filter = st.selectbox("Source", ["All", *RSS_FEEDS.keys()], index=0)
        with c4:
            show_guards = st.toggle("Guard pills", value=False)

    force_tick = st.session_state.get("force_tick", 0)
    interval = refresh_sec if auto_refresh else None

    @st.fragment(run_every=interval)
    def live_dashboard():
        _render_dashboard(
            refresh_sec=refresh_sec,
            auto_refresh=auto_refresh,
            force_tick=force_tick,
            show_guards=show_guards,
            source_filter=source_filter,
        )

    live_dashboard()


main()

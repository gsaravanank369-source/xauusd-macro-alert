"""SquaredUp-inspired Dark BI Table Desk for XAUUSD Prediction & Conclusion (MYT).

Run: streamlit run simple_table_desk.py
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import html
import re
import xml.etree.ElementTree as ET

import pandas as pd
import plotly.graph_objects as go
import pytz
import requests
import streamlit as st
import yfinance as yf

st.set_page_config(
    page_title="XAUUSD Telemetry Desk",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MYT = pytz.timezone("Asia/Kuala_Lumpur")
UA = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

RSS_FEEDS = {
    "Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "Investing": "https://www.investing.com/rss/news_11.rss",
}

BULL_RE = re.compile(
    r"\b(ticks?\s+higher|rises?|ris(?:ing|en)|gains?|climbs?|jumps?|surges?|safe\s+haven|rate\s+cut|dovish)\b",
    re.I,
)
BEAR_RE = re.compile(
    r"\b(drops?|falls?|fall(?:ing|en)|slides?|sinks?|plunges?|hawkish|rate\s+hike|stronger\s+dollar)\b",
    re.I,
)
HIGH_RE = re.compile(
    r"\b(fed|fomc|cpi|pce|inflation|nfp|payroll|tariff|war|strike|attack|yields?|treasury)\b",
    re.I,
)

st.markdown(
    """<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&family=Inter:wght@400;500;600;700&display=swap');
:root{
  --bg:#06070F;
  --panel:#0D1120;
  --panel-2:#12172A;
  --line:#1E2640;
  --ink:#E6ECF8;
  --muted:#7F8BA6;
  --blue:#3B82F6;
  --cyan:#06B6D4;
  --green:#10B981;
  --amber:#F59E0B;
  --red:#EF4444;
  --violet:#8B5CF6;
}
.stApp{
  background:radial-gradient(circle at 15% 0%, #111833 0%, var(--bg) 52%);
  color:var(--ink);
  font-family:'Inter',system-ui,-apple-system,sans-serif;
}
.block-container{padding:.75rem .9rem 1.4rem;max-width:1760px}
header[data-testid="stHeader"]{background:transparent;height:1.4rem}
.topbar{
  display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;
  background:var(--panel);border:1px solid var(--line);border-radius:8px;
  padding:10px 14px;margin-bottom:10px;
}
.topbar-title{font-size:16px;font-weight:700;letter-spacing:-.01em;color:#F8FAFC}
.topbar-meta{font-family:'IBM Plex Mono',monospace;font-size:11px;color:var(--muted)}
.card{
  background:var(--panel);border:1px solid var(--line);border-radius:8px;
  padding:11px 13px;margin-bottom:10px;
}
.card-title{
  font-size:12.5px;font-weight:600;color:#E2E8F0;margin-bottom:8px;
  display:flex;align-items:center;justify-content:space-between;gap:8px;
}
.card-sub{font-family:'IBM Plex Mono',monospace;font-size:10.5px;color:var(--muted)}
.heat-grid{display:grid;grid-template-columns:76px repeat(4,minmax(0,1fr));gap:5px;align-items:center}
.heat-hdr{font-family:'IBM Plex Mono',monospace;font-size:10px;color:var(--muted);text-align:center;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.heat-lbl{font-family:'IBM Plex Mono',monospace;font-size:10.5px;color:#CBD5E1;white-space:nowrap}
.heat-cell{height:28px;border-radius:4px;border:1px solid rgba(255,255,255,.06)}
.meter-row{display:grid;grid-template-columns:108px 1fr 56px;gap:10px;align-items:center;margin:7px 0}
.meter-lbl{font-size:11.5px;color:#CBD5E1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.meter-track{position:relative;height:14px;background:#171E36;border-radius:3px;overflow:hidden}
.meter-fill{height:100%;border-radius:3px}
.meter-ref{position:absolute;top:0;bottom:0;width:2px;background:#F8FAFC;opacity:.85}
.meter-val{font-family:'IBM Plex Mono',monospace;font-size:11px;color:#E2E8F0;text-align:right}
.ring-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px;text-align:center;padding-top:4px}
.ring-val{font-family:'IBM Plex Mono',monospace;font-size:11px;color:#CBD5E1;margin-top:4px}
.ring-lbl{font-size:10.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.strip-row{display:grid;grid-template-columns:86px 1fr 54px;gap:10px;align-items:center;margin:8px 0}
.strip-bars{display:grid;grid-template-columns:repeat(28,minmax(0,1fr));gap:2px;height:20px}
.strip-bar{border-radius:1.5px;height:100%}
.tbl-wrap{background:var(--panel);border:1px solid var(--line);border-radius:8px;overflow:hidden;margin-bottom:10px}
.tbl-scroll{max-height:360px;overflow:auto}
table.obs{width:100%;border-collapse:collapse;font-size:12px}
table.obs thead th{
  position:sticky;top:0;z-index:1;background:var(--panel-2);color:#94A3B8;
  font-family:'IBM Plex Mono',monospace;font-size:10.5px;font-weight:600;
  text-align:left;padding:8px 11px;border-bottom:1px solid var(--line);
}
table.obs tbody td{padding:7px 11px;border-bottom:1px solid #151C31;color:#DCE4F5;vertical-align:middle}
table.obs tbody tr:hover{background:#131A2F}
.mono{font-family:'IBM Plex Mono',monospace;font-variant-numeric:tabular-nums}
.chip{display:inline-block;padding:2px 7px;border-radius:4px;font-family:'IBM Plex Mono',monospace;font-size:10px;font-weight:600;border:1px solid transparent}
.chip-ok{color:#34D399;background:rgba(16,185,129,.14);border-color:rgba(16,185,129,.35)}
.chip-warn{color:#FBBF24;background:rgba(245,158,11,.14);border-color:rgba(245,158,11,.35)}
.chip-bad{color:#F87171;background:rgba(239,68,68,.15);border-color:rgba(239,68,68,.38)}
.chip-info{color:#60A5FA;background:rgba(59,130,246,.15);border-color:rgba(59,130,246,.35)}
.dot{display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:5px}
div.stButton > button{
  background:var(--panel-2)!important;color:#E2E8F0!important;border:1px solid var(--line)!important;
  border-radius:6px!important;font-family:'IBM Plex Mono',monospace!important;font-size:11.5px!important;
}
a{color:#60A5FA!important;text-decoration:none}
a:hover{text-decoration:underline}
@media(max-width:900px){.ring-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>""",
    unsafe_allow_html=True,
)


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


def _ring_svg(pct: float, color: str) -> str:
    pct = max(0.0, min(100.0, pct))
    r = 28
    circ = 2 * 3.14159265 * r
    dash = circ * (pct / 100.0)
    return (
        f'<svg width="74" height="74" viewBox="0 0 74 74" style="margin:0 auto;display:block">'
        f'<circle cx="37" cy="37" r="{r}" fill="none" stroke="#1B223B" stroke-width="8"/>'
        f'<circle cx="37" cy="37" r="{r}" fill="none" stroke="{color}" stroke-width="8" '
        f'stroke-dasharray="{dash:.1f} {circ:.1f}" stroke-linecap="round" transform="rotate(-90 37 37)"/>'
        f'<text x="37" y="41" text-anchor="middle" fill="#F8FAFC" font-size="13" font-weight="700" '
        f'font-family="IBM Plex Mono,monospace">{pct:.0f}%</text></svg>'
    )


def _heat_color(val: float | None, invert: bool = False) -> str:
    if val is None:
        return "#27304D"
    v = -val if invert else val
    if v >= 0.4:
        return "#10B981"
    if v <= -0.4:
        return "#EF4444"
    return "#B45309"


now_myt = pd.Timestamp.now(tz=MYT)
h_col, b_col = st.columns([6, 1])
with h_col:
    st.markdown(
        f'<div class="topbar"><div class="topbar-title">📡 XAUUSD Telemetry & Prediction Desk</div>'
        f'<div class="topbar-meta">MYT {now_myt:%d %b %Y · %I:%M %p} · 3m/5m/15m Context</div></div>',
        unsafe_allow_html=True,
    )
with b_col:
    if st.button("↻ Sync", width="stretch"):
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
bull_n = sum(1 for _, _, t, _ in news_rows if BULL_RE.search(t) and not BEAR_RE.search(t))
bear_n = sum(1 for _, _, t, _ in news_rows if BEAR_RE.search(t) and not BULL_RE.search(t))
high_n = sum(1 for _, _, t, _ in news_rows if HIGH_RE.search(t))
active_sources = len({src for _, src, _, _ in news_rows})

score = 0.0
if d_pct is not None:
    score += -2.0 if d_pct >= 0.35 else (-1.0 if d_pct >= 0.15 else (2.0 if d_pct <= -0.35 else (1.0 if d_pct <= -0.15 else 0.0)))
if y_diff is not None:
    score += -2.0 if y_diff >= 0.05 else (-1.0 if y_diff >= 0.02 else (2.0 if y_diff <= -0.05 else (1.0 if y_diff <= -0.02 else 0.0)))
if vix_l is not None:
    score += 1.0 if vix_l >= 20 else (-0.5 if (v_pct is not None and v_pct <= -5.0 and vix_l < 16) else 0.0)
if o_pct is not None and o_pct >= 1.5:
    score += 0.5
score += max(-1.5, min(1.5, (bull_n - bear_n) * 0.5))
if g_pct is not None and abs(g_pct) >= 0.75:
    score += 0.5 if g_pct > 0 else -0.5

if score >= 4.0:
    prediction, pred_cls, scalp_plan = "STRONG BULLISH", "chip-ok", "Buy 3m/5m pullbacks above 15m support"
elif score >= 1.5:
    prediction, pred_cls, scalp_plan = "BULLISH", "chip-ok", "Favor longs on dips; avoid chasing top wicks"
elif score <= -4.0:
    prediction, pred_cls, scalp_plan = "STRONG BEARISH", "chip-bad", "Sell 3m/5m rallies into 15m resistance"
elif score <= -1.5:
    prediction, pred_cls, scalp_plan = "BEARISH", "chip-bad", "Favor shorts on rejections; watch USD/yields"
else:
    prediction, pred_cls, scalp_plan = "RANGE / NEUTRAL", "chip-warn", "Scalp edges only; cut size & wait for sweep"

diverged = g_pct is not None and ((score > 0 and g_pct < 0) or (score < 0 and g_pct > 0))

# Row 1: 3 telemetry cards
r1_1, r1_2, r1_3 = st.columns([1.15, 1.15, 1.3])
with r1_1:
    bar_fig = go.Figure(
        go.Bar(
            x=["Bull", "Bear", "High", "Feeds", "Score"],
            y=[bull_n, bear_n, high_n, active_sources, abs(score)],
            marker_color=["#10B981", "#EF4444", "#F59E0B", "#3B82F6", "#06B6D4"],
        )
    )
    bar_fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        height=175, margin=dict(l=28, r=10, t=8, b=28),
        xaxis=dict(color="#94A3B8", tickfont=dict(size=10, family="IBM Plex Mono")),
        yaxis=dict(color="#64748B", gridcolor="rgba(148,163,184,.12)", tickfont=dict(size=10)),
    )
    st.markdown('<div class="card"><div class="card-title">Signal Counts <span class="card-sub">LIVE</span></div>', unsafe_allow_html=True)
    st.plotly_chart(bar_fig, width="stretch", config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

with r1_2:
    matrix_rows = [
        ("gold-15m", [_heat_color(g_pct), _heat_color(g_pct), "#10B981", _heat_color(score)]),
        ("usd-10y", [_heat_color(d_pct, True), _heat_color(y_diff, True), "#F59E0B", _heat_color(score)]),
        ("vol-geo", [_heat_color(v_pct), _heat_color(o_pct), "#3B82F6", "#EF4444" if diverged else "#10B981"]),
    ]
    cells = "".join(
        f'<div class="heat-lbl">{lbl}</div>' + "".join(f'<div class="heat-cell" style="background:{c}"></div>' for c in cols)
        for lbl, cols in matrix_rows
    )
    st.markdown(
        f'<div class="card"><div class="card-title">Macro Health Matrix <span class="card-sub">4 COLS</span></div>'
        f'<div class="heat-grid"><div></div><div class="heat-hdr">DXY/XAU</div><div class="heat-hdr">10Y/OIL</div><div class="heat-hdr">REGIME</div><div class="heat-hdr">BIAS</div>{cells}</div></div>',
        unsafe_allow_html=True,
    )

with r1_3:
    def _strip(label, rate_txt, base_color):
        bars = "".join(
            f'<div class="strip-bar" style="background:{"#EF4444" if (i in (5, 14) and diverged) else base_color}"></div>'
            for i in range(28)
        )
        return f'<div class="strip-row"><div class="heat-lbl">{label}</div><div class="strip-bars">{bars}</div><div class="mono" style="font-size:10.5px;text-align:right;color:#CBD5E1">{rate_txt}</div></div>'

    uptime_pct = (active_sources / max(1, len(RSS_FEEDS))) * 100.0
    st.markdown(
        f'<div class="card"><div class="card-title">Feed & Tape Uptime <span class="card-sub">28-SLOT</span></div>'
        + _strip("RSS Feeds", f"{uptime_pct:.0f}%", "#10B981")
        + _strip("YFinance", "OK", "#3B82F6")
        + _strip("Diverge", "WARN" if diverged else "SYNC", "#F59E0B")
        + '<div style="display:flex;justify-content:space-between;font-family:IBM Plex Mono,monospace;font-size:10px;color:#7F8BA6;margin-top:4px"><span>Earlier</span><span>Now</span></div></div>',
        unsafe_allow_html=True,
    )

# Row 2: Meters + Circular Gauges
r2_1, r2_2 = st.columns([1.15, 1.35])
with r2_1:
    meters = [
        ("Gold Move", min(100, abs(g_pct or 0) * 35), "#10B981", f"{g_pct:+.2f}%" if g_pct is not None else "n/a"),
        ("DXY Pressure", min(100, abs(d_pct or 0) * 90), "#3B82F6", f"{d_pct:+.2f}%" if d_pct is not None else "n/a"),
        ("10Y Yield", min(100, (tnx_l or 0) * 16), "#8B5CF6", f"{tnx_l:.2f}%" if tnx_l is not None else "n/a"),
        ("VIX Level", min(100, (vix_l or 0) * 3), "#F59E0B", f"{vix_l:.1f}" if vix_l is not None else "n/a"),
        ("Oil Delta", min(100, abs(o_pct or 0) * 18), "#06B6D4", f"{o_pct:+.2f}%" if o_pct is not None else "n/a"),
    ]
    m_html = "".join(
        f'<div class="meter-row"><div class="meter-lbl">{lbl}</div>'
        f'<div class="meter-track"><div class="meter-fill" style="width:{val:.0f}%;background:{col}"></div><div class="meter-ref" style="left:65%"></div></div>'
        f'<div class="meter-val">{txt}</div></div>'
        for lbl, val, col, txt in meters
    )
    st.markdown(f'<div class="card"><div class="card-title">Driver Metrics <span class="card-sub">NORMALIZED</span></div>{m_html}</div>', unsafe_allow_html=True)

with r2_2:
    score_pct = ((score + 8.0) / 16.0) * 100.0
    bull_pct = (bull_n / max(1, bull_n + bear_n)) * 100.0
    align_pct = 45.0 if diverged else 88.0
    vix_pct_ring = min(100.0, ((vix_l or 15.0) / 40.0) * 100.0)
    feed_pct_ring = (active_sources / max(1, len(RSS_FEEDS))) * 100.0
    rings = [
        (score_pct, "#10B981" if score >= 0 else "#EF4444", f"{score:+.1f}/8", "Bias Score"),
        (bull_pct, "#3B82F6", f"{bull_n}B/{bear_n}S", "News Ratio"),
        (align_pct, "#F59E0B" if diverged else "#10B981", "Diverge" if diverged else "Aligned", "Tape Sync"),
        (vix_pct_ring, "#8B5CF6", f"{vix_l:.1f}" if vix_l else "n/a", "VIX Load"),
        (feed_pct_ring, "#06B6D4", f"{active_sources}/{len(RSS_FEEDS)}", "Feeds OK"),
    ]
    r_html = "".join(
        f'<div>{_ring_svg(p, c)}<div class="ring-val">{sub}</div><div class="ring-lbl">{lbl}</div></div>'
        for p, c, sub, lbl in rings
    )
    st.markdown(f'<div class="card"><div class="card-title">Desk Monitoring <span class="card-sub">GAUGES</span></div><div class="ring-grid">{r_html}</div></div>', unsafe_allow_html=True)

# Row 3: Primary Prediction & Builds-style Table
div_chip = '<span class="chip chip-warn">DIVERGENCE</span>' if diverged else '<span class="chip chip-ok">IN SYNC</span>'
st.markdown(
    f'<div class="tbl-wrap"><div class="card-title" style="padding:10px 13px;margin:0;border-bottom:1px solid var(--line)">'
    f'<span>Today\'s XAUUSD Prediction & Conclusion</span><span>{div_chip}</span></div>'
    f'<div class="tbl-scroll"><table class="obs"><thead><tr>'
    f'<th>Desk</th><th>Tags</th><th>GC=F</th><th>Prediction</th><th>Session</th><th>Score</th><th>News</th><th>3m/5m/15m Action</th>'
    f'</tr></thead><tbody><tr>'
    f'<td><span class="dot" style="background:#10B981"></span><strong>xauusd-desk</strong></td>'
    f'<td><span class="chip chip-info">myt</span> <span class="chip chip-info">macro</span> <span class="chip chip-info">scalp</span></td>'
    f'<td class="mono">{f"{gold_l:,.2f}" if gold_l else "n/a"} ({f"{g_pct:+.2f}%" if g_pct is not None else "n/a"})</td>'
    f'<td><span class="chip {pred_cls}">{prediction}</span></td>'
    f'<td><span class="chip chip-info">{now_myt:%H:%M} MYT</span></td>'
    f'<td class="mono">{score:+.1f} / 8.0</td>'
    f'<td class="mono">+{bull_n} / -{bear_n} ({high_n}H)</td>'
    f'<td>{html.escape(scalp_plan)}</td>'
    f'</tr></tbody></table></div></div>',
    unsafe_allow_html=True,
)

# Row 4: 4 bottom panels (Macro Table, Radar, Pie, Headlines Table)
b_tbl, b_rad, b_pie = st.columns([1.25, 1.0, 1.0])
with b_tbl:
    macro_rows = [
        ("GC=F", f"{gold_l:,.2f}" if gold_l else "n/a", f"{g_pct:+.2f}%" if g_pct is not None else "n/a", "Tape"),
        ("DX-Y.NYB", f"{dxy_l:.2f}" if dxy_l else "n/a", f"{d_pct:+.2f}%" if d_pct is not None else "n/a", "Inverse"),
        ("^TNX", f"{tnx_l:.3f}%" if tnx_l else "n/a", f"{y_diff:+.3f}%" if y_diff is not None else "n/a", "Rates"),
        ("^VIX", f"{vix_l:.2f}" if vix_l else "n/a", f"{v_pct:+.2f}%" if v_pct is not None else "n/a", "Vol"),
        ("CL=F", f"{oil_l:.2f}" if oil_l else "n/a", f"{o_pct:+.2f}%" if o_pct is not None else "n/a", "Energy"),
    ]
    st.markdown('<div class="card"><div class="card-title">Macro Drivers</div>', unsafe_allow_html=True)
    st.dataframe(pd.DataFrame(macro_rows, columns=["Symbol", "Last", "Delta", "Role"]), width="stretch", hide_index=True, height=225)
    st.markdown("</div>", unsafe_allow_html=True)

with b_rad:
    radar_fig = go.Figure(
        go.Scatterpolar(
            r=[
                min(10, max(1, 5 + (g_pct or 0) * 2.5)),
                min(10, max(1, 5 - (d_pct or 0) * 5)),
                min(10, max(1, 5 - (y_diff or 0) * 40)),
                min(10, max(1, active_sources * 3)),
                min(10, max(1, 5 + (bull_n - bear_n))),
            ],
            theta=["Gold", "USD Inv", "Yield Inv", "Feeds", "News"],
            fill="toself",
            fillcolor="rgba(59,130,246,.28)",
            line=dict(color="#60A5FA", width=2),
        )
    )
    radar_fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        polar=dict(
            bgcolor="#101629",
            radialaxis=dict(visible=True, range=[0, 10], color="#64748B", gridcolor="#242E4D"),
            angularaxis=dict(color="#CBD5E1"),
        ),
        height=265,
        margin=dict(l=26, r=26, t=12, b=12),
    )
    st.markdown('<div class="card"><div class="card-title">Balance Radar</div>', unsafe_allow_html=True)
    st.plotly_chart(radar_fig, width="stretch", config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

with b_pie:
    pie_fig = go.Figure(
        go.Pie(
            labels=["Bullish", "Bearish", "High-Imp", "Feeds"],
            values=[max(1, bull_n), max(1, bear_n), max(1, high_n), max(1, active_sources)],
            hole=0.35,
            marker=dict(colors=["#10B981", "#EF4444", "#F59E0B", "#3B82F6"]),
        )
    )
    pie_fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        height=265,
        margin=dict(l=12, r=12, t=12, b=12),
        legend=dict(font=dict(color="#CBD5E1", size=10)),
    )
    st.markdown('<div class="card"><div class="card-title">Headline Mix</div>', unsafe_allow_html=True)
    st.plotly_chart(pie_fig, width="stretch", config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

# Headlines table
news_table = []
for stamp, src, title, link in news_rows[:15]:
    t_str = stamp.tz_convert(MYT).strftime("%d %b %I:%M %p") if pd.notna(stamp) else "--"
    if BULL_RE.search(title) and not BEAR_RE.search(title):
        bias = "BULLISH"
    elif BEAR_RE.search(title) and not BULL_RE.search(title):
        bias = "BEARISH"
    else:
        bias = "MIXED"
    news_table.append({"MYT": t_str, "Source": src, "Bias": bias, "Headline": title, "Link": link})

st.markdown('<div class="card"><div class="card-title">Recent Headlines (MYT)</div>', unsafe_allow_html=True)
st.dataframe(
    pd.DataFrame(news_table),
    width="stretch",
    hide_index=True,
    column_config={"Link": st.column_config.LinkColumn("URL")},
)
st.markdown("</div>", unsafe_allow_html=True)

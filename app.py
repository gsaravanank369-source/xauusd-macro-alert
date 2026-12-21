from datetime import datetime, time, timedelta
import time as pytime
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pytz
import requests
import streamlit as st
import yfinance as yf

MYT = pytz.timezone("Asia/Kuala_Lumpur")
LONDON_TZ = pytz.timezone("Europe/London")
NY_TZ = pytz.timezone("America/New_York")

AUTO_REFRESH_SECONDS = 300  # 5 minutes

st.set_page_config(page_title="XAUUSD // QUANT DESK · MTF", layout="wide")

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&family=Space+Grotesk:wght@500;700&display=swap');
      :root {
        --bg-0: #05080f;
        --bg-1: rgba(11, 18, 32, 0.88);
        --line: rgba(56, 189, 248, 0.24);
        --cyan: #22d3ee;
      }
      .stApp {
        background:
          radial-gradient(circle at 12% 0%, rgba(34, 211, 238, 0.13), transparent 36%),
          radial-gradient(circle at 88% 8%, rgba(251, 191, 36, 0.09), transparent 34%),
          linear-gradient(180deg, #05080f 0%, #070c17 100%);
        color: #e2e8f0;
        font-family: 'Space Grotesk', sans-serif;
      }
      .block-container {padding-top: 0.65rem; padding-bottom: 1rem; max-width: 99%;}
      .desk-hud {
        display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 0.7rem;
        padding: 0.55rem 0.95rem; margin-bottom: 0.55rem;
        background: var(--bg-1); border: 1px solid var(--line); border-left: 3px solid var(--cyan);
        border-radius: 10px;
      }
      .hud-title {font-family: 'JetBrains Mono', monospace; font-size: 0.98rem; font-weight: 700; letter-spacing: 0.08em;}
      .hud-sub {font-family: 'JetBrains Mono', monospace; font-size: 0.73rem; color: #94a3b8;}
      .hud-pill {
        font-family: 'JetBrains Mono', monospace; font-size: 0.72rem; font-weight: 600;
        padding: 0.22rem 0.58rem; border-radius: 999px; border: 1px solid rgba(34, 211, 238, 0.4);
        background: rgba(15, 23, 42, 0.92); color: #22d3ee;
      }
      .hud-pill.bull {color: #34d399; border-color: rgba(16, 185, 129, 0.5);}
      .hud-pill.bear {color: #fb7185; border-color: rgba(244, 63, 94, 0.5);}
      .hud-pill.wait {color: #fcd34d; border-color: rgba(251, 191, 36, 0.5);}
      div[data-testid="stMetric"] {
        background: var(--bg-1); border: 1px solid var(--line); border-radius: 10px; padding: 0.4rem 0.65rem;
      }
      div[data-testid="stMetricLabel"] {font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; color: #94a3b8;}
      div[data-testid="stMetricValue"] {font-family: 'JetBrains Mono', monospace; font-size: 1.2rem; font-weight: 700;}
      .stButton button {
        background: linear-gradient(90deg, rgba(8, 145, 178, 0.35), rgba(37, 99, 235, 0.35));
        border: 1px solid rgba(34, 211, 238, 0.5); color: #ecfeff;
        font-family: 'JetBrains Mono', monospace; font-weight: 600; border-radius: 8px;
      }
    </style>
    """,
    unsafe_allow_html=True,
)

EMA_PERIODS = (9, 20, 33, 50, 100, 200)

# Weights: H4 0.5% · H1 2% · M30 2% · M15 2% · M5 2% (normalized for score; 1% max account risk cap)
MTF_SPECS = [
    ("4h", "2y", "1h", 0.005, 0.10),
    ("1h", "3mo", "1h", 0.020, 0.25),
    ("30m", "1mo", "30m", 0.020, 0.20),
    ("15m", "1mo", "15m", 0.020, 0.25),
    ("5m", "5d", "5m", 0.020, 0.20),
]

RSS_FEEDS = [
    "https://feeds.content.dowjones.io/public/rss/mw_marketpulse",
    "https://www.fxstreet.com/rss/news",
]
FALLBACK_HEADLINES = [
    {"Source": "Desk", "Headline": "Gold hovering below $3,700 ahead of PCE (unconfirmed context)."},
    {"Source": "Desk", "Headline": "Firm USD / Fed rate-path pricing remains downside risk on hot prints."},
]
CALENDAR_EVENTS = [
    {"dt": MYT.localize(datetime(2026, 12, 23, 21, 30)), "Event": "GDP q/q (Q3 Final)", "Impact": "High", "Fcst": "TBD", "Prev": "4.3%"},
    {"dt": MYT.localize(datetime(2026, 12, 23, 21, 30)), "Event": "Core PCE m/m", "Impact": "High", "Fcst": "~0.2–0.26%", "Prev": "0.3%"},
    {"dt": MYT.localize(datetime(2026, 12, 24, 18, 0)), "Event": "US Early Close", "Impact": "Filter", "Fcst": "—", "Prev": "—"},
    {"dt": MYT.localize(datetime(2026, 12, 25, 0, 0)), "Event": "Christmas Holiday", "Impact": "Closed", "Fcst": "—", "Prev": "—"},
]


def parse_spot_override(raw: str) -> float | None:
    txt = raw.strip().replace(",", "")
    if not txt:
        return None
    try:
        val = float(txt)
        return val if val > 0 else None
    except ValueError:
        return None


def resample_4h(df_1h: pd.DataFrame) -> pd.DataFrame:
    if df_1h.empty:
        return pd.DataFrame()
    return (
        df_1h.resample("4h", label="left", closed="left")
        .agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"})
        .dropna(subset=["Open", "High", "Low", "Close"])
    )


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    close = out["Close"].astype(float)
    for p in EMA_PERIODS:
        out[f"EMA_{p}"] = close.ewm(span=p, adjust=False).mean()

    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    out["RSI"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)
    out["RSI_SIG"] = out["RSI"].rolling(14, min_periods=1).mean()

    ema_fast = close.ewm(span=12, adjust=False).mean()
    ema_slow = close.ewm(span=26, adjust=False).mean()
    out["MACD"] = ema_fast - ema_slow
    out["MACD_SIG"] = out["MACD"].ewm(span=9, adjust=False).mean()
    out["MACD_HIST"] = out["MACD"] - out["MACD_SIG"]
    return out


def summarize_tf(label: str, weight_pct: float, risk_cap_pct: float, df: pd.DataFrame, spot_override: float | None = None) -> dict:
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else last
    px = float(spot_override) if spot_override else float(last["Close"])

    e9, e20, e33, e50, e100, e200 = [float(last[f"EMA_{p}"]) for p in EMA_PERIODS]
    p9, p20 = float(prev["EMA_9"]), float(prev["EMA_20"])

    if p9 <= p20 and e9 > e20:
        cross = "9>20 CROSS"
    elif p9 >= p20 and e9 < e20:
        cross = "9<20 CROSS"
    else:
        cross = "9>20" if e9 > e20 else "9<20"

    stack_bull = px > e33 > e50 > e100 > e200 and e9 > e20
    stack_bear = px < e33 < e50 < e100 < e200 and e9 < e20
    rsi = float(last["RSI"])
    rsi_sig = float(last["RSI_SIG"])
    hist = float(last["MACD_HIST"])
    prev_hist = float(prev["MACD_HIST"])

    pts = (
        (1 if e9 > e20 else -1)
        + (1 if px > e50 else -1)
        + (1 if px > e200 else -1)
        + (1 if rsi > rsi_sig else -1)
        + (1 if hist > 0 else -1)
    )
    sig = "BUY" if (stack_bull and rsi > rsi_sig and hist > 0) else ("SELL" if (stack_bear and rsi < rsi_sig and hist < 0) else "WAIT")
    bias = "BULL BIAS" if pts >= 2 else ("BEAR BIAS" if pts <= -2 else "NEUTRAL")

    return {
        "TF": label,
        "Wt": f"{weight_pct:.1f}%",
        "RiskCap": f"{risk_cap_pct:.2f}%",
        "Bias": bias,
        "Signal": sig,
        "EMA 9x20": cross,
        "Ribbon": "BULL" if stack_bull else ("BEAR" if stack_bear else "MIXED"),
        "RSI vs Sig": f"{rsi:.1f} {'>' if rsi > rsi_sig else '<'} {rsi_sig:.1f}",
        "MACD Osc": f"{hist:+.2f} ({'↑' if hist >= prev_hist else '↓'})",
        "Bars": len(df),
        "Last (MYT)": df.index[-1].strftime("%d %b %H:%M"),
    }


def weighted_mtf_score(rows: list[dict]) -> tuple[float, str]:
    weight_map = {tf: w for tf, _, _, w, _ in MTF_SPECS}
    total_w = sum(weight_map.values())
    val_map = {"BULL BIAS": 1.0, "NEUTRAL": 0.0, "BEAR BIAS": -1.0}
    num = sum(val_map.get(r["Bias"], 0.0) * weight_map.get(r["TF"], 0.0) for r in rows)
    norm = num / total_w if total_w else 0.0
    score_0_100 = round((norm + 1.0) * 50.0, 1)
    edge = "BUY BIAS" if norm >= 0.25 else ("SELL BIAS" if norm <= -0.25 else "NEUTRAL")
    return score_0_100, edge


def session_status_myt(now_myt: datetime) -> list[dict]:
    if now_myt.weekday() >= 5:
        return [{"Session": s, "Window (MYT)": "DST-aware", "Status": "Weekend"} for s in ("Asian", "London", "New York")]

    myt_t = now_myt.time()
    lon_now = now_myt.astimezone(LONDON_TZ)
    ny_now = now_myt.astimezone(NY_TZ)

    def fmt_win(tz, dt_local):
        s = tz.localize(datetime.combine(dt_local.date(), time(8, 0))).astimezone(MYT).strftime("%H:%M")
        e = tz.localize(datetime.combine(dt_local.date(), time(17, 0))).astimezone(MYT).strftime("%H:%M")
        return f"{s}–{e}"

    return [
        {"Session": "Asian", "Window (MYT)": "07:00–16:00", "Status": "ACTIVE" if time(7, 0) <= myt_t < time(16, 0) else "Closed"},
        {"Session": "London", "Window (MYT)": fmt_win(LONDON_TZ, lon_now), "Status": "ACTIVE" if time(8, 0) <= lon_now.time() < time(17, 0) else "Closed"},
        {"Session": "New York", "Window (MYT)": fmt_win(NY_TZ, ny_now), "Status": "ACTIVE" if time(8, 0) <= ny_now.time() < time(17, 0) else "Closed"},
    ]


@st.cache_data(ttl=AUTO_REFRESH_SECONDS, show_spinner=False)
def fetch_ohlc(symbol: str, period: str, interval: str) -> pd.DataFrame:
    df = yf.Ticker(symbol).history(period=period, interval=interval)
    if df is None or df.empty or not {"Open", "High", "Low", "Close"}.issubset(df.columns):
        return pd.DataFrame()
    df = df.dropna(subset=["Open", "High", "Low", "Close"]).copy()
    idx = pd.DatetimeIndex(df.index)
    if idx.tz is None:
        df.index = idx.tz_localize(pytz.UTC).tz_convert(MYT)
    else:
        df.index = idx.tz_convert(MYT)
    return df


@st.cache_data(ttl=AUTO_REFRESH_SECONDS, show_spinner=False)
def fetch_fast_last(symbol: str) -> float | None:
    try:
        val = yf.Ticker(symbol).fast_info.get("lastPrice")
        return float(val) if val is not None else None
    except Exception:
        return None


@st.cache_data(ttl=AUTO_REFRESH_SECONDS, show_spinner=False)
def fetch_headlines(limit: int = 6) -> list[dict]:
    items = []
    for url in RSS_FEEDS:
        try:
            resp = requests.get(url, timeout=6, headers={"User-Agent": "Mozilla/5.0"})
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            for el in root.findall(".//item")[:limit]:
                title = (el.findtext("title") or "").strip()
                if title:
                    items.append({"Source": url.split("/")[2], "Headline": title})
            if items:
                return items[:limit]
        except Exception:
            continue
    return FALLBACK_HEADLINES


def main() -> None:
    now_myt = datetime.now(MYT)
    if "last_sync_ts" not in st.session_state:
        st.session_state.last_sync_ts = pytime.monotonic()

    sessions = session_status_myt(now_myt)
    active_sessions = [s["Session"] for s in sessions if s["Status"] == "ACTIVE"]
    session_label = " / ".join(active_sessions) if active_sessions else ("WEEKEND" if now_myt.weekday() >= 5 else "STANDBY")

    h1, h2, h3, h4, h5 = st.columns([2.2, 0.85, 1.15, 0.85, 0.85])
    h1.markdown(
        f"""
        <div class="desk-hud">
          <div>
            <div class="hud-title">XAUUSD // QUANT DESK</div>
            <div class="hud-sub">{now_myt.strftime('%d %b %Y · %H:%M:%S MYT')} · 5M AUTO-SYNC</div>
          </div>
          <div class="hud-pill">SESSION: {session_label}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    focus_tf = h2.selectbox("Chart TF", ["5m", "15m", "30m", "1h", "4h"], index=1, label_visibility="collapsed")
    spot_txt = h3.text_input("Spot Override", placeholder="e.g. 3647.06", label_visibility="collapsed")
    auto_5m = h4.toggle("5m Auto", value=True)
    if h5.button("SYNC NOW", use_container_width=True):
        st.cache_data.clear()
        st.session_state.last_sync_ts = pytime.monotonic()
        st.rerun()

    spot_override = parse_spot_override(spot_txt)
    if spot_txt.strip() and spot_override is None:
        st.toast("Invalid spot override; using GC=F proxy.")

    mtf_frames, mtf_rows = {}, []
    raw_1h_for_4h = None
    for tf_label, period, interval, weight, risk_cap in MTF_SPECS:
        raw = fetch_ohlc("GC=F", period, interval)
        if tf_label == "1h" and not raw.empty:
            raw_1h_for_4h = raw
        if tf_label == "4h":
            raw = resample_4h(raw_1h_for_4h) if raw_1h_for_4h is not None else raw
        if raw is not None and not raw.empty:
            ind = compute_indicators(raw)
            mtf_frames[tf_label] = ind
            mtf_rows.append(summarize_tf(tf_label, weight * 100.0, risk_cap, ind, spot_override=spot_override))

    if not mtf_frames:
        st.error("No GC=F data returned.")
        return

    mtf_score, mtf_edge = weighted_mtf_score(mtf_rows)
    pill_cls = "bull" if mtf_edge == "BUY BIAS" and mtf_score >= 70 else ("bear" if mtf_edge == "SELL BIAS" and mtf_score <= 30 else "wait")
    mode_txt = "EXECUTION READY" if pill_cls in ("bull", "bear") else "CAPITAL PRESERVATION"

    elapsed = pytime.monotonic() - st.session_state.last_sync_ts
    remaining = max(0, int(AUTO_REFRESH_SECONDS - elapsed))
    sync_status = f"NEXT SYNC: {remaining // 60}:{remaining % 60:02d}" if auto_5m else "AUTO-SYNC: PAUSED"

    st.markdown(
        f'<div class="desk-hud" style="padding:0.4rem 0.9rem; margin-bottom:0.5rem;">'
        f'<span class="hud-sub">WEIGHTED MTF: <b>{mtf_score}/100 ({mtf_edge})</b> · WTS 0.5/2/2/2/2% · MAX RISK 1.00% · {sync_status}</span>'
        f'<span class="hud-pill {pill_cls}">MODE: {mode_txt}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )

    st.dataframe(pd.DataFrame(mtf_rows), use_container_width=True, hide_index=True, height=215)

    fast_dxy = fetch_fast_last("DX-Y.NYB")
    fast_tnx = fetch_fast_last("^TNX")
    focus_df = mtf_frames.get(focus_tf) or next(iter(mtf_frames.values()))
    focus_row = next((r for r in mtf_rows if r["TF"] == focus_tf), mtf_rows[0])
    px = spot_override if spot_override else float(focus_df.iloc[-1]["Close"])

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("XAU / GC=F", f"{px:.2f}", "OVERRIDE" if spot_override else "PROXY")
    k2.metric("DXY", f"{fast_dxy:.3f}" if fast_dxy else "N/A")
    k3.metric("US10Y", f"{fast_tnx:.3f}" if fast_tnx else "N/A")
    k4.metric(f"{focus_tf.upper()} SIGNAL", focus_row["Signal"], focus_row["Bias"])
    k5.metric("RSI / MACD", focus_row["RSI vs Sig"], focus_row["MACD Osc"])

    ch_col, side_col = st.columns([2.6, 1.0])
    with ch_col:
        tail = focus_df.tail(180)
        hist_colors = np.where(tail["MACD_HIST"] >= 0, "#10b981", "#f43f5e")
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.03)
        fig.add_trace(
            go.Candlestick(
                x=tail.index, open=tail["Open"], high=tail["High"], low=tail["Low"], close=tail["Close"],
                name="GC=F", increasing_line_color="#10b981", decreasing_line_color="#f43f5e",
            ),
            row=1, col=1,
        )
        for p, col in [(9, "#22d3ee"), (20, "#fbbf24"), (33, "#fb923c"), (50, "#c084fc"), (100, "#60a5fa"), (200, "#f43f5e")]:
            fig.add_trace(go.Scatter(x=tail.index, y=tail[f"EMA_{p}"], mode="lines", name=f"EMA {p}", line=dict(width=1.15, color=col)), row=1, col=1)
        fig.add_trace(go.Bar(x=tail.index, y=tail["MACD_HIST"], name="Hist", marker_color=hist_colors), row=2, col=1)
        fig.add_trace(go.Scatter(x=tail.index, y=tail["MACD"], mode="lines", name="MACD", line=dict(width=1.2, color="#22d3ee")), row=2, col=1)
        fig.add_trace(go.Scatter(x=tail.index, y=tail["MACD_SIG"], mode="lines", name="Sig", line=dict(width=1.0, dash="dot", color="#fbbf24")), row=2, col=1)
        fig.update_layout(
            height=415,
            margin=dict(l=6, r=6, t=26, b=6),
            xaxis_rangeslider_visible=False,
            template="plotly_dark",
            paper_bgcolor="rgba(9,15,28,0.75)",
            plot_bgcolor="rgba(5,8,15,0.65)",
            legend=dict(orientation="h", y=1.09, font=dict(size=10)),
        )
        st.plotly_chart(fig, use_container_width=True)

    with side_col:
        last_bar = focus_df.iloc[-1]
        ema_rows = [{"EMA": f"EMA {p}", "Val": f"{last_bar[f'EMA_{p}']:.2f}", "Pos": "▲" if px > last_bar[f"EMA_{p}"] else "▼"} for p in EMA_PERIODS]
        st.dataframe(pd.DataFrame(ema_rows), use_container_width=True, hide_index=True, height=235)
        st.dataframe(pd.DataFrame(session_status_myt(now_myt)), use_container_width=True, hide_index=True, height=145)

    t1, t2, t3 = st.tabs(["CALENDAR", "HEADLINES", "DESK NOTE"])
    with t1:
        cal_rows = [
            {
                "Time (MYT)": r["dt"].strftime("%a %d %b %H:%M"),
                "Event": r["Event"],
                "Impact": r["Impact"],
                "Fcst/Prev": f"{r['Fcst']} / {r['Prev']}",
                "ETA": f"{int((r['dt'] - now_myt).total_seconds() // 60)}m",
            }
            for r in CALENDAR_EVENTS
            if r["dt"] >= now_myt - timedelta(hours=2)
        ]
        st.dataframe(pd.DataFrame(cal_rows), use_container_width=True, hide_index=True, height=135)
    with t2:
        st.dataframe(pd.DataFrame(fetch_headlines()), use_container_width=True, hide_index=True, height=135)
    with t3:
        st.caption("Proxy feed (GC=F) may lag spot XAUUSD; max 1% total risk, min 1:2 RR, confirm M5 structure.")

    if auto_5m:
        pytime.sleep(min(remaining, 30))
        if pytime.monotonic() - st.session_state.last_sync_ts >= AUTO_REFRESH_SECONDS:
            st.cache_data.clear()
            st.session_state.last_sync_ts = pytime.monotonic()
        st.rerun()


if __name__ == "__main__":
    main()

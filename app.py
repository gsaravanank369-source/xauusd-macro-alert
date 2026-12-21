from datetime import datetime, time, timedelta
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

st.set_page_config(page_title="XAUUSD Radar · MTF", layout="wide")

st.markdown(
    """
    <style>
      .block-container {padding-top: 0.8rem; padding-bottom: 1rem; max-width: 98%;}
      div[data-testid="stMetric"] {padding: 0.3rem 0.55rem; border: 1px solid #2b2f3a; border-radius: 6px;}
      div[data-testid="stMetricValue"] {font-size: 1.2rem;}
    </style>
    """,
    unsafe_allow_html=True,
)

EMA_PERIODS = (9, 20, 33, 50, 100, 200)
MTF_SPECS = {"1h": ("3mo", "1h"), "15m": ("1mo", "15m")}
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


def summarize_tf(label: str, df: pd.DataFrame, spot_override: float | None = None) -> dict:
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
        "Bias": bias,
        "Signal": sig,
        "EMA 9x20": cross,
        "Ribbon": "BULL" if stack_bull else ("BEAR" if stack_bear else "MIXED"),
        "RSI vs Sig": f"{rsi:.1f} {'>' if rsi > rsi_sig else '<'} {rsi_sig:.1f}",
        "MACD Osc": f"{hist:+.2f} ({'↑' if hist >= prev_hist else '↓'})",
        "Bars": len(df),
        "Last Bar (MYT)": df.index[-1].strftime("%d %b %H:%M"),
    }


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


@st.cache_data(ttl=30, show_spinner=False)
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


@st.cache_data(ttl=30, show_spinner=False)
def fetch_fast_last(symbol: str) -> float | None:
    try:
        val = yf.Ticker(symbol).fast_info.get("lastPrice")
        return float(val) if val is not None else None
    except Exception:
        return None


@st.cache_data(ttl=300, show_spinner=False)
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
    h1, h2, h3, h4 = st.columns([2.3, 1.0, 1.3, 0.9])
    h1.markdown("### XAUUSD Radar · 1h/15m MTF")
    focus_tf = h2.selectbox("Chart TF", ["15m", "1h"], index=0, label_visibility="collapsed")
    spot_txt = h3.text_input("Spot Override", placeholder="e.g. 3647.06", label_visibility="collapsed")
    if h4.button("Refresh", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    spot_override = parse_spot_override(spot_txt)
    if spot_txt.strip() and spot_override is None:
        st.toast("Invalid spot override; using GC=F proxy.")

    mtf_frames, mtf_rows = {}, []
    for tf_label, (period, interval) in MTF_SPECS.items():
        raw = fetch_ohlc("GC=F", period, interval)
        if not raw.empty:
            ind = compute_indicators(raw)
            mtf_frames[tf_label] = ind
            mtf_rows.append(summarize_tf(tf_label, ind, spot_override=spot_override))

    if not mtf_frames:
        st.error("No GC=F data returned.")
        return

    fast_dxy = fetch_fast_last("DX-Y.NYB")
    fast_tnx = fetch_fast_last("^TNX")
    focus_df = mtf_frames[focus_tf]
    focus_row = next(r for r in mtf_rows if r["TF"] == focus_tf)
    px = spot_override if spot_override else float(focus_df.iloc[-1]["Close"])

    st.dataframe(pd.DataFrame(mtf_rows), use_container_width=True, hide_index=True, height=112)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Gold Ref", f"{px:.2f}", "Override" if spot_override else "GC=F proxy")
    k2.metric("DXY", f"{fast_dxy:.3f}" if fast_dxy else "N/A")
    k3.metric("US10Y", f"{fast_tnx:.3f}" if fast_tnx else "N/A")
    k4.metric("1h Signal", next((r["Signal"] for r in mtf_rows if r["TF"] == "1h"), "WAIT"), next((r["Bias"] for r in mtf_rows if r["TF"] == "1h"), "NEUTRAL"))
    k5.metric("15m Signal", next((r["Signal"] for r in mtf_rows if r["TF"] == "15m"), "WAIT"), focus_row["RSI vs Sig"])

    ch_col, side_col = st.columns([2.6, 1.0])
    with ch_col:
        tail = focus_df.tail(180)
        fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.74, 0.26], vertical_spacing=0.03)
        fig.add_trace(go.Candlestick(x=tail.index, open=tail["Open"], high=tail["High"], low=tail["Low"], close=tail["Close"], name="GC=F"), row=1, col=1)
        for p, col in [(9, "#00e5ff"), (20, "#ffd54f"), (33, "#ff8a65"), (50, "#ba68c8"), (100, "#4dd0e1"), (200, "#ef5350")]:
            fig.add_trace(go.Scatter(x=tail.index, y=tail[f"EMA_{p}"], mode="lines", name=f"EMA {p}", line=dict(width=1.1, color=col)), row=1, col=1)
        fig.add_trace(go.Bar(x=tail.index, y=tail["MACD_HIST"], name="Hist", marker_color="#90caf9"), row=2, col=1)
        fig.add_trace(go.Scatter(x=tail.index, y=tail["MACD"], mode="lines", name="MACD", line=dict(width=1.1)), row=2, col=1)
        fig.add_trace(go.Scatter(x=tail.index, y=tail["MACD_SIG"], mode="lines", name="Sig", line=dict(width=1.0, dash="dot")), row=2, col=1)
        fig.update_layout(height=410, margin=dict(l=6, r=6, t=22, b=6), xaxis_rangeslider_visible=False, template="plotly_dark", legend=dict(orientation="h", y=1.08))
        st.plotly_chart(fig, use_container_width=True)

    with side_col:
        last_bar = focus_df.iloc[-1]
        ema_rows = [{"EMA": f"EMA {p}", "Val": f"{last_bar[f'EMA_{p}']:.2f}", "Pos": ">" if px > last_bar[f"EMA_{p}"] else "<"} for p in EMA_PERIODS]
        st.dataframe(pd.DataFrame(ema_rows), use_container_width=True, hide_index=True, height=235)
        st.dataframe(pd.DataFrame(session_status_myt(now_myt)), use_container_width=True, hide_index=True, height=145)

    t1, t2, t3 = st.tabs(["Calendar", "Headlines", "Desk Note"])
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
        st.caption("Proxy feed (GC=F) may lag spot XAUUSD; max 1% risk, min 1:2 RR, confirm M5 structure.")


if __name__ == "__main__":
    main()

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

MYT = ZoneInfo("Asia/Kuala_Lumpur")

st.set_page_config(
    page_title="XAUUSD Macro Alert · Streamlit",
    layout="wide",
)

DESK_NOTES = {
    "bias": "Bearish below $3,700 pending PCE confirmation",
    "support": "$3,625–$3,645, then $3,550",
    "resistance": "$3,654–$3,676, then $3,700",
    "risk_rule": "Context headlines only; reduce size or stand aside around PCE.",
}

SESSIONS_MYT = [
    ("Asian", time(7, 0), time(16, 0)),
    ("London", time(15, 0), time(0, 0)),
    ("New York", time(20, 30), time(5, 0)),
]

NEWS_HEADLINES = [
    {
        "Time (MYT)": "Context",
        "Source": "Desk Feed",
        "Headline": "Gold holding steady below $3,700; early rally faded toward $3,654 ahead of PCE.",
        "Tag": "Unconfirmed Context",
    },
    {
        "Time (MYT)": "Context",
        "Source": "Desk Feed",
        "Headline": "Dollar firming cited in notes as a risk for further downside if Core PCE runs hot.",
        "Tag": "Unconfirmed Context",
    },
]

CALENDAR_EVENTS = [
    {
        "dt": datetime(2026, 12, 15, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Tue 15 Dec, 09:30 PM",
        "Event": "Core PPI m/m (seeded)",
        "Forecast": "0.2%",
        "Previous": "0.3%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 15, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Tue 15 Dec, 09:30 PM",
        "Event": "PPI m/m (seeded)",
        "Forecast": "-0.1%",
        "Previous": "0.3%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 16, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Wed 16 Dec, 09:30 PM",
        "Event": "Core Retail Sales m/m (seeded)",
        "Forecast": "-0.1%",
        "Previous": "0.6%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 16, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Wed 16 Dec, 09:30 PM",
        "Event": "Retail Sales m/m (seeded)",
        "Forecast": "0.0%",
        "Previous": "0.2%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 23, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Wed 23 Dec, 09:30 PM",
        "Event": "GDP q/q (Q3 Final)",
        "Forecast": "TBD",
        "Previous": "4.3%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 23, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Wed 23 Dec, 09:30 PM",
        "Event": "Core PCE Price Index m/m",
        "Forecast": "~0.2%–0.26% (est.)",
        "Previous": "0.3% (Oct)",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 24, 18, 0, tzinfo=MYT),
        "Time (MYT)": "Thu 24 Dec, Early Close",
        "Event": "US Holiday Eve (Thin Liquidity)",
        "Forecast": "—",
        "Previous": "—",
        "Impact": "Filter",
    },
    {
        "dt": datetime(2026, 12, 25, 0, 0, tzinfo=MYT),
        "Time (MYT)": "Fri 25 Dec, All Day",
        "Event": "US Market Holiday (Christmas)",
        "Forecast": "—",
        "Previous": "—",
        "Impact": "Closed",
    },
]

FALLBACK_METRICS = {
    "Gold (GC=F)": ("3670.3", "-1.72%"),
    "DXY (Dollar)": ("106.040", "-0.01%"),
    "US10Y Yield": ("4.971", "+1.55%"),
}

TICKER_MAP = {
    "Gold (GC=F)": "GC=F",
    "DXY (Dollar)": "DX-Y.NYB",
    "US10Y Yield": "^TNX",
}

TIMEFRAME_MAP = {
    "15m (5d)": ("5d", "15m"),
    "1h (1mo)": ("1mo", "1h"),
    "1d (3mo)": ("3mo", "1d"),
}


def is_session_active(now_t: time, start_t: time, end_t: time) -> bool:
    if start_t <= end_t:
        return start_t <= now_t < end_t
    return now_t >= start_t or now_t < end_t


def build_session_rows(now_myt: datetime) -> list[dict[str, str]]:
    now_t = now_myt.time()
    rows = []
    for name, start_t, end_t in SESSIONS_MYT:
        active = is_session_active(now_t, start_t, end_t)
        rows.append(
            {
                "Session": name,
                "Window (MYT)": f"{start_t.strftime('%H:%M')}–{end_t.strftime('%H:%M')}",
                "Status": "ACTIVE" if active else "Closed",
            }
        )
    return rows


@st.cache_data(ttl=60, show_spinner=False)
def fetch_ohlc(symbol: str, period: str, interval: str) -> pd.DataFrame:
    df = yf.Ticker(symbol).history(period=period, interval=interval)
    if df is None or df.empty:
        return pd.DataFrame()
    required = ["Open", "High", "Low", "Close"]
    if not all(col in df.columns for col in required):
        return pd.DataFrame()
    df = df.dropna(subset=required).copy()
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC").tz_convert(MYT)
    else:
        df.index = df.index.tz_convert(MYT)
    return df


@st.cache_data(ttl=60, show_spinner=False)
def fetch_market_metrics() -> tuple[dict[str, tuple[str, str]], bool]:
    results: dict[str, tuple[str, str]] = {}
    used_fallback = False

    for label, symbol in TICKER_MAP.items():
        try:
            hist = fetch_ohlc(symbol, "5d", "1d")
            closes = hist["Close"].dropna() if not hist.empty else pd.Series(dtype=float)
            if len(closes) >= 2:
                prev_val = float(closes.iloc[-2])
                last_val = float(closes.iloc[-1])
                pct = ((last_val - prev_val) / prev_val) * 100
                fmt = "{:.3f}" if label != "Gold (GC=F)" else "{:.1f}"
                results[label] = (fmt.format(last_val), f"{pct:+.2f}%")
            else:
                results[label] = FALLBACK_METRICS[label]
                used_fallback = True
        except Exception:
            results[label] = FALLBACK_METRICS[label]
            used_fallback = True

    return results, used_fallback


def build_candlestick_chart(title: str, df: pd.DataFrame) -> go.Figure:
    fig = go.Figure(
        data=[
            go.Candlestick(
                x=df.index,
                open=df["Open"],
                high=df["High"],
                low=df["Low"],
                close=df["Close"],
                name=title,
            )
        ]
    )
    fig.update_layout(
        title=title,
        height=380,
        margin=dict(l=10, r=10, t=40, b=10),
        xaxis_rangeslider_visible=False,
        template="plotly_dark",
    )
    return fig


def format_countdown(minutes_away: int) -> str:
    if minutes_away < 0:
        return f"{minutes_away}m (passed)"
    days, rem = divmod(minutes_away, 1440)
    hours, mins = divmod(rem, 60)
    if days > 0:
        return f"{days}d {hours}h {mins}m ({minutes_away}m)"
    return f"{hours}h {mins}m ({minutes_away}m)"


def main() -> None:
    st.title("Radar")
    st.caption("Tracks high-impact USD prints (CPI, PCE, NFP, FOMC) alongside DXY & US10Y.")

    if "desk_note_override" not in st.session_state:
        st.session_state.desk_note_override = DESK_NOTES["risk_rule"]

    _, tf_col, btn_col = st.columns([4, 1.5, 1.2])
    with tf_col:
        tf_label = st.selectbox("Chart Timeframe", list(TIMEFRAME_MAP.keys()), index=0)
    with btn_col:
        st.write("")
        if st.button("Refresh Data Now", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    period, interval = TIMEFRAME_MAP[tf_label]
    now_myt = datetime.now(MYT)
    metrics, is_fallback = fetch_market_metrics()

    m1, m2, m3 = st.columns(3)
    m1.metric("Gold (GC=F)", *metrics["Gold (GC=F)"])
    m2.metric("DXY (Dollar)", *metrics["DXY (Dollar)"])
    m3.metric("US10Y Yield", *metrics["US10Y Yield"])

    if is_fallback:
        st.caption("Using fallback snapshot values where live ticker fetch was delayed or unavailable.")

    st.subheader("Desk Notes & Session Status (MYT)")
    dn_col, ses_col = st.columns([1.4, 1])
    with dn_col:
        st.markdown(
            f"**Bias:** {DESK_NOTES['bias']}  \n"
            f"**Support:** {DESK_NOTES['support']}  \n"
            f"**Resistance:** {DESK_NOTES['resistance']}"
        )
        st.session_state.desk_note_override = st.text_area(
            "Execution Note",
            value=st.session_state.desk_note_override,
            height=76,
        )
    with ses_col:
        session_rows = build_session_rows(now_myt)
        active_names = [r["Session"] for r in session_rows if r["Status"] == "ACTIVE"]
        if len(active_names) >= 2:
            st.info(f"Overlap active: {' / '.join(active_names)}")
        elif active_names:
            st.caption(f"Active session: {active_names[0]}")
        else:
            st.caption("No major session window active.")
        st.dataframe(pd.DataFrame(session_rows), use_container_width=True, hide_index=True)

    st.subheader("Side-by-Side Candlestick Charts (MYT)")
    c1, c2, c3 = st.columns(3)
    for col, label in zip([c1, c2, c3], ["Gold (GC=F)", "DXY (Dollar)", "US10Y Yield"]):
        symbol = TICKER_MAP[label]
        ohlc = fetch_ohlc(symbol, period, interval)
        with col:
            if ohlc.empty:
                st.warning(f"No OHLC data for {label} ({symbol}).")
            else:
                st.plotly_chart(
                    build_candlestick_chart(label, ohlc),
                    use_container_width=True,
                    key=f"chart_{symbol}",
                )

    st.divider()

    st.subheader("News Context (Unconfirmed Headlines)")
    st.dataframe(pd.DataFrame(NEWS_HEADLINES), use_container_width=True, hide_index=True)

    enriched = []
    for item in CALENDAR_EVENTS:
        mins_away = int((item["dt"] - now_myt).total_seconds() // 60)
        enriched.append({**item, "Minutes Away": mins_away})

    high_upcoming = [
        e for e in enriched if e["Impact"] == "High" and e["Minutes Away"] >= -5
    ]
    next_event = min(high_upcoming, key=lambda x: x["Minutes Away"]) if high_upcoming else None

    imminent = [e for e in high_upcoming if -5 <= e["Minutes Away"] <= 60]
    if imminent:
        names = ", ".join(f"{e['Event']} ({e['Minutes Away']}m)" for e in imminent)
        st.error(f"HIGH-IMPACT ALERT: {names} — pause 5m/15m entries.")
    else:
        st.success("No High-Impact USD prints in the next 60 minutes. Normal 5m structure.")

    if next_event is not None:
        countdown = format_countdown(next_event["Minutes Away"])
        if next_event["Minutes Away"] <= 1440:
            st.warning(
                f"UPCOMING NEWS ALERT: **{next_event['Event']}** at "
                f"**{next_event['Time (MYT)']} MYT** — in {countdown}."
            )
        else:
            st.info(
                f"UPCOMING NEWS ALERT: Next High-Impact USD print is **{next_event['Event']}** "
                f"on **{next_event['Time (MYT)']} MYT** — in {countdown}."
            )

    st.subheader("Upcoming High-Impact USD Prints & Holiday Filters")
    upcoming_rows = [
        {
            "Time (MYT)": e["Time (MYT)"],
            "Event": e["Event"],
            "Impact": e["Impact"],
            "Forecast": e["Forecast"],
            "Previous": e["Previous"],
            "Countdown": format_countdown(e["Minutes Away"]),
        }
        for e in enriched
        if e["Minutes Away"] >= -60
    ]
    st.dataframe(pd.DataFrame(upcoming_rows), use_container_width=True, hide_index=True)

    show_passed = st.checkbox("Show already passed events from this week", value=True)
    st.subheader("This Week's High-Impact USD Prints")

    table_rows = []
    for e in enriched:
        if e["Minutes Away"] < 0 and not show_passed:
            continue
        table_rows.append(
            {
                "Time (MYT)": e["Time (MYT)"],
                "Event": e["Event"],
                "Forecast": e["Forecast"],
                "Previous": e["Previous"],
                "Countdown": format_countdown(e["Minutes Away"]),
            }
        )
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
    st.caption(f"As of {now_myt.strftime('%a %d %b, %I:%M %p MYT')}")


if __name__ == "__main__":
    main()

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import yfinance as yf

MYT = ZoneInfo("Asia/Kuala_Lumpur")

st.set_page_config(
    page_title="XAUUSD Macro Alert · Streamlit",
    layout="wide",
)

# Seeded calendar events in MYT (replace or merge with a live API feed as needed)
CALENDAR_EVENTS = [
    {
        "dt": datetime(2026, 12, 15, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Tue 15 Dec, 09:30 PM",
        "Event": "Core PPI m/m",
        "Forecast": "0.2%",
        "Previous": "0.3%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 15, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Tue 15 Dec, 09:30 PM",
        "Event": "PPI m/m",
        "Forecast": "-0.1%",
        "Previous": "0.3%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 16, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Wed 16 Dec, 09:30 PM",
        "Event": "Core Retail Sales m/m",
        "Forecast": "-0.1%",
        "Previous": "0.6%",
        "Impact": "High",
    },
    {
        "dt": datetime(2026, 12, 16, 21, 30, tzinfo=MYT),
        "Time (MYT)": "Wed 16 Dec, 09:30 PM",
        "Event": "Retail Sales m/m",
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
        "Forecast": "TBD",
        "Previous": "0.3%",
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
    "Gold (GC=F)": ("3666.3", "-0.8%"),
    "DXY (Dollar)": ("106.079", "-0.39%"),
    "US10Y Yield": ("4.971", "+2.05%"),
}


@st.cache_data(ttl=60, show_spinner=False)
def fetch_market_metrics() -> tuple[dict[str, tuple[str, str]], bool]:
    tickers = {
        "Gold (GC=F)": "GC=F",
        "DXY (Dollar)": "DX-Y.NYB",
        "US10Y Yield": "^TNX",
    }
    results: dict[str, tuple[str, str]] = {}
    used_fallback = False

    for label, symbol in tickers.items():
        try:
            hist = yf.Ticker(symbol).history(period="5d", interval="1d")
            closes = hist["Close"].dropna()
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

    top_col, btn_col = st.columns([5, 1])
    with btn_col:
        if st.button("Refresh Data Now", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    now_myt = datetime.now(MYT)
    metrics, is_fallback = fetch_market_metrics()

    m1, m2, m3 = st.columns(3)
    m1.metric("Gold (GC=F)", *metrics["Gold (GC=F)"])
    m2.metric("DXY (Dollar)", *metrics["DXY (Dollar)"])
    m3.metric("US10Y Yield", *metrics["US10Y Yield"])

    if is_fallback:
        st.caption("Using fallback snapshot values (live ticker fetch unavailable or delayed).")

    st.divider()

    # Compute minutes away for all events
    enriched = []
    for item in CALENDAR_EVENTS:
        mins_away = int((item["dt"] - now_myt).total_seconds() // 60)
        enriched.append({**item, "Minutes Away": mins_away})

    high_upcoming = [
        e for e in enriched if e["Impact"] == "High" and e["Minutes Away"] >= -5
    ]
    next_event = min(high_upcoming, key=lambda x: x["Minutes Away"]) if high_upcoming else None

    # Immediate 60m radar + Upcoming News Alert banner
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

    # Upcoming prints table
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

    # Existing passed-events toggle & table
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
                "Minutes Away": e["Minutes Away"],
            }
        )
    st.dataframe(pd.DataFrame(table_rows), use_container_width=True, hide_index=True)
    st.caption(f"As of {now_myt.strftime('%a %d %b, %I:%M %p MYT')}")


if __name__ == "__main__":
    main()

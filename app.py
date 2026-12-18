import streamlit as st
import pandas as pd
import requests
import yfinance as yf
from datetime import datetime
import pytz

# Page Config
st.set_page_config(page_title="XAUUSD Macro Alert", layout="wide")
MYT = pytz.timezone("Asia/Kuala_Lumpur")

st.title("XAU/USD 5m — High-Impact US Macro Radar")
st.caption("Tracks high-impact USD prints (CPI, PCE, NFP, FOMC) alongside DXY & US10Y.")

# --- 1. Live Macro Correlation Strip ---
@st.cache_data(ttl=60)
def get_market_snapshot():
    tickers = {
        "Gold (GC=F)": "GC=F",
        "DXY (Dollar)": "DX-Y.NYB",
        "US10Y Yield": "^TNX",
    }
    results = {}
    for label, symbol in tickers.items():
        try:
            t = yf.Ticker(symbol)
            hist = t.history(period="2d", interval="1h")
            if len(hist) >= 2:
                last = hist["Close"].iloc[-1]
                prev = hist["Close"].iloc[0]
                pct = ((last - prev) / prev) * 100
                results[label] = (round(last, 3), round(pct, 2))
            else:
                results[label] = (None, None)
        except Exception:
            results[label] = (None, None)
    return results

snapshot = get_market_snapshot()
cols = st.columns(3)
for col, (label, (price, pct)) in zip(cols, snapshot.items()):
    if price is not None:
        col.metric(label=label, value=f"{price}", delta=f"{pct}%")
    else:
        col.metric(label=label, value="N/A", delta="Feed unavailable")

st.divider()

# --- 2. Weekly High-Impact USD News Feed ---
@st.cache_data(ttl=900)  # Refresh every 15 mins
def get_us_high_impact_news():
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        return pd.DataFrame(), str(e)

    rows = []
    now_myt = datetime.now(MYT)

    for event in data:
        if event.get("country") == "USD" and event.get("impact") == "High":
            # Parse ISO timestamp and convert to MYT
            raw_date = event.get("date")
            dt_utc = pd.to_datetime(raw_date, utc=True)
            dt_myt = dt_utc.tz_convert(MYT)
            mins_away = int((dt_myt - now_myt).total_seconds() // 60)

            rows.append({
                "Time (MYT)": dt_myt.strftime("%a %d %b, %I:%M %p"),
                "Event": event.get("title"),
                "Forecast": event.get("forecast", "-"),
                "Previous": event.get("previous", "-"),
                "Minutes Away": mins_away,
            })

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("Minutes Away").reset_index(drop=True)
    return df, None

df_news, err = get_us_high_impact_news()

if err:
    st.error(f"Could not fetch calendar feed: {err}")
elif df_news.empty:
    st.info("No High-Impact USD events remaining on the calendar this week.")
else:
    # Alert Banner for Imminent Prints (within next 60 mins)
    imminent = df_news[(df_news["Minutes Away"] >= 0) & (df_news["Minutes Away"] <= 60)]
    if not imminent.empty:
        for _, row in imminent.iterrows():
            st.warning(
                f"**VOLATILITY ALERT:** {row['Event']} drops in **{row['Minutes Away']} mins** "
                f"({row['Time (MYT)']}) | Forecast: {row['Forecast']} | Prev: {row['Previous']}"
            )
    else:
        st.success("No High-Impact USD prints in the next 60 minutes. Normal 5m structure.")

    # Filter toggle for upcoming vs full week
    show_all = st.checkbox("Show already passed events from this week", value=False)
    display_df = df_news if show_all else df_news[df_news["Minutes Away"] >= -30]

    st.subheader("This Week's High-Impact USD Prints")
    st.dataframe(
        display_df[["Time (MYT)", "Event", "Forecast", "Previous", "Minutes Away"]],
        use_container_width=True,
        hide_index=True,
    )

if st.button("Refresh Data Now"):
    st.cache_data.clear()
    st.rerun()

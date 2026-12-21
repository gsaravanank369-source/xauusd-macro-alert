"""XAUUSD intraday desk HUD (MYT). Run: streamlit run app.py"""
import html, re, time as pytime
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, time

import pandas as pd
import plotly.graph_objects as go
import pytz, requests, streamlit as st, yfinance as yf
from plotly.subplots import make_subplots

st.set_page_config(page_title="XAUUSD Desk", page_icon="⚜️", layout="wide", initial_sidebar_state="collapsed")

MYT, UTC, NY = pytz.timezone("Asia/Kuala_Lumpur"), pytz.UTC, pytz.timezone("America/New_York")
GOLD, CYAN, UP, DOWN, MUTE = "#F2C66D", "#62E6FF", "#3EF0B0", "#FF5C7A", "#7F8AA8"
WEIGHTS = {"4h": 0.5, "1h": 2.0, "30m": 2.0, "15m": 2.0, "5m": 2.0}
LABEL = {"4h": "H4", "1h": "H1", "30m": "M30", "15m": "M15", "5m": "M5"}
MINUTES = {"4h": 240, "1h": 60, "30m": 30, "15m": 15, "5m": 5}
EMAS = [9, 20, 33, 50, 100, 200]
EMA_COLORS = [CYAN, GOLD, "#B69CFF", "#4C8DFF", "#FF9F5A", "#FFFFFF"]
UA = {"User-Agent": "Mozilla/5.0"}
REFRESH = 300

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;700&family=Manrope:wght@400;600;800&display=swap');
.stApp{background:radial-gradient(900px 420px at 8% -5%,#2b21104d,transparent),radial-gradient(900px 500px at 100% 0,#0b3a5266,transparent),linear-gradient(#ffffff05 1px,transparent 1px) 0 0/100% 34px,#05060B;color:#E8ECF8;font-family:Manrope,sans-serif}
.block-container{padding:2.6rem 1rem 1rem;max-width:1500px}header[data-testid="stHeader"]{background:transparent}
.glass{background:linear-gradient(145deg,#ffffff0f,#ffffff04);border:1px solid #ffffff17;border-radius:14px;backdrop-filter:blur(16px);box-shadow:inset 0 1px #ffffff1c,0 12px 34px #0008;padding:10px 14px;margin-bottom:8px}
.hud{display:flex;gap:16px;align-items:center;flex-wrap:wrap;border-color:#F2C66D55}
.ring{width:82px;height:82px;border-radius:50%;display:grid;place-items:center;flex-shrink:0;filter:drop-shadow(0 0 9px var(--c));background:conic-gradient(var(--c) calc(var(--p)*1%),#ffffff14 0)}
.ring b{width:66px;height:66px;border-radius:50%;background:#090B13;display:grid;place-items:center;font:700 24px 'Chakra Petch';color:var(--c)}
.title{font:700 24px 'Chakra Petch';color:#F2C66D;text-shadow:0 0 18px #F2C66D66}
.pill{white-space:nowrap;flex-shrink:0;border:1px solid var(--c);color:var(--c);border-radius:99px;padding:5px 14px;font:700 14px 'Chakra Petch';box-shadow:0 0 16px -3px var(--c)}
.muted{color:#7F8AA8;font-size:12px}.grow{flex:1;min-width:220px}
.kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:8px}
.kpi{border-top:2px solid var(--c)}.kpi b{display:block;font:700 23px 'Chakra Petch';color:var(--c)}
.sess{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}.bar{height:3px;background:#ffffff14;margin-top:6px}.bar i{display:block;height:3px;background:#62E6FF;box-shadow:0 0 10px #62E6FF}
.tbl{overflow-x:auto}.tbl table{width:100%;border-collapse:collapse;font-size:12px}.tbl th{color:#7F8AA8;text-align:left;font-weight:600}.tbl td,.tbl th{padding:5px 7px;border:0;border-bottom:1px solid #ffffff10;white-space:nowrap}
div.stButton>button{background:#F2C66D14;border:1px solid #F2C66D88;color:#F2C66D;border-radius:10px;font-family:'Chakra Petch'}
a{color:#62E6FF!important}@media(max-width:800px){.kpis{grid-template-columns:repeat(2,1fr)}.sess{grid-template-columns:1fr}}
</style>""", unsafe_allow_html=True)


st.markdown("""<style>
.stApp{animation:grid 12s linear infinite}
@keyframes grid{to{background-position:0 0,0 0,0 340px,0 0}}
.kpi:hover{transform:translateY(-4px);box-shadow:0 0 24px -6px var(--c)}
.ring{position:relative;animation:glow 3s ease-in-out infinite;animation-delay:var(--t,0s)}
.ring::before{content:"";position:absolute;inset:-6px;border-radius:50%;border:2px solid transparent;border-top-color:var(--c);border-bottom-color:#62E6FF;animation:spin 4s linear infinite;animation-delay:var(--t,0s)}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes glow{50%{filter:drop-shadow(0 0 20px var(--c))}}
.pill{animation:pulse 2s ease-in-out infinite;animation-delay:var(--t,0s)}
@keyframes pulse{50%{box-shadow:0 0 28px 0 var(--c)}}
.bar i{background:linear-gradient(90deg,#62E6FF,#fff,#62E6FF);background-size:60px 100%;animation:flow 1.5s linear infinite}
@keyframes flow{to{background-position:60px 0}}
.tbl tr:hover{background:#62E6FF12}
div.stButton>button{transition:box-shadow .25s,transform .15s}div.stButton>button:hover{box-shadow:0 0 18px #F2C66D88}div.stButton>button:active{transform:scale(.95)}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>""", unsafe_allow_html=True)


def card(body, cls="", color=GOLD):
    return f'<div class="glass {cls}" style="--c:{color}">{body}</div>'


def table(head, rows):
    h = "".join(f"<th>{c}</th>" for c in head)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return card(f"<table><tr>{h}</tr>{b}</table>", "tbl")


def tint(text, good):
    color = MUTE if good is None else UP if good else DOWN
    return f'<span style="color:{color}">{text}</span>'


def parse_price(raw):
    s = raw.strip().replace(" ", "")
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+,\d+", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d{1,2}", s):
        s = s.replace(",", ".")
    try:
        value = float(s)
        return value if 0 < value < 100000 else float("nan")
    except ValueError:
        return float("nan")


@st.cache_resource
def guard_store():
    return {}  # shared by every browser tab on this server


def guarded(key, fetch, min_gap=60):
    """Limit request rate, back off after failures and keep the last good data."""
    e = guard_store().setdefault(key, {"data": None, "tried": 0.0, "fails": 0, "until": 0.0})
    t = pytime.time()
    if t < e["until"] or t - e["tried"] < min_gap:
        return e["data"]
    e["tried"] = t
    try:
        data = fetch()
        if data is None or len(data) == 0:
            raise ValueError("empty response")
        e.update(data=data, fails=0, until=0.0)
    except Exception as ex:
        e["fails"] += 1
        wait = min(3600, 300 * 2 ** min(e["fails"] - 1, 4))  # 5, 10, 20, 40, 60 min
        response = getattr(ex, "response", None)
        retry = response.headers.get("Retry-After", "") if response is not None else ""
        e["until"] = t + max(wait, int(retry) if retry.isdigit() else 0)
    return e["data"]


@st.cache_data(ttl=REFRESH, show_spinner=False)
def history(symbol, interval, period):
    def fetch():
        df = yf.Ticker(symbol).history(interval=interval, period=period, auto_adjust=False)
        df = df[["Open", "High", "Low", "Close"]].dropna()
        df.index = pd.to_datetime(df.index, utc=True)
        return df
    data = guarded(f"{symbol} {interval}", fetch)
    return data if data is not None else pd.DataFrame()


def indicators(df):
    d = df.copy()
    for n in EMAS:
        d[f"E{n}"] = d.Close.ewm(span=n, adjust=False).mean()
    delta = d.Close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False, min_periods=14).mean()
    d["RSI"] = 100 - 100 / (1 + gain / loss)
    d["RSIsig"] = d.RSI.rolling(14).mean()
    d["MACD"] = d.Close.ewm(span=12, adjust=False).mean() - d.Close.ewm(span=26, adjust=False).mean()
    d["Sig"] = d.MACD.ewm(span=9, adjust=False).mean()
    d["Hist"] = d.MACD - d.Sig
    low, high = d.Low.rolling(14).min(), d.High.rolling(14).max()
    raw = 100 * (d.Close - low) / (high - low).where(high > low)
    d["K"] = raw.rolling(3).mean()
    d["D"] = d.K.rolling(3).mean()
    return d


def analyse(d):
    x = d.iloc[-1]
    ribbon = [x[f"E{n}"] for n in EMAS if len(d) >= n]
    stack = 0
    if len(ribbon) == len(EMAS):
        stack = 1 if ribbon == sorted(ribbon, reverse=True) else -1 if ribbon == sorted(ribbon) else 0
    sign = lambda v: 1 if v > 0 else -1 if v < 0 else 0
    votes = [sign(x.E9 - x.E20), sign(x.Close - x.E200) if len(d) >= 200 else 0,
             sign(x.K - x.D), sign(x.Hist), stack]
    s = sum(votes) / len(votes)
    above = d.E9 > d.E20
    flips = above.ne(above.shift()).iloc[1:].tail(3)
    cross = ("Bull cross" if above.iloc[-1] else "Bear cross") if flips.any() else "None"
    return dict(s=s, bias="BUY" if s >= 0.6 else "SELL" if s <= -0.6 else "WAIT",
                cross=cross, stack={1: "Bull stack", -1: "Bear stack", 0: "Mixed"}[stack])


def get_text(url):
    r = requests.get(url, headers=UA, timeout=8)
    r.raise_for_status()
    return r


@st.cache_data(ttl=900, show_spinner=False)
def calendar():
    data = guarded("Calendar", lambda: get_text(
        "https://nfs.faireconomy.media/ff_calendar_thisweek.json").json(), 900)
    return (data, "") if data else ([], "paused or unreachable")


@st.cache_data(ttl=REFRESH, show_spinner=False)
def headlines():
    feeds = {"Google News": "https://news.google.com/rss/search?q=gold+XAUUSD+when:2d&hl=en-US&gl=US&ceid=US:en",
             "FXStreet": "https://www.fxstreet.com/rss/news",
             "Investing": "https://www.investing.com/rss/news_11.rss"}
    out, seen, failed = [], set(), []
    for source, url in feeds.items():
        try:
            raw = guarded(source, lambda: get_text(url).content, 120)
            if raw is None:
                failed.append(source)
                continue
            try:
                items = [(i.findtext("title", ""), i.findtext("link", ""), i.findtext("pubDate", ""))
                         for i in ET.fromstring(raw).iter("item")]
            except ET.ParseError:  # tolerant fallback for malformed XML
                text = raw.decode("utf-8", "ignore").replace("<![CDATA[", "").replace("]]>", "")
                items = [(t, l, "") for t, l in re.findall(
                    r"<item>.*?<title>(.*?)</title>.*?<link>(.*?)</link>", text, re.S)]
            for title, link, when in items[:12]:
                key = re.sub(r"\W", "", title.split(" - ")[0].lower())
                if key and key not in seen:
                    seen.add(key)
                    stamp = pd.to_datetime(when, utc=True, errors="coerce")
                    out.append((stamp, html.unescape(title).strip(), link.strip(), source))
        except Exception:
            failed.append(source)
    out.sort(key=lambda h: h[0].timestamp() if pd.notna(h[0]) else 0, reverse=True)
    return out[:18], failed


def sessions(now):
    out = []
    for name, zone, start, end in [("Asian", "Asia/Tokyo", 9, 18), ("London", "Europe/London", 8, 17),
                                   ("New York", "America/New_York", 8, 17)]:
        tz = pytz.timezone(zone)
        day = now.astimezone(tz).date()
        while True:
            a = tz.localize(datetime.combine(day, time(start)))
            b = tz.localize(datetime.combine(day, time(end)))
            if b > now and day.weekday() < 5:
                break
            day += timedelta(days=1)
        out.append((name, a.astimezone(MYT), b.astimezone(MYT)))
    return out


def market_closed(now):
    t = now.astimezone(NY)
    wd, h = t.weekday(), t.hour
    return wd == 5 or (wd == 4 and h >= 17) or (wd == 6 and h < 18) or h == 17


def span(delta):
    m = max(0, int(delta.total_seconds() // 60))
    return f"{m // 1440}d {m % 1440 // 60}h" if m >= 1440 else f"{m // 60}h {m % 60:02d}m"


# ---------- controls ----------
ss = st.session_state
ss.setdefault("deadline", pytime.time() + REFRESH)
hud = st.empty()
c1, c2, c3, c4, c5 = st.columns([2.2, 1, 1.2, 0.9, 0.9], vertical_alignment="bottom")
raw_spot = c1.text_input("Spot / broker override", placeholder="e.g. 3647.06 or 3,647.06")
focus_tf = c2.selectbox("Chart frame", ["3m", *WEIGHTS], index=0, format_func=lambda t: LABEL.get(t, "M3"))
risk = c3.number_input("Total risk % (max 1.00)", 0.10, 1.00, 0.50, 0.05)
auto = c4.toggle("5m Auto", value=True)
clicked = c5.button("SYNC NOW")
if clicked or (auto and pytime.time() >= ss.deadline):
    if clicked:
        st.cache_data.clear()
    else:  # leave the calendar cached so its feed is not rate-limited
        history.clear()
        headlines.clear()
    ss.deadline = pytime.time() + REFRESH
    st.rerun()

# ---------- data ----------
now = datetime.now(UTC)
with st.spinner("Syncing market feeds"):
    base = {tf: history("GC=F", tf, p) for tf, p in [("1h", "730d"), ("30m", "60d"), ("15m", "60d"), ("5m", "30d")]}
    if not base["1h"].empty:
        base["4h"] = base["1h"].resample("4h").agg(
            {"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
    macro = {s: history(s, "1d", "1mo") for s in ("DX-Y.NYB", "^TNX", "GC=F")}

mtf_frames = {}
for tf in WEIGHTS:
    df = base.get(tf)
    if df is not None and not df.empty:
        closed = df[df.index + pd.Timedelta(minutes=MINUTES[tf]) <= now]  # closed bars only
        if len(closed) >= 35:
            mtf_frames[tf] = indicators(closed)
if not mtf_frames:
    st.error("No gold data from Yahoo Finance. Press SYNC NOW, or check your connection and yfinance version.")
    st.stop()
focus_df = mtf_frames[focus_tf] if focus_tf in mtf_frames else next(iter(mtf_frames.values()))
shown_tf = focus_tf if focus_tf in mtf_frames else next(iter(mtf_frames))

# M3 is for the chart and EMA table only, so it carries no score weight
LABEL["3m"] = "M3"
if focus_tf == "3m":
    one = history("GC=F", "1m", "7d")
    m3 = pd.DataFrame()
    if not one.empty:
        m3 = one.resample("3min").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
        m3 = m3[m3.index + pd.Timedelta(minutes=3) <= now]
    if len(m3) >= 35:
        focus_df, shown_tf = indicators(m3), "3m"
    else:
        st.warning(f"M3 data is unavailable, so the chart shows {LABEL[shown_tf]}.")

latest = base["5m"] if not base["5m"].empty else focus_df
proxy, stamp = float(latest.Close.iloc[-1]), latest.index[-1]
age = (now - stamp.to_pydatetime()).total_seconds() / 60
spot = parse_price(raw_spot)
if spot is not None and (pd.isna(spot) or abs(spot / proxy - 1) > 0.05):
    st.warning("Override ignored: enter a price within 5% of the GC=F proxy.")
    spot = None
price = spot if spot is not None else proxy
offset = price - proxy  # futures-to-broker basis applied to displayed levels

results = {tf: analyse(d) for tf, d in mtf_frames.items()}
score = 50 + 50 * sum(WEIGHTS[t] * r["s"] for t, r in results.items()) / sum(WEIGHTS.values())
side = "LONG" if score >= 70 else "SHORT" if score <= 30 else None
lower = [results.get(t, {}).get("bias", "WAIT") for t in ("15m", "5m")]
blocks = []
if not side: blocks.append("score is between 30 and 70")
if all(b == "WAIT" for b in lower): blocks.append("M15 and M5 both WAIT")
if side and ("SELL" if side == "LONG" else "BUY") in lower: blocks.append("a lower frame opposes")
if market_closed(now): blocks.append("market closed")
elif age > 30: blocks.append("data is stale")
if any(k.startswith("GC=F") and v["until"] > pytime.time() for k, v in guard_store().items()):
    blocks.append("gold feed paused")
ready = not blocks
mode = "EXECUTION READY" if ready else "CAPITAL PRESERVATION"
mode_color = (UP if side == "LONG" else DOWN) if ready else GOLD
reason = f"{side} bias. Confirm the trigger on your broker chart." if ready else "Stand aside: " + ", ".join(blocks) + "."


def draw_hud():
    left = max(0, int(ss.deadline - pytime.time()))
    timer = f"Next sync in {left // 60}:{left % 60:02d}" if auto else "Auto sync off"
    hud.markdown(card(
        f'<div class="ring" style="--p:{score:.0f}"><b>{score:.0f}</b></div>'
        f'<div class="grow"><div class="title">XAUUSD scalping desk</div><div>{reason}</div>'
        f'<div class="muted">{datetime.now(MYT):%a %d %b %Y, %I:%M:%S %p} MYT. {timer}</div></div>'
        f'<div class="pill">{mode}</div>', "hud", f"{mode_color};--t:-{pytime.time() % 12:.2f}s"), unsafe_allow_html=True)


draw_hud()


def daily(symbol):
    d = macro[symbol]
    if len(d) < 2:
        return None, None
    return float(d.Close.iloc[-1]), float(d.Close.iloc[-1] - d.Close.iloc[-2])


prev = macro["GC=F"].Close.iloc[-2] if len(macro["GC=F"]) > 1 else proxy
dxy, dxy_chg = daily("DX-Y.NYB")
tny, tny_chg = daily("^TNX")


def move(change, base):
    if change is None or not base:
        return tint("n/a", None)
    pct = round(float(change / base * 100), 2)
    arrow = "▲" if pct > 0 else "▼" if pct < 0 else "■"
    return tint(f"{arrow} {abs(pct):.2f}%", None if pct == 0 else pct > 0)


def kpi(name, value, delta, note, color):
    return card(f'<span class="muted">{name}</span><b>{value}</b>'
                f'<div>{delta}</div><span class="muted">{note}</span>', "kpi", color)


# score as it stood one closed M5 bar ago
prev_score = None
if "5m" in mtf_frames:
    cutoff = mtf_frames["5m"].index[-1]
    total = 0
    for t, d in mtf_frames.items():
        older = d[d.index + pd.Timedelta(minutes=MINUTES[t]) <= cutoff]
        if len(older) >= 35:
            total += WEIGHTS[t] * analyse(older)["s"]
    prev_score = 50 + 50 * total / sum(WEIGHTS.values())

# risk change versus the previous selection
if ss.get("risk_now") != risk:
    ss.risk_before, ss.risk_now = ss.get("risk_now", risk), risk

st.markdown('<div class="kpis">' +
    kpi("Broker spot" if spot is not None else "Gold proxy GC=F", f"{price:,.2f}",
        move(proxy - prev, prev), f"{proxy - prev:+.2f} on day (futures)", GOLD) +
    kpi("DXY", f"{dxy:.2f}" if dxy else "n/a", move(dxy_chg, dxy - dxy_chg if dxy else None),
        f"{dxy_chg:+.2f}, rising weighs on gold" if dxy else "feed unavailable", CYAN) +
    kpi("US10Y yield", f"{tny:.3f}%" if tny else "n/a", move(tny_chg, tny - tny_chg if tny else None),
        f"{tny_chg * 100:+.1f} bp on day" if tny else "feed unavailable", "#B69CFF") +
    kpi("Weighted score", f"{score:.1f}/100",
        move(score - prev_score if prev_score is not None else None, 100),
        "vs last M5 bar. Long ≥70, short ≤30", mode_color) +
    kpi("Total risk cap", f"{risk:.2f}%", move(risk - ss.risk_before, ss.risk_before),
        f"{risk * 100:.0f}% of 1.00% cap. 1:2 RR or better", UP) +
    "</div>", unsafe_allow_html=True)

sess_html = ""
for name, a, b in sessions(now):
    live = a <= now < b and not market_closed(now)
    pct = (now - a) / (b - a) * 100 if live else 0
    status = f"Open, closes in {span(b - now)}" if live else f"Closed, opens in {span(a - now)}" if a > now else "Market closed"
    sess_html += card(f'<b>{name}</b> {tint(status, True if live else None)}<div class="muted">{a:%a %I:%M %p} to {b:%I:%M %p} MYT</div>'
                      f'<div class="bar"><i style="width:{pct:.0f}%"></i></div>')
st.markdown(f'<div class="sess">{sess_html}</div>', unsafe_allow_html=True)

# ---------- matrix and EMA position ----------
left, right = st.columns([1.7, 1])
rows = []
for tf, w in WEIGHTS.items():
    if tf not in mtf_frames:
        rows.append([LABEL[tf], f"{w}%", "No data (WAIT)", "", "", "", "", "", "0"])
        continue
    r, x = results[tf], mtf_frames[tf].iloc[-1]
    rows.append([LABEL[tf], f"{w}%",
        tint(r["bias"], None if r["bias"] == "WAIT" else r["bias"] == "BUY"),
        tint(r["cross"], None if r["cross"] == "None" else r["cross"].startswith("Bull")),
        tint(r["stack"], None if r["stack"] == "Mixed" else r["stack"].startswith("Bull")),
        tint(f"{x.RSI:.1f} / {x.RSIsig:.1f}", bool(x.RSI > x.RSIsig)),
        tint(f"{x.K:.1f} / {x.D:.1f}" + (" overbought" if x.K >= 80 else " oversold" if x.K <= 20 else ""), bool(x.K > x.D)),
        tint(f"{x.Hist:+.2f}", bool(x.Hist > 0)), len(mtf_frames[tf])])
left.markdown(table(["Frame", "Weight", "Bias", "9×20 (3 bars)", "Ribbon", "RSI / signal", "Stoch %K / %D", "MACD hist", "Bars"], rows),
              unsafe_allow_html=True)
last = focus_df.iloc[-1]
right.markdown(table([f"{LABEL[shown_tf]} EMA", "Level", "Distance", "Price is"], [
    [n, f"{last[f'E{n}'] + offset:,.2f}", f"{price - last[f'E{n}'] - offset:+.2f}",
     tint("Above" if price > last[f"E{n}"] + offset else "Below", bool(price > last[f"E{n}"] + offset))]
    if len(focus_df) >= n else [n, "n/a", "", "Too few bars"] for n in EMAS]), unsafe_allow_html=True)

# ---------- chart ----------
view = focus_df.tail(120)
x = view.index.tz_convert(MYT).strftime("%d %b %I:%M %p")
fig = make_subplots(rows=2, cols=2, column_widths=[0.66, 0.34], horizontal_spacing=0.06, vertical_spacing=0.14,
                    specs=[[{"rowspan": 2}, {}], [None, {}]],
                    subplot_titles=(f"{LABEL[shown_tf]} price and EMA ribbon", "MACD 12, 26, 9", "Stochastic 14, 3, 3"))
fig.add_trace(go.Candlestick(x=x, open=view.Open + offset, high=view.High + offset, low=view.Low + offset,
    close=view.Close + offset, name="Price", increasing_line_color=UP, decreasing_line_color=DOWN), 1, 1)
for n, color in zip(EMAS, EMA_COLORS):
    if len(focus_df) >= n:
        fig.add_trace(go.Scatter(x=x, y=view[f"E{n}"] + offset, name=f"EMA {n}", line=dict(color=color, width=1.2)), 1, 1)
rising = view.Hist.diff() >= 0
bars = [(UP if r else "#1C7F63") if h >= 0 else ("#8C3246" if r else DOWN) for h, r in zip(view.Hist, rising)]
fig.add_trace(go.Bar(x=x, y=view.Hist, marker_color=bars, name="Histogram"), 1, 2)
for col, color in (("MACD", CYAN), ("Sig", GOLD)):
    fig.add_trace(go.Scatter(x=x, y=view[col], name=col, line=dict(color=color, width=1.4)), 1, 2)
for col, color, label in (("K", CYAN, "%K"), ("D", GOLD, "%D")):
    fig.add_trace(go.Scatter(x=x, y=view[col], name=label, line=dict(color=color, width=1.4)), 2, 2)
for level in (20, 80):
    fig.add_hline(y=level, line_dash="dash", line_color=MUTE, line_width=1, row=2, col=2)
fig.update_yaxes(range=[0, 100], row=2, col=2)
fig.add_hline(y=price, line_dash="dot", line_color=GOLD, row=1, col=1)
fig.update_layout(template="plotly_dark", height=500, margin=dict(l=8, r=8, t=30, b=8), hovermode="x unified",
    paper_bgcolor="rgba(255,255,255,0.02)", plot_bgcolor="rgba(0,0,0,0)", xaxis_rangeslider_visible=False,
    legend=dict(orientation="h", y=-0.14), font=dict(family="Manrope", color="#C9D1EA"))
fig.update_xaxes(type="category", nticks=6, showgrid=False)
fig.update_yaxes(gridcolor="#ffffff0d")
fig.update_xaxes(showticklabels=False, row=1, col=2)  # same times as the panel below
fig.update_xaxes(nticks=3, tickangle=0, row=2, col=2)
st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

# ---------- calendar, headlines, notes ----------
tab_cal, tab_news, tab_note = st.tabs(["CALENDAR", "HEADLINES", "DESK NOTE"])
with tab_cal:
    today = now.astimezone(MYT)
    if (today.month == 12 and today.day >= 21) or (today.month == 1 and today.day <= 2):
        st.warning("Year-end holiday window: expect thin liquidity, wider spreads and early closes.")
    f1, f2 = st.columns([3, 1])
    impacts = f1.multiselect("Impact", ["High", "Medium", "Low"], ["High", "Medium"])
    holidays = f2.toggle("Holiday / liquidity", value=True)
    events, error = calendar()
    rows, seen = [], set()
    for e in sorted(events, key=lambda e: pd.Timestamp(e["date"])):
        when = pd.Timestamp(e["date"]).tz_convert(MYT)
        holiday = e.get("impact") == "Holiday"
        wanted = holidays if holiday else e.get("impact") in impacts and e.get("country") == "USD"
        key = (e.get("title"), e.get("country"), when)
        if wanted and key not in seen and when > now - timedelta(hours=2):
            seen.add(key)
            rows.append([f"{when:%a %d %b %I:%M %p}", span(when - now) if when > now else "Passed",
                *[html.escape(str(e.get(k) or "")) for k in ("country", "title", "impact", "forecast", "previous")]])
    if rows:
        st.markdown(table(["MYT", "In", "Ccy", "Event", "Impact", "Forecast", "Previous"], rows[:20]), unsafe_allow_html=True)
    elif error:
        st.info(f"Calendar feed unavailable ({error}). Check an official calendar before trading.")
    else:
        st.info("No matching events left in this week's feed.")
with tab_news:
    items, failed = headlines()
    st.caption("Unconfirmed context from RSS. Never a trade signal." + (f" Unavailable: {', '.join(failed)}." if failed else ""))
    body = "".join(
        f'<div><span class="muted">{t.tz_convert(MYT).strftime("%d %b %I:%M %p") if pd.notna(t) else "Time unknown"}, {src}, unconfirmed</span><br>'
        + (f'<a href="{html.escape(link)}" target="_blank">{html.escape(title)}</a>' if link.startswith("http") else html.escape(title))
        + "</div>" for t, title, link, src in items)
    st.markdown(card(body or "No headlines returned. Press SYNC NOW to retry."), unsafe_allow_html=True)
with tab_note:
    ss.setdefault("note", "Bias:\nKey levels:\nInvalidation:\nRules: max 1.00% total risk, minimum 1:2 RR, flat before high-impact news.")
    st.text_area("Session override note (this browser session only)", key="note", height=140)

st.caption(f"GC=F is COMEX futures, a proxy that differs from spot XAUUSD. Yahoo data may be delayed. "
           f"Latest bar {stamp.tz_convert(MYT):%d %b %I:%M %p} MYT ({age:.0f} min old). "
           f"Signals use closed bars; H4 is resampled from H1. Override shifts price levels by {offset:+.2f}. "
           "Cache 300s (calendar 15 min). Not financial advice.")

paused = [f"{k} until {datetime.fromtimestamp(v['until'], MYT):%I:%M %p}"
          for k, v in guard_store().items() if v["until"] > pytime.time()]
if paused:
    st.warning("Feeds paused after failed requests, showing last good data if any: " + ", ".join(paused))

# ---------- auto refresh (last, so the page renders first) ----------
if auto:
    try:
        from streamlit_autorefresh import st_autorefresh  # optional backstop
        st_autorefresh(interval=(REFRESH + 5) * 1000, key="backstop")
    except ImportError:
        pass
    while pytime.time() < ss.deadline:
        draw_hud()
        pytime.sleep(1)
    st.rerun()

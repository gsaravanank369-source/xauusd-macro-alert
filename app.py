"""XAUUSD market cards and headlines (MYT). Run: streamlit run app.py"""
import html, re, time as pytime
import xml.etree.ElementTree as ET

import pandas as pd
import pytz, requests, streamlit as st, yfinance as yf

st.set_page_config(page_title="XAUUSD Desk", page_icon="⚜️", layout="wide", initial_sidebar_state="collapsed")

MYT = pytz.timezone("Asia/Kuala_Lumpur")
GOLD, CYAN, VIOLET, UP, DOWN, MUTE = "#F2C66D", "#62E6FF", "#B69CFF", "#3EF0B0", "#FF5C7A", "#7F8AA8"
UA = {"User-Agent": "Mozilla/5.0"}
REFRESH = 300

st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;700&family=Manrope:wght@400;600;800&display=swap');
.stApp{background:radial-gradient(900px 420px at 8% -5%,#2b21104d,transparent),radial-gradient(900px 500px at 100% 0,#0b3a5266,transparent),linear-gradient(#ffffff05 1px,transparent 1px) 0 0/100% 34px,#05060B;color:#E8ECF8;font-family:Manrope,sans-serif;animation:grid 12s linear infinite}
@keyframes grid{to{background-position:0 0,0 0,0 340px,0 0}}
.block-container{padding:2.6rem 1rem 1rem;max-width:1500px}header[data-testid="stHeader"]{background:transparent}
.glass{background:linear-gradient(145deg,#ffffff0f,#ffffff04);border:1px solid #ffffff17;border-radius:14px;backdrop-filter:blur(16px);box-shadow:inset 0 1px #ffffff1c,0 12px 34px #0008;padding:10px 14px;margin-bottom:8px}
.muted{color:#7F8AA8;font-size:12px}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.kpi{border-top:2px solid var(--c)}.kpi b{display:block;font:700 23px 'Chakra Petch';color:var(--c)}
.kpi:hover{transform:translateY(-4px);box-shadow:0 0 24px -6px var(--c)}
a{color:#62E6FF!important}@media(max-width:800px){.kpis{grid-template-columns:1fr}}
@media(prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
</style>""", unsafe_allow_html=True)


def card(body, cls="", color=GOLD):
    return f'<div class="glass {cls}" style="--c:{color}">{body}</div>'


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


@st.cache_data(ttl=REFRESH - 10, show_spinner=False)
def history(symbol, interval, period):
    def fetch():
        df = yf.Ticker(symbol).history(interval=interval, period=period, auto_adjust=False)
        df = df[["Close"]].dropna()
        df.index = pd.to_datetime(df.index, utc=True)
        return df
    data = guarded(f"{symbol} {interval}", fetch)
    return data if data is not None else pd.DataFrame()


def get_text(url):
    r = requests.get(url, headers=UA, timeout=8)
    r.raise_for_status()
    return r


@st.cache_data(ttl=REFRESH - 10, show_spinner=False)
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


def kpi(name, last, prev, fmt, color, note):
    if last is None:
        value, delta, note = "n/a", "", "feed unavailable"
    else:
        value = fmt.format(last)
        pct = round((last / prev - 1) * 100, 2) if prev else 0
        arrow, tone = ("▲", UP) if pct > 0 else ("▼", DOWN) if pct < 0 else ("■", MUTE)
        delta = f'<span style="color:{tone}">{arrow} {abs(pct):.2f}%</span>' if prev else ""
    return card(f'<span class="muted">{name}</span><b>{value}</b>'
                f'<div>{delta}</div><span class="muted">{note}</span>', "kpi", color)


def quote(symbol):
    """Latest daily close and the one before it."""
    d = history(symbol, "1d", "1mo")
    if len(d) < 2:
        return None, None
    return float(d.Close.iloc[-1]), float(d.Close.iloc[-2])


@st.fragment(run_every=REFRESH)
def dashboard():
    # ---------- index cards ----------
    gold, gold_prev = quote("GC=F")
    note = "COMEX futures, not spot"
    live = history("GC=F", "5m", "5d")
    if not live.empty:
        gold = float(live.Close.iloc[-1])
        note += f". Last bar {live.index[-1].tz_convert(MYT):%d %b %I:%M %p} MYT"
    st.markdown('<div class="kpis">'
                + kpi("Gold proxy GC=F", gold, gold_prev, "{:,.2f}", GOLD, note)
                + kpi("DXY", *quote("DX-Y.NYB"), "{:.2f}", CYAN, "Rising weighs on gold")
                + kpi("US10Y yield", *quote("^TNX"), "{:.3f}%", VIOLET, "Change is relative to prior yield")
                + "</div>", unsafe_allow_html=True)

    # ---------- headlines ----------
    items, failed = headlines()
    st.caption("Unconfirmed context from RSS. Never a trade signal."
               + (f" Unavailable: {', '.join(failed)}." if failed else ""))
    body = "".join(
        f'<div><span class="muted">{t.tz_convert(MYT).strftime("%d %b %I:%M %p") if pd.notna(t) else "Time unknown"}, {src}, unconfirmed</span><br>'
        + (f'<a href="{html.escape(link)}" target="_blank">{html.escape(title)}</a>' if link.startswith("http") else html.escape(title))
        + "</div>" for t, title, link, src in items)
    st.markdown(card(body or "No headlines returned. They will retry automatically."), unsafe_allow_html=True)


dashboard()

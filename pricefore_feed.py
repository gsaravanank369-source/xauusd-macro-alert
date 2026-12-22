import re
import time
import requests
import streamlit as st

PRICEFORE_URL = "https://pricefore.com/gold"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
    "Accept-Language": "en-US,en;q=0.9",
}

@st.cache_data(ttl=900, show_spinner=False)
def fetch_pricefore_gold() -> dict:
    try:
        resp = requests.get(PRICEFORE_URL, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        html = resp.text

        # Lightweight text/regex fallback; prefer BeautifulSoup if in requirements.txt
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text)

        updated_match = re.search(r"Updated:\s*([^.]+?)(?:\s+Market|\s+Gold)", text)
        price_match = re.search(r"Gold\s*\$?\s*([\d,]+(?:\.\d+)?)", text)
        prob_matches = re.findall(r"Probability\s*(\d+%)", text)

        return {
            "status": "ok",
            "updated": updated_match.group(1).strip() if updated_match else "unknown",
            "ref_price": price_match.group(1) if price_match else None,
            "probabilities": prob_matches[:5],
            "fetched_at": int(time.time()),
        }
    except Exception as exc:
        return {
            "status": "backoff",
            "error": str(exc)[:120],
            "fetched_at": int(time.time()),
        }

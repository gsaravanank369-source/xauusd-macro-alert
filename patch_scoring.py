"""Fix the XAUUSD scoring rules. Put next to app.py, then run: python patch_scoring.py"""
from pathlib import Path
import shutil

path = Path("app.py")
src = path.read_text(encoding="utf-8")


def swap(start, end, new):
    """Replace from `start` up to (not including) `end`."""
    global src
    if src.count(start) != 1 or end not in src[src.index(start):]:
        raise SystemExit(f"Nothing changed. Could not find: {start.strip()!r}")
    a = src.index(start)
    b = a if start == end else src.index(end, a + len(start))
    src = src[:a] + new + src[b:]


# 1. War regime switch
anchor = "def _compile_word_patterns"
if "OIL_DRIVES_RATES" in src:
    raise SystemExit("Already patched.")
if src.count(anchor) != 1:
    raise SystemExit("Nothing changed. This does not look like the expected app.py.")
src = src.replace(anchor, '''# True while higher oil -> inflation -> Fed hikes is hurting gold.
# Set to False when war news lifts gold again (safe haven).
OIL_DRIVES_RATES = True
if OIL_DRIVES_RATES:
    _ESCALATION = ("war", "strike", "attack")
    BULLISH_GOLD_WORDS = tuple(w for w in BULLISH_GOLD_WORDS if w not in _ESCALATION)
    BEARISH_GOLD_WORDS = BEARISH_GOLD_WORDS + _ESCALATION


''' + anchor)

# 2. De-escalation headlines
swap("    if DEESCALATION_RE.search(title):", "    if len(hits) >= 2",
'''    if DEESCALATION_RE.search(title):
        if OIL_DRIVES_RATES:
            bull_hits += 1
        else:
            bear_hits += 1

''')

# 3. "Strong" needs at least 3 net headlines
for old, new in (("if net >= 3 or (net >= 2 and b[\"high\"] >= 2):", "if net >= 3:"),
                 ("elif net <= -3 or (net <= -2 and b[\"high\"] >= 2):", "elif net <= -3:")):
    swap(old, "\n", new)

# 4. Gold's own price move
swap("max_score = 8.0", "\n", "max_score = 10.0")
swap("    # DXY (daily", "    # DXY (daily",
'''    # Gold price move (up to ±2.0)
    if g_pct is not None:
        size = 2.0 if abs(g_pct) >= 0.7 else (1.0 if abs(g_pct) >= 0.25 else 0.0)
        pts = size if g_pct > 0 else -size
        score += pts
        factors.append((f"Gold {g_pct:+.2f}% · {pts:+.1f}", UP if pts > 0 else (DOWN if pts < 0 else MUTE)))
        if pts:
            reasons.append(f"gold itself is {'up' if pts > 0 else 'down'} {abs(g_pct):.2f}% today")

''')

# 5. Oil works both ways
swap("    if o_pct is not None:\n        if abs(o_pct)", "    # Today's Daily News Balance",
'''    if o_pct is not None:
        pts = 0.0
        if abs(o_pct) >= 1.5:
            pts = 0.5 if o_pct > 0 else -0.5
            if OIL_DRIVES_RATES:
                pts = -pts
            reasons.append(f"oil moved {o_pct:+.2f}% today, shifting inflation and rate expectations")
        score += pts
        factors.append((f"Oil {o_pct:+.2f}% · {pts:+.1f}", UP if pts > 0 else (DOWN if pts < 0 else CYAN)))

''')

# 6. News weight follows the number of directional headlines
swap("    if today_row:\n        w = 2.0", "    if score >= 4.0:",
'''    if today_row:
        net = today_row["bull"] - today_row["bear"]
        pts = max(-2.0, min(2.0, 0.5 * net))
        score += pts
        factors.append((f"News +{today_row['bull']}/−{today_row['bear']} · {pts:+.1f}", UP if pts > 0 else (DOWN if pts < 0 else CYAN)))
        if pts:
            lean = "bullish" if pts > 0 else "bearish"
            reasons.append(f"today's headlines lean {lean} ({today_row['drivers']})")
    else:
        factors.append(("News · None today", MUTE))

''')

compile(src, "app.py", "exec")
shutil.copy(path, "app.py.bak")
path.write_text(src, encoding="utf-8")
print("Patched app.py (backup: app.py.bak)")

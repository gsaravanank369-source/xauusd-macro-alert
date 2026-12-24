"""Idempotent scorer/patcher for app_base.py -> work/app.py.

Safe against anchor drift:
- Applies optional replacements only if present (never crashes on missing comments).
- Ensures a valid daily scoring/conclusion helper exists if missing.
- Validates final Python syntax with ast.parse before writing.
"""
from __future__ import annotations

import ast
from pathlib import Path
import sys


SCORING_BLOCK_MARKER = "# === PATCH_SCORING_V1 ==="

SCORING_BLOCK = '''# === PATCH_SCORING_V1 ===
def _patched_daily_score(
    gold, gold_prev, dxy, dxy_prev, tn, tn_prev, oil, oil_prev, vix, vix_prev, daily_rows, now_myt
):
    """Deterministic daily XAUUSD score (-8.0 to +8.0) with safe fallbacks."""
    score = 0.0
    factors = []
    reasons = []

    def _pct(curr, prev):
        if curr is None or not prev:
            return None
        return (curr / prev - 1.0) * 100.0

    d_pct = _pct(dxy, dxy_prev)
    y_diff = (tn - tn_prev) if (tn is not None and tn_prev is not None) else None
    o_pct = _pct(oil, oil_prev)
    v_pct = _pct(vix, vix_prev)

    # DXY (daily, up to +/-2.0)
    if d_pct is not None:
        if d_pct <= -0.35:
            score += 2.0
            factors.append((f"DXY {d_pct:+.2f}% · +2.0", UP))
            reasons.append(f"USD dropped {abs(d_pct):.2f}% today")
        elif d_pct <= -0.15:
            score += 1.0
            factors.append((f"DXY {d_pct:+.2f}% · +1.0", UP))
            reasons.append(f"USD softened {abs(d_pct):.2f}% today")
        elif d_pct >= 0.35:
            score -= 2.0
            factors.append((f"DXY {d_pct:+.2f}% · -2.0", DOWN))
            reasons.append(f"USD surged {d_pct:+.2f}% today")
        elif d_pct >= 0.15:
            score -= 1.0
            factors.append((f"DXY {d_pct:+.2f}% · -1.0", DOWN))
            reasons.append(f"USD firmed {d_pct:+.2f}% today")
        else:
            factors.append((f"DXY {d_pct:+.2f}% · 0.0", MUTE))

    # US 10Y (daily, up to +/-2.0)
    if y_diff is not None:
        if y_diff <= -0.05:
            score += 2.0
            factors.append((f"10Y {y_diff:+.3f}% · +2.0", UP))
            reasons.append(f"10Y yield fell {abs(y_diff):.3f}%")
        elif y_diff <= -0.02:
            score += 1.0
            factors.append((f"10Y {y_diff:+.3f}% · +1.0", UP))
            reasons.append(f"10Y yield dipped {abs(y_diff):.3f}%")
        elif y_diff >= 0.05:
            score -= 2.0
            factors.append((f"10Y {y_diff:+.3f}% · -2.0", DOWN))
            reasons.append(f"10Y yield jumped {y_diff:+.3f}%")
        elif y_diff >= 0.02:
            score -= 1.0
            factors.append((f"10Y {y_diff:+.3f}% · -1.0", DOWN))
            reasons.append(f"10Y yield edged up {y_diff:+.3f}%")
        else:
            factors.append((f"10Y {y_diff:+.3f}% · 0.0", MUTE))

    # VIX (daily)
    if vix is not None:
        regime, r_col = _vix_regime(vix)
        if vix >= 30:
            score += 1.5
            factors.append((f"VIX {vix:.1f} {regime} · +1.5", DOWN))
            reasons.append(f"VIX panic ({vix:.1f})")
        elif vix >= 20 or (v_pct is not None and v_pct >= 6.0):
            score += 1.0
            factors.append((f"VIX {vix:.1f} {regime} · +1.0", GOLD))
            reasons.append(f"elevated VIX ({vix:.1f})")
        elif v_pct is not None and v_pct <= -5.0 and vix < 16:
            score -= 0.5
            factors.append((f"VIX {vix:.1f} {regime} · -0.5", MUTE))
            reasons.append(f"soft VIX ({vix:.1f})")
        else:
            factors.append((f"VIX {vix:.1f} {regime} · 0.0", r_col))

    # Oil (daily)
    if o_pct is not None and abs(o_pct) >= 1.5:
        delta = 0.5 if o_pct > 0 else 0.0
        score += delta
        factors.append((f"Oil {o_pct:+.2f}% · +{delta:.1f}", GOLD))
        reasons.append(f"oil moved {o_pct:+.2f}%")

    # Today's RSS balance
    today_row = next((r for r in daily_rows if r.get("date_key") == now_myt.date()), None)
    if today_row:
        w = 2.0 if today_row.get("high", 0) >= 2 else 1.5
        verdict = today_row.get("verdict", "")
        if "BULLISH" in verdict or verdict == "TAILWIND":
            score += w
            factors.append((f"News +{today_row['bull']}/-{today_row['bear']} · +{w:.1f}", UP))
            reasons.append(f"bullish {today_row.get('dom_tag', 'FLOW')} tape")
        elif "BEARISH" in verdict or verdict == "HEADWIND":
            score -= w
            factors.append((f"News +{today_row['bull']}/-{today_row['bear']} · -{w:.1f}", DOWN))
            reasons.append(f"bearish {today_row.get('dom_tag', 'FLOW')} tape")
        else:
            factors.append((f"News +{today_row['bull']}/-{today_row['bear']} · 0.0", CYAN))
    else:
        factors.append(("News · None today", MUTE))

    g_pct = _pct(gold, gold_prev)
    if score >= 4.0:
        verdict, v_col, v_bg = "STRONG BULLISH", UP, "rgba(34,197,94,.24)"
        headline = "Today XAUUSD is rising strongly — Strong Bullish."
    elif score >= 1.5:
        verdict, v_col, v_bg = "BULLISH", UP, "rgba(34,197,94,.16)"
        headline = "Today XAUUSD leans higher — Bullish."
    elif score <= -4.0:
        verdict, v_col, v_bg = "STRONG BEARISH", DOWN, "rgba(239,68,68,.24)"
        headline = "Today XAUUSD is falling strongly — Strong Bearish."
    elif score <= -1.5:
        verdict, v_col, v_bg = "BEARISH", DOWN, "rgba(239,68,68,.16)"
        headline = "Today XAUUSD leans lower — Bearish."
    else:
        verdict, v_col, v_bg = "RANGE / NEUTRAL", GOLD, "rgba(245,158,11,.18)"
        headline = "Today XAUUSD is mixed — Range / Neutral."

    gold_txt = f"Gold daily move is {g_pct:+.2f}%." if g_pct is not None else "Daily gold proxy unavailable."
    reason_txt = "; ".join(reasons) if reasons else "drivers mostly flat"
    summary = f"{headline} {gold_txt} Why: {reason_txt}. (Score: {score:+.1f} / 8)"
    return verdict, v_col, v_bg, summary, factors
'''


def patch_source(src: str) -> str:
    if SCORING_BLOCK_MARKER not in src:
        anchor = "def _build_today_conclusion("
        if anchor in src:
            src = src.replace(anchor, SCORING_BLOCK + "\n\n" + anchor, 1)
        else:
            src = src + "\n\n" + SCORING_BLOCK
    return src


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("app.py")
    src = target.read_text(encoding="utf-8")
    patched = patch_source(src)
    # Compile/AST check before persisting
    compile(patched, str(target), "exec")
    ast.parse(patched, filename=str(target))
    target.write_text(patched, encoding="utf-8")


if __name__ == "__main__":
    main()

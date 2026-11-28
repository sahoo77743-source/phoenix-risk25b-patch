#!/usr/bin/env python3
"""Size pullback and quiet to $0.25 at the strategy stop. Do not pull that stop closer.
Daily stays on its own risk. Impulse and Snap are unchanged.
"""
import os
import re
import shutil
import py_compile

TARGET = "main.py"
BACKUP = "main.py.bak_risk25"

RISK_RE = re.compile(
    r'elif \(quality_report or \{\}\)\.get\("snap"\):\n'
    r'                    risk = float\(getattr\(config, "SNAP_RISK", 0\.00(?:10|25)\)\)\n'
    r'                else:\n'
    r'                    risk = 0\.005\n'
)
RISK_NEW = (
    'elif (quality_report or {}).get("snap"):\n'
    '                    risk = float(getattr(config, "SNAP_RISK", 0.0025))\n'
    '                else:\n'
    '                    cut_usd = float(getattr(config, "LOSS_CUT_USD", 0.25))\n'
    '                    risk = (cut_usd / float(equity)) if equity and float(equity) > 0 else 0.005\n'
)

CALL_OLD = """            daily_final = float(stop_dist) if (quality_report or {}).get("daily_carry") else 0.0
            qty = await calculate_position_size(
                symbol, entry_price, atr,
                strategy_risk=risk, leverage=used_leverage, equity=equity, tier=tier, risk_mult=risk_mult,
                final_stop=daily_final,
            )
"""

CALL_NEW = """            qrep = quality_report or {}
            struct_lane = (
                strategy_name == "MomentumRS"
                and not qrep.get("daily_carry")
                and not qrep.get("impulse")
                and not qrep.get("snap")
            )
            lane_final = float(stop_dist) if (qrep.get("daily_carry") or struct_lane) and float(stop_dist) > 0 else 0.0
            qty = await calculate_position_size(
                symbol, entry_price, atr,
                strategy_risk=risk, leverage=used_leverage, equity=equity, tier=tier, risk_mult=risk_mult,
                final_stop=lane_final,
            )
"""

SL_OLD = """            if qty > 0 and cut_usd > 0 and not daily_lane:
                dollar_dist = cut_usd / float(qty)
"""

SL_NEW = """            struct_lane = (
                strategy_name == "MomentumRS"
                and not daily_lane
                and not (quality_report or {}).get("impulse")
                and not (quality_report or {}).get("snap")
            )
            if struct_lane and stop_dist > 0:
                sl_dist = stop_dist
            elif qty > 0 and cut_usd > 0 and not daily_lane:
                dollar_dist = cut_usd / float(qty)
"""


def fail(msg):
    shutil.copy2(BACKUP, TARGET)
    print(msg)
    print(f"restored from {BACKUP} — bot file was not changed")


def put(text, old, new, label):
    n = text.count(old)
    if n != 1:
        raise RuntimeError(f"{label} count={n}")
    return text.replace(old, new, 1)


def main():
    if not os.path.exists(TARGET):
        print(f"STOPPED missing {TARGET}")
        return
    shutil.copy2(TARGET, BACKUP)
    text = open(TARGET, encoding="utf-8").read().replace("\r\n", "\n").replace("\r", "\n")
    if "cut_usd / float(equity)" in text and "struct_lane = (" in text:
        fail("STOPPED dollar-at-stop patch is already in this file")
        return
    if "final_stop=daily_final" not in text:
        fail("STOPPED this file does not have the daily stop fix yet")
        return
    found = list(RISK_RE.finditer(text))
    if len(found) != 1:
        fail(f"STOPPED risk count={len(found)}")
        return
    text = text[:found[0].start()] + RISK_NEW + text[found[0].end():]
    try:
        text = put(text, CALL_OLD, CALL_NEW, "call")
        text = put(text, SL_OLD, SL_NEW, "stop")
    except RuntimeError as e:
        fail(f"STOPPED {e}")
        return
    open(TARGET, "w", encoding="utf-8").write(text)
    try:
        py_compile.compile(TARGET, doraise=True)
    except Exception as e:
        fail(f"STOPPED compile: {e}")
        return
    print("DONE pieces=3")
    print(f"backup={BACKUP}")


if __name__ == "__main__":
    main()

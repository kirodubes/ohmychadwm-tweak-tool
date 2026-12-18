#!/usr/bin/env python3
"""Toolkit-free tests for the Displays layout geometry in ott_display (no X, no GTK).

Run: python3 tests/test_display_layout.py
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "usr", "share",
                                "ohmychadwm-tweak-tool"))

import ott_display as d  # noqa: E402

FAILS = []
FHD = (1920, 1080)


def check(label, got, want):
    """Record a FAIL when got != want."""
    ok = got == want
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + ("" if ok else f"\n      got  {got}\n      want {want}"))
    if not ok:
        FAILS.append(label)


def row(*names):
    """Return names side by side, 1920x1080 each."""
    return {n: (i * 1920, 0, *FHD) for i, n in enumerate(names)}


def order(layout):
    """Return the names left to right."""
    return [n for n, _r in sorted(layout.items(), key=lambda kv: (kv[1][0], kv[1][1]))]


# ── normalize / resize ───────────────────────────────────────────────────────
check("normalize: negative x", d.normalize({"A": (-1920, 0, *FHD), "B": (0, 0, *FHD)}),
      {"A": (0, 0, *FHD), "B": (1920, 0, *FHD)})
riker = row("DVI", "HDMI", "BenQ")
big = d.resize(riker, "DVI", 2560, 1440)
check("resize: neighbours move along", (big["HDMI"][0], big["BenQ"][0]), (2560, 4480))
check("resize: the order stays", order(big), ["DVI", "HDMI", "BenQ"])

# ── plan + build_script: a stack (y != 0) stays a stack ──────────────────────
outs = [
    d.Output(name="HDMI-1", connected=True, primary=True, mode="1920x1080", x=0, y=1080,
             modes={"1920x1080": ["60.00"]}),
    d.Output(name="DP-1", connected=True, mode="1920x1080", x=0, y=0, modes={"1920x1080": ["60.00"]}),
]
planned = d.plan(outs, {})
check("plan: positions are kept", [(o.name, o.x, o.y) for o in planned], [("HDMI-1", 0, 1080), ("DP-1", 0, 0)])
script = d.build_script(planned, {"HDMI-1": "aa", "DP-1": "bb"})
check("build_script: writes y", "--pos 0x1080" in script, True)
check("build_script: keeps the primary", "--output HDMI-1 --primary" in script, True)
check("plan: a mode change keeps a stack", [(o.x, o.y) for o in d.plan(
    [d.Output(name="A", connected=True, mode="1920x1080", x=0, y=0, modes={"1920x1080": ["60.00"],
                                                                            "1280x720": ["60.00"]}),
     d.Output(name="B", connected=True, mode="1920x1080", x=0, y=1080, modes={"1920x1080": ["60.00"]})],
    {"A": ("1280x720", "60.00")})], [(0, 0), (0, 720)])
check("plan: a screen that is off stays off", [o.mode for o in d.plan(
    [d.Output(name="A", connected=True, mode="1920x1080", modes={"1920x1080": ["60.00"]}),
     d.Output(name="B", connected=True, mode=None, modes={"1920x1080": ["60.00"]})],
    {"B": ("1920x1080", "60.00")})], ["1920x1080", None])

# ── heal: a stacked layout whose outputs got new names (NVIDIA: HDMI-1 → HDMI-0) ──
healed, renamed = d.heal(script, [d.Output(name="HDMI-0", connected=True), d.Output(name="DP-1", connected=True)],
                         {"HDMI-0": "aa", "DP-1": "bb"})
check("heal: renamed by monitor id", renamed, {"HDMI-1": "HDMI-0"})
check("heal: the stack position survives", "--output HDMI-0 --primary --mode 1920x1080 --pos 0x1080" in (healed or ""), True)

print(f"\n{len(FAILS)} FAIL" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)

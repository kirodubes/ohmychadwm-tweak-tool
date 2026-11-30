#!/usr/bin/env python3
"""Toolkit-free tests for the Displays arrangement geometry in ott_display (no X, no GTK).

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


# ── aligned / normalize ──────────────────────────────────────────────────────
check("aligned: a row", d.aligned(row("A", "B", "C")), True)
check("aligned: one screen", d.aligned({"A": (0, 0, *FHD)}), True)
check("aligned: a gap", d.aligned({"A": (0, 0, *FHD), "B": (2000, 0, *FHD)}), False)
check("aligned: an overlap", d.aligned({"A": (0, 0, *FHD), "B": (1000, 0, *FHD)}), False)
check("aligned: corner only", d.aligned({"A": (0, 0, *FHD), "B": (1920, 1080, *FHD)}), False)
check("aligned: two pairs apart", d.aligned({**row("A", "B"), "C": (5000, 0, *FHD), "D": (6920, 0, *FHD)}), False)
check("normalize: negative x", d.normalize({"A": (-1920, 0, *FHD), "B": (0, 0, *FHD)}),
      {"A": (0, 0, *FHD), "B": (1920, 0, *FHD)})

# ── drop: reorder a row (riker 2026-11-30: DVI / HDMI / BenQ → HDMI / DVI / BenQ) ──
riker = row("DVI", "HDMI", "BenQ")
check("drop: HDMI with its centre left of DVI's", order(d.drop(riker, "HDMI", -500, 0)), ["HDMI", "DVI", "BenQ"])
check("drop: DVI to the far right", order(d.drop(riker, "DVI", 5000, 0)), ["HDMI", "BenQ", "DVI"])
check("drop: BenQ to the far left", order(d.drop(riker, "BenQ", -1500, 50)), ["BenQ", "DVI", "HDMI"])
check("drop: back on its own place", d.drop(riker, "HDMI", 1930, 20), riker)
check("drop: result starts at 0,0", min(r[0] for r in d.drop(riker, "BenQ", -1500, 0).values()), 0)

# ── drop: above / below ──────────────────────────────────────────────────────
two = row("A", "B")
up = d.drop(two, "B", 100, -1000)
check("drop: B above A is a valid stack", d.aligned(up), True)
check("drop: B above A, left edges lined up", (up["B"][0], up["B"][1] + 1080 == up["A"][1]), (up["A"][0], True))
check("drop: far away snaps back next to A", d.aligned(d.drop(two, "B", 9000, 9000)), True)

# ── snap ─────────────────────────────────────────────────────────────────────
s = d.snap(two, "B", 1950, 40)
check("snap: flush right, tops lined up", s["B"][:2], (1920, 0))
blocked = {"A": (0, 0, *FHD), "B": (1920, 0, *FHD)}
check("snap: never onto another screen", d.aligned(d.snap(blocked, "B", 0, 0)), True)

# ── resize / remove / add ────────────────────────────────────────────────────
big = d.resize(riker, "DVI", 2560, 1440)
check("resize: neighbours move along", (big["HDMI"][0], big["BenQ"][0]), (2560, 4480))
check("resize: still aligned", d.aligned(big), True)
gone = d.remove(riker, "HDMI")
check("remove: the gap closes", gone, {"DVI": (0, 0, *FHD), "BenQ": (1920, 0, *FHD)})
back = d.add(gone, "HDMI", *FHD)
check("add: joins at the right", back["HDMI"][:2], (3840, 0))

# ── plan + build_script with explicit positions (a stack, y != 0) ────────────
outs = [
    d.Output(name="HDMI-1", connected=True, mode="1920x1080", x=0, y=0, modes={"1920x1080": ["60.00"]}),
    d.Output(name="DP-1", connected=True, mode="1920x1080", x=1920, y=0, modes={"1920x1080": ["60.00"]}),
]
planned = d.plan(outs, {}, "HDMI-1", {"HDMI-1": (0, 1080), "DP-1": (0, 0)})
check("plan: positions are used", [(o.name, o.x, o.y) for o in planned], [("HDMI-1", 0, 1080), ("DP-1", 0, 0)])
script = d.build_script(planned, {"HDMI-1": "aa", "DP-1": "bb"})
check("build_script: writes y", "--pos 0x1080" in script, True)
check("plan: a mode change keeps a stack", [(o.x, o.y) for o in d.plan(
    [d.Output(name="A", connected=True, mode="1920x1080", x=0, y=0, modes={"1920x1080": ["60.00"],
                                                                            "1280x720": ["60.00"]}),
     d.Output(name="B", connected=True, mode="1920x1080", x=0, y=1080, modes={"1920x1080": ["60.00"]})],
    {"A": ("1280x720", "60.00")}, "A")], [(0, 0), (0, 720)])
check("plan: turning one off closes the row", [(o.name, o.x) for o in d.plan(
    [d.Output(name=n, connected=True, mode="1920x1080", x=i * 1920, modes={"1920x1080": ["60.00"]})
     for i, n in enumerate(("A", "B", "C"))], {"B": (None, None)}, "A") if o.mode], [("A", 0), ("C", 1920)])

# ── heal: a stacked layout whose outputs got new names (NVIDIA: HDMI-1 → HDMI-0) ──
healed, renamed = d.heal(script, [d.Output(name="HDMI-0", connected=True), d.Output(name="DP-1", connected=True)],
                         {"HDMI-0": "aa", "DP-1": "bb"})
check("heal: renamed by monitor id", renamed, {"HDMI-1": "HDMI-0"})
check("heal: the stack position survives", "--output HDMI-0 --primary --mode 1920x1080 --pos 0x1080" in (healed or ""), True)

print(f"\n{len(FAILS)} FAIL" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)

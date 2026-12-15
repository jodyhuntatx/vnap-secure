#!/usr/bin/env python3
"""Draw the stage B figure for the paper (Papers/stage-b-frontier.png, 300 dpi): tracking success (the
stronger attacker) against the stale share for the 5 policies in each of the 6 conditions (4, 8
and 12 vehicles, equal and spread speeds), one panel per condition, with 95 % bootstrap intervals
on both axes. Policies on the condition's primary frontier are filled; the others are open. The
baseline without pseudonym changes is the grey star at tracking success 1, its value by definition.

The x-axis is the stale share, not the conflict exposure share as in stage A: only 12 vehicles
with spread speeds reach the encounter minimum, so the other five frontiers are on tracking
success and stale share alone, and the stale share is the safety measure every panel's frontier
uses. Colours and markers are those of the stage A figure (stage-a-frontier.py).

Each point is the stronger attacker's tracking success; a small black dot inside a point marks
the guessing attacker as the stronger one ("strongest" in frontier.json), points without one
are A0's.

  scripts/papers/.venv/bin/python scripts/papers/stage-b-frontier.py [frontier.json] [output]

frontier.json defaults to ~/vnap-sweeps/joint-stage-b/frontier.json (vnapctl frontier)."""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/vnap-sweeps/joint-stage-b/frontier.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "Papers", "stage-b-frontier.png")
CM = 1 / 2.54

plt.rcParams["font.family"] = "DejaVu Sans"

# Okabe-Ito colours per change trigger, a marker per silent period (as in stage A)
TRIGGERS = {
    "periodic-30": ("periodic 30 s", "#E69F00"),
    "mixzone-min2": ("mix zone, 2 vehicles", "#0072B2"),
    "dynamic": ("dynamic mix zone", "#009E73"),
}
SILENCES = {"none": ("no silence", "o"), "3-13": ("3–13 s", "s"), "6-12": ("6–12 s", "^")}
ROWS = [("equal", "equal speeds"), ("spread", "spread speeds")]
COLS = [4, 8, 12]

d = json.load(open(SRC))
conditions = {c["condition"]: c for c in d["conditions"]}

fig = plt.figure(figsize=(17 * CM, 12.5 * CM))
fig.suptitle("Stage B - Across Densities", x=0.5, y=0.975, fontsize=10, fontweight="bold")
grid = fig.add_gridspec(2, 3, left=0.08, right=0.74, bottom=0.1, top=0.86, wspace=0.12, hspace=0.32)

for r, (speed, speed_name) in enumerate(ROWS):
    for k, vehicles in enumerate(COLS):
        ax = fig.add_subplot(grid[r, k])
        c = conditions[f"v{vehicles}-{speed}"]
        frontier = set(c["frontier"]["primary"])
        for p in c["policies"]:
            trig, sil = p["policy"].removeprefix("trigger-").split("_silence-")
            _, colour = TRIGGERS[trig]
            _, marker = SILENCES[sil]
            t, s = p["tracking_success"], p["safety"]["stale share"]
            x, y = s["mean"] * 100, t["mean"]
            ax.errorbar(x, y, xerr=[[x - s["lo"] * 100], [s["hi"] * 100 - x]],
                        yerr=[[y - t["lo"]], [t["hi"] - y]],
                        fmt="none", ecolor=colour, elinewidth=0.7, capsize=1.5, zorder=2, clip_on=False)
            on = p["policy"] in frontier
            ax.plot(x, y, marker=marker, ms=5, mfc=colour if on else "white", mec="black" if on else colour,
                    mew=0.9 if on else 1.2, ls="none", zorder=3, clip_on=False)
            if p["strongest"] == "guess":   # the guessing attacker is the stronger one here
                ax.plot(x, y, marker="o", ms=1.9, mfc="black", mec="white", mew=0.4, ls="none", zorder=4,
                        clip_on=False)
        # the baseline: tracking success 1 by definition (it never changes), its measured stale share
        b = c["baseline"]["safety"]["stale share"]
        bx = b["mean"] * 100
        ax.errorbar(bx, 1.0, xerr=[[bx - b["lo"] * 100], [b["hi"] * 100 - bx]], fmt="none", ecolor="#777777",
                    elinewidth=0.7, capsize=1.5, zorder=4, clip_on=False)
        ax.plot(bx, 1.0, ls="none", marker="*", ms=8, mfc="#9a9a9a", mec="black", mew=0.7, zorder=5,
                clip_on=False)
        ax.set_title(f"{vehicles} vehicles, {speed_name}", fontsize=7)
        ax.set_xlim(0, 30)
        ax.set_ylim(0, 1)
        ax.xaxis.set_major_locator(MultipleLocator(10))
        ax.yaxis.set_major_locator(MultipleLocator(0.2))
        ax.tick_params(labelsize=6.5, labelleft=k == 0, labelbottom=r == 1)
        ax.grid(color="#e5e5e5", lw=0.5, zorder=0)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)

fig.supxlabel("Stale share (%)", x=0.41, y=0.02, fontsize=8)
fig.supylabel("Tracking success (stronger attacker)", x=0.015, y=0.48, fontsize=8)

# legend: triggers by colour, silences by marker; the frontier by fill, said in words
handles = [Line2D([], [], color=col, marker="o", ls="none", ms=5, label=n) for n, col in TRIGGERS.values()]
handles += [Line2D([], [], color="#444444", marker=m, ls="none", ms=5, mfc="white", label=n)
            for n, m in SILENCES.values()]
handles += [Line2D([], [], ls="none", marker="*", ms=9, mfc="#9a9a9a", mec="black", mew=0.7,
                   label="baseline: no pseudonym\nchanges (tracked by\ndefinition)")]
leg = fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.76, 0.5), fontsize=6.5,
                 frameon=False, title="Change trigger, silent period", title_fontsize=6.5, alignment="left")
fig.canvas.draw()
box = leg.get_window_extent().transformed(fig.transFigure.inverted())
fig.text(box.x0 + 0.012, box.y0 - 0.01, "Filled data points are\non the frontier of\ntheir condition\n\nA dot inside a point: the\nguessing attacker is\nstronger; otherwise A0",
         fontsize=6.5, va="top", ha="left")

fig.savefig(OUT, dpi=300, facecolor="white")
print(OUT)

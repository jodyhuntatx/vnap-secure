#!/usr/bin/env python3
"""Draw the stage B figure for the paper by vehicle count (Papers/stage-b-vehicles.png, 300 dpi):
tracking success (the stronger attacker) against the number of vehicles (4, 8, 12) for the 5
stage B policies, one line per policy, with 95 % bootstrap intervals; equal speeds in the left
panel, spread speeds in the right. A policy's point is filled where it is on that condition's
primary frontier, open where it is not. The baseline without pseudonym changes is the grey star at
tracking success 1, its value by definition. Points of one vehicle count are spread slightly
sideways so their intervals do not hide each other. Colours, markers, canvas and title follow
the stage A and C figures.

Each point is the stronger attacker's tracking success; a small black dot inside a point marks
the guessing attacker as the stronger one ("strongest" in frontier.json), points without one
are A0's.

  scripts/papers/.venv/bin/python scripts/papers/stage-b-vehicles.py [frontier.json] [output]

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
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "Papers", "stage-b-vehicles.png")
CM = 1 / 2.54

plt.rcParams["font.family"] = "DejaVu Sans"

# Okabe-Ito colours per change trigger, a marker per silent period (as in stages A and C)
TRIGGERS = {
    "periodic-30": ("periodic 30 s", "#E69F00"),
    "mixzone-min2": ("mix zone, 2 vehicles", "#0072B2"),
    "dynamic": ("dynamic mix zone", "#009E73"),
}
SILENCES = {"none": ("no silence", "o"), "3-13": ("3–13 s", "s"), "6-12": ("6–12 s", "^")}
POLICIES = ["periodic-30_none", "periodic-30_3-13", "mixzone-min2_3-13", "mixzone-min2_6-12", "dynamic_6-12"]
SHIFT = {k: (i - 2) * 0.22 for i, k in enumerate(POLICIES)}   # sideways spread, in vehicles
VEHICLES = [4, 8, 12]
PANELS = [("equal", "Equal speeds"), ("spread", "Spread speeds")]

d = json.load(open(SRC))
conditions = {c["condition"]: c for c in d["conditions"]}

fig = plt.figure(figsize=(17 * CM, 12.5 * CM))
fig.suptitle("Stage B - Across Densities", x=0.5, y=0.975, fontsize=10, fontweight="bold")
grid = fig.add_gridspec(1, 2, left=0.08, right=0.74, bottom=0.1, top=0.86, wspace=0.1)

for k, (speed, title) in enumerate(PANELS):
    ax = fig.add_subplot(grid[0, k])
    ax.plot(VEHICLES, [1.0] * 3, color="#9a9a9a", lw=0.7, zorder=1, clip_on=False)
    ax.plot(VEHICLES, [1.0] * 3, ls="none", marker="*", ms=9, mfc="#9a9a9a", mec="black", mew=0.7,
            zorder=5, clip_on=False)
    for key in POLICIES:
        trig, sil = key.split("_")
        _, colour = TRIGGERS[trig]
        _, marker = SILENCES[sil]
        xs, ys = [], []
        for v in VEHICLES:
            c = conditions[f"v{v}-{speed}"]
            p = next(q for q in c["policies"] if q["policy"] == f"trigger-{trig}_silence-{sil}")
            t = p["tracking_success"]
            x, y = v + SHIFT[key], t["mean"]
            xs.append(x)
            ys.append(y)
            on = p["policy"] in c["frontier"]["primary"]
            ax.errorbar(x, y, yerr=[[y - t["lo"]], [t["hi"] - y]], fmt="none", ecolor=colour, elinewidth=0.7,
                        capsize=1.5, zorder=2)
            ax.plot(x, y, marker=marker, ms=5.5, mfc=colour if on else "white", mec="black" if on else colour,
                    mew=0.9 if on else 1.2, ls="none", zorder=3)
            if p["strongest"] == "guess":   # the guessing attacker is the stronger one here
                ax.plot(x, y, marker="o", ms=1.9, mfc="black", mec="white", mew=0.4, ls="none", zorder=4,
                        clip_on=False)
        ax.plot(xs, ys, color=colour, lw=0.8, alpha=0.6, zorder=1)
    ax.set_title(title, fontsize=8)
    ax.set_xlim(2, 14)
    ax.set_ylim(0, 1)
    ax.set_xticks(VEHICLES)
    ax.yaxis.set_major_locator(MultipleLocator(0.1))
    ax.tick_params(labelsize=7, labelleft=k == 0)
    ax.grid(color="#e5e5e5", lw=0.5, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)

fig.supxlabel("Vehicles", x=0.41, y=0.02, fontsize=8)
fig.supylabel("Tracking success (stronger attacker)", x=0.015, y=0.48, fontsize=8)

# legend: triggers by colour, silences by marker, the baseline; the frontier by fill, said in words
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

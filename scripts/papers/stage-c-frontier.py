#!/usr/bin/env python3
"""Draw the stage C figure for the paper (Papers/stage-c-frontier.png, 300 dpi): tracking success (the
stronger attacker) against the conflict exposure share for the 11 stage C policies at 12 vehicles
with spread speeds (periodic changes every 30 s and the 2-vehicle mix zone, each from no silence
to 3-13 s, the mix zone also with 6-12 s), with 95 % bootstrap intervals on both axes. Policies on
the primary frontier are filled; the others are open. A thin line joins each trigger's policies
in order of silence. The baseline without pseudonym changes is the grey star at tracking success 1, its value by
definition. Style, canvas and
margins are those of the stage A and B figures.

Each point is the stronger attacker's tracking success; a small black dot inside a point marks
the guessing attacker as the stronger one ("strongest" in frontier.json), points without one
are A0's.

  scripts/papers/.venv/bin/python scripts/papers/stage-c-frontier.py [frontier.json] [output]

frontier.json defaults to ~/vnap-sweeps/joint-stage-c/frontier.json (vnapctl frontier)."""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/vnap-sweeps/joint-stage-c/frontier.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "Papers", "stage-c-frontier.png")
CM = 1 / 2.54

plt.rcParams["font.family"] = "DejaVu Sans"

# Okabe-Ito colours per change trigger, a marker per silent period
TRIGGERS = {
    "periodic-30": ("periodic 30 s", "#E69F00"),
    "mixzone-min2": ("mix zone, 2 vehicles", "#0072B2"),
}
# in order of silence; the markers of stage A's three silences are kept
SILENCES = {"none": ("no silence", "o"), "0.5-1": ("0.5–1 s", "D"), "1-2": ("1–2 s", "p"),
            "2-3": ("2–3 s", "v"), "3-13": ("3–13 s", "s"), "6-12": ("6–12 s", "^")}

d = json.load(open(SRC))
c = d["conditions"][0]
frontier = set(c["frontier"]["primary"])
base = c["baseline"]["safety"]["conflict exposure share"]

# the canvas, title and margins of the stage B figure (stage-b-frontier.py), so the two match
fig = plt.figure(figsize=(17 * CM, 12.5 * CM))
ax = fig.add_axes([0.08, 0.1, 0.66, 0.76])
fig.suptitle("Stage C - Short Silences", x=0.5, y=0.975, fontsize=10, fontweight="bold")
# the baseline never changes its pseudonym, so the attacker follows it throughout: tracking success
# 1 by definition (not measured, so no interval on it), its measured exposure share with interval
bx = base["mean"] * 100
ax.errorbar(bx, 1.0, xerr=[[bx - base["lo"] * 100], [base["hi"] * 100 - bx]], fmt="none", ecolor="#777777",
            elinewidth=0.7, capsize=1.5, zorder=4, clip_on=False)
ax.plot(bx, 1.0, ls="none", marker="*", ms=9, mfc="#9a9a9a", mec="black", mew=0.7, zorder=5, clip_on=False)

curves = {}
for p in c["policies"]:
    trig, sil = p["policy"].removeprefix("trigger-").split("_silence-")
    curves.setdefault(trig, []).append((list(SILENCES).index(sil), p))
    _, colour = TRIGGERS[trig]
    _, marker = SILENCES[sil]
    t, e = p["tracking_success"], p["safety"]["conflict exposure share"]
    x, y = e["mean"] * 100, t["mean"]
    ax.errorbar(x, y, xerr=[[x - e["lo"] * 100], [e["hi"] * 100 - x]],
                yerr=[[y - t["lo"]], [t["hi"] - y]],
                fmt="none", ecolor=colour, elinewidth=0.7, capsize=1.5, zorder=2)
    on = p["policy"] in frontier
    ax.plot(x, y, marker=marker, ms=5.5, mfc=colour if on else "white", mec="black" if on else colour,
            mew=0.9 if on else 1.2, ls="none", zorder=3)
    if p["strongest"] == "guess":   # the guessing attacker is the stronger one here
        ax.plot(x, y, marker="o", ms=1.9, mfc="black", mec="white", mew=0.4, ls="none", zorder=4,
                clip_on=False)

for trig, members in curves.items():
    members.sort(key=lambda m: m[0])
    ax.plot([m[1]["safety"]["conflict exposure share"]["mean"] * 100 for m in members],
            [m[1]["tracking_success"]["mean"] for m in members],
            color=TRIGGERS[trig][1], lw=0.7, alpha=0.6, zorder=1)

ax.set_xlim(0, 50)
ax.set_ylim(0, 1)
ax.xaxis.set_major_locator(MultipleLocator(10))
ax.yaxis.set_major_locator(MultipleLocator(0.1))
ax.set_xlabel("Conflict exposure share (%)", fontsize=8)
ax.set_ylabel("Tracking success (stronger attacker)", fontsize=8)
ax.tick_params(labelsize=7)
ax.grid(color="#e5e5e5", lw=0.5, zorder=0)
ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)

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
fig.text(box.x0 + 0.012, box.y0 - 0.01, "Filled data points are\non the frontier\n\nA dot inside a point: the\nguessing attacker is\nstronger; otherwise A0", fontsize=6.5,
         va="top", ha="left")

fig.savefig(OUT, dpi=300, facecolor="white")
print(OUT)

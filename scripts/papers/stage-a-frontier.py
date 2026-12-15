#!/usr/bin/env python3
"""Draw the stage A figure for the paper (Papers/stage-a-frontier.png, 300 dpi): tracking success (the
stronger attacker) against the conflict exposure share for the 15 policies at 12 vehicles with
spread speeds, with 95 % bootstrap intervals on both axes. Policies on the primary frontier (on
tracking success, stale share and conflict exposure share together) are filled; the others are
open. The baseline without changes is the dashed line. Labels run diagonally so that they do
not overlap; where points crowd, the labels sit on a staggered row joined to their points.

  scripts/papers/.venv/bin/python scripts/papers/stage-a-frontier.py [frontier.json] [output]

frontier.json defaults to ~/vnap-sweeps/joint-stage-a2/frontier.json (vnapctl frontier)."""

import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/vnap-sweeps/joint-stage-a2/frontier.json")
OUT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(REPO, "Papers", "stage-a-frontier.png")
CM = 1 / 2.54

plt.rcParams["font.family"] = "DejaVu Sans"

# Okabe-Ito colours per change trigger, a marker per silent period
TRIGGERS = {
    "periodic-30": ("periodic 30 s", "#E69F00"),
    "periodic-10": ("periodic 10 s", "#D55E00"),
    "mixzone-min1": ("mix zone, 1 vehicle", "#56B4E9"),
    "mixzone-min2": ("mix zone, 2 vehicles", "#0072B2"),
    "dynamic": ("dynamic mix zone", "#009E73"),
}
SILENCES = {"none": ("no silence", "o"), "3-13": ("3–13 s", "s"), "6-12": ("6–12 s", "^")}

# crowded points get their labels on a staggered row (data coordinates), one step apart, joined to
# their points by leader lines; parallel diagonal labels then clear each other. Points outside a
# group are labelled next to themselves.
GROUPS = [
    # no silence: five points at about 15 %, tracking 0.73 to 0.91; ordered by tracking
    dict(members=lambda k: k.endswith("_none"), order="y", x0=20, step=4.2, y=0.55),
    # 3-13 s and 6-12 s except periodic 10 s: eight points at 33 to 43 %; ordered by exposure
    dict(members=lambda k: not k.endswith("_none") and not k.startswith("periodic-10"),
         order="x", x0=29, step=4.2, y=0.40),
]
ANGLE = 40  # degrees

d = json.load(open(SRC))
c = d["conditions"][0]
frontier = set(c["frontier"]["primary"])
base = c["baseline"]["safety"]["conflict exposure share"]["mean"] * 100

fig = plt.figure(figsize=(16 * CM, 11 * CM))
ax = fig.add_axes([0.09, 0.11, 0.62, 0.84])
ax.axvline(base, color="#555555", lw=0.8, ls=(0, (4, 3)), zorder=1)
ax.text(base + 0.8, 0.02, "baseline,\nno changes", fontsize=6, color="#555555", va="bottom")

points = []
for p in c["policies"]:
    trig, sil = p["policy"].removeprefix("trigger-").split("_silence-")
    name, colour = TRIGGERS[trig]
    _, marker = SILENCES[sil]
    t, e = p["tracking_success"], p["safety"]["conflict exposure share"]
    x, y = e["mean"] * 100, t["mean"]
    ax.errorbar(x, y, xerr=[[x - e["lo"] * 100], [e["hi"] * 100 - x]], yerr=[[y - t["lo"]], [t["hi"] - y]],
                fmt="none", ecolor=colour, elinewidth=0.7, capsize=1.5, zorder=2)
    on = p["policy"] in frontier
    ax.plot(x, y, marker=marker, ms=5.5, mfc=colour if on else "white", mec="black" if on else colour,
            mew=0.9 if on else 1.2, ls="none", zorder=3)
    points.append(dict(key=f"{trig}_{sil}", x=x, y=y, label=f"{name}, {SILENCES[sil][0]}"))

text = dict(rotation=ANGLE, rotation_mode="anchor", ha="left", va="center", fontsize=5.5, zorder=4)
placed = set()
for g in GROUPS:
    members = sorted((q for q in points if g["members"](q["key"])), key=lambda q: q[g["order"]])
    for i, q in enumerate(members):
        ax.annotate(q["label"], (q["x"], q["y"]), xytext=(g["x0"] + i * g["step"], g["y"]),
                    textcoords="data", **text,
                    arrowprops=dict(arrowstyle="-", color="#999999", lw=0.5, shrinkA=0, shrinkB=3))
        placed.add(q["key"])
for q in points:
    if q["key"] not in placed:
        ax.annotate(q["label"], (q["x"], q["y"]), xytext=(4, 4), textcoords="offset points", **text)

ax.set_xlim(10, 90)
ax.set_ylim(0, 1.0)
ax.set_xlabel("Conflict exposure share (%)", fontsize=8)
ax.set_ylabel("Tracking success (stronger attacker)", fontsize=8)
ax.tick_params(labelsize=7)
ax.grid(color="#e5e5e5", lw=0.5, zorder=0)
ax.set_axisbelow(True)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)

# legend: triggers by colour, silences by marker, frontier by fill
handles = [Line2D([], [], color=col, marker="o", ls="none", ms=5, label=n) for n, col in TRIGGERS.values()]
handles += [Line2D([], [], color="#444444", marker=m, ls="none", ms=5, mfc="white", label=n)
            for n, m in SILENCES.values()]
handles += [Line2D([], [], color="black", marker="o", ls="none", ms=5, mfc="#999999", label="on the frontier"),
            Line2D([], [], color="#999999", marker="o", ls="none", ms=5, mfc="white", mew=1.2,
                   label="dominated")]
fig.legend(handles=handles, loc="center left", bbox_to_anchor=(0.73, 0.5), fontsize=6.5, frameon=False,
           title="Change trigger, silent period", title_fontsize=6.5, alignment="left")

fig.savefig(OUT, dpi=300, facecolor="white")
print(OUT)

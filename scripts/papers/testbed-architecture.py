#!/usr/bin/env python3
"""Draw the testbed architecture figure for the paper (Papers/testbed-architecture.png): the
station image's Vanetza, Vanetza-NAP and vnap-secure patch layers, the helper containers, the
per-run PKI with C-ITS-PKI, and the two run networks with their channels. A 1000 dpi PNG, the
resolution Elsevier asks for bitmap line art; a .pdf output path gives vector PDF with embedded
fonts.

  python3 -m venv scripts/papers/.venv
  scripts/papers/.venv/bin/pip install -r scripts/papers/requirements.txt
  scripts/papers/.venv/bin/python scripts/papers/testbed-architecture.py [output]"""

import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "Papers", "testbed-architecture.png")
CM = 1 / 2.54
X0, X1, Y0, Y1 = -0.1, 22.2, -5.7, 10.8

C = {
    "base": "#dcdcdc", "nap": "#b2d5ec", "patch": "#f5d899",
    "helper": "#99d8c7", "cits": "#ebcadc", "white": "#ffffff",
}
BUS = "#737373"

fig = plt.figure(figsize=((X1 - X0) * CM, (Y1 - Y0) * CM))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(X0, X1)
ax.set_ylim(Y0, Y1)
ax.set_aspect("equal")
ax.axis("off")
plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["pdf.fonttype"] = 42  # embed TrueType fonts, not Type 3


def box(x, y, w, h, fill, lines, title=None, size=5.5, dashed=False, lw=0.7):
    """A rounded box centred on (x, y); an optional bold title line, then the body lines."""
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h,
                                boxstyle="round,pad=0,rounding_size=0.07",
                                fc=C[fill], ec="black", lw=lw,
                                ls=(0, (3, 2)) if dashed else "-", zorder=2))
    rows = ([(title, "bold")] if title else []) + [(t, "normal") for t in lines]
    lh = size * 0.047  # line height in cm
    top = y + (len(rows) - 1) * lh / 2
    for i, (t, wt) in enumerate(rows):
        ax.text(x, top - i * lh, t, ha="center", va="center", fontsize=size,
                fontweight=wt, zorder=3)
    return (x, y, w, h)


def south(b): return (b[0], b[1] - b[3] / 2)
def north(b): return (b[0], b[1] + b[3] / 2)


def arrow(p, q, style="<|-|>", dashed=False):
    ax.annotate("", xy=q, xytext=p, zorder=1,
                arrowprops=dict(arrowstyle=style, color="black", lw=0.9,
                                ls=(0, (3, 2)) if dashed else "-",
                                mutation_scale=7, shrinkA=0, shrinkB=0))


def label(x, y, t, ha="left", va="center", size=4.8):
    ax.text(x, y, t, ha=ha, va=va, fontsize=size, zorder=4,
            bbox=dict(fc="white", ec="none", pad=0.4, alpha=0.85))


# layout: message network and its containers on top, the station centred, the control network
# and its clients at the bottom
SX0, SX1, SY0, SY1 = 4.75, 17.25, 0.6, 7.0   # station container
MSG, CTL = 7.6, 0.0                           # network buses
BUS_X0 = 3.2


def bus(y, name, iface, detail):
    ax.plot([BUS_X0, 22], [y, y], color=BUS, lw=3.2, solid_capstyle="butt", zorder=1)
    ax.text(3.0, y + 0.12, f"{name}\n{iface}", ha="right", va="bottom", fontsize=6.5,
            fontweight="bold", linespacing=1.1)
    ax.text(3.0, y - 0.1, detail, ha="right", va="top", fontsize=4.8, linespacing=1.1)


bus(MSG, "Message network", "vanetzalan0", "Docker bridge;\nGeoNetworking frames\n(ethertype 0x8947)")
bus(CTL, "Control network", "vnapctl0", "MQTT over IP")

# station container
ax.add_patch(FancyBboxPatch((SX0, SY0), SX1 - SX0, SY1 - SY0,
                            boxstyle="round,pad=0,rounding_size=0.1",
                            fc="white", ec="black", lw=1.2, zorder=1))
ax.text((SX0 + SX1) / 2, SY1 - 0.3, "Station container (vnap:latest): OBUs and RSU",
        ha="center", va="center", fontsize=7, fontweight="bold")
Y_BASE, Y_NAP, Y_PATCH = 5.65, 3.8, 1.85
for y, t in [(Y_BASE, "Vanetza"), (Y_NAP, "Vanetza-NAP"), (Y_PATCH, "vnap-secure patches")]:
    ax.text(SX0 - 0.35, y, t, rotation=90, ha="center", va="center", fontsize=5.5, style="italic")

base = [
    ["Raw-socket", "link layer"],
    ["GeoNetworking", "router"],
    ["BTP"],
    ["DCC"],
    ["Security: sign,", "verify (TS 103 097", "v2, v3)"],
    ["ASN.1 (asn1c)"],
]
nap = [
    ["socktap", "applications:", "CAM, DENM, CPM,", "VAM, …"],
    ["JSON ↔ ASN.1", "(JER-RapidJSON)"],
    ["Pub/sub: MQTT,", "DDS, Zenoh"],
    ["Embedded", "Mosquitto broker", "(vanetza/… topics)"],
    ["Multi-link;", "RSSI reader"],
    ["Docker image;", "entrypoint", "(environment)"],
]
patches = [
    ["Full-chain", "verification (v3);", "startup checks"],
    ["Pseudonym pool;", "ID change", "service (TS", "102 723-8)"],
    ["Silent period;", "CAM timer", "rephase"],
    ["Pseudonym", "change", "channel"],
    ["Position channel;", "CAM kinematics", "and generation"],
    ["PKI channel;", "butterfly key", "derivation"],
    ["Thread-safety", "fixes; operation", "counters"],
]
for i, t in enumerate(base):
    box(SX0 + 1.175 + i * 2.05, Y_BASE, 1.95, 1.2, "base", t)
for i, t in enumerate(nap):
    box(SX0 + 1.175 + i * 2.05, Y_NAP, 1.95, 1.2, "nap", t)
for i, t in enumerate(patches):
    box(SX0 + 1.025 + i * 1.75, Y_PATCH, 1.65, 1.3, "patch", t, size=5)

arrow((8.25, SY1), (8.25, MSG))
label(8.35, (SY1 + MSG) / 2, "signed CAMs, DENMs")
arrow((14.75, SY0), (14.75, CTL))
label(14.85, (SY0 + CTL) / 2, "MQTT, second interface (OBUs only)")

# message network containers (top)
YT = 9.25
rsu = box(6.0, YT, 2.8, 1.5, "white", ["(vnap:latest);", "message network only"], title="RSU")
eav = box(10.5, YT, 3.8, 1.5, "helper",
          ["(vnap-eavesdropper): passive; raw", "socket, GeoNetworking frames only"],
          title="Eavesdropper")
col = box(15.0, YT, 4.2, 1.5, "helper",
          ["(vnap-collector): receptions and", "security reports; warning", "probe (DENMs)"],
          title="Collector")
arrow(south(rsu), (6.0, MSG))
arrow((10.5, MSG), south(eav), style="-|>")
label(10.6, 8.05, "receive only")
arrow(south(col), (15.0, MSG))
label(15.1, 8.05, "MQTT over IP to each\nstation's embedded broker")

# orchestration (left of the station), fed by the eavesdropper's links
orch = box(2.15, 3.8, 3.8, 1.9, "helper",
           ["multi-user service: start,", "stop, check runs; score", "tracking against ground truth",
            "(station logs, PKI issue log)"],
           title="vnapctl / vnapsim and service", dashed=True)
ytop = north(eav)[1] + 0.45
ax.plot([10.5, 10.5, 3.6], [north(eav)[1], ytop, ytop], color="black", lw=0.9, ls=(0, (3, 2)))
arrow((3.6, ytop), (3.6, north(orch)[1]), style="-|>", dashed=True)
label(7.0, ytop + 0.05, "links and tracks for scoring", ha="center", va="bottom")

# control network containers (bottom)
YB = -1.6
broker = box(4.5, YB, 3.8, 1.5, "helper", ["(Mosquitto, pseudo-ctl):", "pseudonym change events"],
             title="Control broker and event client")
mob = box(9.2, YB, 3.8, 1.5, "helper",
          ["(vnap-mobility): routes, random", "turns; fixed and dynamic", "mix zones"],
          title="Mobility client")
pki = box(19.0, YB, 3.8, 1.5, "helper",
          ["(vnap-pki): CA hierarchy,", "butterfly AT batches, issue log"], title="Per-run PKI")
cits = box(19.0, -3.75, 3.8, 1.5, "cits",
           ["(git submodule): src/ modules pki,", "certificates, crypto (butterfly", "expansion), types"],
           title="C-ITS-PKI")
arrow(north(broker), (4.5, CTL))
label(4.6, -0.42, "all control topics")
arrow(north(mob), (9.2, CTL))
label(9.3, -0.42, "vnap/position/<id>;\nvnap/pseudonym/<id>/change")
arrow(north(pki), (19.0, CTL))
label(18.9, -0.42, "vnap/pki/<id>/request,\n…/batch", ha="right")
arrow(north(cits), south(pki), style="-|>", dashed=True)
label(19.1, (north(cits)[1] + south(pki)[1]) / 2, "built into image")

# per-run PKI volume (right of the station)
vol = box(19.9, 3.6, 3.6, 1.4, "white",
          ["CA and station certificates;", "vehicles' secrets for", "key derivation"],
          title="Per-run PKI volume", dashed=True)
arrow((20.4, north(pki)[1]), (20.4, south(vol)[1]), style="-|>", dashed=True)
label(20.5, 1.5, "writes at start")
arrow((vol[0] - vol[2] / 2, 3.6), (SX1, 3.6), style="-|>", dashed=True)
label(19.9, north(vol)[1] + 0.12, "each station mounts its own\ndirectory and the public certificates",
      ha="center", va="bottom")

# legend
legend = [("base", "Vanetza (base)"), ("nap", "Vanetza-NAP additions"),
          ("patch", "vnap-secure patch set (new files;\nalso modifies Vanetza and\nVanetza-NAP files)"),
          ("helper", "vnap-secure containers and tools"), ("cits", "C-ITS-PKI")]
for i, (k, t) in enumerate(legend):
    x = 0.3 + i * 4.4
    ax.add_patch(Rectangle((x, -5.25), 0.3, 0.3, fc=C[k], ec="black", lw=0.6))
    ax.text(x + 0.45, -5.1, t, ha="left", va="center", fontsize=5.5)

fig.savefig(OUT, dpi=1000, facecolor="white")
print(OUT)

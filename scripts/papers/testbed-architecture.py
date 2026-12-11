#!/usr/bin/env python3
"""Draw the testbed architecture figure for the paper (Papers/testbed-architecture.pdf): the
station image's Vanetza, Vanetza-NAP and vnap-secure patch layers, the helper containers, the
per-run PKI with C-ITS-PKI, and the two run networks with their channels. Vector PDF with
embedded fonts, as Elsevier asks for line art; a .png output path gives a 300 dpi raster.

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
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(REPO, "Papers", "testbed-architecture.pdf")
CM = 1 / 2.54
X0, X1, Y0, Y1 = -0.8, 22.2, -5.3, 9.5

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


# networks
ax.plot([0, 22], [7.0, 7.0], color=BUS, lw=3.2, solid_capstyle="butt", zorder=1)
label(0.1, 6.82, "control network vnapctl0 (MQTT over IP)", va="center")
ax.plot([0, 22], [-0.6, -0.6], color=BUS, lw=3.2, solid_capstyle="butt", zorder=1)
label(22, -0.38, "message network vanetzalan0 (Docker bridge; GeoNetworking frames, ethertype 0x8947)",
      ha="right")

# station container
ax.add_patch(FancyBboxPatch((0, 0.2), 12.5, 6.4, boxstyle="round,pad=0,rounding_size=0.1",
                            fc="white", ec="black", lw=1.2, zorder=1))
ax.text(6.25, 6.3, "Station container (vnap:latest): OBUs and RSU", ha="center", va="center",
        fontsize=7, fontweight="bold")
for y, t in [(5.2, "vnap-secure patches"), (3.3, "Vanetza-NAP"), (1.45, "Vanetza")]:
    ax.text(-0.35, y, t, rotation=90, ha="center", va="center", fontsize=5.5, style="italic")

patches = [
    ["Full-chain", "verification (v3);", "startup checks"],
    ["Pseudonym pool;", "ID change", "service (TS", "102 723-8)"],
    ["Silent period;", "CAM timer", "rephase"],
    ["Pseudonym", "change", "channel"],
    ["Position channel;", "CAM kinematics", "and generation"],
    ["PKI channel;", "butterfly key", "derivation"],
    ["Thread-safety", "fixes; operation", "counters"],
]
for i, t in enumerate(patches):
    box(1.025 + i * 1.75, 5.2, 1.65, 1.3, "patch", t, size=5)

nap = [
    ["socktap", "applications:", "CAM, DENM, CPM,", "VAM, …"],
    ["JSON ↔ ASN.1", "(JER-RapidJSON)"],
    ["Pub/sub: MQTT,", "DDS, Zenoh"],
    ["Embedded", "Mosquitto broker", "(vanetza/… topics)"],
    ["Multi-link;", "RSSI reader"],
    ["Docker image;", "entrypoint", "(environment)"],
]
base = [
    ["Raw-socket", "link layer"],
    ["GeoNetworking", "router"],
    ["BTP"],
    ["DCC"],
    ["Security: sign,", "verify (TS 103 097", "v2, v3)"],
    ["ASN.1 (asn1c)"],
]
for i, t in enumerate(nap):
    box(1.175 + i * 2.05, 3.3, 1.95, 1.2, "nap", t)
for i, t in enumerate(base):
    box(1.175 + i * 2.05, 1.45, 1.95, 1.2, "base", t)

arrow((5.5, 0.2), (5.5, -0.6))
label(5.6, -0.2, "signed CAMs, DENMs")
arrow((10.0, 6.6), (10.0, 7.0))
label(10.1, 6.8, "MQTT, second interface (OBUs only)")

# control network containers
H = 1.5
broker = box(2.2, 8.6, 3.8, H, "helper", ["(Mosquitto, pseudo-ctl):", "pseudonym change events"],
             title="Control broker and event client")
mob = box(6.9, 8.6, 3.8, H, "helper",
          ["(vnap-mobility): routes, random", "turns; fixed and dynamic", "mix zones"],
          title="Mobility client")
pki = box(14.8, 8.6, 3.8, H, "helper",
          ["(vnap-pki): CA hierarchy,", "butterfly AT batches, issue log"], title="Per-run PKI")
cits = box(20.0, 8.6, 3.8, H, "cits",
           ["(git submodule): src/ modules pki,", "certificates, crypto (butterfly", "expansion), types"],
           title="C-ITS-PKI")

arrow(south(broker), (2.2, 7.0))
label(2.3, 7.4, "all control topics")
arrow(south(mob), (6.9, 7.0))
label(7.0, 7.4, "vnap/position/<id>;\nvnap/pseudonym/<id>/change")
arrow(south(pki), (14.8, 7.0))
label(14.7, 7.4, "vnap/pki/<id>/request,\n…/batch", ha="right")
arrow((cits[0] - 1.9, 8.6), (pki[0] + 1.9, 8.6), style="-|>", dashed=True)
label(17.4, 8.85, "built into\nimage", ha="center", va="bottom")

# per-run PKI volume
vol = box(16.5, 4.3, 4.0, 1.4, "white",
          ["CA and station certificates;", "vehicles' secrets for key derivation"],
          title="Per-run PKI volume", dashed=True)
arrow((16.0, south(pki)[1]), (16.0, north(vol)[1]), style="-|>", dashed=True)
label(16.1, 5.6, "writes at start")
arrow((vol[0] - 2.0, 4.3), (12.5, 4.3), style="-|>", dashed=True)
label(13.5, 3.85, "each station mounts\nits own directory and\nthe public certificates",
      ha="center", va="top")

# message network containers
rsu = box(1.8, -2.3, 2.8, 1.5, "white", ["(vnap:latest);", "message network only"], title="RSU")
eav = box(6.0, -2.3, 3.8, 1.5, "helper",
          ["(vnap-eavesdropper): passive; raw", "socket, GeoNetworking frames only"],
          title="Eavesdropper")
col = box(10.5, -2.3, 4.2, 1.5, "helper",
          ["(vnap-collector): receptions and", "security reports; warning", "probe (DENMs)"],
          title="Collector")
orch = box(17.0, -2.3, 4.6, 1.5, "helper",
           ["multi-user service: start, stop, check runs;", "score tracking against ground truth", "(station logs, PKI issue log)"],
           title="vnapctl / vnapsim and service", dashed=True)

arrow(north(rsu), (1.8, -0.6))
arrow((6.0, -0.6), north(eav), style="-|>")
label(6.1, -1.1, "receive only")
arrow(north(col), (10.5, -0.6))
label(10.6, -1.1, "MQTT over IP to each\nstation's embedded broker")
ybot = south(eav)[1] - 0.5
ax.plot([6.0, 6.0, 17.0], [south(eav)[1], ybot, ybot], color="black", lw=0.9, ls=(0, (3, 2)))
arrow((17.0, ybot), south(orch), style="-|>", dashed=True)
label(11.5, ybot - 0.05, "links and tracks for scoring", va="top")

# legend
legend = [("base", "Vanetza (base)"), ("nap", "Vanetza-NAP additions"),
          ("patch", "vnap-secure patch set (new files;\nalso modifies Vanetza and\nVanetza-NAP files)"),
          ("helper", "vnap-secure containers and tools"), ("cits", "C-ITS-PKI")]
for i, (k, t) in enumerate(legend):
    x = 0.5 + i * 4.4
    ax.add_patch(Rectangle((x, -4.75), 0.3, 0.3, fc=C[k], ec="black", lw=0.6))
    ax.text(x + 0.45, -4.6, t, ha="left", va="center", fontsize=5.5)

fig.savefig(OUT, dpi=300, facecolor="white")
print(OUT)

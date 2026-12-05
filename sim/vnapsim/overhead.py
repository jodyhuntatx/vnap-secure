"""Privacy and cost of pseudonym changes in one run, from its results directory (overhead.json).

Phase 1 of the overhead design (Specs/VNAP-Secure-Simulation-Service-PRD.md, section 10): only data every
run keeps.

  station logs (<station>.log)   when each vehicle changed pseudonym, to which certificate, and
                                 its silent periods (the ground truth, as for scoring)
  eavesdropper-logs.tar          messages.jsonl: every frame on the link. On the lossless link
                                 every receiver hears the same frames, so the eavesdropper serves
                                 as the reference receiver
  positions.jsonl                the vehicles' true positions, 5 times a second (the mobility
                                 client's recorder); without it no position measures
  score.json                     which changes the eavesdropper linked, correctly or wrongly
  status.json                    the stations, pool sizes and the refill figures
  cert-sizes.json                sizes of the stations' AT and key files (else the AT size is
                                 inferred from CAMs with and without the certificate)

Per change: reception gap (last CAM under the old certificate to the first under the new one),
CAMs missing in it, the logged silent period, whether those explain the gap, the position error
during it, ghost time, the history lost with the old identity, and the eavesdropper's outcome.
Per vehicle: pseudonym lifetime, share of time stale (latest CAM older than STALE_S), inter-CAM
gaps, delivery ratio, position error, full-certificate share, CAM size and pool storage. Per run:
tracking success ratio, time and distance followed, change synchronization ratio, and outages:
stretches where the reference receiver heard nothing from stations that were not silent, or the
recorder stalled (the host, not the stations; gaps that overlap one are not counted against
the change). Phase 2 (vnapsim.receivers): with the collector's recording (collector-logs.tar), the
receivers' verification failures and the warning probe's delays and losses; with recorded positions,
conflict exposure. Phase 4 (vnapsim.counters): with station images from vnap:r2-p20, the stations'
security operation counts and times, per change (the ID change, the neighbours' chain checks) and per
refill (key derivations, batch checks). Phase 3 (vnapsim.cpu): the containers' CPU time from the
collector's samples, per station (the cost per change comes from the sweep, vnapsim.sweep). Phase 6
(vnapsim.guessing): the guessing attacker's tracking success on the same frames, the run's chance level,
and the stale share at the thresholds of STALE_SENSITIVITY_S.

  python3 -m vnapsim.overhead <results dir> [--json] [--write]
"""

import argparse
import bisect
import io
import json
import math
import os
import statistics
import sys
import tarfile
from datetime import datetime

from .logs import RE_CHANGED, RE_IDC_PHASE, RE_IDC_SILENT, RE_IDC_SILENT_END, RE_POOL_START, RE_REJECTED
from . import counters as op_counters
from . import cpu as cpu_time
from . import guessing
from . import receivers

VERSION = 21
CONFLICT_WARMUP_S = 30.0   # conflicts in the first 30 s of the recording are left out (stations starting; PRD 10.9.6)
STALE_S = 1.0          # the longest CAM interval of EN 302 637-2
STALE_SENSITIVITY_S = (0.5, 2.0)   # the stale share again at these thresholds (PRD 10.9.6)
CONFLICT_SENSITIVITY_RUNS = {   # the conflict exposure share again at: (TTC threshold s, stale threshold s)
    "ttc_3": (3.0, STALE_S), "ttc_5": (5.0, STALE_S), "stale_0_5": (4.0, 0.5), "stale_2_0": (4.0, 2.0)}
SYNC_WINDOW_S = 2.0    # changes of two vehicles this close count as synchronized
GAP_MARK = 1.5         # timeline: inter-CAM gaps longer than this many median intervals are drawn
TOLERANCE_MS = 250     # scheduling slack before a gap counts as longer than its causes explain
GHOST_TIMEOUT_S = 1.1  # assumed neighbour-table timeout: a little over the longest CAM interval
OUTAGE_S = 2.5         # no frame from anyone for this long, though a station should have sent: link or host down
EXPECTED_S = 1.5       # ... should have sent: this long outside its silent periods (more than one CAM interval)
STALL_S = 1.0          # the recorder ticks 5 times a second; a tick this late means the host stalled
BURST_S = 0.5          # after an outage, frames read from the socket buffer at once
LOG_LAG_S = 1.0        # a silent period logged as over this much sooner than its length: the log was stamped late
LOG_STALL_S = 5.0      # ... right after the station's log was quiet this long (stations log counters every second)
KEY_BYTES = 32         # ECDSA P-256 private key, stored with each authorization ticket
EARTH_RADIUS = 6371008.8



def _last_heard(receptions):
    """Station -> the last message it received (key None: the last of all): when it stopped, for the warnings."""
    ends = {}
    for r in receptions or []:
        if r.get("rx") is not None and r["t"] > ends.get(r["rx"], float("-inf")):
            ends[r["rx"]] = r["t"]
    return ends | {None: max(ends.values())} if ends else None

def log_time(line):
    """Docker's --timestamps prefix (RFC 3339, nanoseconds) as a Unix time, or None."""
    stamp = line.split(" ", 1)[0]
    if not stamp.endswith("Z") or "T" not in stamp:
        return None
    head, _, frac = stamp[:-1].partition(".")
    try:
        t = datetime.fromisoformat(head + "+00:00").timestamp()
    except ValueError:
        return None
    return t + (float("0." + frac[:6]) if frac else 0.0)


def distance(a, b):
    """Great-circle distance in m between (lat, lon) points (haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_RADIUS * math.asin(math.sqrt(min(1.0, h)))


def extend(lat, lon, speed, heading, dt):
    """The position after dt seconds at constant speed (m/s) and heading (degrees, 0 = north)."""
    d = speed * dt
    north, east = d * math.cos(math.radians(heading)), d * math.sin(math.radians(heading))
    return lat + north / 111195.0, lon + east / (111195.0 * math.cos(math.radians(lat)))


def read_station_log(path):
    """The pseudonym history of one station: start certificate, changes, rejections, silent periods (with
    the time logged as over), the CAM timer's new phases, and the gaps in its log longer than STALL_S (for
    lagged_logs)."""
    out = {"start": None, "changes": [], "rejected": 0, "silent": [], "silent_end": [], "phase": [], "log_gaps": [],
           "last_line": None}
    last = None
    with open(path, errors="replace") as f:
        for line in f:
            t = log_time(line)
            if t is not None:
                if last is not None and t - last > STALL_S:
                    out["log_gaps"].append((last, t))
                last = t if last is None else max(last, t)
            if "[PSEUDONYM]" not in line and "[IDCHANGE] silent period" not in line and "[IDCHANGE] CAM timer" not in line:
                continue
            if (m := RE_POOL_START.search(line)) and out["start"] is None:
                out["start"] = {"t": t, "cert": m[4]}
            elif m := RE_CHANGED.search(line):
                out["changes"].append({"t": t, "cert": m[4], "index": int(m[2])})
            elif RE_REJECTED.search(line):
                out["rejected"] += 1
            elif m := RE_IDC_SILENT.search(line):
                out["silent"].append({"t": t, "ms": int(m[1])})
            elif RE_IDC_SILENT_END.search(line):
                out["silent_end"].append(t)
            elif m := RE_IDC_PHASE.search(line):
                out["phase"].append({"t": t, "ms": int(m[1])})
    out["last_line"] = last
    return out


def lagged_logs(history):
    """Stretches a station's log was stamped late: the host stalled (an NVMe timeout holds disk I/O for 30 s)
    and the lines written meanwhile got the time they reached the disk. It shows where a silent period is
    logged as over sooner than its length, in a burst right after the log was quiet for LOG_STALL_S; the
    stretch runs from the last line before the burst to the end of the silence as logged. A silence cut
    short by the next change (another silent period logged before its end) is not one. [(from, to)].
    The CAMs heard may show nothing: the radio kept going."""
    found = []
    for hist in history.values():
        ends = sorted(t for t in hist.get("silent_end", []) if t is not None)
        starts = sorted(s["t"] for s in hist["silent"] if s["t"] is not None)
        for s in hist["silent"]:
            if s["t"] is None:
                continue
            end = next((t for t in ends if t >= s["t"]), None)
            if end is None or end - s["t"] >= s["ms"] / 1000 - LOG_LAG_S:
                continue
            if any(s["t"] < t <= end for t in starts):
                continue   # restarted by the next change
            # in the burst: the station's two output streams can be stamped slightly out of order, so the
            # silent period line may come just before the first line after the quiet stretch
            gap = next((g for g in hist.get("log_gaps", []) if g[1] - g[0] >= LOG_STALL_S
                        and abs(s["t"] - g[1]) <= BURST_S), None)
            if gap:
                found.append((gap[0], end))
    return found


def read_frames(tar_path):
    """CAMs from messages.jsonl in the eavesdropper's archive, sorted by time:
    [(t, cert, bytes, full certificate, lat, lon, speed, heading, CAM stationId)]."""
    frames = []
    with tarfile.open(tar_path) as tar:
        member = next((m for m in tar.getmembers() if m.name.endswith("messages.jsonl")), None)
        if member is None:
            return None
        for line in io.TextIOWrapper(tar.extractfile(member), errors="replace"):
            try:
                fr = json.loads(line)
            except json.JSONDecodeError:
                continue
            if fr.get("message") == "CAM" and fr.get("cert_digest"):
                frames.append((fr["t"], fr["cert_digest"], fr.get("length", 0), fr.get("signer") == "certificate",
                               fr.get("cam_lat"), fr.get("cam_lon"), fr.get("cam_speed_mps") or 0.0,
                               fr.get("cam_heading_deg") or 0.0, fr.get("station_id")))
    frames.sort()
    return frames


def mobility_road(results_dir):
    """The mobility model a run drove: "lanes" when its mobility client says so, else "centreline" (runs
    before lanes, whose client did not log a road)."""
    try:
        with open(os.path.join(results_dir, "mobility.log"), errors="replace") as f:
            return "lanes" if any(", road lanes," in line for line in f) else "centreline"
    except OSError:
        return "centreline"


def read_positions(path):
    """The recorder's true positions: ({station id: [(t, lat, lon, speed, heading)]}, [tick times])."""
    tracks, ticks = {}, []
    with open(path, errors="replace") as f:
        for line in f:
            try:
                rec = json.loads(line)
                t = float(rec["t"])
            except (ValueError, KeyError, TypeError):
                continue   # a line cut off when the container stopped
            ticks.append(t)
            for sid, (lat, lon, speed, heading) in rec.get("v", {}).items():
                tracks.setdefault(int(sid), []).append((t, lat, lon, speed, heading))
    return tracks, ticks


def pct(values, q):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def r3(x):
    return None if x is None else round(x, 3)


def r1(x):
    return None if x is None else round(x, 1)


def covered(a, b, intervals):
    """Length of [a, b] covered by the union of the given intervals."""
    total, end = 0.0, a
    for lo, hi in sorted(intervals):
        lo, hi = max(lo, end), min(hi, b)
        if hi > lo:
            total += hi - lo
            end = hi
    return total


def find_outages(frames, owner, silent_windows, ticks, lagged=()):
    """Stretches the reference receiver heard nothing from a station that should have sent (not in a
    silent period, heard before and after), stretches the position recorder stalled, and stretches a
    station's log was stamped late (lagged_logs): the link or the host was down, not the change.
    [(from, to, seen by)], merged where they overlap."""
    found = []
    times = [f[0] for f in frames]
    first, last = {}, {}   # sender (vehicle name, or certificate of a station without pseudonyms) -> times
    for t, cert, *_ in frames:
        sender = owner.get(cert, cert)
        first.setdefault(sender, t)
        last[sender] = t
    for a, b in zip(times, times[1:]):
        if b - a <= OUTAGE_S:
            continue
        for sender in first:
            if first[sender] <= a and last[sender] >= b:
                # it should have sent at least one CAM in the time not excused by a silent period
                free = (b - a) - covered(a, b, silent_windows.get(sender, []))
                if free > EXPECTED_S:
                    found.append([a, b, "receiver"])
                    break
    found += [[a, b, "recorder"] for a, b in zip(ticks, ticks[1:]) if b - a > STALL_S]
    found += [[a, b, "station log"] for a, b in lagged]
    merged = []
    for a, b, by in sorted(found):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
            if by not in merged[-1][2]:
                merged[-1][2].append(by)
        else:
            merged.append([a, b, [by]])
    return merged


def truth_at(track, times, t):
    """The recorded true position at time t (the latest tick at or before it), or None."""
    i = bisect.bisect_right(times, t) - 1
    return track[i] if i >= 0 else None


def path_length(track, times, a, b):
    """Distance driven between times a and b along the recorded positions."""
    i, j = bisect.bisect_left(times, a), bisect.bisect_right(times, b)
    pts = track[i:j]
    return sum(distance(p[1:3], q[1:3]) for p, q in zip(pts, pts[1:]))


def belief_errors(cams, track):
    """At every recorder tick while the vehicle is on the air: (t, error of the last known position,
    error of that position extended by speed and heading), against the true position."""
    out, k = [], -1
    if not cams or not track:
        return out
    for t, lat, lon, _, _ in track:
        if t < cams[0][0] or t > cams[-1][0]:
            continue
        while k + 1 < len(cams) and cams[k + 1][0] <= t:
            k += 1
        c = cams[k]
        if c[4] is None or c[5] is None:
            continue
        out.append((t, distance((c[4], c[5]), (lat, lon)),
                    distance(extend(c[4], c[5], c[6], c[7], t - c[0]), (lat, lon))))
    return out


def analyse(results_dir):
    """The analysis of one results directory, as a dict (what overhead.json holds)."""
    def load(name):
        try:
            with open(os.path.join(results_dir, name)) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    status = load("status.json") or {}
    score = load("score.json")
    vehicles = [st for st in status.get("stations", []) if st.get("pseudonym")]
    history = {}
    for st in vehicles:
        path = os.path.join(results_dir, f"{st['name']}.log")
        if os.path.isfile(path):
            history[st["name"]] = read_station_log(path)
    tar = os.path.join(results_dir, "eavesdropper-logs.tar")
    frames = read_frames(tar) if os.path.isfile(tar) else None
    pos_path = os.path.join(results_dir, "positions.jsonl")
    tracks, ticks = read_positions(pos_path) if os.path.isfile(pos_path) else ({}, [])
    road = mobility_road(results_dir)
    station_id = {st["name"]: st.get("station_id") for st in vehicles}

    owner = {}   # certificate -> vehicle, from the logs (ground truth)
    for name, hist in history.items():
        for c in ([hist["start"]] if hist["start"] else []) + hist["changes"]:
            owner[c["cert"]] = name
    by_vehicle = {name: [] for name in history}
    for fr in frames or []:
        if fr[1] in owner:
            by_vehicle[owner[fr[1]]].append(fr)
    links = {}   # new certificate -> the eavesdropper's link to it
    for link in (score or {}).get("link_list", []):
        links[link["new"]] = link
    t0 = min([f[0] for f in frames or []] + [c["t"] for h in history.values() for c in h["changes"] if c["t"]], default=None)
    t_end = max([f[0] for f in frames or []], default=None)
    t_first = min([f[0] for f in frames or []], default=None)   # the recording, for stale time and delivery
    rel = lambda t: r3(t - t0) if t is not None and t0 is not None else None   # noqa: E731

    # the silent period of each change: the station logs it right before or after the change line; the
    # nearest such line, as changes held up by a disk stall can follow each other within milliseconds
    for hist in history.values():
        for c in hist["changes"]:
            near = [s for s in hist["silent"] if c["t"] is not None and s["t"] is not None and -1.0 <= s["t"] - c["t"] < 2.0]
            c["silent_ms"] = min(near, key=lambda s: abs(s["t"] - c["t"]))["ms"] if near else 0
        # the CAM timer's new phase after each change: logged at the first timer tick after it, before the next change
        changes = [c for c in hist["changes"] if c["t"] is not None]
        for c, after in zip(changes, [c["t"] for c in changes[1:]] + [float("inf")]):
            c["phase"] = next(((p["t"] - c["t"], p["ms"]) for p in hist.get("phase", [])
                               if p["t"] is not None and c["t"] <= p["t"] < min(after, c["t"] + 2.0)), None)
            # the silent period as the station ran it: logged as over, before the next change. A scheduling
            # delay can end it later than drawn; a line stamped late by a log stall (its log quiet longer than
            # the counters' second plus BURST_S, then a burst) says nothing
            end = next((t for t in hist.get("silent_end", []) if t is not None and c["t"] <= t < after), None)
            stamped_late = end is not None and any(g[0] < end <= g[1] + BURST_S and g[1] - g[0] > STALL_S + BURST_S
                                                   for g in hist.get("log_gaps", []))
            c["silent_logged_ms"] = round((end - c["t"]) * 1000) if end is not None and not stamped_late else None
    silent_windows = {name: [(c["t"], c["t"] + c["silent_ms"] / 1000 + 2 * STALE_S) for c in hist["changes"] if c["t"]]
                      for name, hist in history.items()}
    outages = find_outages(frames or [], owner, silent_windows, ticks, lagged_logs(history))

    def in_outage(a, b):
        # frames buffered during a stall may be stamped in a burst right after it (older eavesdroppers stamp
        # them when read, not when received): the first BURST_S after an outage still belong to it
        return any(a < hi + BURST_S and b > lo for lo, hi, _ in outages)

    changes, per_vehicle, timeline, chains_all, gap_errors_all = [], [], [], [], []
    all_change_times = sorted((c["t"], name) for name, h in history.items() for c in h["changes"] if c["t"] is not None)
    sizes = {True: [], False: []}
    for fr in frames or []:
        if fr[1] in owner:
            sizes[fr[3]].append(fr[2])
    files = load("cert-sizes.json") or {}   # the stations' AT and key files, measured at collection
    at_files = [n for v in files.values() for n in v.get("at", []) if n]
    key_files = [n for v in files.values() for n in v.get("key", []) if n]
    if at_files:
        cert_bytes = round(statistics.mean(at_files))
    elif sizes[True] and sizes[False]:   # what the certificate adds to a CAM against the 8-byte digest
        cert_bytes = round(statistics.mean(sizes[True]) - statistics.mean(sizes[False])) + 8
    else:
        cert_bytes = None
    key_bytes = round(statistics.mean(key_files)) if key_files else KEY_BYTES
    for name, hist in history.items():
        cams = by_vehicle[name]
        times = [c[0] for c in cams]
        gaps = [b - a for a, b in zip(times, times[1:])]
        median = statistics.median(gaps) if gaps else None
        last_by_cert, first_by_cert, count_by_cert, times_by_cert = {}, {}, {}, {}
        for fr in cams:
            times_by_cert.setdefault(fr[1], []).append(fr[0])
            first_by_cert.setdefault(fr[1], fr[0])
            last_by_cert[fr[1]] = fr[0]
            count_by_cert[fr[1]] = count_by_cert.get(fr[1], 0) + 1
        track = tracks.get(station_id.get(name)) or []
        track_times = [p[0] for p in track]
        errors = belief_errors(cams, track)
        err_times = [e[0] for e in errors]
        previous = hist["start"]["cert"] if hist["start"] else None
        lifetimes, own, gap_errors = [], [], []
        last_t = hist["start"]["t"] if hist["start"] else None
        for c in hist["changes"]:
            old_last, new_first = last_by_cert.get(previous), first_by_cert.get(c["cert"])
            gap = new_first - old_last if old_last is not None and new_first is not None else None
            link = links.get(c["cert"])
            if link is None:
                outcome = "not linked"
            else:
                outcome = "linked correctly" if link.get("correct") else "linked wrongly"
            near = [n for t, n in all_change_times if n != name and abs(t - c["t"]) <= SYNC_WINDOW_S] if c["t"] else []
            # explained: the silent period plus two CAM intervals (the CAM timer restarts at a random phase):
            # the old identity's last and the new one's first, at least the median (the interval follows the
            # vehicle's speed and turns, EN 302 637-2); or, if longer, the station's logged restart: the
            # first timer tick after the change plus the new phase, up to a full interval at any speed
            old_t, new_t = times_by_cert.get(previous) or [], times_by_cert.get(c["cert"]) or []
            restart = c["phase"][0] + c["phase"][1] / 1000 if c.get("phase") else 0
            around = (max(median, old_t[-1] - old_t[-2] if len(old_t) > 1 else 0)
                      + max(median, new_t[1] - new_t[0] if len(new_t) > 1 else 0, restart)) if median else None
            # the silent period: as drawn, or as the station ran it if longer (it ended late)
            silent = max(c["silent_ms"], c.get("silent_logged_ms") or 0)
            excess = (round(gap * 1000) - silent - round(around * 1000)
                      if gap is not None and median else None)
            outage = gap is not None and (in_outage(old_last, new_first) or in_outage(c["t"], c["t"]))
            # at the end: the run stopped the station (its last log line) before the gap's causes had run
            # their course; what came after, if anything, says nothing about the change (as for warnings)
            at_end = (gap is not None and excess is not None and hist.get("last_line") is not None
                      and old_last + (silent + around * 1000 + TOLERANCE_MS) / 1000 > hist["last_line"])
            during = errors[bisect.bisect_left(err_times, old_last):bisect.bisect_right(err_times, new_first)] \
                if gap is not None else []
            gap_errors += during
            rec = {"vehicle": name, "t": rel(c["t"]),
                   "old": previous, "new": c["cert"], "silent_ms": c["silent_ms"],
                   "silent_logged_ms": c.get("silent_logged_ms"),
                   "gap_ms": None if gap is None else round(gap * 1000),
                   "cams_missing": None if gap is None or not median else max(0, round(gap / median) - 1),
                   "explained": None if excess is None else (excess <= TOLERANCE_MS or outage or at_end),
                   "excess_ms": excess if excess is not None and excess > TOLERANCE_MS else None,
                   "outage": outage, "at_end": at_end,
                   "pos_error_m_max": r1(max((e[1] for e in during), default=None)) if during else None,
                   "pos_error_m_max_extended": r1(max((e[2] for e in during), default=None)) if during else None,
                   # the old entry outlives the change in a neighbour table until its timeout; it overlaps the new
                   # one only when the new identity is heard before then (no silent period)
                   "ghost_ms": None if gap is None else max(0, round((GHOST_TIMEOUT_S - gap) * 1000)),
                   # what a receiver knew under the old identity and can no longer attach to the vehicle
                   "history_s": r3(old_last - first_by_cert[previous]) if old_last is not None else None,
                   "history_cams": count_by_cert.get(previous),
                   "outcome": outcome, "technique": link.get("technique") if link else None,
                   "linked_to": link.get("old_station") if link and not link.get("correct") else None,
                   "synchronized_with": sorted(set(near))}
            changes.append(rec)
            own.append(rec)
            if last_t is not None and c["t"] is not None:
                lifetimes.append(c["t"] - last_t)
            last_t, previous = c["t"], c["cert"]
        gap_errors_all += gap_errors
        # time and distance followed: chains of identities the eavesdropper linked correctly one to the next
        sequence = ([hist["start"]["cert"]] if hist["start"] else []) + [c["cert"] for c in hist["changes"]]
        chains, chain = [], []
        for i, cert in enumerate(sequence):
            if chain and not (links.get(cert) or {}).get("correct"):
                chains.append(chain)
                chain = []
            chain.append(cert)
        if chain:
            chains.append(chain)
        followed = []
        for ch in chains:
            heard = [x for x in ch if x in first_by_cert]
            if heard:
                a, b = first_by_cert[heard[0]], last_by_cert[heard[-1]]
                followed.append({"identities": len(ch), "s": b - a,
                                 "m": path_length(track, track_times, a, b) if track else None})
        chains_all += followed
        # inter-CAM gaps that overlap an outage are left out with their time: the link or host was down
        kept = [b - a for a, b in zip(times, times[1:]) if not in_outage(a, b)]
        # stale time and delivery from the vehicle's first CAM (before it, it was starting, not silent) to the end
        # of the recording: the time after its last CAM counts, so that a vehicle kept silent to the end
        # (changes faster than its silent periods) is stale
        edges = (list(zip(times, times[1:])) + [(times[-1], t_end)]) if times else []
        held = [b - a for a, b in edges if not in_outage(a, b)]
        lost = sum(b - a for a, b in edges if in_outage(a, b))
        stale = sum(max(0.0, g - STALE_S) for g in held)
        stale_at = {str(th): sum(max(0.0, g - th) for g in held) for th in STALE_SENSITIVITY_S}
        window = (t_end - times[0] - lost) if len(times) > 1 else 0
        # a gap up to the longest CAM interval of EN 302 637-2 is how dynamic generation spaces CAMs (a vehicle
        # slowing or turning sends less often), so only a longer one shows CAMs missing, at the usual rate
        missing = sum(max(0, round(g / median) - 1) for g in held if g > STALE_S) if median else 0
        pool = (next((st.get("security") or {} for st in vehicles if st["name"] == name), {})).get("pseudonym_pool")
        refill = next((st["pseudonym"].get("refill") for st in vehicles if st["name"] == name), None)
        peak = (pool or 0) + ((refill or {}).get("added") or 0) if pool else None
        per_vehicle.append({
            "vehicle": name, "changes": len(hist["changes"]), "rejected": hist["rejected"], "cams": len(cams),
            "lifetime_s_mean": r3(statistics.mean(lifetimes)) if lifetimes else None,
            "lifetime_s_min": r3(min(lifetimes)) if lifetimes else None,
            "lifetime_s_max": r3(max(lifetimes)) if lifetimes else None,
            "cam_interval_ms_median": round(median * 1000) if median else None,
            "gap_ms_p95": round(pct(kept, 0.95) * 1000) if kept else None,
            "gap_ms_max": round(max(kept) * 1000) if kept else None,
            "stale_share": r3(stale / window) if window else None,
            "stale_share_at": {k: r3(v / window) for k, v in stale_at.items()} if window else None,
            "delivery_ratio": r3(len(cams) / (len(cams) + missing)) if cams else None,
            "full_cert_share": r3(sum(1 for c in cams if c[3]) / len(cams)) if cams else None,
            "cam_bytes_mean": round(statistics.mean(c[2] for c in cams)) if cams else None,
            "pos_error_m_p95": r1(pct([e[1] for e in gap_errors], 0.95)),
            "pos_error_m_p95_extended": r1(pct([e[2] for e in gap_errors], 0.95)),
            "pos_error_m_p95_all": r1(pct([e[1] for e in errors], 0.95)),
            "followed_s_max": r1(max((f["s"] for f in followed), default=None)) if followed else None,
            "followed_m_max": r1(max((f["m"] for f in followed if f["m"] is not None), default=None))
            if any(f["m"] is not None for f in followed) else None,
            "distance_m": r1(path_length(track, track_times, times[0], times[-1])) if track and times else None,
            # certificates held at most: the initial pool and every refilled one (the station keeps used ones)
            "pool_peak": peak,
            "pool_bytes": peak * (cert_bytes + key_bytes) if peak and cert_bytes else None,
            "refill": refill,
        })
        # the timeline: long gaps between CAMs (with what caused them) and the changes
        long_gaps = []
        if median:
            for a, b in zip(times, times[1:]):
                if b - a > GAP_MARK * median and b - a > 0.3:
                    if in_outage(a, b):
                        kind = "outage"
                    elif any(s["t"] is not None and a - 0.5 <= s["t"] <= b for s in hist["silent"]):
                        kind = "silent"
                    else:
                        kind = "gap"
                    long_gaps.append([rel(a), rel(b), kind])
        timeline.append({"vehicle": name, "first": rel(times[0]) if times else None,
                         "last": rel(times[-1]) if times else None, "gaps": long_gaps,
                         "changes": [[r["t"], r["outcome"]] for r in own]})

    # phase 2: what the receivers made of the messages (the collector), the probe's DENMs, conflicts
    col_tar = os.path.join(results_dir, "collector-logs.tar")
    receptions, probe = receivers.read_collector(col_tar) if os.path.isfile(col_tar) else (None, None)
    logs = {}
    for st in status.get("stations", []):
        path = os.path.join(results_dir, f"{st['name']}.log")
        if os.path.isfile(path):
            with open(path, errors="replace") as f:
                logs[st["name"]] = f.read()
    id_owner, id_changes = receivers.identities(status, logs)
    outage_times = [(a, b) for a, b, _ in outages]
    verification = receivers.verification(receptions, id_owner, id_changes) if receptions is not None else None
    configured = {st["name"]: st.get("station_id") for st in status.get("stations", [])}
    warnings = receivers.warnings(probe, receptions or [], id_owner, configured, history, outage_times,
                                  start={name: v[0][0] for name, v in by_vehicle.items() if v} | {None: t_first},
                                  end=_last_heard(receptions)) if probe else None
    vehicle_of = {sid: n for n, sid in station_id.items()}
    conflicts = receivers.conflicts(tracks, by_vehicle, vehicle_of, STALE_S, outage_times, extend, road=road,
                                    warmup_s=CONFLICT_WARMUP_S) if tracks and frames else None
    if conflicts:
        # the primary safety measure of the joint experiment (PRD 10.9.3) again at other TTC and stale thresholds
        conflicts["sensitivity"] = {}
        for key, (ttc, stale) in CONFLICT_SENSITIVITY_RUNS.items():
            alt = receivers.conflicts(tracks, by_vehicle, vehicle_of, stale, outage_times, extend, ttc_s=ttc, road=road,
                                      warmup_s=CONFLICT_WARMUP_S)
            conflicts["sensitivity"][key] = {"ttc_s": ttc, "stale_s": stale, "exposure_share": alt["exposure_share"] if alt else None}
    # phase 4: the stations' operation counters
    ops = op_counters.analyse(logs, [{"vehicle": name, "t": c["t"], "silent_ms": c["silent_ms"]}
                                     for name, h in history.items() for c in h["changes"]])
    # phase 6: the guessing attacker on the eavesdropper's frames: the chance level of this run
    guess = guessing.analyse(frames, owner, [c["cert"] for h in history.values() for c in h["changes"]],
                             guessing.link_window(results_dir)) if frames and score is not None else None
    # phase 3: the containers' CPU time, sampled by the collector
    roles = {st["name"]: "vehicle" if st.get("pseudonym") else "rsu" if st.get("station_type") == 15 else "station"
             for st in status.get("stations", [])}
    samples = cpu_time.read(col_tar) if os.path.isfile(col_tar) else None
    cpu = cpu_time.analyse(samples, {n: roles.get(n, "pki") for n in samples[1]}) if samples else None
    for rows, keys in (((verification or {}).get("changes", []), ("t",)), ((warnings or {}).get("worst", []), ("t",)),
                       ((conflicts or {}).get("events", []), ("from", "to")),
                       ((ops or {}).get("changes", []), ("t",)), ((ops or {}).get("refills", []), ("t",))):
        for r in rows:
            for k in keys:
                r[k] = rel(r[k])

    measured = [c for c in changes if c["gap_ms"] is not None]
    clean = [c for c in measured if not c["outage"]]
    correct = sum(1 for c in changes if c["outcome"] == "linked correctly")
    shares = [v["stale_share"] for v in per_vehicle if v["stale_share"] is not None]
    delivery = [v["delivery_ratio"] for v in per_vehicle if v["delivery_ratio"] is not None]
    mean_of = lambda key: (round(statistics.mean(v[key] for v in per_vehicle if v[key])) if any(v[key] for v in per_vehicle)  # noqa: E731
                           else None)
    followed_m = [f["m"] for f in chains_all if f["m"] is not None]
    return {
        # the eavesdropper serves as the reference receiver; without one, or before it heard a CAM, there
        # are no reception figures; without the recorder no position figures
        "version": VERSION, "reference_receiver": "eavesdropper" if frames else None,
        "positions": "recorder" if ticks else None,
        "cams_recorded": None if frames is None else len(frames),
        "settings": {"stale_s": STALE_S, "sync_window_s": SYNC_WINDOW_S, "tolerance_ms": TOLERANCE_MS,
                     "ghost_timeout_s": GHOST_TIMEOUT_S, "outage_s": OUTAGE_S, "stall_s": STALL_S},
        "duration_s": r3(t_end - t0) if t_end is not None and t0 is not None else None,
        "summary": {
            "vehicles": len(history), "changes": len(changes),
            "tracking_success": r3(correct / len(changes)) if changes and score is not None else None,
            "linked_correctly": correct if score is not None else None,
            "linked_wrongly": sum(1 for c in changes if c["outcome"] == "linked wrongly") if score is not None else None,
            "followed_s_mean": r1(statistics.mean(f["s"] for f in chains_all)) if chains_all and score is not None else None,
            "followed_s_max": r1(max(f["s"] for f in chains_all)) if chains_all and score is not None else None,
            "followed_m_mean": r1(statistics.mean(followed_m)) if followed_m and score is not None else None,
            "followed_m_max": r1(max(followed_m)) if followed_m and score is not None else None,
            # gaps that overlap an outage of the link or host are left out: the change did not cause them
            "gap_ms_mean": round(statistics.mean(c["gap_ms"] for c in clean)) if clean else None,
            "gap_ms_max": max((c["gap_ms"] for c in clean), default=None),
            "unexplained": sum(1 for c in measured if c["explained"] is False),
            "outage_changes": len(measured) - len(clean),
            "at_end_changes": sum(1 for c in measured if c["at_end"]),
            "stale_share": r3(statistics.mean(shares)) if shares else None,
            **{f"stale_share_{str(th).replace('.', '_')}": r3(statistics.mean(v["stale_share_at"][str(th)] for v in per_vehicle
                                                                              if v.get("stale_share_at")))
               if any(v.get("stale_share_at") for v in per_vehicle) else None for th in STALE_SENSITIVITY_S},
            "guess_tracking_success": guess["tracking_success"] if guess else None,
            "delivery_ratio": r3(statistics.mean(delivery)) if delivery else None,
            "sync_ratio": r3(sum(1 for c in changes if c["synchronized_with"]) / len(changes)) if changes else None,
            "full_cert_share": r3(statistics.mean(v["full_cert_share"] for v in per_vehicle if v["full_cert_share"] is not None))
            if any(v["full_cert_share"] is not None for v in per_vehicle) else None,
            "cam_bytes_mean": mean_of("cam_bytes_mean"),
            "cam_bytes_digest": round(statistics.mean(sizes[False])) if sizes[False] else None,
            "cam_bytes_certificate": round(statistics.mean(sizes[True])) if sizes[True] else None,
            "cert_bytes": cert_bytes, "key_bytes": key_bytes if cert_bytes else None,
            "cert_bytes_source": "files" if at_files else "frames" if cert_bytes else None,
            "pool_bytes_mean": mean_of("pool_bytes"),
            "pos_error_m_p95": r1(pct([e[1] for e in gap_errors_all], 0.95)),
            "pos_error_m_p95_extended": r1(pct([e[2] for e in gap_errors_all], 0.95)),
            "ghost_ms_mean": round(statistics.mean(c["ghost_ms"] for c in clean)) if clean else None,
            "history_s_mean": r1(statistics.mean(c["history_s"] for c in measured if c["history_s"] is not None))
            if any(c["history_s"] is not None for c in measured) else None,
            "history_cams": sum(c["history_cams"] or 0 for c in measured) if measured else None,
            "verify_failed": verification["failed"] if verification else None,
            "verify_failed_startup": verification["failed_startup"] if verification else None,
            "verify_failed_after_change": verification["failed_after_change"] if verification else None,
            "verify_failure_share": verification["failure_share"] if verification else None,
            "denm_triggers": warnings["triggers"] if warnings else None,
            "denm_lost": warnings["lost"] if warnings else None,
            "denm_delayed": warnings["delayed"] if warnings else None,
            "denm_delay_ms_max": warnings["delay_ms_max"] if warnings else None,
            "denm_unexplained": warnings["unexplained"] if warnings else None,
            "denm_id_leaks": warnings["id_leaks"] if warnings else None,
            "conflicts": conflicts["conflicts"] if conflicts else None,
            "encounters": conflicts["encounters"] if conflicts else None,
            "conflict_exposure_s": conflicts["exposure_s"] if conflicts else None,
            "conflict_exposure_share": conflicts["exposure_share"] if conflicts else None,
            **{f"conflict_exposure_share_{key}": conflicts["sensitivity"][key]["exposure_share"] if conflicts else None
               for key in CONFLICT_SENSITIVITY_RUNS},
            "conflict_missed": conflicts["missed"] if conflicts else None,
            **{key: (ops["summary"][key] if ops else None)
               for key in ("id_change_us_mean", "id_change_us_max", "chain_checks_per_change", "receivers_per_change",
                           "unknown_signer_per_change", "chain_check_us_mean", "chain_check_us_per_change",
                           "derivation_us_mean", "batch_check_us_mean", "sign_us_mean", "verify_us_mean")},
            **{"cpu_" + key: (cpu["summary"][key] if cpu else None)
               for key in ("vehicle_ms_per_s", "rsu_ms_per_s", "pki_ms_per_s", "stations_ms_per_s")},
        },
        "collector": "recorded" if receptions is not None else None,
        "verification": verification, "warnings": warnings, "conflicts": conflicts,
        "counters": ops, "cpu": cpu, "guessing": guess,
        "outages": [{"from": rel(a), "to": rel(b), "s": r3(b - a), "seen_by": by} for a, b, by in outages],
        "vehicles": per_vehicle, "changes": changes, "timeline": timeline,
    }


def write(results_dir):
    """Analyse and write overhead.json; returns the analysis."""
    result = analyse(results_dir)
    tmp = os.path.join(results_dir, "overhead.json.tmp")
    with open(tmp, "w") as f:
        json.dump(result, f, indent=1)
    os.replace(tmp, os.path.join(results_dir, "overhead.json"))
    return result


def load_or_analyse(results_dir):
    """overhead.json of the current version, computed and written when missing or older."""
    path = os.path.join(results_dir, "overhead.json")
    try:
        with open(path) as f:
            data = json.load(f)
        if data.get("version") == VERSION:
            return data
    except (OSError, ValueError):
        pass
    return write(results_dir)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="vnapsim.overhead", description=__doc__.split("\n\n")[0])
    ap.add_argument("dir")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--write", action="store_true", help="also write overhead.json into the directory")
    args = ap.parse_args(argv)
    result = write(args.dir) if args.write else analyse(args.dir)
    if args.json:
        print(json.dumps(result, indent=1))
        return 0
    print(format_text(result))
    return 0


def format_text(result):
    s = result["summary"]
    pctf = lambda x: "-" if x is None else f"{x * 100:.0f} %"   # noqa: E731
    num = lambda x, unit: "-" if x is None else f"{x} {unit}"   # noqa: E731
    lines = [f"{s['vehicles']} vehicle(s), {s['changes']} pseudonym change(s)"
             + ("" if result["reference_receiver"] else " (no CAMs recorded by an eavesdropper: no reception figures)")
             + ("" if result.get("positions") else " (no recorded positions: no position figures)"),
             f"tracking success {pctf(s['tracking_success'])} ({s['linked_correctly']} linked correctly, {s['linked_wrongly']} wrongly); "
             f"followed mean {num(s['followed_s_mean'], 's')}, longest {num(s['followed_s_max'], 's')}"
             + (f" ({num(s['followed_m_max'], 'm')})" if s.get("followed_m_max") is not None else ""),
             f"synchronized changes {pctf(s['sync_ratio'])}"]
    g = result.get("guessing")
    if g:
        lines.append(f"guessing attacker (chance level): tracking success {pctf(g['tracking_success'])} "
                     f"(sd {g['tracking_success_sd']} over {g['repetitions']} guesses; {g['candidates_mean']} silent tracks "
                     f"per change within {g['window_s']:g} s; 1 / vehicles: {pctf(g['formula'])})")
    if result["reference_receiver"]:
        lines += [f"reception gap mean {s['gap_ms_mean']} ms, max {s['gap_ms_max']} ms; stale {pctf(s['stale_share'])}; "
                  f"delivery {pctf(s['delivery_ratio'])}; ghost mean {num(s['ghost_ms_mean'], 'ms')}",
                  f"unexplained gaps {s['unexplained']}; gaps during an outage {s['outage_changes']}",
                  f"CAMs with the full certificate {pctf(s['full_cert_share'])}, mean CAM {s['cam_bytes_mean']} bytes "
                  f"(digest {num(s['cam_bytes_digest'], 'B')}, certificate {num(s['cam_bytes_certificate'], 'B')}); "
                  f"pool storage {num(s['pool_bytes_mean'], 'bytes')} per vehicle"]
    v, w, c = result.get("verification"), result.get("warnings"), result.get("conflicts")
    if v:
        lines.append(f"verification at the receivers: {v['received']} message(s), {v['failed']} failed "
                     f"({v['failed_after_change']} within {v['window_s']:g} s after a change)")
    if w:
        lines.append(f"warning probe: {w['triggers']} DENM(s) to {w['deliveries']} receiver(s): {w['on_time']} on time, "
                     f"{w['delayed']} delayed, {w['lost']} lost ({w['lost_in_silence']} in a silent period); "
                     f"delay max {num(w['delay_ms_max'], 'ms')}; unexplained {w['unexplained']}"
                     + (f"; IDENTITY LEAKS {w['id_leaks']} (DENMs with the configured stationId)" if w["id_leaks"] else ""))
    if c:
        lines.append(f"conflicts (TTC < {c['ttc_s']:g} s): {c['conflicts']}, {c['conflict_s']} s; exposure {c['exposure_s']} s, "
                     f"missed {c['missed']}")
    o = result.get("counters")
    if o:
        t = o["summary"]
        lines += [f"operations: ID change mean {num(t['id_change_us_mean'], 'us')} (max {num(t['id_change_us_max'], 'us')}); "
                  f"per change {num(t['chain_checks_per_change'], 'chain check(s)')} at {num(t['receivers_per_change'], 'receiver(s)')}, "
                  f"{num(t['chain_check_us_per_change'], 'us')}; unknown signers {num(t['unknown_signer_per_change'], 'per change')}",
                  f"  signing {num(t['sign_us_mean'], 'us')} per message, verifying {num(t['verify_us_mean'], 'us')}, "
                  f"chain check {num(t['chain_check_us_mean'], 'us')}; {t['refills']} refill(s): "
                  f"{t['derivations']} key derivation(s) ({num(t['derivation_us_mean'], 'us')} each), "
                  f"{t['batch_checks']} batch check(s) ({num(t['batch_check_us_mean'], 'us')} each)"]
    p = result.get("cpu")
    if p:
        t = p["summary"]
        lines.append(f"CPU (ms per s, 1000 = one core): vehicles {num(t['vehicle_ms_per_s'], '')}, RSU {num(t['rsu_ms_per_s'], '')}, "
                     f"PKI {num(t['pki_ms_per_s'], '')}; all stations {num(t['stations_ms_per_s'], '')}"
                     .replace(" ,", ",").replace(" ;", ";"))
    if result.get("positions"):
        lines.append(f"position error during gaps p95 {num(s['pos_error_m_p95'], 'm')} (last known), "
                     f"{num(s['pos_error_m_p95_extended'], 'm')} (extended)")
    for o in result.get("outages", []):
        lines.append(f"  outage {o['from']} s to {o['to']} s ({o['s']} s), seen by {', '.join(o['seen_by'])}")
    for c in result["changes"]:
        gap = "-" if c["gap_ms"] is None else f"{c['gap_ms']} ms"
        note = " outage" if c["outage"] else " at end" if c["at_end"] else (f" UNEXPLAINED +{c['excess_ms']} ms" if c["explained"] is False else "")
        lines.append(f"  {c['t'] if c['t'] is not None else '-':>8} s  {c['vehicle']:<12} silent {c['silent_ms']:>5} ms  "
                     f"gap {gap:>8}  missing {c['cams_missing'] if c['cams_missing'] is not None else '-'}  {c['outcome']}"
                     + (f" ({c['technique']})" if c["technique"] else "") + note)
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())

"""What the receivers knew around the pseudonym changes (phase 2 of the overhead design), for overhead.json.

  verification  from the collector's receptions.jsonl: each station's security report for every message
                it received; failures within VERIFY_WINDOW_S after a receiver first hears a vehicle's new
                identity, and over the run. Failures in a receiver's first STARTUP_S on the air are counted
                apart: it has not yet heard its neighbours' certificates (sent about once a second)
  warnings      from the warning probe (probe.jsonl) and the DENMs the collector recorded: per triggered
                DENM and receiver, the delay to the first copy received, or lost; whether the sender's
                silent period explains it. DENMs that still carry the sender's configured stationId after a
                change are counted as identity leaks (a station image without the DENM stationId fix)
  conflicts     from the recorded true positions and the reference receiver's CAMs: pairs of vehicles
                whose true time-to-collision is below CONFLICT_TTC_S, and the time in such a conflict
                during which one's latest information about the other is stale or shows no conflict.
                Runs with lanes (the mobility model's default from 2026-11-28): the vehicles' footprints
                along the positions they really drove; earlier runs on the centreline: constant-velocity
                TTC between points, with oncoming vehicles (more than ONCOMING_DEG apart) left out

The receivers cannot link the identities themselves; the analysis maps stationIds to vehicles from the
station logs ([IDCHANGE] facilities lines), as the scoring does with certificates.
"""

import io
import json
import math
import statistics
import tarfile

from .logs import RE_IDC_FAC

VERIFY_WINDOW_S = 5.0     # failures this soon after a receiver first hears the new identity count against the change
CONFLICT_TTC_S = 4.0      # forward-collision and intersection warnings act in this range
CONFLICT_DISTANCE_M = 4.0  # centres this close count as a collision (about a car length)
ONCOMING_DEG = 150.0      # centreline runs: headings this far apart are oncoming, in the other lane
FOOTPRINT_M = (4.5, 1.8)  # a car's length and width: runs with lanes judge conflicts by footprints overlapping
FOOTPRINT_REACH_M = math.hypot(*FOOTPRINT_M)   # centres farther apart than this: the footprints cannot overlap
DELAY_TOLERANCE_MS = 250  # scheduling slack of the probe, the broker and the station
SILENCE_SLACK_S = 0.25    # a trigger this soon before the change line may still meet the silence
STARTUP_S = 2.0           # receivers still starting: warnings triggered this soon are left out, verification failures counted apart


def read_collector(tar_path):
    """(receptions, probe records) from the collector's archive; None for a member that is missing."""
    out = {"receptions.jsonl": None, "probe.jsonl": None}
    with tarfile.open(tar_path) as tar:
        for member in tar.getmembers():
            name = member.name.rsplit("/", 1)[-1]
            if name in out:
                rows = []
                for line in io.TextIOWrapper(tar.extractfile(member), errors="replace"):
                    try:
                        rows.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue   # a line cut off when the container stopped
                out[name] = rows
    return out["receptions.jsonl"], out["probe.jsonl"]


def identities(status, logs):
    """stationId -> (station, time it was taken: None for the configured one), from status.json and the
    station logs; and station -> [(time, new stationId)] of its full ID changes."""
    from .overhead import log_time   # noqa: PLC0415 (overhead imports this module)
    owner, changes = {}, {}
    for st in status.get("stations", []):
        if st.get("station_id") is not None:
            owner[int(st["station_id"])] = (st["name"], None)
    for name, text in logs.items():
        for line in text.splitlines():
            if m := RE_IDC_FAC.search(line):
                t = log_time(line)
                owner[int(m[2])] = (name, t)
                changes.setdefault(name, []).append((t, int(m[2])))
    return owner, changes


def verification(receptions, owner, changes):
    """Security reports per receiver, and the failures right after each full ID change. A failure in the
    receiver's first STARTUP_S on the air (from its first reception) counts as start-up, not as failed: a
    station that has just come up cannot verify a digest-signed message until it hears the signer's
    certificate."""
    per_rx, by_pair, rx_first = {}, {}, {}
    for r in receptions:
        if r["rx"] not in rx_first or r["t"] < rx_first[r["rx"]]:
            rx_first[r["rx"]] = r["t"]
    startup = lambda r: r["t"] < rx_first[r["rx"]] + STARTUP_S   # noqa: E731
    for r in receptions:
        rx = per_rx.setdefault(r["rx"], {"received": 0, "success": 0, "failed": 0, "startup": 0, "unsecured": 0,
                                         "reports": {}})
        rx["received"] += 1
        if not r.get("sec"):
            rx["unsecured"] += 1
        elif r.get("rep") == "Success":
            rx["success"] += 1
        else:
            rx["startup" if startup(r) else "failed"] += 1
            rx["reports"][r.get("rep")] = rx["reports"].get(r.get("rep"), 0) + 1
        sender = owner.get(r.get("from"), (None, None))[0]
        if sender:
            by_pair.setdefault((r["rx"], sender), []).append(r)
    after_change = []
    for vehicle, seq in changes.items():
        for t, new_id in seq:
            failed = heard = 0
            for (rx, sender), rows in by_pair.items():
                if sender != vehicle:
                    continue
                first = next((r["t"] for r in rows if r.get("from") == new_id), None)
                if first is None:
                    continue
                heard += 1
                failed += sum(1 for r in rows if first <= r["t"] <= first + VERIFY_WINDOW_S
                              and r.get("sec") and r.get("rep") != "Success" and not startup(r))
            after_change.append({"vehicle": vehicle, "t": t, "receivers": heard, "failed": failed})
    total_failed = sum(v["failed"] for v in per_rx.values())
    secured = sum(v["received"] - v["unsecured"] for v in per_rx.values())
    return {
        "window_s": VERIFY_WINDOW_S,
        "receivers": [{"receiver": k, **v} for k, v in sorted(per_rx.items())],
        "received": sum(v["received"] for v in per_rx.values()),
        "failed": total_failed,
        "failed_startup": sum(v["startup"] for v in per_rx.values()),
        "failure_share": round(total_failed / secured, 5) if secured else None,
        "failed_after_change": sum(c["failed"] for c in after_change),
        "changes": after_change,
    }


def warnings(probe, receptions, owner, configured, history, outages, start=None, end=None):
    """Per triggered DENM and receiver: delay of the first copy received, or lost; explained by the sender's
    silent period or not. `history`: station -> read_station_log() result (changes with silent_ms);
    `configured`: station -> configured stationId; `outages`: [(from, to)] in Unix time; `start`: the
    first frame recorded, or station -> its first CAM heard (key None: the first frame, for the others).
    DENMs triggered before the sender's or receiver's start + STARTUP_S are left out (during_startup): the probe starts
    once the stations are up, but they may not yet send or take messages. `end`: the last frame recorded,
    or station -> its last CAM heard, as `start`. DENMs whose latest expected delivery (the trigger plus the
    silence left, one repetition interval and DELAY_TOLERANCE_MS) falls after the sender's or receiver's end are left out too
    (at_end): the run stopped before they could go out."""
    starts = start if isinstance(start, dict) else {None: start}
    ends = end if isinstance(end, dict) else {None: end}
    triggers = [p for p in probe if p.get("event") == "trigger"]
    sends = {}
    for p in probe:
        if p.get("event") == "send":
            sends.setdefault(p["seq"], []).append(p["t"])
    if not triggers:
        return None
    repeat = None   # the repetition interval and duration, from the send times of the first repeated DENM
    for times in sends.values():
        if len(times) > 1:
            repeat = round(statistics.median(b - a for a, b in zip(times, times[1:])), 2)
            break
    receivers = sorted({r["rx"] for r in receptions})
    first, leaks, leak_examples = {}, 0, []
    trig_by_seq = {p["seq"]: p for p in triggers}
    for r in receptions:
        if r.get("m") != "denm" or r.get("seq") not in trig_by_seq:
            continue
        key = (r["seq"], r["rx"])
        if key not in first or r["t"] < first[key]:
            first[key] = r["t"]
        sender = trig_by_seq[r["seq"]]["station"]
        own = configured.get(sender)
        # the station sets the stationId when it encodes a copy, after the probe hands it over: judge the copy by
        # that moment, not by its reception, which comes later (a copy signed just before a change can be
        # received after the change is logged as complete)
        copies = sends.get(r["seq"]) or [trig_by_seq[r["seq"]]["t"]]
        handed = max((t for t in copies if t <= r["t"]), default=copies[0])
        changed = any(c["t"] is not None and c["t"] < handed for c in (history.get(sender) or {}).get("changes", []))
        if own is not None and changed and own in (r.get("hdr"), r.get("orig")):
            leaks += 1
            if len(leak_examples) < 3:
                leak_examples.append({"seq": r["seq"], "rx": r["rx"], "hdr": r.get("hdr"), "orig": r.get("orig")})
    silences = {st: _silences(h) for st, h in history.items()}
    rows = []
    for p in triggers:
        t, sender = p["t"], p["station"]
        # the silent period the trigger fell into: from the change line (logged within milliseconds of the
        # routers' lock) to its end; a trigger just before the change goes out under the old identity
        silence_left = before = 0.0   # before: the silence a trigger just ahead of the change line may meet
        for lo, hi in silences.get(sender, []):
            if lo <= t <= hi:
                silence_left = max(silence_left, hi - t)
            elif lo - SILENCE_SLACK_S <= t < lo:
                before = max(before, hi - t)
        span = (max(sends.get(p["seq"], [t])) - t)   # the time over which copies were sent
        # the copies sent in a silent period: back-to-back silences can leave gaps shorter than the
        # repetition interval, with no copy sent in them
        silent_at = lambda x: any(lo - SILENCE_SLACK_S <= x <= hi + DELAY_TOLERANCE_MS / 1000   # noqa: E731
                                  for lo, hi in silences.get(sender, []))
        copies = sorted(sends.get(p["seq"], []))
        outage = any(lo - 1 <= t <= hi + 1 for lo, hi in outages)
        for rx in receivers:
            if rx == sender:
                continue
            begin = [x for x in (starts.get(sender, starts.get(None)), starts.get(rx, starts.get(None))) if x is not None]
            startup = bool(begin) and t < max(begin) + STARTUP_S   # either end may not be up yet
            got = first.get((p["seq"], rx))
            delay = None if got is None else max(0, round((got - t) * 1000))
            # a trigger just before the change: in the silence only if its first copy did not go out in time
            left = silence_left or (before if got is None or delay >= (repeat or 1.0) * 1000 else 0.0)
            stop = [x for x in (ends.get(sender, ends.get(None)), ends.get(rx, ends.get(None))) if x is not None]
            at_end = bool(stop) and t + left + (repeat or 0) + DELAY_TOLERANCE_MS / 1000 > min(stop)   # either end stopped first
            # explained: on time outside a silent period; delayed by about the remaining silence; lost when
            # the silence outlasted the repetitions, or every copy (before the one received) went out in a silence
            if got is None:
                explained = (left * 1000 > span * 1000 - DELAY_TOLERANCE_MS
                             or (bool(copies) and all(map(silent_at, copies))))
            else:   # the copy received is the last sent by then
                before_got = [x for x in copies if x <= got][:-1]
                explained = (delay <= left * 1000 + (repeat or 0) * 1000 + DELAY_TOLERANCE_MS
                             or (bool(before_got) and all(map(silent_at, before_got))))
            rows.append({"seq": p["seq"], "sender": sender, "receiver": rx, "t": t,
                         "silent_left_ms": round(left * 1000), "delay_ms": delay, "lost": got is None,
                         "explained": explained or outage, "outage": outage, "startup": startup,
                         "at_end": at_end})
    clean = [r for r in rows if not r["outage"] and not r["startup"] and not r["at_end"]]
    got = [r["delay_ms"] for r in clean if not r["lost"]]
    on_time = [r for r in clean if not r["lost"] and r["delay_ms"] < ((repeat or 1.0) * 1000)]
    silent = [r for r in clean if r["silent_left_ms"] > 0]
    return {
        "triggers": len(triggers), "deliveries": len(clean), "repeat_interval_s": repeat,
        "on_time": len(on_time), "delayed": len(got) - len(on_time), "lost": sum(1 for r in clean if r["lost"]),
        "delay_ms_mean": round(statistics.mean(got)) if got else None,
        "delay_ms_p95": _pct(got, 0.95), "delay_ms_max": max(got, default=None),
        "in_silence": len(silent), "lost_in_silence": sum(1 for r in silent if r["lost"]),
        "lost_outside_silence": sum(1 for r in clean if r["lost"] and r["silent_left_ms"] == 0),
        "unexplained": sum(1 for r in clean if not r["explained"]),
        "unexplained_examples": [r for r in clean if not r["explained"]][:5],
        "id_leaks": leaks, "id_leak_examples": leak_examples,
        "during_outage": sum(1 for r in rows if r["outage"]),
        "during_startup": sum(1 for r in rows if r["startup"] and not r["outage"]),
        "at_end": sum(1 for r in rows if r["at_end"] and not r["startup"] and not r["outage"]),
        "worst": sorted((r for r in clean if r["lost"] or r["delay_ms"] >= (repeat or 1.0) * 1000),
                        key=lambda r: (not r["lost"], -(r["delay_ms"] or 0)))[:20],
    }


def _silences(h):
    """A station's silent periods as [(from, to)], from its change lines: a change made while the vehicle is
    still silent (a short change interval and a long silent period) starts a new silent period, so the two
    are one, ending with the later."""
    out = []
    for c in sorted((c for c in (h or {}).get("changes", []) if c["t"] is not None), key=lambda c: c["t"]):
        lo, hi = c["t"], c["t"] + c["silent_ms"] / 1000
        if out and lo <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def _pct(values, q):
    if not values:
        return None
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def _xy(lat, lon, lat0, lon0):
    """Local metres east and north of (lat0, lon0)."""
    return ((lon - lon0) * 111195.0 * math.cos(math.radians(lat0)), (lat - lat0) * 111195.0)


def _velocity(speed, heading):
    return speed * math.sin(math.radians(heading)), speed * math.cos(math.radians(heading))


def oncoming(va, vb):
    """Velocities more than ONCOMING_DEG apart (False when either vehicle stands still)."""
    na, nb = math.hypot(*va), math.hypot(*vb)
    if na == 0 or nb == 0:
        return False
    return (va[0] * vb[0] + va[1] * vb[1]) / (na * nb) < math.cos(math.radians(ONCOMING_DEG))


def ttc(pa, va, pb, vb, distance=CONFLICT_DISTANCE_M):
    """Time until two points moving at constant velocity come within `distance` (0 if they already are);
    None if they never do."""
    px, py = pb[0] - pa[0], pb[1] - pa[1]
    wx, wy = vb[0] - va[0], vb[1] - va[1]
    c = px * px + py * py - distance * distance
    if c <= 0:
        return 0.0
    a, b = wx * wx + wy * wy, 2 * (px * wx + py * wy)
    if a == 0 or b >= 0:
        return None   # not closing in
    disc = b * b - 4 * a * c
    if disc < 0:
        return None   # they pass each other farther apart
    return (-b - math.sqrt(disc)) / (2 * a)


def _corners(p, heading, length=FOOTPRINT_M[0], width=FOOTPRINT_M[1]):
    """The four corners of a vehicle's footprint, centred on p (m east, north), along heading (deg)."""
    h = math.radians(heading)
    fx, fy = math.sin(h), math.cos(h)        # forward
    rx, ry = fy, -fx                         # right
    hl, hw = length / 2, width / 2
    return [(p[0] + fx * a + rx * b, p[1] + fy * a + ry * b) for a, b in ((hl, hw), (hl, -hw), (-hl, -hw), (-hl, hw))]


def overlap(pa, ha, pb, hb):
    """Do two footprints overlap (separating axis test on the rectangles' edge normals)?"""
    if (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 > FOOTPRINT_REACH_M ** 2:
        return False
    ca, cb = _corners(pa, ha), _corners(pb, hb)
    for h in (ha, ha + 90, hb, hb + 90):
        ax, ay = math.sin(math.radians(h)), math.cos(math.radians(h))
        a = [x * ax + y * ay for x, y in ca]
        b = [x * ax + y * ay for x, y in cb]
        if max(a) < min(b) or max(b) < min(a):
            return False
    return True


def conflicts(tracks, cams, vehicle_of, stale_s, outages, extend, ttc_s=CONFLICT_TTC_S, road="centreline",
              warmup_s=0.0):
    """Conflict exposure between every pair of vehicles. `tracks`: {station id: [(t, lat, lon, speed,
    heading)]} (5 Hz), `cams`: {vehicle: [(t, cert, bytes, full, lat, lon, speed, heading, sid)]} as the
    reference receiver heard them, `vehicle_of`: station id -> vehicle name. Ticks during outages and the
    first `warmup_s` of the recording are left out.

    road "lanes" (the mobility model with lanes and turn arcs): a conflict is a moment from which the two
    vehicles' footprints (FOOTPRINT_M) overlap within ttc_s along the positions they really drove (nobody
    yields in the model). The receiver's view: its own path as it really drove it, the other at constant
    velocity from its latest CAM, extended to now. road "centreline" (runs before lanes): constant-velocity
    TTC between points, CONFLICT_DISTANCE_M apart, oncoming vehicles left out."""
    ids = [sid for sid in tracks if vehicle_of.get(sid) in cams]
    if len(ids) < 2:
        return None
    lanes = road == "lanes"
    lat0, lon0 = tracks[ids[0]][0][1], tracks[ids[0]][0][2]
    by_time = {}
    for sid in ids:
        for t, lat, lon, speed, heading in tracks[sid]:
            by_time.setdefault(round(t, 3), {})[sid] = (_xy(lat, lon, lat0, lon0), _velocity(speed, heading), heading)
    ticks = sorted(by_time)
    step = statistics.median(b - a for a, b in zip(ticks, ticks[1:])) if len(ticks) > 1 else 0.2
    horizon = int(round(ttc_s / step))
    true_ttc = {}
    if lanes:
        # per pair, the next tick at which the footprints overlap (scanned backwards): the true TTC
        for ra, rb in ((a, b) for k, a in enumerate(ids) for b in ids[k + 1:]):
            nxt = [None] * len(ticks)
            following = None
            for k in range(len(ticks) - 1, -1, -1):
                now = by_time[ticks[k]]
                if ra in now and rb in now and overlap(now[ra][0], now[ra][2], now[rb][0], now[rb][2]):
                    following = k
                elif not (ra in now and rb in now):
                    following = None
                nxt[k] = following
            true_ttc[(ra, rb)] = true_ttc[(rb, ra)] = nxt
    cursor = {v: -1 for v in cams}
    state = {}   # (receiver, other) -> current conflict: {"start", "stale_all"}
    exposure = conflict_time = oncoming_time = 0.0
    events, pairs = [], {}
    for k, t in enumerate(ticks):
        if any(lo <= t <= hi for lo, hi in outages) or t < ticks[0] + warmup_s:
            continue
        now = by_time[t]
        latest = {}
        for v, rows in cams.items():
            c = cursor[v]
            while c + 1 < len(rows) and rows[c + 1][0] <= t:
                c += 1
            cursor[v] = c
            latest[v] = rows[c] if c >= 0 else None
        for ra in ids:
            for rb in ids:
                if ra == rb or ra not in now or rb not in now:
                    continue
                (pa, va, ha), (pb, vb, hb) = now[ra], now[rb]
                key = (vehicle_of[ra], vehicle_of[rb])   # what ra's vehicle knows about rb's
                if lanes:
                    nxt = true_ttc[(ra, rb)][k]
                    in_conflict = nxt is not None and nxt - k <= horizon
                else:
                    true = ttc(pa, va, pb, vb)
                    in_conflict = true is not None and true < ttc_s
                    if in_conflict and oncoming(va, vb):
                        oncoming_time += step   # passing in the other lane
                        in_conflict = False
                cam = latest.get(vehicle_of[rb])
                stale = cam is None or t - cam[0] > stale_s or cam[4] is None
                missed = stale
                if not stale and in_conflict:
                    lat, lon = extend(cam[4], cam[5], cam[6], cam[7], t - cam[0])
                    if lanes:
                        pb_seen, vb_seen = _xy(lat, lon, lat0, lon0), _velocity(cam[6], cam[7])
                        missed = True
                        for d in range(0, horizon + 1):
                            own = by_time.get(ticks[k + d]) if k + d < len(ticks) else None
                            if not own or ra not in own:
                                break
                            seen = (pb_seen[0] + vb_seen[0] * d * step, pb_seen[1] + vb_seen[1] * d * step)
                            if overlap(own[ra][0], own[ra][2], seen, cam[7]):
                                missed = False
                                break
                    else:
                        believed = ttc(pa, va, _xy(lat, lon, lat0, lon0), _velocity(cam[6], cam[7]))
                        missed = believed is None or believed >= ttc_s
                if in_conflict:
                    conflict_time += step
                    pairs.setdefault(key, {"conflict_s": 0.0, "exposure_s": 0.0})
                    pairs[key]["conflict_s"] += step
                    if missed:
                        exposure += step
                        pairs[key]["exposure_s"] += step
                    cur = state.setdefault(key, {"start": t, "stale_all": True, "exposure_s": 0.0})
                    cur["stale_all"] = cur["stale_all"] and stale
                    cur["exposure_s"] += step if missed else 0.0
                elif key in state:
                    cur = state.pop(key)
                    events.append({"receiver": key[0], "other": key[1], "from": cur["start"], "to": t,
                                   "missed": cur["stale_all"], "exposure_s": round(cur["exposure_s"], 2)})
    for key, cur in state.items():
        events.append({"receiver": key[0], "other": key[1], "from": cur["start"], "to": ticks[-1],
                       "missed": cur["stale_all"], "exposure_s": round(cur["exposure_s"], 2)})
    return {
        "road": road, "ttc_s": ttc_s, "stale_s": stale_s, "warmup_s": warmup_s,
        **({"footprint_m": list(FOOTPRINT_M)} if lanes else
           {"distance_m": CONFLICT_DISTANCE_M, "oncoming_deg": ONCOMING_DEG, "oncoming_s": round(oncoming_time, 1)}),
        "conflicts": len(events),
        "encounters": len({(frozenset((e["receiver"], e["other"])), e["from"]) for e in events}),
        "conflict_s": round(conflict_time, 1), "exposure_s": round(exposure, 1),
        "exposure_share": round(exposure / conflict_time, 3) if conflict_time else None,
        "missed": sum(1 for e in events if e["missed"]),
        "pairs": [{"receiver": a, "other": b, "conflict_s": round(v["conflict_s"], 1), "exposure_s": round(v["exposure_s"], 1)}
                  for (a, b), v in sorted(pairs.items())],
        "events": sorted(events, key=lambda e: -e["exposure_s"])[:50],
    }

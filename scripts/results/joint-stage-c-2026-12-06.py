#!/usr/bin/env python3
"""Write results/joint-stage-c-2026-12-06.docx, the test summary of stage C of the joint experiment (PRD 10.9.14),
from the sweep's runs.

  scripts/results/joint-stage-c-2026-12-06.py ~/vnap-sweeps/joint-stage-c [out.docx]

The tables come from the sweep (frontier.json from `vnapctl frontier DIR`, sweep.json from `vnapctl sweep DIR
--analyse`) and from each run's overhead.json; the tests of C1, C2 and C4 are paired by seed, as the frontier's.
The text states what they showed on 2026-12-06. Rerunning it on another sweep gives that sweep's tables under
this sweep's text, so copy it for a new summary.
"""

import glob
import json
import os
import random
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "service"))
sys.path.insert(0, os.path.join(ROOT, "sim"))

from vnapapi.report import write_docx  # noqa: E402
from vnapsim.frontier import BOOTSTRAP, _boot_indices  # noqa: E402

OUT = os.path.join(ROOT, "results", "joint-stage-c-2026-12-06.docx")
GROUP = "v12-spread"
TRIGGERS = [("mixzone-min2", "2-vehicle mix zone"), ("periodic-30", "periodic 30 s")]
SILENCES = [("none", "none", 0.0), ("0.5-1", "0.5–1 s", 0.75), ("1-2", "1–2 s", 1.5), ("2-3", "2–3 s", 2.5),
            ("3-13", "3–13 s", 8.0), ("6-12", "6–12 s", 9.0)]
NEW = {"trigger-mixzone-min2_silence-none", "trigger-mixzone-min2_silence-0.5-1", "trigger-mixzone-min2_silence-1-2",
       "trigger-mixzone-min2_silence-2-3", "trigger-periodic-30_silence-0.5-1", "trigger-periodic-30_silence-1-2",
       "trigger-periodic-30_silence-2-3"}
SETTINGS = ["primary", "TTC 3 s", "TTC 5 s", "stale 0.5 s", "stale 2.0 s", "tracking and stale share",
            "tracking and conflict exposure share", "attacker A0", "attacker guess"]


def cell(trigger, silence):
    return f"trigger-{trigger}_silence-{silence}"


def short(policy):
    """'trigger-mixzone-min2_silence-1-2' -> 'mix zone, 1–2 s'."""
    trig, sil = policy[len("trigger-"):].split("_silence-")
    name = {"mixzone-min2": "mix zone", "periodic-30": "periodic 30 s"}[trig]
    return f"{name}, {dict((s, n) for s, n, _ in SILENCES)[sil]}"


def ci(sp, scale=1.0, digits=2):
    if not sp:
        return "-"
    return f"{sp['mean'] * scale:.{digits}f} [{sp['lo'] * scale:.{digits}f}, {sp['hi'] * scale:.{digits}f}]"


def paired(a, b, seed="stage-c"):
    """Mean of a - b over the seeds both have, with its 95 % bootstrap interval; a, b: {seed: value}."""
    seeds = sorted(set(a) & set(b))
    d = [a[s] - b[s] for s in seeds if a[s] is not None and b[s] is not None]
    rng = random.Random(seed)
    means = sorted(statistics.mean(d[i] for i in _boot_indices(len(d), rng)) for _ in range(BOOTSTRAP))
    return {"mean": statistics.mean(d), "lo": means[int(0.025 * BOOTSTRAP)], "hi": means[int(0.975 * BOOTSTRAP) - 1]}


def neg(d):
    return {"mean": -d["mean"], "lo": -d["hi"], "hi": -d["lo"]}


def beyond(d):
    return d["lo"] > 0 or d["hi"] < 0


def warnings_by_cell(sweep_dir, group):
    """{cell: (lost or delayed share, lost share)} over the (warning, receiver) pairs that count."""
    out = {}
    for cell_dir in sorted(glob.glob(os.path.join(sweep_dir, group, "*"))):
        lost = delayed = pairs = 0
        for path in glob.glob(os.path.join(cell_dir, "seed-*", "overhead.json")):
            with open(path) as f:
                w = json.load(f)["warnings"]
            pairs += w["deliveries"] - w.get("during_startup", 0) - w.get("at_end", 0) - w.get("during_outage", 0)
            lost, delayed = lost + w["lost"], delayed + w["delayed"]
        if pairs:
            out[os.path.basename(cell_dir)] = ((lost + delayed) / pairs, lost / pairs)
    return out


def totals(sweep_dir, cells):
    """Totals over the runs of `cells` (the new runs; the reused ones are counted in stage B)."""
    t = {"runs": 0, "changes": 0, "received": 0, "verify_failed": 0, "verify_startup": 0, "gaps_unexplained": 0,
         "at_end_changes": 0, "denm_triggers": 0, "denm_id_leaks": 0, "outages": 0, "outage_runs": 0, "cpu_gap_max": 0.0}
    for path in glob.glob(os.path.join(sweep_dir, GROUP, "*", "seed-*", "overhead.json")):
        if path.split(os.sep)[-3] not in cells:
            continue
        with open(path) as f:
            o = json.load(f)
        s = o["summary"]
        t["runs"] += 1
        t["changes"] += s.get("changes") or 0
        t["received"] += sum(r["received"] for r in o["verification"]["receivers"])
        t["verify_failed"] += s.get("verify_failed") or 0
        t["verify_startup"] += s.get("verify_failed_startup") or 0
        t["gaps_unexplained"] += s.get("unexplained") or 0
        t["at_end_changes"] += s.get("at_end_changes") or 0
        t["denm_triggers"] += o["warnings"]["triggers"]
        t["denm_id_leaks"] += s.get("denm_id_leaks") or 0
        t["outages"] += len(o.get("outages") or [])
        t["outage_runs"] += 1 if o.get("outages") else 0
        t["cpu_gap_max"] = max(t["cpu_gap_max"], ((o.get("cpu") or {}).get("settings") or {}).get("gap_s_max") or 0.0)
    return t


def main(sweep_dir, out=OUT):
    with open(os.path.join(sweep_dir, "frontier.json")) as f:
        fj = json.load(f)
    c = next(x for x in fj["conditions"] if x["condition"] == GROUP)
    by = {p["policy"]: p for p in c["policies"]}
    with open(os.path.join(sweep_dir, "sweep.json")) as f:
        slopes = {s["series"].get("cell"): s["measures"] for g in json.load(f)["groups"] if g["group"] == GROUP
                  for s in g["slopes"]}
    warn = warnings_by_cell(sweep_dir, GROUP)
    t = totals(sweep_dir, NEW)
    on = set(c["frontier"]["primary"])
    versions = ", ".join(str(v) for v in c["versions"])
    seed = lambda p, k: by[p]["per_seed"][k]   # noqa: E731
    a0_guess = {p: paired(seed(p, "tracking_success"), seed(p, "guess_tracking_success"), f"{p}/a0-guess") for p in by}
    stale_per_change = lambda p: slopes[p]["stale_share"]["slope"]["mean"]   # noqa: E731
    fmt = lambda d, scale=1.0, digits=3: (f"{d['mean'] * scale:+.{digits}f} [{d['lo'] * scale:+.{digits}f}, "   # noqa: E731
                                          f"{d['hi'] * scale:+.{digits}f}]")

    b = [("title", "Privacy against Safety, Stage C: Test Summary"),
         ("subtitle", "Phase 7 of the overhead design (PRD 10.9), stage C of the joint experiment (10.9.14): silent "
                      "periods of 0.5 to 3 s for the 2-vehicle mix zone and periodic changes every 30 s, at 12 vehicles "
                      "with spread speeds"),
         ("table", ["Item", "Value"], [
             ["Date", f"2026-12-05 to 2026-12-06, {len(NEW) * 12} new runs of 10 minutes, one at a time; "
                      f"{fj['runs'] - len(NEW) * 12} runs of stage B reused, {fj['runs']} in the analysis"],
             ["Plan", "sim/sweeps/joint-stage-c.toml (vnapctl sweep), fixed in PRD 10.9.13 with its hypotheses and "
                      "decision rule before the first run; seeds 701 to 712, as stage B"],
             ["Condition", "crossing-12: 12 vehicles at speeds spread evenly from 30 to 50 km/h (stage B's v12-spread), "
                           "lanes, turn arcs, random turns, random start points; an RSU; the run's own PKI with refill; "
                           "the warning probe"],
             ["Policies", "new: the mix zone with at least 2 vehicles without silence and with 0.5–1, 1–2 and 2–3 s; "
                          "periodic changes every 30 s with 0.5–1, 1–2 and 2–3 s. Reused from stage B, same settings "
                          "and seeds: periodic 30 s without silence and with 3–13 s, the 2-vehicle mix zone with 3–13 "
                          "and 6–12 s, and the baseline"],
             ["Image", "vnap:r2-p22, as stages A and B"],
             ["Attackers", "A0 (link window 15 s, timing and position) and the guessing attacker, replayed on the same "
                           "frames; a policy is scored against the stronger of the two"],
             ["Analysis", f"vnapctl frontier, overhead.json version {versions}; 95 % intervals from {fj['bootstrap']} "
                          "bootstrap resamples over seeds; the analysis of stage B"],
             ["Host", "one VM, 4 vCPUs shared by all containers"],
             ["Raw results", "~/vnap-sweeps/joint-stage-c on the host: frontier.txt, frontier.json, "
                             "frontier-v12-spread.svg, sweep.json, one directory per run (stage B's runs hard-linked)"]],
          [0.18, 0.82]),
         ("h1", "1. Purpose"),
         ("p", "Every silent period of stages A and B is 3 s or longer. Lefevre et al. (IEEE VNC 2013) found that "
               "intersection collision avoidance needs silence under about 2 s, and the policy stage B supports, the "
               "2-vehicle mix zone with 3–13 s, goes silent where vehicles meet. Stage C asks whether a silence short "
               "enough for collision avoidance still brings tracking to the guessing level (C1), and gives tracking and "
               "cost against the length of the silence rather than for one range."),
         ("h1", "2. Method"),
         ("bullet", "Measures, attackers, frontier rule, hard limit and precision rule as in stage B (PRD 10.9.6, "
                    "10.9.11). Tracking success: correct links over pseudonym changes made, for the stronger attacker. "
                    "Stale share: the share of time a vehicle's latest CAM is older than 1 s. Conflict exposure share: "
                    "of the time two vehicles' footprints would meet within 4 s, the share in which the first vehicle's "
                    "information about the other was stale or showed no conflict."),
         ("bullet", f"One condition, 12 vehicles at spread speeds, the only one of stage B with {fj['min_encounters']} or "
                    f"more encounters per cell; here every cell has {c['encounters_min']} or more, so the frontier is on "
                    "all three measures."),
         ("bullet", "C1, C2 and C4 are tested paired by seed: the 95 % bootstrap interval of the mean difference over "
                    "the 12 seeds; beyond chance when it excludes 0. C1 asks that A0 not be above the guessing attacker "
                    "beyond chance; C2 that it be above it beyond chance; C4 that the conflict exposure share with "
                    "0.5–1 s not differ from that without silence beyond chance."),
         ("bullet", "Silent periods are drawn uniformly in their range; their means are 0.75, 1.5, 2.5, 8 and 9 s. A "
                    "station ends its silence at its first frame after the drawn length, a median 0.15 s later; gaps "
                    "are judged against the silence as logged."),
         ("h1", "3. Results"),
         ("h2", "3.1 The frontier")]

    rows = []
    for trig, _ in TRIGGERS:
        for sil, _, _ in SILENCES:
            p = cell(trig, sil)
            if p not in by:
                continue
            q = by[p]
            rows.append([short(p) + (" *" if p in on else ""), "new" if p in NEW else "stage B",
                         q["strongest"].replace("guess", "guessing"), ci(q["tracking_success"]),
                         f"{q['by_attacker']['A0']['mean']:.2f}", f"{q['by_attacker']['guess']['mean']:.2f}",
                         ci(q["safety"]["stale share"], 100, 1), ci(q["safety"]["conflict exposure share"], 100, 1),
                         "ok" if q["within_limit"] else f"{q['warnings_unexplained']} unexplained"])
    base = c["baseline"]
    rows.append(["baseline", "stage B", "-", "-", "-", "-", ci(base["safety"]["stale share"], 100, 1),
                 ci(base["safety"]["conflict exposure share"], 100, 1), "ok"])
    b.append(("table", ["Policy", "Runs", "Strongest", "Tracking success", "A0", "Guessing", "Stale share %",
                        "Conflict exposure share %", "Warnings"], rows,
              [0.16, 0.07, 0.08, 0.15, 0.06, 0.08, 0.12, 0.17, 0.08]))
    b.append(("p", "Mean [95 % interval] over 12 seeds; * on the primary frontier (tracking success, stale share and "
                   "conflict exposure share). Warnings: ok when every lost or late warning is explained by its sender's "
                   "silent periods (the hard limit); every policy is within it."))
    b.append(("bullet", "On the frontier: periodic changes every 30 s without silence, and the 2-vehicle mix zone "
                        "without silence and with 1–2, 2–3, 3–13 and 6–12 s. Each longer silence in the mix zone tracks "
                        "less than the next shorter one beyond chance, at more stale time and conflict exposure beyond "
                        "chance, so none dominates another."))
    b.append(("bullet", "The mix zone with 0.5–1 s is off it: periodic changes without silence track no more (0.73 "
                        "against 0.73) with no stale time and less exposure, beyond chance. Periodic changes with silence are on no "
                        "primary frontier: at each short silence the mix zone tracks less beyond chance at a lower stale "
                        "share, at the same exposure share (1–2 and 2–3 s) or 0.5 points more (0.5–1 s)."))
    b.append(("bullet", "Periodic changes with 0.5–1 s track more than without silence, beyond chance (0.80 against "
                        "0.73, paired difference +0.075 [+0.040, +0.105]), and A0 follows a vehicle longer (523 against "
                        "413 s at most). The cause was not examined."))

    b.append(("h2", "3.2 Tracking and cost against the length of the silence"))
    rows = []
    for trig, name in TRIGGERS:
        for sil, label_, mean_s in SILENCES:
            p = cell(trig, sil)
            if p not in by:
                continue
            q = by[p]
            both, lost = warn.get(p, (0.0, 0.0))
            rows.append([name, label_, f"{mean_s:g}", f"{q['by_attacker']['A0']['mean']:.2f}",
                         f"{q['by_attacker']['guess']['mean']:.2f}", f"{q['safety']['stale share']['mean'] * 100:.1f}",
                         f"{stale_per_change(p):.2f}", f"{q['safety']['conflict exposure share']['mean'] * 100:.1f}",
                         f"{both * 100:.1f} / {lost * 100:.1f}", f"{q['secondary']['conflict_missed']['mean']:.1f}",
                         f"{q['secondary']['pos_error_m_p95_extended']['mean']:.1f}"])
    b.append(("table", ["Trigger", "Silence", "Mean s", "A0", "Guessing", "Stale %", "Stale s per change", "Exposure %",
                        "Warnings lost or late / lost %", "Conflicts missed", "Position error p95, m"], rows,
              [0.13, 0.08, 0.06, 0.06, 0.08, 0.07, 0.1, 0.09, 0.13, 0.09, 0.11]))
    b.append(("p", "Means over 12 seeds. Stale s per change: the slope of the stale share against the change rate, "
                   "over the seeds. Warnings: (warning, receiver) pairs after start-up, before the end of the run and "
                   "outside outages; late means the first copy missed. Conflicts missed: conflicts that lay entirely in "
                   "stale time. Position error: the 95th percentile of a neighbour's extrapolated error."))
    b.append(("bullet", "In the mix zone the guessing level is not fixed: it rises as the silence shortens, 0.22 and "
                        "0.27 at 6–12 and 3–13 s, 0.55 at 2–3 s, 0.63 at 1–2 s, 0.71 at 0.5–1 s and 0.76 without "
                        "silence, because fewer of the vehicles changing together are silent at the same moment. With "
                        "periodic changes all 12 vehicles change at once and it stays at 0.08 to 0.09."))
    b.append(("bullet", "A0 falls with silence in both triggers, but in the mix zone much faster: 0.75, 0.73, 0.62, "
                        "0.39 from none to 2–3 s, against 0.73, 0.80, 0.69, 0.57 with periodic changes. From 2–3 s A0 "
                        "is below the guessing attacker in the mix zone, which then sets the tracking success."))
    b.append(("bullet", "Up to 2–3 s the cost is small: stale share 0.4 to 6.2 %, no warning lost (late only, 1.0 to "
                        "8.6 %), no conflict missed but 0.2 a run in the mix zone with 2–3 s, a neighbour's position "
                        "within 7 m. From 3–13 s it jumps: 10.8 to 24.1 % stale, 1.1 to 3.1 % of warnings lost, 3 to 5 "
                        "conflicts missed a run, 68 to 78 m."))
    b.append(("bullet", "The conflict exposure share grows with the silence in step for both triggers: from 15.4 to "
                        "15.6 % without silence to 15.8 to 16.3, 17.7 to 18.5 and 20.8 to 21.9 % at 0.5–1, 1–2 and 2–3 "
                        "s, against 33.9 to 35.5 % from 3–13 s."))

    b.append(("h2", "3.3 Hypotheses"))
    m05, m12 = cell("mixzone-min2", "0.5-1"), cell("mixzone-min2", "1-2")
    p_short = [cell("periodic-30", s) for s in ("0.5-1", "1-2", "2-3")]
    c4 = {trig: paired(seed(cell(trig, "0.5-1"), "conflict_exposure_share"), seed(cell(trig, "none"), "conflict_exposure_share"),
                       f"{trig}/c4") for trig, _ in TRIGGERS}
    c3 = lambda sil: [stale_per_change(cell(trig, sil)) for trig, _ in TRIGGERS]   # noqa: E731
    b.append(("table", ["Id", "Result", "Numbers"], [
        ["C1: the 2-vehicle mix zone with 0.5–1 s and with 1–2 s tracks at the guessing level",
         "supported at 1–2 s, not at 0.5–1 s",
         f"A0 less guessing, paired: {fmt(a0_guess[m12])} at 1–2 s (A0 {by[m12]['by_attacker']['A0']['mean']:.2f}, "
         f"guessing {by[m12]['by_attacker']['guess']['mean']:.2f}); {fmt(a0_guess[m05])} at 0.5–1 s, beyond chance. "
         "But the guessing level at 1–2 s is 0.63, against 0.27 at 3–13 s; without silence the zone meets C1 too "
         f"({fmt(a0_guess[cell('mixzone-min2', 'none')])}, guessing 0.76)"],
        ["C2: periodic changes every 30 s with silences up to 3 s track above the guessing level", "supported",
         "A0 less guessing, paired: " + "; ".join(f"{fmt(a0_guess[p])} at {short(p).split(', ')[1]}" for p in p_short)
         + ". A short silence leaves A0 at 0.57 to 0.80 though all 12 vehicles change together"],
        ["C3: stale time per change is the silent period less 1 s, and about 0 below 1 s", "not supported as stated",
         f"{min(c3('0.5-1')):.2f} to {max(c3('0.5-1')):.2f} s per change at 0.5–1 s (mean 0.75), "
         f"{min(c3('1-2')):.2f} to {max(c3('1-2')):.2f} at 1–2 s (1.5), {min(c3('2-3')):.2f} to {max(c3('2-3')):.2f} "
         f"at 2–3 s (2.5), {min(c3('3-13')):.2f} to {max(c3('3-13')):.2f} at 3–13 s (8): the silent period less 0.5 to "
         "0.8 s. The reception gap is the silence plus about 0.4 s (1151, 1913 and 2908 ms with periodic changes), "
         "the stale time the gap less the 1 s threshold, so even 0.5–1 s leaves stale time"],
        ["C4: for both triggers the conflict exposure share with 0.5–1 s is no different from no silence",
         "not supported; the difference is small",
         f"0.5–1 s less none, paired: {fmt(c4['mixzone-min2'], 100, 1)} points in the mix zone, "
         f"{fmt(c4['periodic-30'], 100, 1)} with periodic changes, both beyond chance"]], [0.27, 0.18, 0.55]))

    b.append(("h2", "3.4 The decision rule"))
    m12_313 = {k: paired(seed(m12, k), seed(cell("mixzone-min2", "3-13"), k), f"{k}/1-2-3-13")
               for k in ("strongest", "stale_share", "conflict_exposure_share")}
    b.append(("p", "Fixed before the runs (PRD 10.9.13): if a 2-vehicle mix zone cell with a silence under 2 s meets C1 "
                   "and is on the primary frontier, the shortest such silence replaces 3–13 s as the policy the results "
                   "support; otherwise 3–13 s stands. Either way the whole curve is reported."))
    b.append(("bullet", "As fixed, the rule is met. The mix zone with 1–2 s meets C1 and is on the primary frontier; "
                        "with 0.5–1 s it meets neither. By the rule, the 2-vehicle mix zone with 1–2 s replaces 3–13 s."))
    b.append(("bullet", "The rule did not foresee what C1 would measure. It took the guessing level as the level of "
                        "protection stages A and B found (0.22 to 0.27 at this condition); it is not fixed, and at 1–2 s "
                        "it is 0.63. Against 3–13 s, 1–2 s tracks "
                        f"{fmt(m12_313['strongest'], 1, 2)} more, with a stale share "
                        f"{fmt(neg(m12_313['stale_share']), 100, 1)} points and a conflict exposure share "
                        f"{fmt(neg(m12_313['conflict_exposure_share']), 100, 1)} points lower: an attacker follows about five changes in eight instead of one in four, for an eighth of "
                        "the stale time and a sixth of the added exposure."))
    b.append(("bullet", "So the result answers the question of 10.9.13 the other way from the rule's outcome: a silence "
                        "short enough for collision avoidance did not protect at the crossing as 3–13 s did; it protected "
                        "a little (0.63 against 0.76 without silence) at a small cost. The rule's outcome is reported as "
                        "fixed."))
    b.append(("bullet", "Decided after the results (2026-12-06), not part of the plan: the results support no single "
                        "policy. What they give is the curve of 3.2, the trade-off between privacy and safety along the "
                        "length of the silence; the rule's outcome and why C1 was met are reported beside it, and the "
                        "choice of a point on the curve is left to how a deployer weighs the two."))

    b.append(("h2", "3.5 Sensitivity"))
    rows = []
    for trig, _ in TRIGGERS:
        for sil, _, _ in SILENCES:
            p = cell(trig, sil)
            if p in by:
                fr = c["frontier"]
                n = sum(1 for s in SETTINGS if s in fr and p in fr[s])
                rows.append([short(p), f"{n} of {sum(1 for s in SETTINGS if s in fr)}",
                             ", ".join(s for s in SETTINGS if s in fr and p in fr[s]) or "-"])
    b.append(("table", ["Policy", "Frontiers", "Which"], rows, [0.22, 0.1, 0.68]))
    b.append(("bullet", "The frontier is the same under the TTC thresholds of 3 and 5 s, a staleness threshold of 2 s, "
                        "each safety measure alone and A0 alone. At a staleness threshold of 0.5 s the mix zone without "
                        "silence leaves it."))
    b.append(("bullet", "Against the guessing attacker alone the frontier is periodic changes without silence and with "
                        "0.5–1 s, as in stage B only periodic policies."))

    b.append(("h2", "3.6 Precision and the runs"))
    b.append(("bullet", "Precision: every frontier policy is within the targets on all three measures at 12 seeds, so "
                        f"no seeds were added; the most any cell needs is {c['seeds_needed']} (the mix zone with 3–13 "
                        "and 6–12 s, on the conflict exposure share)."))
    b.append(("bullet", f"New runs: {t['runs']}, none failed or repeated. CPU samples at most {t['cpu_gap_max']:.2f} s "
                        f"apart (no host pauses), {t['changes']:,} changes, {t['at_end_changes']} cut off by the end of a "
                        f"run, no warning beyond the hard limit."))
    b.append(("bullet", f"One unexplained reception gap in {t['changes']:,} changes: the mix zone without silence, seed "
                        "706, a vehicle silent 1.14 s, 0.34 s more than its CAM intervals allow. Its ID change took 176 "
                        "ms (6 ms on average in that run) and its signing slowed in that second, at a change synchronized with "
                        "another vehicle: a stall on the shared host, not a silence. No warning was affected."))
    b.append(("bullet", f"Outages: {t['outages']} in {t['outage_runs']} new runs, all in the mix zone with 1–2 s (seeds "
                        "704 and 707): stretches of 10 to 30 s in which a station's log was stamped late, each with NVMe "
                        "timeouts in the kernel log at the time. Left out of every measure. With stage B's, every "
                        "stamped-late log of stages B and C fell in a mix zone or dynamic zone run; the kernel logged "
                        "NVMe timeouts at 92 moments during stage C's runs, so most disk stalls leave no outage."))

    b.append(("h2", "3.7 Other findings"))
    every = t["verify_failed"] + t["verify_startup"]
    b.append(("bullet", f"Verification failures in the new runs: {every} of {t['received']:,} receptions "
                        f"({every / t['received'] * 1e6:.0f} per million), {t['verify_startup']} of them in a receiver's "
                        "first 2 s on the air: the same two kinds as in stages A and B. They touch no measure."))
    b.append(("bullet", f"Warnings with the old stationId: none in {t['denm_triggers']:,} warnings."))
    b.append(("bullet", "Stage B's cells reproduce what stage B reported for them: the same runs, analysed with the "
                        "same version."))

    b += [("h1", "4. Conclusion"),
          ("p", "At 12 vehicles with spread speeds, tracking falls steadily as the silence in the 2-vehicle mix zone "
                "grows: 0.76 without silence, 0.73 at 0.5–1 s, 0.63 at 1–2 s, 0.55 at 2–3 s, 0.27 at 3–13 s and 0.22 at "
                "6–12 s. Its costs grow too, slowly up to 3 s and then steeply: in the mix zone a silence under 2 s costs at most 1.4 % "
                "stale time and 3 points of conflict exposure share, loses no warning and misses no conflict; 3–13 s "
                "costs 10.8 % and 18 points, and misses 4 conflicts a run. Periodic changes every 30 s with a short "
                "silence protect little (A0 0.57 to 0.80) and are dominated by the mix zone at each silence. Under the "
                "decision rule fixed beforehand, the 2-vehicle mix zone with 1–2 s would replace 3–13 s, because it meets "
                "C1 and is on the frontier; but C1 was met because the guessing level itself rose to 0.63, not because the "
                "silence protected as 3–13 s does. A silence short enough for collision avoidance buys some privacy at "
                "the crossing, not the privacy of a longer one: the conflict Lefevre et al. describe holds here, as a "
                "curve rather than a cliff. The results therefore support no single silence (decided after the "
                "results): they give the curve, on which a deployer chooses."),
          ("h1", "5. Limitations"),
          ("bullet", "One condition: 12 vehicles at spread speeds, one crossing, 10-minute runs. Stage B showed that "
                     "fewer vehicles protect less, so the curve is likely higher at 4 and 8."),
          ("bullet", "The guessing attacker defines chance as a random pick among the tracks silent at a new "
                     "pseudonym; with short silences few are, and it is the strongest attacker in the mix zone from "
                     "1–2 s. A stronger attacker would raise the curve."),
          ("bullet", "Lossless link: warnings are lost only to silence and host stalls. With radio losses a short "
                     "silence may matter more or less than here."),
          ("bullet", "60 of the 144 runs are stage B's, run 3 to 4 days earlier on the same host and image."),
          ("bullet", "The limits of PRD 10.9.8 apply: these are comparisons within the simulation, not recommendations "
                     "to manufacturers."),
          ("h1", "6. Recommendations"),
          ("number", "Present the result as the curve of 3.2, tracking, stale share and conflict exposure share against "
                     "the mean silence for both triggers, and recommend no single policy; say that this was decided after "
                     "the results. It answers the criticism that 3–13 s is too long for collision avoidance directly: "
                     "shorter silences are cheaper and protect less."),
          ("number", "Report the decision rule's outcome as fixed (the 2-vehicle mix zone with 1–2 s) beside the curve, "
                     "with the reason C1 was met and the comparison with 3–13 s."),
          ("number", "Do not use periodic changes with a silence under 3 s for privacy: they leave A0 at 0.57 to 0.80."),
          ("number", "Examine why periodic changes with 0.5–1 s track more than without silence (0.80 against 0.73)."),
          ("number", "Find why the host's disk stalls show as outages only in mix zone and dynamic zone runs, before "
                     "the next sweep.")]
    write_docx(b, out, title="Privacy against Safety, Stage C: Test Summary")
    print(f"{out}: {fj['runs']} runs")


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or not os.path.isfile(os.path.join(sys.argv[1], "frontier.json")):
        sys.exit(__doc__)
    main(*sys.argv[1:])

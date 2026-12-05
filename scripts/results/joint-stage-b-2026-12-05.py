#!/usr/bin/env python3
"""Write results/joint-stage-b-2026-12-05.docx, the test summary of stage B of the joint experiment (PRD 10.9.12),
from the sweep's runs.

  scripts/results/joint-stage-b-2026-12-05.py ~/vnap-sweeps/joint-stage-b ~/vnap-sweeps/joint-stage-a2 [out.docx]

The tables come from the sweep (frontier.json from `vnapctl frontier DIR`, sweep.json from `vnapctl sweep DIR
--analyse`) and from each run's overhead.json; the comparison with stage A from the second stage A's
frontier.json. The text states what they showed on 2026-12-05. Rerunning it on another sweep gives that
sweep's tables under this sweep's text, so copy it for a new summary.
"""

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "service"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "results"))

from vnapapi.report import write_docx  # noqa: E402

OUT = os.path.join(ROOT, "results", "joint-stage-b-2026-12-05.docx")
CONDITIONS = ["v4-equal", "v4-spread", "v8-equal", "v8-spread", "v12-equal", "v12-spread"]
POLICIES = ["trigger-periodic-30_silence-none", "trigger-periodic-30_silence-3-13", "trigger-mixzone-min2_silence-3-13",
            "trigger-mixzone-min2_silence-6-12", "trigger-dynamic_silence-6-12"]
SHORT = {"trigger-periodic-30_silence-none": "periodic 30 s, none", "trigger-periodic-30_silence-3-13": "periodic 30 s, 3–13 s",
         "trigger-mixzone-min2_silence-3-13": "mix zone, 3–13 s", "trigger-mixzone-min2_silence-6-12": "mix zone, 6–12 s",
         "trigger-dynamic_silence-6-12": "dynamic zone, 6–12 s"}
SETTINGS = ["primary", "TTC 3 s", "TTC 5 s", "stale 0.5 s", "stale 2.0 s", "tracking and stale share",
            "tracking and conflict exposure share", "attacker A0", "attacker guess"]


def label(condition):
    """'v12-spread' -> '12, spread'."""
    vehicles, speeds = condition[1:].split("-")
    return f"{vehicles}, {speeds}"


def ci(sp, scale=1.0, digits=2):
    if not sp:
        return "-"
    return f"{sp['mean'] * scale:.{digits}f} [{sp['lo'] * scale:.{digits}f}, {sp['hi'] * scale:.{digits}f}]"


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


def totals(sweep_dir):
    t = {"runs": 0, "changes": 0, "received": 0, "verify_failed": 0, "verify_startup": 0, "baseline_verify_failed": 0,
         "gaps_unexplained": 0, "at_end_changes": 0, "denm_triggers": 0, "denm_id_leaks": 0, "outages": 0,
         "outage_runs": 0, "outage_runs_periodic": 0, "cpu_gap_max": 0.0}
    for path in glob.glob(os.path.join(sweep_dir, "*", "*", "seed-*", "overhead.json")):
        with open(path) as f:
            o = json.load(f)
        s = o["summary"]
        t["runs"] += 1
        t["changes"] += s.get("changes") or 0
        t["received"] += sum(r["received"] for r in o["verification"]["receivers"])
        t["verify_failed"] += s.get("verify_failed") or 0
        t["verify_startup"] += s.get("verify_failed_startup") or 0
        if "/baseline/" in path:
            t["baseline_verify_failed"] += (s.get("verify_failed") or 0) + (s.get("verify_failed_startup") or 0)
        t["gaps_unexplained"] += s.get("unexplained") or 0
        t["at_end_changes"] += s.get("at_end_changes") or 0
        t["denm_triggers"] += o["warnings"]["triggers"]
        t["denm_id_leaks"] += s.get("denm_id_leaks") or 0
        t["outages"] += len(o.get("outages") or [])
        if o.get("outages"):
            t["outage_runs"] += 1
            t["outage_runs_periodic"] += 1 if ("/baseline/" in path or "periodic" in path) else 0
        t["cpu_gap_max"] = max(t["cpu_gap_max"], ((o.get("cpu") or {}).get("settings") or {}).get("gap_s_max") or 0.0)
    return t


def main(sweep_dir, stage_a_dir, out=OUT):
    with open(os.path.join(sweep_dir, "frontier.json")) as f:
        fj = json.load(f)
    conds = {c["condition"]: c for c in fj["conditions"]}
    by = {g: {p["policy"]: p for p in c["policies"]} for g, c in conds.items()}
    with open(os.path.join(sweep_dir, "sweep.json")) as f:
        slopes = {g["group"]: {s["series"].get("cell"): s["measures"] for s in g["slopes"]} for g in json.load(f)["groups"]}
    with open(os.path.join(stage_a_dir, "frontier.json")) as f:
        stage_a = {p["policy"]: p for p in json.load(f)["conditions"][0]["policies"]}
    warn = {g: warnings_by_cell(sweep_dir, g) for g in CONDITIONS}
    t = totals(sweep_dir)
    versions = sorted({v for c in fj["conditions"] for v in c["versions"]})
    tr = lambda g, p: by[g][p]["tracking_success"]["mean"]   # noqa: E731
    stale = lambda g, p: by[g][p]["safety"]["stale share"]["mean"] * 100   # noqa: E731

    b = [("title", "Privacy against Safety, Stage B: Test Summary"),
         ("subtitle", "Phase 7 of the overhead design (PRD 10.9), stage B of the joint experiment (10.9.12): 5 pseudonym-"
                      "change policies and a baseline at 4, 8 and 12 vehicles with equal and spread speeds, on tracking "
                      "success, stale share and conflict exposure share"),
         ("table", ["Item", "Value"], [
             ["Date", f"2026-12-01 to 2026-12-05, {fj['runs']} runs of 10 minutes, one at a time"],
             ["Plan", "sim/sweeps/joint-stage-b.toml (vnapctl sweep), fixed in PRD 10.9.11 before the first run; seeds 701 "
                      "to 712; the same seed drives the same paths in every cell of a condition"],
             ["Conditions", "crossing (4 vehicles), crossing-8, crossing-12, each with all vehicles at 36 km/h (equal) and "
                            "with speeds spread evenly from 30 to 50 km/h (spread); lanes, turn arcs, random turns, random "
                            "start points; an RSU; the run's own PKI with refill; the warning probe"],
             ["Policies", "chosen from stage A by criteria fixed before stage B (PRD 10.9.11): periodic changes every 30 s "
                          "without silence (the reference) and with 3–13 s; the mix zone with at least 2 vehicles with "
                          "3–13 s and 6–12 s; the dynamic mix zone with 6–12 s; and the baseline without changes"],
             ["Image", "vnap:r2-p22, as stage A"],
             ["Attackers", "A0 (link window 15 s, timing and position) and the guessing attacker, replayed on the same frames; "
                           "a policy is scored against the stronger of the two"],
             ["Analysis", f"vnapctl frontier, overhead.json version {', '.join(str(v) for v in versions)}; 95 % intervals "
                          f"from {fj['bootstrap']} bootstrap resamples over seeds; the analysis of the second stage A"],
             ["Host", "one VM, 4 vCPUs shared by all containers"],
             ["Raw results", "~/vnap-sweeps/joint-stage-b on the host: frontier.txt, frontier.json, frontier-<condition>.svg, "
                             "sweep.json, one directory per run"]], [0.18, 0.82]),
         ("h1", "1. Purpose"),
         ("p", "Stage A screened 15 pseudonym-change policies at one condition, 12 vehicles at spread speeds. Stage B "
               "takes 5 of them to 4, 8 and 12 vehicles with equal and spread speeds, and asks whether the policies that "
               "no other beats on both privacy and safety (the frontier) are the same at every density (H5). If they are, "
               "one recommendation can hold across densities; if not, it must say where it holds."),
         ("p", "The 5 policies were chosen for what a deployer could use: policies stale more than half the time were "
               "left out (periodic changes every 10 s with silence), every change trigger is tested, and within a trigger "
               "the policy on the most sensitivity frontiers. Periodic changes every 30 s with 3–13 s, behind the "
               "2-vehicle mix zone at 12 vehicles, are in to show whether the zone keeps that lead where fewer vehicles "
               "meet."),
         ("h1", "2. Method"),
         ("bullet", "Measures, attackers, frontier rule, hard limit and precision rule as in the second stage A (PRD "
                    "10.9.6, 10.9.11). Tracking success: correct links over pseudonym changes made, for the stronger "
                    "attacker. Stale share: the share of time a vehicle's latest CAM is older than 1 s. Conflict exposure "
                    "share: of the time two vehicles' footprints would meet within 4 s, the share in which the first "
                    "vehicle's information about the other was stale or showed no conflict."),
         ("bullet", "Frontier per condition: a policy is dominated if another is better beyond chance on at least one "
                    "measure and worse beyond chance on none (95 % bootstrap interval of the paired difference excludes "
                    f"0). The conflict exposure share counts only where every cell has {fj['min_encounters']} or more "
                    "encounters after the first 30 s; otherwise the frontier is on tracking success and stale share, and "
                    "the share is reported."),
         ("bullet", "Precision, fixed before the runs: 6 seeds more for every cell, once, if a frontier policy's interval "
                    "is wider than ± 0.1 on tracking success, ± 0.02 on the stale share or ± 0.05 on the conflict "
                    "exposure share, where these are in the frontier."),
         ("h1", "3. Results"),
         ("h2", "3.1 The frontier per condition")]

    rows = []
    for g in CONDITIONS:
        c = conds[g]
        on = c["frontier"]["primary"]
        rows.append([label(g), "three" if c["share_in_frontier"] else "tracking and stale share",
                     str(c["encounters_min"]), "; ".join(SHORT[p] for p in POLICIES if p in on)])
    b.append(("table", ["Vehicles, speeds", "Frontier on", "Fewest encounters", "On the frontier"], rows,
              [0.14, 0.2, 0.12, 0.54]))
    b.append(("p", "Fewest encounters: in any cell of the condition, after the first 30 s. Only 12 vehicles at spread "
                   "speeds reach 200; with equal speeds the vehicles meet less often (168 at 12 vehicles), so the "
                   "conflict exposure share is in one frontier of six."))
    b.append(("bullet", "Periodic changes every 30 s without silence and the 2-vehicle mix zone with 3–13 s are on the "
                        "frontier in every condition: the two ends of the trade-off do not depend on density or speeds."))
    b.append(("bullet", "The 2-vehicle mix zone with 6–12 s joins from 8 vehicles. There it tracks less than with 3–13 s "
                        "beyond chance (e.g. 0.29 against 0.32 at 8 vehicles, spread) at 1.4 to 1.7 points more stale "
                        "share. At 4 vehicles its tracking is no lower (0.44 against 0.45 and 0.46) and the 3–13 s zone "
                        "dominates it."))
    b.append(("bullet", f"The dynamic mix zone is on the frontier only at 8 vehicles with equal speeds, where it tracks "
                        f"{tr('v8-equal', 'trigger-dynamic_silence-6-12'):.2f} against "
                        f"{tr('v8-equal', 'trigger-mixzone-min2_silence-6-12'):.2f} for the fixed zone with 6–12 s, at twice "
                        f"its stale share ({stale('v8-equal', 'trigger-dynamic_silence-6-12'):.1f} against "
                        f"{stale('v8-equal', 'trigger-mixzone-min2_silence-6-12'):.1f} %). Elsewhere its tracking is no "
                        "lower than the fixed zone's beyond chance, and its stale share always about twice."))
    b.append(("bullet", "Periodic changes every 30 s with 3–13 s are on no primary frontier. The 2-vehicle mix zone with "
                        "the same silence dominates them in every condition: it tracks less (beyond chance everywhere but "
                        "12 vehicles at spread speeds, 0.27 against 0.28) at a third to a half of the stale share (7.5 to "
                        "10.8 against 24.1 to 24.6 %), and where the conflict exposure share counts it is no different "
                        "(33.9 against 35.0 %). The mix zone keeps its stage A lead at 4 and 8 vehicles."))

    b.append(("h2", "3.2 All policies"))
    rows = []
    for g in CONDITIONS:
        on = set(conds[g]["frontier"]["primary"])
        for p in POLICIES:
            q = by[g][p]
            rows.append([label(g), SHORT[p] + (" *" if p in on else ""), q["strongest"].replace("guess", "guessing"),
                         ci(q["tracking_success"]), f"{q['by_attacker']['A0']['mean']:.2f}",
                         f"{q['by_attacker']['guess']['mean']:.2f}", ci(q["safety"]["stale share"], 100, 1),
                         ci(q["safety"]["conflict exposure share"], 100, 1),
                         "ok" if q["within_limit"] else f"{q['warnings_unexplained']} unexplained"])
        base = conds[g]["baseline"]
        rows.append([label(g), "baseline", "-", "-", "-", "-", ci(base["safety"]["stale share"], 100, 1),
                     ci(base["safety"]["conflict exposure share"], 100, 1), "ok"])
    b.append(("table", ["Vehicles, speeds", "Policy", "Strongest", "Tracking success", "A0", "Guessing", "Stale share %",
                        "Conflict exposure share %", "Warnings"],
              rows, [0.1, 0.16, 0.08, 0.14, 0.06, 0.08, 0.12, 0.14, 0.08]))
    b.append(("p", "Mean [95 % interval] over 12 seeds; * on the frontier. The conflict exposure share is in the frontier "
                   "only at 12 vehicles with spread speeds; elsewhere its intervals are wide (up to ± 18 points at 4 "
                   "vehicles). Warnings: ok when every lost or late warning is explained by its sender's silent periods "
                   "(the hard limit); every policy is within it in every condition."))

    b.append(("h2", "3.3 Sensitivity"))
    rows = []
    for p in POLICIES:
        cells = []
        for g in CONDITIONS:
            fr = conds[g]["frontier"]
            settings = [s for s in SETTINGS if s in fr]
            cells.append(f"{sum(1 for s in settings if p in fr[s])} of {len(settings)}")
        rows.append([SHORT[p]] + cells)
    b.append(("table", ["Policy"] + [label(g) for g in CONDITIONS], rows, [0.22] + [0.13] * len(CONDITIONS)))
    b.append(("p", "The number of frontiers of PRD 10.9.6 a policy is on. Where the conflict exposure share is not in "
                   "the frontier, its threshold variants are not computed: the frontiers are the primary one, tracking "
                   "with each safety measure alone, and each attacker alone."))
    b.append(("bullet", "Against the guessing attacker alone the frontier is the two periodic policies in every condition "
                        "but 4 vehicles with equal speeds: all vehicles change together, so a guess is right about 1 time "
                        "in 4 at 4 vehicles and 1 in 12 at 12, against about 1 in 2 to 1 in 4 in the mix zones. This is "
                        "the only frontier periodic changes with silence are on."))
    b.append(("bullet", "On tracking and the conflict exposure share alone the dynamic zone joins in four conditions, all "
                        "where that share has too few encounters to count; at 12 vehicles with spread speeds, where it "
                        "counts, the dynamic zone's share is higher than the fixed zone's beyond chance (40.6 against 35.5 %)."))
    b.append(("bullet", "At 12 vehicles with spread speeds the frontier is the same under every threshold (TTC 3 and 5 s, "
                        "staleness 0.5 and 2 s) and on each safety measure alone."))

    b.append(("h2", "3.4 Density and speeds"))
    rows = []
    for p in POLICIES:
        rows.append([SHORT[p]] + [f"{tr(g, p):.2f}" for g in CONDITIONS]
                    + [f"{stale('v4-spread', p):.1f} / {stale('v8-spread', p):.1f} / {stale('v12-spread', p):.1f}"])
    b.append(("table", ["Policy"] + [label(g) for g in CONDITIONS] + ["Stale % at 4 / 8 / 12, spread"], rows,
              [0.2] + [0.09] * len(CONDITIONS) + [0.26]))
    b.append(("p", "Tracking success against the stronger attacker, means over 12 seeds."))
    b.append(("bullet", "More vehicles protect better: every policy with silence tracks less at 8 and 12 vehicles than at "
                        "4, because more vehicles are silent at once and each new pseudonym has more candidates. The "
                        "2-vehicle mix zone with 3–13 s falls from 0.45 and 0.46 at 4 vehicles to 0.27 at 12, periodic "
                        "changes every 30 s with 3–13 s from 0.55 and 0.60 to 0.32 and 0.28. Without silence a change protects little at any density "
                        "(0.73 to 0.76)."))
    b.append(("bullet", "At 4 vehicles even the best policy is followed almost half the time: the mix zones track at the "
                        "guessing level, which is 0.44 to 0.47 when two or three vehicles are silent together."))
    b.append(("bullet", "The mix zones' stale share grows with density (7.5 to 12.5 %), as more vehicles meet at the "
                        "crossing and trigger the zone (5.8 to 6.4 changes per vehicle in 10 minutes at 4 vehicles, 8.7 to "
                        "9.2 at 12). The periodic policies' does not (24.1 to 24.6 %)."))
    b.append(("bullet", "Equal speeds did not favour the defender in the mix zone, as the design expected: there tracking "
                        "at equal speeds was the same or up to 0.04 higher (2-vehicle zone, 3–13 s, at 8 vehicles: 0.36 "
                        "against 0.32). Across all policies the differences go both ways, at most 0.05, and the frontier differs between the speeds only at 8 vehicles, by the dynamic "
                        "zone. With equal speeds the vehicles meet less often (22, 96 and 168 encounters per cell at 4, 8 "
                        "and 12 vehicles, against 26, 146 and 350) and the baseline's conflict exposure share is higher "
                        "(24, 20 and 18 % against 18, 16 and 15 %)."))

    b.append(("h2", "3.5 Safety and warnings"))
    rows = []
    for g in CONDITIONS:
        for p in POLICIES[1:]:
            sec = by[g][p]["secondary"]
            both, lost = warn[g].get(p, (None, None))
            rows.append([label(g), SHORT[p], f"{stale(g, p):.1f} %", "-" if both is None else f"{both * 100:.1f} %",
                         "-" if lost is None else f"{lost * 100:.1f} %", f"{sec['conflict_missed']['mean']:.1f}",
                         f"{sec['delivery_ratio']['mean']:.2f}"])
    b.append(("table", ["Vehicles, speeds", "Policy (with silence)", "Stale share", "Warnings lost or late", "Warnings lost",
                        "Conflicts missed", "Delivery ratio"], rows, [0.13, 0.22, 0.12, 0.15, 0.12, 0.13, 0.13]))
    b.append(("p", "Per run, means over the seeds. Warnings: (warning, receiver) pairs after start-up, before the end of "
                   "the run and outside outages; late means the first copy missed. Conflicts missed: conflicts that lay "
                   "entirely in stale time. Delivery ratio: CAMs received against those expected, counting gaps longer "
                   "than 1 s. Without silence no warning is lost and no conflict missed."))
    b.append(("bullet", "Warnings lost or late follow the stale share (H3): 8 to 14 % in the fixed mix zones, 17 to 26 % "
                        "in the dynamic zone, 26 to 27 % with periodic changes. Lost outright: 0.6 to 3.1 %; the copies "
                        "every second carry a warning over most silences."))
    b.append(("bullet", "The mix zone's silence is where the vehicles meet: at 12 vehicles with spread speeds the 2-vehicle "
                        "zone misses more conflicts (4.1 and 5.2 a run) than periodic changes every 30 s with the same "
                        "silence (3.1) at under half their stale share."))

    b.append(("h2", "3.6 Stage A repeated"))
    rows = []
    for p in POLICIES:
        a, q = stage_a[p], by["v12-spread"][p]
        rows.append([SHORT[p], ci(a["tracking_success"]), ci(q["tracking_success"]), ci(a["safety"]["stale share"], 100, 1),
                     ci(q["safety"]["stale share"], 100, 1), ci(a["safety"]["conflict exposure share"], 100, 1),
                     ci(q["safety"]["conflict exposure share"], 100, 1)])
    b.append(("table", ["Policy", "Tracking, stage A", "Tracking, stage B", "Stale %, A", "Stale %, B", "Exposure %, A",
                        "Exposure %, B"], rows, [0.2, 0.14, 0.14, 0.13, 0.13, 0.13, 0.13]))
    b.append(("p", "12 vehicles at spread speeds in both: stage A with seeds 501 to 512, stage B with 701 to 712, so "
                   "other paths. Every mean of stage B lies within stage A's interval except the dynamic zone's tracking "
                   "(0.23 against 0.21 [0.20, 0.21]). With it the dynamic zone leaves this condition's frontier: it no "
                   "longer tracks less than the fixed zone with 6–12 s beyond chance. The other three frontier policies "
                   "of stage A among these five are on it again."))

    b.append(("h2", "3.7 Hypotheses"))
    st = lambda p_end: [slopes[g][p]["stale_share"]["slope"]["mean"] for g in CONDITIONS for p in POLICIES[1:]   # noqa: E731
                        if p.endswith(p_end)]
    b.append(("table", ["Id", "Result", "Numbers"], [
        ["H1: silence brings tracking to chance only when several vehicles change together", "not supported as stated",
         "As in stage A. The fixed mix zones bring A0 below the guessing level at every density (3–13 s: 0.30 against "
         "0.46 at 4 vehicles, 0.17 against 0.27 at 12, equal speeds); periodic changes do not (A0 0.28 to 0.60 against "
         "0.08 to 0.25), though all vehicles change together. The dynamic zone does at 4 vehicles and not at 8 and 12. "
         "Where the vehicles change matters, not how many change at once"],
        ["H2: stale share ≈ changes × (silent period + two CAM intervals)", "supported, with a different constant",
         f"stale time per change {min(st('3-13')):.1f} to {max(st('3-13')):.1f} s for 3–13 s (mean silence 8 s) and "
         f"{min(st('6-12')):.1f} to {max(st('6-12')):.1f} s for 6–12 s (9 s) in every condition: the silent period less "
         "the 1 s stale threshold, as in stage A"],
        ["H3: warning loss ≈ share of time silent", "supported for warnings lost or late, not lost alone",
         "lost or late 7.9 to 11.8 % against a stale share of 7.5 to 10.8 % (2-vehicle zone, 3–13 s), 26.1 to 27.0 "
         "against 24.1 to 24.6 % (periodic 30 s), 16.9 to 26.2 against 15.8 to 24.0 % (dynamic zone); lost alone 0.6 "
         "to 3.1 %"],
        ["H4: the dynamic zone reaches the fixed zone's tracking at lower exposure and stale share",
         "not supported at any density",
         "Its stale share is about twice the fixed zone's with the same silence in every condition (16 against 9 % at "
         "4 vehicles, 21 to 22 against 11 % at 8, 23 to 24 against 12 % at 12). Its tracking is lower beyond chance "
         "only at 8 vehicles with equal speeds (0.25 against 0.32); where the exposure share counts it is higher "
         "beyond chance (40.6 against 35.5 %). It changes about twice as often, less synchronized (0.63 to 0.78 "
         "against 0.66 to 0.91). Default settings, untuned"],
        ["H5: the frontier differs between vehicle counts", "supported at the margins only",
         "Both ends are the same in every condition: periodic changes every 30 s without silence and the 2-vehicle "
         "mix zone with 3–13 s. The 2-vehicle zone with 6–12 s joins from 8 vehicles, the dynamic zone only at 8 "
         "vehicles with equal speeds; periodic changes every 30 s with silence are on none. A recommendation of the "
         "2-vehicle mix zone with 3–13 s holds at every density tested"]], [0.27, 0.18, 0.55]))

    b.append(("h2", "3.8 Precision and the runs"))
    b.append(("bullet", "Precision: every frontier policy is within the targets on the measures of its frontier at 12 "
                        "seeds, so no seeds were added. The conflict exposure share would need 18 seeds at 8 vehicles "
                        "with spread speeds and 42 to 107 elsewhere outside 12 vehicles with spread speeds; it is not in "
                        "those frontiers."))
    b.append(("bullet", f"Runs: {t['runs']}, none failed or repeated. CPU samples at most {t['cpu_gap_max']:.1f} s apart "
                        "(no host pauses), no client errors, "
                        f"{t['gaps_unexplained']} unexplained reception gaps in {t['changes']:,} changes, no warning "
                        "beyond the hard limit."))
    b.append(("bullet", f"Outages: {t['outages']} in {t['outage_runs']} runs. 14 are stretches of 14 to 41 s in which a "
                        "station's log was stamped late during a disk stall of the host (most with an NVMe timeout in the "
                        "kernel log at the time), one a 1.3 s stall of the position recorder. They are left out of every "
                        "measure. All fell in mix zone or dynamic zone runs "
                        f"({t['outage_runs_periodic']} in periodic or baseline runs); stage A had 7 runs with a stamped-late "
                        "log, one of them periodic. The cause of that pattern is not known; see the limitations."))
    b.append(("bullet", "Three amendments to the analysis during the runs, each in PRD 10.9.12 with the runs done when it "
                        "was made, none changing the second stage A's results: a gap is judged against the silent period "
                        "as the station ran it, which ends a median 0.15 s and at most 0.87 s after the drawn length "
                        "(overhead.json version 20, after 349 runs); a stamped-late log is recognised when the burst's "
                        "lines are slightly out of order, and a change the run's end cut off is not counted as "
                        "unexplained (version 21, after 413 runs). Before them, 12 warnings of one run counted against "
                        "the hard limit (12 vehicles, spread speeds, 2-vehicle zone with 6–12 s, seed 704); they were "
                        "sent during a 30 s disk stall."))

    b.append(("h2", "3.9 Other findings"))
    every = t["verify_failed"] + t["verify_startup"]
    b.append(("bullet", f"Verification failures: {every} of {t['received']:,} receptions "
                        f"({every / t['received'] * 1e6:.0f} per million), {t['verify_startup']} of them in a receiver's "
                        f"first 2 s on the air and {t['baseline_verify_failed']} in the baseline: the same two kinds as in "
                        "stage A (a certificate not yet heard, and the likely race between verifying threads). They touch "
                        "no measure of the experiment."))
    b.append(("bullet", f"Warnings with the old stationId: none in {t['denm_triggers']:,} warnings."))
    b.append(("bullet", "Silent periods run longer than drawn: a station logs its silence as over a median 0.15 s, at the "
                        "90th percentile 0.35 s and at most 0.87 s after the drawn length, in stage A as here. The stale "
                        "share and the conflict exposure come from the CAMs heard and include it."))

    b += [("h1", "4. Conclusion"),
          ("p", "The frontier is the same at its ends at 4, 8 and 12 vehicles with equal and spread speeds. A pseudonym "
                "change without silence costs nothing on either safety measure and protects little (an attacker follows "
                "three quarters of the changes at every density). With silence, the mix zone with at least 2 vehicles "
                "and 3–13 s tracks at the guessing level with the lowest stale share of any policy with silence, in "
                "every condition, and beats periodic changes every 30 s with the same silence in every condition. A "
                "longer silence (6–12 s) in the same zone buys a little more privacy from 8 vehicles at about 1.5 "
                "points more stale share. The dynamic mix zone at its defaults goes silent twice as often for no "
                "consistent gain. How much any policy protects depends on density far more than on the policy: at 4 "
                "vehicles the best is followed almost half the time, at 12 about a quarter. The mix zone's cost falls "
                "where the vehicles meet: where it can be measured, it doubles the share of conflict time with "
                "missing information (15 to 34 %), as periodic changes with the same silence do at over twice the "
                "stale time."),
          ("h1", "5. Limitations"),
          ("bullet", "The conflict exposure share is in the frontier at one condition of six (12 vehicles, spread "
                     "speeds); at the others it has too few encounters and is reported only. A frontier on tracking and "
                     "stale share favours the mix zone, whose silence falls where vehicles meet (3.5)."),
          ("bullet", "One crossing, 10-minute runs, at most 12 vehicles: densities of real traffic, road networks and "
                     "trips of hours are not covered."),
          ("bullet", "Lossless link: no packet loss with distance or congestion, so warnings are lost only to silence "
                     "and to stalls of the host."),
          ("bullet", "Two attackers at one receiver covering the whole crossing; the strongest attacker in the "
                     "adversarial archive is not yet replayed. At every density the mix zones' tracking is set by the "
                     "guessing attacker, A0 is below it."),
          ("bullet", "The dynamic mix zone ran at its default settings."),
          ("bullet", "Host disk stalls left 14 outages, all in mix zone and dynamic zone runs, for a reason not found. "
                     "Their stretches are left out of every measure, so they cost those runs up to 41 s of their 600 s, "
                     "not a bias in what is measured, unless whatever links them to these policies also changes them."),
          ("bullet", "The limits of PRD 10.9.8 apply: these are comparisons within the simulation, not recommendations "
                     "to manufacturers."),
          ("h1", "6. Recommendations"),
          ("number", "Of the policies tested, take the mix zone with at least 2 vehicles and a 3–13 s silent period as "
                     "the candidate for further work: on the frontier at every density and speed, at the guessing level, "
                     "with the lowest stale time of any policy with silence. Prefer it to periodic changes with silence, "
                     "which it beats everywhere. Report its cost as the conflict exposure share it doubles, not only as "
                     "stale time."),
          ("number", "Do not take the dynamic mix zone at its defaults; tune its radius, cooldown and vehicle count before "
                     "testing it again (H4 failed at every density)."),
          ("number", "To answer the safety side at lower densities, give the conflict exposure share more encounters by "
                     "longer runs or more crossings rather than more seeds (42 to 107 seeds would be needed)."),
          ("number", "Find why the host's disk stalls show as outages only in mix zone and dynamic zone runs (14 of 14 "
                     "here, 6 of 7 in stage A) before the next sweep."),
          ("number", "Replay the strongest attacker of the adversarial archive on these runs, and carry the candidate "
                     "into a simulator with a radio channel (PRD 10.9.8).")]
    write_docx(b, out, title="Privacy against Safety, Stage B: Test Summary")
    print(f"{out}: {fj['runs']} runs")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or not os.path.isfile(os.path.join(sys.argv[1], "frontier.json")):
        sys.exit(__doc__)
    main(*sys.argv[1:])

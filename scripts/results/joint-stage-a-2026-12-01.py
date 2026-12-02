#!/usr/bin/env python3
"""Write results/joint-stage-a-2026-12-01.docx, the test summary of stage A of the joint experiment, second
design (PRD 10.9.11), from the sweep's runs.

  scripts/results/joint-stage-a-2026-12-01.py ~/vnap-sweeps/joint-stage-a2 ~/vnap-sweeps/joint-stage-a [out.docx]

The tables come from the sweep (frontier.json from `vnapctl frontier DIR`, sweep.json from `vnapctl sweep DIR
--analyse`) and from each run's overhead.json; the comparison with 4 vehicles from the first design's
frontier.json. The text states what they showed on 2026-12-01. Rerunning it on another sweep gives that
sweep's tables under this sweep's text, so copy it for a new summary.
"""

import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "service"))

from vnapapi.report import write_docx  # noqa: E402

OUT = os.path.join(ROOT, "results", "joint-stage-a-2026-12-01.docx")
TRIGGERS = {"periodic-30": "periodic 30 s", "periodic-10": "periodic 10 s", "mixzone-min1": "mix zone, 1 vehicle",
            "mixzone-min2": "mix zone, 2 vehicles", "dynamic": "dynamic mix zone"}
SETTINGS = [("primary", "Primary"), ("TTC 3 s", "TTC 3 s"), ("TTC 5 s", "TTC 5 s"), ("stale 0.5 s", "Stale 0.5 s"),
            ("stale 2.0 s", "Stale 2 s"), ("tracking and stale share", "Stale share alone"),
            ("tracking and conflict exposure share", "Exposure share alone"), ("attacker A0", "A0 alone"),
            ("attacker guess", "Guessing alone")]


def name(policy):
    """'trigger-periodic-30_silence-3-13' -> ('periodic 30 s', '3–13 s')."""
    trigger, silence = policy.replace("trigger-", "").split("_silence-")
    return TRIGGERS.get(trigger, trigger), "none" if silence == "none" else silence.replace("-", "–") + " s"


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


def totals(sweep_dir, group):
    t = {"runs": 0, "changes": 0, "received": 0, "verify_failed": 0, "verify_failed_after_change": 0, "verify_startup": 0,
         "baseline_verify_failed": 0, "gaps_unexplained": 0, "denm_triggers": 0, "denm_id_leaks": 0, "leak_runs": 0,
         "outages": 0, "cpu_gap_max": 0.0}
    for path in glob.glob(os.path.join(sweep_dir, group, "*", "seed-*", "overhead.json")):
        with open(path) as f:
            o = json.load(f)
        s = o["summary"]
        t["runs"] += 1
        t["changes"] += s.get("changes") or 0
        t["received"] += sum(r["received"] for r in o["verification"]["receivers"])
        t["verify_failed"] += s.get("verify_failed") or 0
        t["verify_failed_after_change"] += s.get("verify_failed_after_change") or 0
        t["verify_startup"] += s.get("verify_failed_startup") or 0
        if "/baseline/" in path:
            t["baseline_verify_failed"] += (s.get("verify_failed") or 0) + (s.get("verify_failed_startup") or 0)
        t["gaps_unexplained"] += s.get("unexplained") or 0
        t["denm_triggers"] += o["warnings"]["triggers"]
        t["denm_id_leaks"] += s.get("denm_id_leaks") or 0
        t["leak_runs"] += 1 if s.get("denm_id_leaks") else 0
        t["outages"] += len(o.get("outages") or [])
        t["cpu_gap_max"] = max(t["cpu_gap_max"], ((o.get("cpu") or {}).get("settings") or {}).get("gap_s_max") or 0.0)
    return t


def main(sweep_dir, first_dir, out=OUT):
    with open(os.path.join(sweep_dir, "frontier.json")) as f:
        fj = json.load(f)
    cond = fj["conditions"][0]
    group = cond["condition"]
    policies = cond["policies"]
    by = {p["policy"]: p for p in policies}
    frontier = cond["frontier"]
    on = set(frontier["primary"])
    base = cond["baseline"]
    with open(os.path.join(sweep_dir, "sweep.json")) as f:
        slopes = {s["series"].get("cell"): s["measures"] for s in json.load(f)["groups"][0]["slopes"]}
    with open(os.path.join(first_dir, "frontier.json")) as f:
        first = {p["policy"]: p for p in json.load(f)["conditions"][0]["policies"]}
    warn = warnings_by_cell(sweep_dir, group)
    t = totals(sweep_dir, group)
    vehicles = 12

    b = [("title", "Privacy against Safety, Stage A: Test Summary"),
         ("subtitle", "Phase 7 of the overhead design (PRD 10.9), stage A of the joint experiment, second design (10.9.11): "
                      "15 pseudonym-change policies and a baseline at 12 vehicles, on tracking success, stale share and "
                      "conflict exposure share"),
         ("table", ["Item", "Value"], [
             ["Date", f"2026-11-28 to 2026-12-01, {fj['runs']} runs of 10 minutes, one at a time"],
             ["Plan", "sim/sweeps/joint-stage-a2.toml (vnapctl sweep), pre-registered in PRD 10.9.11 before the first run; "
                      "seeds 501 to 512; the same seed drives the same paths in every cell"],
             ["Scenario", "crossing-12: 12 vehicles, three per arm, at 30 to 50 km/h, lanes, turn arcs, random turns, random "
                          "start points; an RSU; the run's own PKI with refill; the warning probe (DENMs repeated every second)"],
             ["Policies", "change trigger (periodic every 30 s or 10 s, from a random phase; mix zone with at least 1 or 2 "
                          "vehicles; dynamic mix zone) × silent period (none, 3–13 s, 6–12 s), and the baseline without changes"],
             ["Image", "vnap:r2-p22: full ID change, CAM timer restart, CAM generation by EN 302 637-2, the full certificate "
                       "on the first CAM after every silent period"],
             ["Attackers", "A0 (link window 15 s, timing and position) and the guessing attacker, replayed on the same frames; "
                           "a policy is scored against the stronger of the two"],
             ["Analysis", f"vnapctl frontier, overhead.json version {', '.join(str(v) for v in cond['versions'])}; 95 % "
                          f"intervals from {fj['bootstrap']} bootstrap resamples over seeds"],
             ["Host", "one VM, 4 vCPUs shared by all containers"],
             ["Raw results", "~/vnap-sweeps/joint-stage-a2 on the host: frontier.txt, frontier.json, "
                             f"frontier-{group}.svg, sweep.json, one directory per run"]], [0.18, 0.82]),
         ("h1", "1. Purpose"),
         ("p", "A pseudonym change protects a vehicle only if an eavesdropper cannot follow it to its new identity. A silent "
               "period before the new identity helps, but while the vehicle is silent its neighbours' information about it "
               "goes stale. This experiment measures both sides for the same runs, and asks which policies are not beaten "
               "on both by another tested policy: the frontier. Stage A screens all 15 policies at one condition (12 "
               "vehicles, spread speeds); stage B takes at most 5 of them to 4, 8 and 12 vehicles."),
         ("p", "The first design (4 vehicles, 5 minutes, results in PRD 10.9.10) had too few real conflicts for the "
               "conflict exposure share once vehicles passing in opposite lanes were no longer counted as conflicts. The "
               "second design has 12 vehicles and 10-minute runs, random start points, and both safety measures in the "
               "frontier, so that no conclusion rests on the choice between them."),
         ("h1", "2. Method"),
         ("bullet", "Tracking success: correct links over pseudonym changes made, for the stronger attacker. The guessing "
                    "attacker links each new pseudonym to a random vehicle silent at that moment, so it gives each run's "
                    "chance level."),
         ("bullet", "Stale share: the share of time a vehicle's latest CAM, as the reference receiver heard it, is older "
                    "than 1 s; the mean over the vehicles."),
         ("bullet", "Conflict exposure share: of the time two vehicles' footprints would meet within 4 s (true positions), "
                    "the share in which the first vehicle's information about the other was stale or showed no conflict. "
                    "The first 30 s are left out. It counts in the frontier only with at least "
                    f"{fj['min_encounters']} encounters per cell; every cell had {cond['encounters_min']} or more."),
         ("bullet", "Frontier: a policy is dominated if another is better beyond chance on at least one of the three "
                    "measures and worse beyond chance on none (95 % bootstrap interval of the paired difference excludes "
                    "0). A policy that loses warnings its sender's silent periods do not explain is reported but left out."),
         ("bullet", "Precision, fixed before the runs: if a frontier policy's interval is wider than ± 0.1 on tracking "
                    "success, ± 0.02 on the stale share or ± 0.05 on the conflict exposure share, 6 seeds are added to "
                    "every cell, once."),
         ("h1", "3. Results"),
         ("h2", "3.1 All policies")]

    rows = []
    for p in policies:
        trigger, silence = name(p["policy"])
        mark = " *" if p["policy"] in on else ""
        rows.append([trigger, silence + mark, f"{p['changes_per_run'] / vehicles:.1f}", p["strongest"].replace("guess", "guessing"),
                     ci(p["tracking_success"]), f"{p['by_attacker']['A0']['mean']:.2f}",
                     f"{p['by_attacker']['guess']['mean']:.2f}", ci(p["safety"]["stale share"], 100, 1),
                     ci(p["safety"]["conflict exposure share"], 100, 1),
                     "ok" if p["within_limit"] else f"{p['warnings_unexplained']} unexplained"])
    rows.append(["baseline", "no changes", "0", "-", "-", "-", "-", ci(base["safety"]["stale share"], 100, 1),
                 ci(base["safety"]["conflict exposure share"], 100, 1), "ok"])
    b.append(("table", ["Trigger", "Silence", "Changes per vehicle", "Strongest", "Tracking success", "A0", "Guessing",
                        "Stale share %", "Conflict exposure share %", "Warnings"],
              rows, [0.13, 0.08, 0.08, 0.08, 0.13, 0.05, 0.07, 0.12, 0.13, 0.13]))
    b.append(("p", "Mean [95 % interval] over 12 seeds; * on the frontier. Changes per vehicle in a 10-minute run. "
                   "Every cell had 331 to 338 encounters. Warnings: ok when every lost or late warning is explained by "
                   "its sender's silent periods (the hard limit)."))

    b.append(("h2", "3.2 The frontier"))
    b.append(("p", "Seven policies are on the frontier. They fall into three groups:"))
    b.append(("bullet", "No silent period: periodic changes every 30 s and every 10 s. They leave the safety measures at the "
                        "baseline's (no stale time, a conflict exposure share of 15 %) but A0 follows 0.73 and 0.77 of "
                        "the changes by position. The 2-vehicle mix zone and the dynamic zone without silence track more (0.78 "
                        "and 0.79) at the same safety, and are dominated by them."))
    b.append(("bullet", "Mix zone, 2 vehicles, 3–13 s and 6–12 s, and the dynamic mix zone with 6–12 s: tracking 0.21 to "
                        "0.26 at a stale share of 11 to 24 % and a conflict exposure share of 35 to 43 %. The 2-vehicle "
                        "zone has the lowest stale share of any policy with silence. The dynamic zone with 6–12 s stays "
                        "on the frontier on tracking alone (0.21 against 0.22, beyond chance), at twice the stale share."))
    b.append(("bullet", "Periodic changes every 10 s with silence: the lowest tracking (0.18 and 0.13), but a silent "
                        "period of up to 13 s every 10 s leaves the vehicles silent most of the time: a stale share of 70 "
                        "and 81 %, information missing in 75 and 83 % of the conflict time."))
    b.append(("p", "A silent period roughly doubles the conflict exposure share for the triggers that change less often "
                   "(from 15 % to 34 to 43 %), and the mix zone's silence costs more of it per silent second: the "
                   "2-vehicle zone with 3–13 s has under half the stale share of periodic changes every 30 s with the "
                   "same silence (10.9 against 24.3 %) at the same exposure share (34.5 against 35.2 %), because it goes "
                   "silent where the vehicles meet. The exposure share is not 0 in the baseline either: a CAM extended "
                   "along its heading misses a turn."))
    b.append(("p", "The mix zone with at least 1 vehicle and no silence is left out: 12 of its warnings in seed 508 were "
                   "late beyond any silent period. The first copy of one warning was lost in a stall of the host's link "
                   "of about 1 s, shorter than the 2.5 s the analysis counts as an outage, and the next came 1.29 s after "
                   "the trigger. The rule was not changed after the results; with the policy counted as within the limit, "
                   "the primary frontier and every sensitivity frontier stay the same (it is dominated by periodic "
                   "changes every 30 s), except A0 alone, which would add it."))

    b.append(("h2", "3.3 Sensitivity"))
    rows = []
    for p in policies:
        member = [s for s, _ in SETTINGS if p["policy"] in frontier.get(s, [])]
        if not member:
            continue
        trigger, silence = name(p["policy"])
        rows.append([f"{trigger}, {silence}"] + ["yes" if s in member else "-" for s, _ in SETTINGS])
    b.append(("table", ["Policy"] + [label for _, label in SETTINGS], rows,
              [0.19] + [0.09] * len(SETTINGS)))
    b.append(("p", "The frontier under each setting of PRD 10.9.6: the conflict exposure share at a TTC threshold of 3 or "
                   "5 s and a staleness threshold of 0.5 or 2 s; tracking success with one safety measure alone; each "
                   "attacker alone. Policies on no frontier are not shown."))
    b.append(("bullet", "The 2-vehicle mix zone with 6–12 s is on every frontier but the guessing attacker's. With 3–13 s "
                        "it also leaves the frontier on the exposure share alone, where the 6–12 s zone tracks less at an "
                        "exposure share within the noise: its place rests on the stale share."))
    b.append(("bullet", "Periodic changes every 10 s with silence are on every frontier but A0's. Against A0 alone the "
                        "2-vehicle mix zone with 6–12 s matches their tracking (0.13) at a fraction of their silence. Their "
                        "place on the primary frontier comes from the guessing attacker, who is right more often in the "
                        "mix zone, where few vehicles are silent at once."))
    b.append(("bullet", "Against the guessing attacker alone the frontier is periodic changes only: all 12 vehicles "
                        "change together, so a guess is right about 1 time in 10 to 20, against 1 in 4 or 5 in the mix zones."))
    b.append(("bullet", "The thresholds (TTC, staleness) change the frontier only at its no-silence end: periodic changes "
                        "every 10 s without silence drop off at TTC 3 and 5 s, at a staleness threshold of 0.5 s and with "
                        "the stale share alone, dominated there by every 30 s, which tracks less (0.73 against 0.77)."))

    b.append(("h2", "3.4 Safety and warnings"))
    rows = []
    for p in policies:
        if p["policy"].endswith("silence-none"):
            continue
        trigger, silence = name(p["policy"])
        sec = p["secondary"]
        both, lost = warn.get(p["policy"], (None, None))
        rows.append([f"{trigger}, {silence}", f"{sec['conflict_exposure_s']['mean']:.0f}",
                     f"{sec['conflict_missed']['mean']:.1f}", f"{p['safety']['stale share']['mean'] * 100:.1f} %",
                     "-" if both is None else f"{both * 100:.1f} %", "-" if lost is None else f"{lost * 100:.1f} %",
                     f"{sec['delivery_ratio']['mean']:.2f}", f"{sec['followed_s_max']['mean']:.0f}"])
    b.append(("table", ["Policy (with silence)", "Conflict exposure s", "Conflicts missed", "Stale share",
                        "Warnings lost or late", "Warnings lost", "Delivery ratio", "Longest followed s"],
              rows, [0.24, 0.1, 0.1, 0.1, 0.12, 0.1, 0.1, 0.14]))
    b.append(("p", "Per run, means over the seeds. Warnings: (warning, receiver) pairs after start-up and before the end "
                   "of the run; late means the first copy missed. Conflicts missed: conflicts that lay entirely in stale "
                   "time. Delivery ratio: CAMs received against those expected at the vehicle's usual rate, counting only gaps "
                   "longer than 1 s, the longest CAM interval (from overhead.json version 19; before, the shorter gaps of a "
                   "vehicle slowing or turning counted too, and the baseline read 0.97). Longest followed: the longest "
                   "time A0 followed one vehicle across its changes. Without silence "
                   "every policy loses no warnings and misses no conflicts; the baseline's conflict exposure is "
                   f"{base['secondary']['conflict_exposure_s']['mean']:.0f} s a run."))

    b.append(("h2", "3.5 Compared with 4 vehicles"))
    rows = []
    for p in policies:
        f = first.get(p["policy"])
        if not f or p["policy"].endswith("silence-none"):
            continue
        trigger, silence = name(p["policy"])
        rows.append([f"{trigger}, {silence}", f"{f['tracking_success']['mean']:.2f} ({f['strongest'].replace('guess', 'guessing')})",
                     f"{p['tracking_success']['mean']:.2f} ({p['strongest'].replace('guess', 'guessing')})",
                     f"{f['safety']['stale share']['mean'] * 100:.1f} %", f"{p['safety']['stale share']['mean'] * 100:.1f} %"])
    b.append(("table", ["Policy (with silence)", "Tracking, 4 vehicles", "Tracking, 12 vehicles", "Stale, 4 vehicles",
                        "Stale, 12 vehicles"], rows, [0.28, 0.18, 0.18, 0.18, 0.18]))
    b.append(("p", "4 vehicles: the first design (PRD 10.9.10, 5-minute runs, seeds 301 to 312); its conflict figures are "
                   "superseded, the others stand. With more vehicles every policy with silence tracks less: periodic "
                   "changes every 30 s with 3–13 s fall from 0.57 to 0.28, the 1-vehicle mix zone from 0.63 to 0.29. More "
                   "vehicles are silent at the same time, so each new pseudonym has more candidates. The stale share "
                   "follows the changes per vehicle: about the same for the periodic policies, higher where the denser "
                   "traffic triggers the zones more often (with 3–13 s, 2-vehicle zone 5.5 to 9.0 changes per vehicle in 10 minutes, "
                   "dynamic zone 10.5 to 17.6), lower for the 1-vehicle zone (11.9 to 9.4)."))

    b.append(("h2", "3.6 Hypotheses"))
    st = lambda p, k="stale_share": slopes[p][k]["slope"]["mean"]   # noqa: E731
    h2_313 = [st(p) for p in slopes if p.endswith("3-13")]
    h2_612 = [st(p) for p in slopes if p.endswith("6-12")]
    w = lambda p: warn[p]   # noqa: E731
    p_ = lambda p, a: by[p]["by_attacker"][a]["mean"]   # noqa: E731
    b.append(("table", ["Id", "Result", "Numbers"], [
        ["H1: silence brings tracking to chance only when several vehicles change together",
         "not supported as stated",
         f"With silence the fixed mix zones bring A0 below the guessing level (2 vehicles, 3–13 s: "
         f"{p_('trigger-mixzone-min2_silence-3-13', 'A0'):.2f} against {p_('trigger-mixzone-min2_silence-3-13', 'guess'):.2f}; "
         f"1 vehicle: {p_('trigger-mixzone-min1_silence-3-13', 'A0'):.2f} against "
         f"{p_('trigger-mixzone-min1_silence-3-13', 'guess'):.2f}). The dynamic zone does not "
         f"({p_('trigger-dynamic_silence-3-13', 'A0'):.2f} against {p_('trigger-dynamic_silence-3-13', 'guess'):.2f}), nor "
         f"do periodic changes ({p_('trigger-periodic-30_silence-3-13', 'A0'):.2f} against "
         f"{p_('trigger-periodic-30_silence-3-13', 'guess'):.2f} every 30 s), though all 12 vehicles change together there "
         "(synchronization ratio 1.0, against 0.5 and 0.7 in the mix zones). Where the vehicles change matters, not how "
         "many change at once: at the crossing their paths branch, on the road A0 follows them by position"],
        ["H2: stale share ≈ changes × (silent period + two CAM intervals)", "supported, with a different constant",
         f"stale time per change {min(h2_313):.1f} to {max(h2_313):.1f} s for 3–13 s (mean silence 8 s) and "
         f"{min(h2_612):.1f} to {max(h2_612):.1f} s for 6–12 s (9 s): the silent period less the 1 s stale threshold, "
         "as at 4 vehicles"],
        ["H3: warning loss ≈ share of time silent", "supported for warnings lost or late, not lost alone",
         f"lost or late {w('trigger-mixzone-min2_silence-3-13')[0] * 100:.1f} % against a stale share of "
         f"{by['trigger-mixzone-min2_silence-3-13']['safety']['stale share']['mean'] * 100:.1f} % (2-vehicle zone, "
         f"3–13 s), {w('trigger-periodic-30_silence-3-13')[0] * 100:.1f} against "
         f"{by['trigger-periodic-30_silence-3-13']['safety']['stale share']['mean'] * 100:.1f} % (periodic 30 s), "
         f"{w('trigger-periodic-10_silence-3-13')[0] * 100:.1f} against "
         f"{by['trigger-periodic-10_silence-3-13']['safety']['stale share']['mean'] * 100:.1f} % (periodic 10 s). "
         "Lost alone 1 to 3 % (28 to 37 % at periodic 10 s): the copies every second carry a warning over most "
         "silences"],
        ["H4: the dynamic zone reaches the fixed zone's tracking at lower exposure and stale share", "not supported",
         f"with 3–13 s it tracks {by['trigger-dynamic_silence-3-13']['tracking_success']['mean']:.2f} against "
         f"{by['trigger-mixzone-min2_silence-3-13']['tracking_success']['mean']:.2f}, at an exposure share of "
         f"{by['trigger-dynamic_silence-3-13']['safety']['conflict exposure share']['mean'] * 100:.1f} against "
         f"{by['trigger-mixzone-min2_silence-3-13']['safety']['conflict exposure share']['mean'] * 100:.1f} % and twice the "
         f"stale share; with 6–12 s it tracks {by['trigger-dynamic_silence-6-12']['tracking_success']['mean']:.2f} against "
         f"{by['trigger-mixzone-min2_silence-6-12']['tracking_success']['mean']:.2f}, at "
         f"{by['trigger-dynamic_silence-6-12']['safety']['conflict exposure share']['mean'] * 100:.1f} against "
         f"{by['trigger-mixzone-min2_silence-6-12']['safety']['conflict exposure share']['mean'] * 100:.1f} %. Its changes "
         "are less synchronized (0.78) and twice as frequent. It ran at the schema's defaults (2 vehicles within 50 m, "
         "at most every 30 s), untuned"],
        ["H5: the frontier differs between vehicle counts", "stage B", "-"]], [0.27, 0.18, 0.55]))

    b.append(("h2", "3.7 Precision and the runs"))
    b.append(("bullet", f"Precision: every frontier policy is within the targets at 12 seeds, so no seeds were added. "
                        f"The most any policy needs is {cond['seeds_needed']} (the 2-vehicle mix zone with 6–12 s and "
                        "periodic changes every 30 s with 3–13 s, on the conflict exposure share)."))
    b.append(("bullet", "Runs repeated: 49 runs could not start when the disk filled (the log archives are compressed "
                        "since); 2 for host pauses (CPU samples more than 2 s apart); 2 for a fault of the pseudonym "
                        "client, below. Every figure here is from runs that completed cleanly: CPU samples at most "
                        f"{t['cpu_gap_max']:.1f} s apart, {t['outages']} outages of the host's link in {t['runs']} runs, "
                        f"{t['gaps_unexplained']} unexplained reception gap in {t['changes']:,} changes."))
    b.append(("bullet", "Three amendments to the analysis, each recorded in PRD 10.9.11 with its reason and the runs done "
                        "when it was made. Before any frontier: warnings cut off by the end of a run are left out, as "
                        "start-up ones are (after 20 runs); each change takes its own logged silent period when two come "
                        "within 0.1 s after a disk stall (after 55 runs). After the first frontier: the precision rule "
                        "asked for 6 more seeds because of two periodic-10 runs (seeds 504 and 502) in which the pseudonym "
                        "client's event counter, written by all 12 vehicles' events at once without a lock, broke and no "
                        "vehicle changed again (220 and 339 changes instead of about 720). The client was fixed, the sweep "
                        "now repeats a run with client errors, and the two runs were repeated with the same seeds: the "
                        "frontier stayed the same and the precision rule was then met."))
    b.append(("bullet", "Reception gaps after a change without silence are allowed the CAM timer restart the station "
                        "logs (overhead.json version 16); before, 51 such changes counted as unexplained. This is a "
                        "secondary measure and does not enter the frontier."))

    b.append(("h2", "3.8 Other findings"))
    every = t["verify_failed"] + t["verify_startup"]
    b.append(("bullet", f"Verification failures: {every} of {t['received']:,} receptions "
                        f"({every / t['received'] * 1e6:.0f} per million) failed with Signer_Certificate_Not_Found "
                        f"({t['baseline_verify_failed']} in the baseline, which makes no changes). A station includes its "
                        "certificate in a CAM about once a second and otherwise only its digest, which a receiver can "
                        "verify only once it has heard the certificate. Two kinds:"))
    b.append(("bullet", "373 before the receiver had verified any message of that identity, all in its first 2 s on the "
                        "air: it had not yet heard its neighbours' certificates. This is the scheme as designed (the "
                        "receiver also asks for an unknown certificate)."))
    b.append(("bullet", "102 within 8 to 400 ms after the receiver had verified that same certificate in another message. "
                        "A certificate once stored is never lost: in four runs, none of 630,000 digest messages verified "
                        "more than 0.5 s after their certificate failed. The likely cause is a race in the station: it "
                        "verifies on 4 threads and stores a certificate only once its message is verified, so a digest "
                        "message checked meanwhile on another thread fails. 92 of them came in the receiver's first 2 s, "
                        "when it verifies its neighbours' certificates all at once; 10 later, 6 of them one CAM, the first "
                        "after a change, 0.21 s after the vehicle's warning had carried the new certificate. Not verified "
                        "inside the station; see the limitations."))
    b.append(("bullet", f"From overhead.json version 18 a failure in a receiver's first 2 s on the air is counted apart, as "
                        f"start-up, as start-up warnings are: {t['verify_startup']} here, leaving {t['verify_failed']} "
                        "counted as failed, all of the race kind."))
    b.append(("bullet", "Neither kind moves a measure: the stale share and the conflict exposure come from the reference "
                        "receiver, which does not verify; warnings always carry the full certificate; the attackers do "
                        "not verify. The failures show only in the cost figures."))
    b.append(("bullet", f"Warnings with the old stationId: none ({t['denm_id_leaks']} in {t['denm_triggers']:,} warnings). "
                        "The first analysis counted 8 receptions in 5 runs: copies received after the sender logged its "
                        "change complete that still carried its configured stationId. Each was a copy signed 2 to 21 ms "
                        "before the change event reached the station, sent with the old MAC address, the old certificate "
                        "and the old stationId together, and received while the change ran (14 to 51 ms): one consistent "
                        "old identity, nothing that links it to the new one. Every copy handed to a station after its "
                        "change carried the new stationId or was not sent (silence). The check now judges a copy by "
                        "when the probe handed it to the station, not by its reception (overhead.json version 17)."))

    b += [("h1", "4. Conclusion"),
          ("p", "At 12 vehicles with spread speeds, no single policy is best on privacy and safety at once. Without a "
                "silent period a pseudonym change protects almost nothing (A0 follows three quarters of the changes) but "
                "costs nothing. With a silent period the 2-vehicle mix zone gives tracking at the guessing level (0.22 "
                "to 0.26) at the lowest stale time of any policy with silence (11 to 12 %), but its silence falls where "
                "vehicles meet, so it doubles the share of conflict time with missing information (15 to 35 %). Periodic "
                "changes every 10 s with silence track least (0.13 to 0.18) by keeping the vehicles silent most of the "
                "time, which leaves information missing in three quarters of the conflict time and loses about a third "
                "of the warnings. That end of the frontier holds only against the combined attacker: against A0 alone "
                "the 2-vehicle mix zone with 6–12 s tracks as little. The dynamic mix zone, untuned, did not beat the "
                "fixed one."),
          ("h1", "5. Limitations"),
          ("bullet", "One condition: 12 vehicles at spread speeds on one crossing. Stage B tests 4, 8 and 12 vehicles."),
          ("bullet", "Lossless link: no packet loss with distance or congestion, so warnings are lost only to silence "
                     "and to stalls of the host."),
          ("bullet", "Two attackers, both at one receiver covering the whole crossing; the strongest attacker in the "
                     "adversarial archive is not yet replayed."),
          ("bullet", "The conflict exposure share measures missing information during conflicts, not warnings that came "
                     "too late; it depends on the 4 s TTC threshold and the crossing's geometry (3.3)."),
          ("bullet", "The dynamic mix zone ran at its default settings."),
          ("bullet", "The stations verify received messages on 4 threads, and a digest-signed message can fail in the "
                     "moment between another thread verifying the signer's certificate and storing it (3.8): about 2 "
                     "per million receptions here, almost all as a receiver starts. It touches no measure of this "
                     "experiment, but a receiver of this image can miss a neighbour's message it could have verified. "
                     "The station image is kept for stage B, so that its results compare with these."),
          ("bullet", "The limits of PRD 10.9.8 apply: these are comparisons within the simulation, not recommendations "
                     "to manufacturers."),
          ("h1", "6. Recommendations"),
          ("number", "Stage B with 5 policies on or near this frontier (PRD 10.9.5), chosen for what a deployer could "
                     "use: policies stale more than half the time left out (periodic every 10 s with silence, 70 and 81 % "
                     "stale, 75 and 87 % of the warnings lost or late; no policy lies between 28 and 70 %), each change "
                     "trigger once, and within a trigger the policy on the most of the 9 frontiers of 3.3. Periodic changes "
                     "every 30 s without silence (the reference, on 9); the 2-vehicle mix zone with 6–12 s (8) and with "
                     "3–13 s (7, the lowest stale share with silence); the dynamic mix zone with 6–12 s (7; H4 at every "
                     "density); periodic changes every 30 s with 3–13 s (1, the simplest policy with silence; behind the "
                     "2-vehicle zone with 3–13 s at 12 vehicles, which stage B tests at 4 and 8). An earlier count of "
                     "frontiers alone took both periodic policies every 10 s with silence, which are hard to dominate but "
                     "not usable; these criteria replace it (PRD 10.9.11)."),
          ("number", "Before a new station image, store a verified certificate before another thread can look it up, "
                     "and confirm the race of 3.8 inside the station."),
          ("number", "Tune the dynamic mix zone (radius, cooldown, vehicle count) in a later stage; at its defaults it "
                     "changes twice as often as the fixed zone, less synchronized."),
          ("number", "Replay the strongest attacker of the adversarial archive on these runs, since the frontier's "
                     "periodic end rests on which attacker is strongest (3.3).")]
    write_docx(b, out, title="Privacy against Safety, Stage A: Test Summary")
    print(f"{out}: {fj['runs']} runs")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or not os.path.isfile(os.path.join(sys.argv[1], "frontier.json")):
        sys.exit(__doc__)
    main(*sys.argv[1:])

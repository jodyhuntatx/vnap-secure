"""The joint analysis of privacy against safety (phase 6 of the overhead design, PRD 10.9.6, 10.9.7, 10.9.11).

  vnapctl frontier DIR [--json]      DIR: a sweep (vnapctl sweep) whose runs have overhead.json

Each group of the sweep's plan is a condition (a traffic setting); each cell but the baseline is a policy.
Per run the primary measures are the tracking success of the strongest attacker, the stale share (the share
of time a vehicle's latest CAM is older than 1 s) and the conflict exposure share (the share of the time two
vehicles were in conflict in which one's information about the other was stale or showed no conflict; PRD
10.9.3). The attackers are the eavesdropper as it ran ("A0") and the guessing attacker replayed on the same
frames ("guess", vnapsim.guessing); the strongest is the one with the higher mean for the policy.

- Unit: the run. Means come with 95 % intervals from a bootstrap over the seeds (BOOTSTRAP resamples).
- Hard limit: a policy that lost or delayed warnings beyond what its silent periods explain
  (denm_unexplained) is reported but left off the frontier.
- Frontier: on the three primary measures. A policy is dominated when another is better on at least one
  beyond chance and worse on none beyond chance: beyond chance when the bootstrap interval of the
  difference, paired by seed, excludes 0. A difference within the noise neither keeps a policy on the
  frontier nor takes it off.
- Encounter minimum: the conflict exposure share takes part only when every cell of the condition (the
  baseline too) has at least MIN_ENCOUNTERS encounters over its seeds; otherwise the frontier is on
  tracking success and the stale share, and the share is reported.
- Sensitivity: the frontier again with the conflict exposure share at a TTC threshold of 3 s and 5 s and a
  stale threshold of 0.5 s and 2 s (when the share takes part), on two measures (tracking success with each
  safety measure alone), and with each attacker alone.
- Precision (PRD 10.9.11): when a frontier policy's interval is wider than +/- PRECISION on a primary
  measure, the condition is marked for SEEDS_ADDED more seeds per cell, once; the check looks only at
  interval widths.
- Seeds: the number of seeds per policy for 95 % intervals within PRECISION, from the spread over the seeds
  run (n = (1.96 sd / half width)^2), for the strongest attacker, each attacker alone (the sensitivity
  frontiers use them) and both safety measures: the largest of these.

Writes frontier.json, frontier.txt and frontier-<condition>.svg (the conflict exposure share across, or the
stale share when the share does not take part; tracking success up; the frontier's policies in blue; the
guessing attacker's level as hollow markers).
"""

import json
import math
import os
import random
import statistics

from .overhead import load_or_analyse
from .sweep import load_plan, paused

BOOTSTRAP = 2000
MIN_ENCOUNTERS = 200   # per cell, for the conflict exposure share to take part in a frontier
PRECISION = {"tracking success": 0.1, "stale share": 0.02, "conflict exposure share": 0.05}   # 95 % half widths
SEEDS_ADDED = 6
SHARE = "conflict_exposure_share"
STALE = "stale_share"
SAFETY = {"stale share": STALE, "conflict exposure share": SHARE,   # the primary safety measures, then variants
          "TTC 3 s": "conflict_exposure_share_ttc_3", "TTC 5 s": "conflict_exposure_share_ttc_5",
          "stale 0.5 s": "conflict_exposure_share_stale_0_5", "stale 2.0 s": "conflict_exposure_share_stale_2_0"}
SHARE_VARIANTS = ["TTC 3 s", "TTC 5 s", "stale 0.5 s", "stale 2.0 s"]
ATTACKERS = {"A0": "tracking_success", "guess": "guess_tracking_success"}
SECONDARY = [("conflict_exposure_s", "conflict exposure (s)"), ("conflict_missed", "conflicts missed"),
             ("encounters", "encounters"),
             ("denm_lost", "warnings lost"), ("denm_delayed", "warnings delayed"), ("delivery_ratio", "delivery ratio"),
             ("gap_ms_mean", "reception gap (ms)"), ("pos_error_m_p95_extended", "position error p95, extended (m)"),
             ("followed_s_max", "longest time followed (s)"), ("sync_ratio", "synchronized changes")]


def read_runs(out):
    """[{group, cell, seed, summary}] of every collected run of the sweep, without paused ones."""
    rows = []
    for root, _, files in os.walk(out):
        if "sweep-run.json" not in files or "overhead.json" not in files or paused(root):
            continue
        with open(os.path.join(root, "sweep-run.json")) as f:
            r = json.load(f)
        o = load_or_analyse(root)   # recomputed when older: the guessing attacker and the sensitivity are newer
        rows.append({"group": r["group"], "cell": r["cell"], "seed": r["seed"], "summary": o.get("summary") or {},
                     "version": o.get("version")})
    return rows


def _boot_indices(n, rng):
    return [rng.randrange(n) for _ in range(n)]


def interval(values, seed="ci"):
    """Mean and 95 % bootstrap interval over runs; None without values."""
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    rng = random.Random(seed)
    means = sorted(statistics.mean(vals[i] for i in _boot_indices(len(vals), rng)) for _ in range(BOOTSTRAP))
    return {"mean": statistics.mean(vals), "lo": means[int(0.025 * BOOTSTRAP)], "hi": means[int(0.975 * BOOTSTRAP) - 1],
            "sd": statistics.stdev(vals) if len(vals) > 1 else None, "n": len(vals)}


def paired_better(a, b, seed="diff"):
    """Is policy a better (lower) than b beyond chance? a, b: {seed: value}. The bootstrap interval of the
    mean of b - a over the seeds both have lies above 0."""
    seeds = sorted(set(a) & set(b))
    diffs = [b[s] - a[s] for s in seeds if a[s] is not None and b[s] is not None]
    if len(diffs) < 2:
        return False
    rng = random.Random(seed)
    means = sorted(statistics.mean(diffs[i] for i in _boot_indices(len(diffs), rng)) for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)] > 0


def frontier(policies, keys, cache=None):
    """Names of the undominated policies among those within the hard limit, on the measures `keys` (keys of
    each policy's per_seed, lower is better). `cache`: a dict that keeps the paired comparisons between calls
    on the same policies (the sensitivity frontiers share most of them)."""
    cache = {} if cache is None else cache

    def better(a, b, k):   # is policy a better than b on measure k, beyond chance?
        key = (a["policy"], b["policy"], k)
        if key not in cache:
            cache[key] = paired_better(a["per_seed"][k], b["per_seed"][k])
        return cache[key]

    has = lambda p, k: any(v is not None for v in p["per_seed"][k].values())   # noqa: E731
    eligible = [p for p in policies if p["within_limit"] and all(has(p, k) for k in keys)]
    out = []
    for p in eligible:
        dominated = False
        for q in eligible:
            if q is p:
                continue
            # q dominates p: better beyond chance on at least one measure, worse beyond chance on none (a
            # difference within the noise neither protects p nor counts against it)
            if any(better(q, p, k) for k in keys) and not any(better(p, q, k) for k in keys):
                dominated = True
                break
        if not dominated:
            out.append(p["policy"])
    return out


def seeds_needed(sd, half_width=PRECISION["tracking success"]):
    return None if sd is None else max(2, math.ceil(_seeds(sd, half_width)))


def _seeds(sd, half_width):
    return (1.96 * sd / half_width) ** 2


def _half(x):
    return None if not x else (x["hi"] - x["lo"]) / 2


def analyse(out, plan=None):
    rows = read_runs(out)
    order = {}
    for g in (plan or {}).get("group", []):
        for i, c in enumerate(g.get("_cells", [])):
            order[(g["name"], c)] = i
    result = {"runs": len(rows), "bootstrap": BOOTSTRAP, "precision": PRECISION, "min_encounters": MIN_ENCOUNTERS,
              "seeds_added": SEEDS_ADDED, "conditions": []}
    for group in sorted({r["group"] for r in rows}):
        rs = [r for r in rows if r["group"] == group]
        base = [r for r in rs if r["cell"] == "baseline"]
        policies = []
        for cell in sorted({r["cell"] for r in rs if r["cell"] != "baseline"}, key=lambda c: (order.get((group, c), 99), c)):
            crs = [r for r in rs if r["cell"] == cell]
            per_seed = {key: {r["seed"]: r["summary"].get(key) for r in crs}
                        for key in list(ATTACKERS.values()) + list(SAFETY.values())}
            means = {a: statistics.mean([v for v in per_seed[k].values() if v is not None] or [float("nan")])
                     for a, k in ATTACKERS.items()}
            strongest = max((a for a in ATTACKERS if not math.isnan(means[a])), key=lambda a: means[a], default="A0")
            per_seed["strongest"] = per_seed[ATTACKERS[strongest]]
            unexplained = sum(r["summary"].get("denm_unexplained") or 0 for r in crs)
            probe = any(r["summary"].get("denm_unexplained") is not None for r in crs)
            track = interval(list(per_seed["strongest"].values()), f"{group}/{cell}/track")
            by_attacker = {a: interval(list(per_seed[k].values()), f"{group}/{cell}/{a}") for a, k in ATTACKERS.items()}
            safety = {name: interval(list(per_seed[k].values()), f"{group}/{cell}/{name}") for name, k in SAFETY.items()}
            # seeds: enough for the measures the frontiers are drawn on: tracking success by the strongest and by
            # each attacker alone, and both safety measures
            widths = [(m, x, PRECISION["tracking success"]) for m, x in [("strongest", track)] + list(by_attacker.items())]
            widths += [(m, safety[m], PRECISION[m]) for m in ("stale share", "conflict exposure share")]
            sds = {m: (x["sd"], w) for m, x, w in widths if x and x["sd"] is not None}
            driver = max(sds, key=lambda m: _seeds(*sds[m]), default=None)
            policies.append({
                "policy": cell, "runs": len(crs), "seeds": sorted(r["seed"] for r in crs), "strongest": strongest,
                "tracking_success": track,
                "by_attacker": by_attacker,
                "safety": safety,
                "encounters": _total(crs, "encounters"),
                "secondary": {k: interval([r["summary"].get(k) for r in crs], f"{group}/{cell}/{k}") for k, _ in SECONDARY},
                "changes_per_run": statistics.mean(r["summary"].get("changes") or 0 for r in crs),
                "warnings_measured": probe, "warnings_unexplained": unexplained, "within_limit": unexplained == 0,
                "seeds_needed": seeds_needed(*sds[driver]) if driver else None, "seeds_driven_by": driver,
                "seeds_sd": sds[driver][0] if driver else None,
                "per_seed": per_seed,
            })
        base_enc = _total(base, "encounters")
        counts = [p["encounters"] for p in policies] + ([base_enc] if base else [])
        share_in = bool(counts) and all(n is not None and n >= MIN_ENCOUNTERS for n in counts)
        primary = ["strongest", STALE] + ([SHARE] if share_in else [])
        cache = {}
        front = {"primary": frontier(policies, primary, cache)}
        if share_in:
            for name in SHARE_VARIANTS:
                front[name] = frontier(policies, ["strongest", STALE, SAFETY[name]], cache)
        front["tracking and stale share"] = frontier(policies, ["strongest", STALE], cache)
        front["tracking and conflict exposure share"] = frontier(policies, ["strongest", SHARE], cache)
        for a, key in ATTACKERS.items():
            front[f"attacker {a}"] = frontier(policies, [key] + primary[1:], cache)
        # the precision rule: a frontier policy's interval wider than PRECISION on a primary measure
        wide = []
        for p in (p for p in policies if p["policy"] in front["primary"]):
            for name, x in [("tracking success", p["tracking_success"]), ("stale share", p["safety"]["stale share"])] + (
                    [("conflict exposure share", p["safety"]["conflict exposure share"])] if share_in else []):
                h = _half(x)
                if h is not None and h > PRECISION[name]:
                    wide.append({"policy": p["policy"], "measure": name, "half_width": h})
        needed = [p["seeds_needed"] for p in policies if p["seeds_needed"] is not None]
        result["conditions"].append({
            "condition": group, "policies": policies, "frontier": front, "measures": primary,
            "share_in_frontier": share_in, "encounters_min": min((n for n in counts if n is not None), default=None),
            "precision": {"wide": wide, "add_seeds": SEEDS_ADDED if wide else 0},
            "baseline": {"runs": len(base), "encounters": base_enc,
                         "safety": {name: interval([r["summary"].get(k) for r in base], f"{group}/base/{name}")
                                    for name, k in SAFETY.items()},
                         "secondary": {k: interval([r["summary"].get(k) for r in base], f"{group}/base/{k}") for k, _ in SECONDARY}},
            "seeds_needed": max(needed) if needed else None,
            "versions": sorted({r["version"] for r in rs if r["version"] is not None}),
        })
    for c in result["conditions"]:
        for p in c["policies"]:
            p["per_seed"] = {k: {str(s): v for s, v in d.items()} for k, d in p["per_seed"].items()}
    return result


def _total(rows, key):
    """The sum of a summary count over runs; None if a run lacks it (an overhead.json before it existed)."""
    vals = [r["summary"].get(key) for r in rows]
    return None if not vals or any(v is None for v in vals) else sum(vals)


def _ci(x, scale=1.0, digits=2):
    if not x:
        return "-"
    return f"{x['mean'] * scale:.{digits}f} [{x['lo'] * scale:.{digits}f}, {x['hi'] * scale:.{digits}f}]"


def format_text(result):
    lines = [f"{result['runs']} run(s); 95 % intervals from {result['bootstrap']} bootstrap resamples over seeds"]
    for c in result["conditions"]:
        bs = c["baseline"]["safety"]
        lines += ["", f"condition {c['condition']}: baseline {c['baseline']['runs']} run(s), stale share "
                      f"{_ci(bs['stale share'], 100, 1)} %, conflict exposure share {_ci(bs['conflict exposure share'], 100, 1)} %"]
        enc = c["encounters_min"]
        lines.append("  frontier on tracking success, stale share and conflict exposure share" if c["share_in_frontier"] else
                     f"  frontier on tracking success and stale share: the conflict exposure share is reported but not used "
                     f"(fewest encounters in a cell: {enc if enc is not None else 'not counted'}, below {result['min_encounters']})")
        lines.append(f"  {'policy':<30} {'runs':>4} {'attacker':>8} {'tracking success':>22} {'chance (guess)':>22} "
                     f"{'stale share %':>22} {'conflict exposure %':>22} {'encounters':>10}  warnings")
        for p in c["policies"]:
            warn = ("-" if not p["warnings_measured"] else "ok" if p["within_limit"]
                    else f"{p['warnings_unexplained']} unexplained (off the frontier)")
            mark = " *" if p["policy"] in c["frontier"]["primary"] else ""
            lines.append(f"  {p['policy'] + mark:<30} {p['runs']:>4} {p['strongest']:>8} {_ci(p['tracking_success']):>22} "
                         f"{_ci(p['by_attacker']['guess']):>22} {_ci(p['safety']['stale share'], 100, 1):>22} "
                         f"{_ci(p['safety']['conflict exposure share'], 100, 1):>22} "
                         f"{p['encounters'] if p['encounters'] is not None else '-':>10}  {warn}")
        lines.append("  * on the frontier (no other policy better on one primary measure and worse on none, beyond chance)")
        for name, front in c["frontier"].items():
            lines.append(f"  frontier, {name}: {', '.join(front) or '-'}")
        pr = c["precision"]
        used = [m for m in result["precision"] if c["share_in_frontier"] or m != "conflict exposure share"]
        lines.append("  precision: every frontier policy within " + ", ".join(f"+/- {result['precision'][m]:g} ({m})" for m in used)
                     if not pr["wide"] else
                     f"  precision: add {pr['add_seeds']} seeds to every cell (once): "
                     + "; ".join(f"{w['policy']} {w['measure']} +/- {w['half_width']:.3f}" for w in pr["wide"]))
        lines.append("  secondary (mean [95 % interval]):")
        for key, label in SECONDARY:
            vals = [f"{p['policy']} {_ci(p['secondary'][key], 1, 1)}" for p in c["policies"] if p["secondary"][key]]
            if vals:
                b = c["baseline"]["secondary"].get(key)
                lines.append(f"    {label}: " + "; ".join(vals) + (f"; baseline {_ci(b, 1, 1)}" if b else ""))
        lines.append("  seeds per policy for 95 % intervals within " + ", ".join(f"+/- {w:g} ({m})" for m, w in result["precision"].items())
                     + " (tracking: the strongest attacker and each alone): "
                     + ", ".join(f"{p['policy']} {p['seeds_needed']} ({p['seeds_driven_by']}, sd {p['seeds_sd']:.3f})"
                                 if p["seeds_needed"] is not None else f"{p['policy']} -" for p in c["policies"])
                     + f"; settled: {c['seeds_needed'] if c['seeds_needed'] is not None else '-'}")
    return "\n".join(lines)


def svg(condition):
    """The conflict exposure share (or, when it does not take part, the stale share) across, tracking success up:
    one point per policy with its intervals, the frontier's policies in blue, and the guessing attacker's level per
    policy as a hollow marker."""
    W, H, L, B, T, R = 640, 420, 60, 46, 16, 16
    axis = "conflict exposure share" if condition["share_in_frontier"] else "stale share"
    label = ("conflict exposure share (time in conflict uninformed)" if condition["share_in_frontier"]
             else "stale share (time with information older than 1 s)")
    pts = [p for p in condition["policies"] if p["tracking_success"] and p["safety"][axis]]
    xmax = min(1.0, max([p["safety"][axis]["hi"] for p in pts] + [0.05]) * 1.15)
    X = lambda v: L + (W - L - R) * v / xmax   # noqa: E731
    Y = lambda v: H - B - (H - B - T) * v       # noqa: E731
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
           '<rect width="100%" height="100%" fill="#fff"/>',
           f'<line x1="{L}" y1="{H - B}" x2="{W - R}" y2="{H - B}" stroke="#333"/>',
           f'<line x1="{L}" y1="{T}" x2="{L}" y2="{H - B}" stroke="#333"/>']
    for k in range(6):
        v = k / 5
        out.append(f'<text x="{L - 6}" y="{Y(v) + 4:.1f}" text-anchor="end">{v:.1f}</text>'
                   f'<line x1="{L}" y1="{Y(v):.1f}" x2="{W - R}" y2="{Y(v):.1f}" stroke="#eee"/>')
        xv = xmax * k / 5
        out.append(f'<text x="{X(xv):.1f}" y="{H - B + 16}" text-anchor="middle">{100 * xv:.0f} %</text>')
    out.append(f'<text x="{(L + W - R) / 2}" y="{H - 8}" text-anchor="middle">{label}</text>'
               f'<text x="14" y="{(T + H - B) / 2}" text-anchor="middle" transform="rotate(-90 14 {(T + H - B) / 2})">'
               'tracking success (strongest attacker)</text>')
    for p in pts:
        s, t, g = p["safety"][axis], p["tracking_success"], p["by_attacker"]["guess"]
        colour = "#1f5fae" if p["policy"] in condition["frontier"]["primary"] else "#888"
        x, y = X(s["mean"]), Y(t["mean"])
        out.append(f'<line x1="{X(s["lo"]):.1f}" y1="{y:.1f}" x2="{X(s["hi"]):.1f}" y2="{y:.1f}" stroke="{colour}"/>'
                   f'<line x1="{x:.1f}" y1="{Y(t["lo"]):.1f}" x2="{x:.1f}" y2="{Y(t["hi"]):.1f}" stroke="{colour}"/>'
                   f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{colour}"/>'
                   f'<text x="{x + 7:.1f}" y="{y - 6:.1f}">{p["policy"]}</text>')
        if g:
            out.append(f'<circle cx="{x:.1f}" cy="{Y(g["mean"]):.1f}" r="4" fill="none" stroke="{colour}"/>')
    out.append(f'<text x="{W - R}" y="{T + 10}" text-anchor="end" fill="#555">filled: strongest attacker; hollow: guessing '
               'attacker (chance); blue: frontier on all primary measures</text></svg>')
    return "".join(out)


def write_analysis(out, plan=None):
    result = analyse(out, plan)
    with open(os.path.join(out, "frontier.json"), "w") as f:
        json.dump(result, f, indent=1)
    text = format_text(result)
    with open(os.path.join(out, "frontier.txt"), "w") as f:
        f.write(text + "\n")
    for c in result["conditions"]:
        with open(os.path.join(out, f"frontier-{c['condition']}.svg"), "w") as f:
            f.write(svg(c))
    return result, text


def main(args, log=print):
    path = os.path.join(args.dir, "plan.toml")
    plan = load_plan(path) if os.path.isfile(path) else None
    if plan:
        from .sweep import runs   # noqa: PLC0415
        for g in plan.get("group", []):
            g["_cells"] = list(dict.fromkeys(r["cell"] for r in runs(plan) if r["group"] == g["name"]))
    result, text = write_analysis(args.dir, plan)
    log(json.dumps(result, indent=1) if args.json else text)
    return 0

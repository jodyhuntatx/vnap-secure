"""vnapsim.frontier: privacy against safety over a sweep's runs, on synthetic overhead.json files (no docker)."""
import argparse
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from vnapsim import frontier, overhead  # noqa: E402

# policy: (A0 tracking success, guessing attacker, conflict exposure share, stale share, unexplained warnings)
POLICIES = {
    "quiet": (0.20, 0.25, 0.10, 0.10, 0),     # low tracking, more exposure: on the frontier
    "chatty": (0.70, 0.30, 0.01, 0.01, 0),    # high tracking, hardly exposed: on the frontier
    "worse": (0.75, 0.30, 0.12, 0.12, 0),     # beaten on all three by quiet
    "lossy": (0.10, 0.20, 0.005, 0.005, 3),   # best on all, but loses warnings: off the frontier
    "split": (0.50, 0.30, 0.02, 0.30, 0),     # the share better than quiet's, the stale share worst of all
}
SEEDS = [1, 2, 3, 4, 5]


def sweep_dir(d, encounters=50):
    for cell, (a0, guess, exposure, stale, unexplained) in [("baseline", (None, None, 0.0, 0.0, 0))] + list(POLICIES.items()):
        for i, seed in enumerate(SEEDS):
            out = os.path.join(d, "v4", cell, f"seed-{seed}")
            os.makedirs(out)
            noise = (i - 2) * 0.01
            summary = {"changes": 0 if cell == "baseline" else 20,
                       "tracking_success": None if a0 is None else a0 + noise,
                       "guess_tracking_success": None if guess is None else guess,
                       "conflict_exposure_share": exposure + noise / 10,
                       "conflict_exposure_share_ttc_3": exposure * 0.9, "conflict_exposure_share_ttc_5": exposure * 1.1,
                       "conflict_exposure_share_stale_0_5": exposure * 1.3, "conflict_exposure_share_stale_2_0": exposure * 0.7,
                       "stale_share": stale + noise / 10, "encounters": encounters,
                       "denm_unexplained": unexplained if i == 0 else 0, "conflict_exposure_s": 100 * exposure}
            with open(os.path.join(out, "overhead.json"), "w") as f:
                json.dump({"version": overhead.VERSION, "summary": summary}, f)
            with open(os.path.join(out, "sweep-run.json"), "w") as f:
                json.dump({"group": "v4", "cell": cell, "seed": seed}, f)
    return d


def rewrite(d, cell, change):
    for i, seed in enumerate(SEEDS):
        path = os.path.join(d, "v4", cell, f"seed-{seed}", "overhead.json")
        with open(path) as f:
            o = json.load(f)
        change(o["summary"], i)
        with open(path, "w") as f:
            json.dump(o, f)


class Frontier(unittest.TestCase):
    def test_three_measures_and_hard_limit(self):
        with tempfile.TemporaryDirectory() as d:
            result, text = frontier.write_analysis(sweep_dir(d))
            self.assertTrue(os.path.isfile(os.path.join(d, "frontier-v4.svg")))
        c, = result["conditions"]
        self.assertTrue(c["share_in_frontier"])
        self.assertEqual(c["measures"], ["strongest", "stale_share", "conflict_exposure_share"])
        self.assertEqual(sorted(c["frontier"]["primary"]), ["chatty", "quiet", "split"])
        # split owes its place to the conflict exposure share
        self.assertEqual(sorted(c["frontier"]["tracking and stale share"]), ["chatty", "quiet"])
        self.assertEqual(sorted(c["frontier"]["tracking and conflict exposure share"]), ["chatty", "quiet", "split"])
        for name in frontier.SHARE_VARIANTS:   # the share's variants scale every policy alike
            self.assertEqual(sorted(c["frontier"][name]), ["chatty", "quiet", "split"], name)
        by = {p["policy"]: p for p in c["policies"]}
        self.assertFalse(by["lossy"]["within_limit"])
        self.assertEqual(by["lossy"]["warnings_unexplained"], 3)
        self.assertEqual((by["quiet"]["encounters"], c["encounters_min"], c["baseline"]["runs"]), (250, 250, 5))
        self.assertAlmostEqual(by["quiet"]["safety"]["conflict exposure share"]["mean"], 0.10)
        self.assertEqual(c["precision"], {"wide": [], "add_seeds": 0})
        self.assertIn("off the frontier", text)
        self.assertIn("frontier on tracking success, stale share and conflict exposure share", text)

    def test_too_few_encounters_leave_the_share_out(self):
        for encounters in (30, None):   # 150 a cell, below 200; or not counted (an older overhead.json)
            with tempfile.TemporaryDirectory() as d:
                result, text = frontier.write_analysis(sweep_dir(d, encounters))
            c, = result["conditions"]
            self.assertFalse(c["share_in_frontier"])
            self.assertEqual(sorted(c["frontier"]["primary"]), ["chatty", "quiet"])
            self.assertNotIn("TTC 3 s", c["frontier"])
            self.assertIn("reported but not used", text)

    def test_a_tie_within_the_noise_does_not_protect(self):
        # "nearly": quiet's safety within the noise (a hair lower on average), tracking far worse: dominated
        with tempfile.TemporaryDirectory() as d:
            sweep_dir(d)
            for i, seed in enumerate(SEEDS):
                src = os.path.join(d, "v4", "quiet", f"seed-{seed}")
                out = os.path.join(d, "v4", "nearly", f"seed-{seed}")
                os.makedirs(out)
                with open(os.path.join(src, "overhead.json")) as f:
                    o = json.load(f)
                wobble = (0.01, -0.01, 0.01, -0.01, -0.0025)[i]
                o["summary"].update(tracking_success=0.5 + (i - 2) * 0.01, guess_tracking_success=0.25)
                o["summary"]["conflict_exposure_share"] += wobble
                o["summary"]["stale_share"] += wobble
                with open(os.path.join(out, "overhead.json"), "w") as f:
                    json.dump(o, f)
                with open(os.path.join(out, "sweep-run.json"), "w") as f:
                    json.dump({"group": "v4", "cell": "nearly", "seed": seed}, f)
            result, _ = frontier.write_analysis(d)
        self.assertNotIn("nearly", result["conditions"][0]["frontier"]["primary"])

    def test_the_precision_rule(self):
        # quiet's tracking success spread over seeds: its interval is wider than +/- 0.1
        with tempfile.TemporaryDirectory() as d:
            sweep_dir(d)
            rewrite(d, "quiet", lambda s, i: s.update(tracking_success=0.25 + (i - 2) * 0.15, guess_tracking_success=0.1))
            result, text = frontier.write_analysis(d)
        c, = result["conditions"]
        self.assertIn("quiet", c["frontier"]["primary"])
        self.assertEqual(c["precision"]["add_seeds"], 6)
        self.assertEqual([(w["policy"], w["measure"]) for w in c["precision"]["wide"]], [("quiet", "tracking success")])
        self.assertIn("add 6 seeds to every cell (once)", text)

    def test_strongest_attacker_and_intervals(self):
        with tempfile.TemporaryDirectory() as d:
            result, _ = frontier.write_analysis(sweep_dir(d))
        by = {p["policy"]: p for p in result["conditions"][0]["policies"]}
        self.assertEqual(by["quiet"]["strongest"], "guess")      # 0.25 by guessing beats A0's 0.20
        self.assertEqual(by["chatty"]["strongest"], "A0")
        t = by["chatty"]["tracking_success"]
        self.assertAlmostEqual(t["mean"], 0.70)
        self.assertTrue(t["lo"] < 0.70 < t["hi"])
        self.assertEqual(by["quiet"]["tracking_success"]["sd"], 0.0)   # the guessing attacker's level is the same per seed

    def test_seeds_needed(self):
        self.assertEqual(frontier.seeds_needed(0.25), 25)        # (1.96 * 0.25 / 0.1)^2 = 24.01
        self.assertEqual(frontier.seeds_needed(0.0), 2)
        self.assertIsNone(frontier.seeds_needed(None))

    def test_seeds_by_the_conflict_exposure_share(self):
        # sd 0.1 at +/- 0.05 needs (1.96 * 0.1 / 0.05)^2 = 15.4 seeds, more than tracking success at sd 0.1 (4)
        with tempfile.TemporaryDirectory() as d:
            sweep_dir(d)
            rewrite(d, "quiet", lambda s, i: s.update(conflict_exposure_share=0.10 + (i - 2) * 0.0632))
            result, _ = frontier.write_analysis(d)
        by = {p["policy"]: p for p in result["conditions"][0]["policies"]}
        self.assertEqual((by["quiet"]["seeds_driven_by"], by["quiet"]["seeds_needed"]), ("conflict exposure share", 16))

    def test_seeds_by_the_most_spread_attacker(self):
        with tempfile.TemporaryDirectory() as d:
            result, text = frontier.write_analysis(sweep_dir(d))
        by = {p["policy"]: p for p in result["conditions"][0]["policies"]}
        # quiet: the guessing attacker is strongest and never varies, A0 does (sd 0.016): A0 sets the count
        self.assertEqual((by["quiet"]["seeds_driven_by"], by["quiet"]["seeds_needed"]), ("A0", 2))
        self.assertIn("quiet 2 (A0, sd 0.016)", text)

    def test_main(self):
        with tempfile.TemporaryDirectory() as d:
            sweep_dir(d)
            lines = []
            self.assertEqual(frontier.main(argparse.Namespace(dir=d, json=False), log=lines.append), 0)
        self.assertIn("frontier, primary:", lines[0])
        self.assertIn("frontier, tracking and stale share:", lines[0])


if __name__ == "__main__":
    unittest.main()

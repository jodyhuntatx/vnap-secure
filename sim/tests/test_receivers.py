"""vnapsim.receivers: verification, warning probe and conflict exposure on synthetic records (no docker)."""
import math
import os
import sys
import unittest

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from vnapsim import receivers  # noqa: E402
from vnapsim.overhead import extend  # noqa: E402

T0 = 1_800_000_000.0


class TTC(unittest.TestCase):
    def test_head_on(self):
        # 100 m apart, closing at 20 m/s: within 4 m after 4.8 s
        self.assertAlmostEqual(receivers.ttc((0, 0), (10, 0), (100, 0), (-10, 0)), 4.8)

    def test_parallel_and_apart(self):
        self.assertIsNone(receivers.ttc((0, 0), (10, 0), (0, 10), (10, 0)))   # same speed, side by side
        self.assertIsNone(receivers.ttc((0, 0), (10, 0), (-50, 0), (-10, 0)))   # moving away

    def test_crossing_and_overlap(self):
        # both 40 m from the centre at 10 m/s, crossing at right angles: meet at 4 s, within 4 m a little before
        t = receivers.ttc((-40, 0), (10, 0), (0, -40), (0, 10))
        self.assertTrue(3.6 < t < 4.0)
        self.assertEqual(receivers.ttc((0, 0), (0, 0), (1, 1), (0, 0)), 0.0)


def probe_records(triggers, repeat=1.0, copies=5):
    out = []
    for seq, (t, station) in enumerate(triggers, 1):
        out.append({"t": t, "station": station, "seq": seq, "event": "trigger"})
        out += [{"t": t + n * repeat, "station": station, "seq": seq, "event": "send", "n": n} for n in range(copies)]
    return out


class Warnings(unittest.TestCase):
    # car1 changes at T0+10 with a 3 s silent period, then (by its log) carries stationId 900
    history = {"car1": {"changes": [{"t": T0 + 10, "silent_ms": 3000}]}, "rsu": {"changes": []}}
    configured = {"car1": 2, "rsu": 1}

    def run_probe(self, receptions, triggers):
        return receivers.warnings(probe_records(triggers), receptions, {}, self.configured, self.history, [])

    def test_on_time_delayed_and_lost(self):
        triggers = [(T0 + 5, "car1"), (T0 + 11, "car1"), (T0 + 10.5, "car1")]
        receptions = [
            {"t": T0 + 5.02, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2},       # before the change: on time
            {"t": T0 + 13.03, "rx": "rsu", "m": "denm", "seq": 2, "hdr": 900, "orig": 900},  # held back by the silence
            {"t": T0 + 0.5, "rx": "rsu", "m": "cam", "from": 1},
        ]
        w = self.run_probe(receptions, triggers)
        self.assertEqual((w["triggers"], w["deliveries"], w["on_time"], w["delayed"], w["lost"]), (3, 3, 1, 1, 1))
        self.assertEqual(w["in_silence"], 2)
        self.assertEqual(w["lost_outside_silence"], 0)
        self.assertEqual(w["delay_ms_max"], 2030)
        # seq 3: 2.5 s of silence left, copies for 4 s: it should have come through
        self.assertEqual(w["unexplained"], 1)
        self.assertEqual(w["id_leaks"], 0)

    def test_trigger_just_before_the_change(self):
        # 50 ms before the change line: on time when its first copy got out, else held back by the silence
        sent = [{"t": T0 + 9.96, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}]
        w = self.run_probe(sent, [(T0 + 9.95, "car1")])
        self.assertEqual((w["on_time"], w["in_silence"], w["unexplained"]), (1, 0, 0))
        held = [{"t": T0 + 13.01, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 900, "orig": 900}]
        w = self.run_probe(held, [(T0 + 9.95, "car1")])
        self.assertEqual((w["delayed"], w["in_silence"], w["unexplained"]), (1, 1, 0))

    def warn(self, changes, receptions, trigger, copies=10):
        history = {"car1": {"changes": [{"t": T0 + t, "silent_ms": ms} for t, ms in changes]}, "rsu": {"changes": []}}
        cam = [{"t": T0, "rx": "rsu", "m": "cam", "from": 2}]   # the RSU receives
        return receivers.warnings(probe_records([(T0 + trigger, "car1")], copies=copies), receptions + cam, {},
                                  self.configured, history, [])

    def test_change_during_the_silence(self):
        # the second change comes while the first silence (to +18) lasts: silent to +23, past the copies (to +21)
        w = self.warn([(10, 8000), (15, 8000)], [], 12)
        self.assertEqual((w["lost"], w["unexplained"]), (1, 0))
        late = [{"t": T0 + 23.02, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 901, "orig": 901}]
        w = self.warn([(10, 8000), (15, 8000)], late, 12, copies=12)
        self.assertEqual((w["delayed"], w["unexplained"]), (1, 0))

    def test_silences_back_to_back(self):
        # silent to +15.5 and from +16: no copy (sent every second from +11) falls in the gap
        w = self.warn([(10, 5500), (16, 6000)], [], 11)
        self.assertEqual((w["lost"], w["unexplained"]), (1, 0))
        got = [{"t": T0 + 22.02, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 901, "orig": 901}]
        w = self.warn([(10, 5500), (16, 6000)], got, 11, copies=12)
        self.assertEqual((w["delayed"], w["unexplained"]), (1, 0))
        # silent to +13 and from +15: the copy sent at +14 should have come through
        w = self.warn([(10, 3000), (15, 6000)], [], 11)
        self.assertEqual((w["lost"], w["unexplained"]), (1, 1))
        self.assertEqual(w["unexplained_examples"][0]["seq"], 1)

    def test_lost_outside_silence_is_unexplained(self):
        w = self.run_probe([{"t": T0, "rx": "rsu", "m": "cam", "from": 2}], [(T0 + 20, "car1")])
        self.assertEqual((w["lost"], w["lost_outside_silence"], w["unexplained"]), (1, 1, 1))

    def test_identity_leak(self):
        # after the change a DENM still carries the configured stationId 2
        w = self.run_probe([{"t": T0 + 20.01, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}], [(T0 + 20, "car1")])
        self.assertEqual(w["id_leaks"], 1)
        self.assertEqual(w["on_time"], 1)

    def test_copy_sent_before_the_change_is_no_leak(self):
        # the copy handed over at +9.99 carries the old stationId and is received after the change at +10
        w = self.warn([(10, 3000)], [{"t": T0 + 10.02, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}], 9.99)
        self.assertEqual(w["id_leaks"], 0)
        # a copy handed over after the change with the old stationId is one
        w = self.warn([(10, 0)], [{"t": T0 + 11.0, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}], 9.99)
        self.assertEqual(w["id_leaks"], 1)

    def test_startup_left_out(self):
        # a warning triggered before the recording started, received late: left out, not unexplained
        late = [{"t": T0 + 3.0, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}]
        w = receivers.warnings(probe_records([(T0 + 1, "car1")]), late, {}, self.configured, self.history, [], start=T0 + 1.5)
        self.assertEqual((w["deliveries"], w["during_startup"], w["unexplained"]), (0, 1, 0))
        w = receivers.warnings(probe_records([(T0 + 1, "car1")]), late, {}, self.configured, self.history, [])
        self.assertEqual((w["deliveries"], w["unexplained"]), (1, 1))

    def test_startup_per_station(self):
        # the sender came on the air late (its first CAM at 4 s): its warning at 1 s is start-up, not unexplained
        late = [{"t": T0 + 4.0, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}]
        starts = {None: T0, "car1": T0 + 4.0}
        w = receivers.warnings(probe_records([(T0 + 1, "car1")]), late, {}, self.configured, self.history, [], start=starts)
        self.assertEqual((w["deliveries"], w["during_startup"], w["unexplained"]), (0, 1, 0))
        starts = {None: T0, "car1": T0}   # on the air from the start: the 3 s delay is unexplained
        late = [{"t": T0 + 6.0, "rx": "rsu", "m": "denm", "seq": 1, "hdr": 2, "orig": 2}]
        w = receivers.warnings(probe_records([(T0 + 3, "car1")]), late, {}, self.configured, self.history, [], start=starts)
        self.assertEqual((w["deliveries"], w["unexplained"]), (1, 1))

    def test_cut_off_by_the_end_of_the_run(self):
        # triggered at +11 in the silence to +13; the next copy goes out by +14 (repeats every second); the
        # receiver stopped at +13.5: left out, not unexplained
        cams = [{"t": T0 + 13.5, "rx": "rsu", "m": "cam", "from": 2}]
        w = receivers.warnings(probe_records([(T0 + 11, "car1")]), cams, {}, self.configured, self.history, [],
                               end={None: T0 + 13.5, "rsu": T0 + 13.5})
        self.assertEqual((w["deliveries"], w["at_end"], w["unexplained"]), (0, 1, 0))
        # stopped at +14.5: the warning should have come through
        w = receivers.warnings(probe_records([(T0 + 11, "car1")]), cams, {}, self.configured, self.history, [],
                               end={None: T0 + 14.5, "rsu": T0 + 14.5})
        self.assertEqual((w["deliveries"], w["at_end"], w["unexplained"]), (1, 0, 1))

    def test_no_probe(self):
        self.assertIsNone(receivers.warnings([], [], {}, {}, {}, []))


class Verification(unittest.TestCase):
    def test_failures_after_change(self):
        owner = {2: ("car1", None), 900: ("car1", T0 + 10), 1: ("rsu", None)}
        changes = {"car1": [(T0 + 10, 900)]}
        rows = [{"t": T0 + 1, "rx": "rsu", "m": "cam", "from": 2, "sec": True, "rep": "Success"},
                {"t": T0 + 10.2, "rx": "rsu", "m": "cam", "from": 900, "sec": True, "rep": "Incompatible_Protocol"},
                {"t": T0 + 11.0, "rx": "rsu", "m": "cam", "from": 900, "sec": True, "rep": "Success"},
                {"t": T0 + 30.0, "rx": "rsu", "m": "cam", "from": 900, "sec": True, "rep": "False_Signature"},
                {"t": T0 + 2, "rx": "car1", "m": "cam", "from": 1, "sec": False, "rep": None}]
        v = receivers.verification(rows, owner, changes)
        self.assertEqual((v["received"], v["failed"], v["failed_after_change"]), (5, 2, 1))
        rsu = next(r for r in v["receivers"] if r["receiver"] == "rsu")
        self.assertEqual(rsu["reports"], {"Incompatible_Protocol": 1, "False_Signature": 1})
        self.assertEqual(v["changes"][0]["receivers"], 1)

    def test_failures_while_the_receiver_starts(self):
        # the RSU comes on the air at T0: a digest CAM it cannot verify in its first 2 s counts as start-up
        owner, changes = {2: ("car1", None), 1: ("rsu", None)}, {}
        rows = [{"t": T0, "rx": "rsu", "m": "cam", "from": 2, "sec": True, "rep": "Signer_Certificate_Not_Found"},
                {"t": T0 + 1.9, "rx": "rsu", "m": "cam", "from": 2, "sec": True, "rep": "Signer_Certificate_Not_Found"},
                {"t": T0 + 2.1, "rx": "rsu", "m": "cam", "from": 2, "sec": True, "rep": "Signer_Certificate_Not_Found"}]
        v = receivers.verification(rows, owner, changes)
        self.assertEqual((v["failed"], v["failed_startup"]), (1, 2))
        self.assertEqual(v["receivers"][0]["reports"], {"Signer_Certificate_Not_Found": 3})

    def test_identities_from_logs(self):
        status = {"stations": [{"name": "car1", "station_id": 2}, {"name": "rsu", "station_id": 1}]}
        logs = {"car1": "2027-01-15T08:00:10.000000000Z [IDCHANGE] facilities: stationId 2 -> 900 (id 0011)\n"}
        owner, changes = receivers.identities(status, logs)
        self.assertEqual(owner[900][0], "car1")
        self.assertEqual(owner[2], ("car1", None))
        self.assertEqual([sid for _, sid in changes["car1"]], [900])


def path_track(at, seconds, lat0=40.0, lon0=-8.0):
    """5 Hz true positions along at(tau) -> (x m, y m, speed, heading)."""
    out = []
    for k in range(int(seconds * 5) + 1):
        x, y, speed, heading = at(k / 5)
        out.append((T0 + k / 5, lat0 + y / 111195.0, lon0 + x / (111195.0 * math.cos(math.radians(lat0))), speed, heading))
    return out


def track(start_xy, v, seconds, lat0=40.0, lon0=-8.0):
    """5 Hz true positions moving at constant velocity v (m/s east, north) from start_xy (m)."""
    import math
    out = []
    for k in range(int(seconds * 5) + 1):
        t = T0 + k / 5
        x, y = start_xy[0] + v[0] * k / 5, start_xy[1] + v[1] * k / 5
        speed = math.hypot(*v)
        heading = math.degrees(math.atan2(v[0], v[1])) % 360
        out.append((t, lat0 + y / 111195.0, lon0 + x / (111195.0 * math.cos(math.radians(lat0))), speed, heading))
    return out


def cams_of(tr, every=0.2, silent=None):
    """CAMs from a true track, one per `every` s, none in the silent (from, to) window."""
    out, last = [], None
    for t, lat, lon, speed, heading in tr:
        if silent and silent[0] <= t - T0 < silent[1]:
            continue
        if last is None or t - last >= every - 1e-6:
            out.append((t, "c", 100, False, lat, lon, speed, heading, 0))
            last = t
    return out


class Conflicts(unittest.TestCase):
    def setUp(self):
        # car1 from the west and car2 from the south, 10 m/s, both reaching the centre at 6 s
        self.tracks = {2: track((-60, 0), (10, 0), 10), 3: track((0, -60), (0, 10), 10)}
        self.vehicle_of = {2: "car1", 3: "car2"}

    def test_conflict_with_fresh_information(self):
        c = receivers.conflicts(self.tracks, {"car1": cams_of(self.tracks[2]), "car2": cams_of(self.tracks[3])},
                                self.vehicle_of, 1.0, [], extend)
        self.assertEqual(c["conflicts"], 2)   # each vehicle about the other
        self.assertGreater(c["conflict_s"], 2.0)
        self.assertLess(c["exposure_s"], 0.5)
        self.assertEqual(c["missed"], 0)

    def test_silent_vehicle_is_missed(self):
        # car2 silent from 0.5 s to 9 s (the conflict starts at 1.7 s): car1's information about it is stale through the whole conflict
        cams = {"car1": cams_of(self.tracks[2]), "car2": cams_of(self.tracks[3], silent=(0.5, 9))}
        c = receivers.conflicts(self.tracks, cams, self.vehicle_of, 1.0, [], extend)
        self.assertEqual(c["missed"], 1)
        pair = next(p for p in c["pairs"] if p["receiver"] == "car1")
        self.assertAlmostEqual(pair["exposure_s"], pair["conflict_s"], places=1)
        other = next(p for p in c["pairs"] if p["receiver"] == "car2")
        self.assertLess(other["exposure_s"], 0.5)

    def test_ttc_threshold(self):
        # a higher TTC threshold starts the conflict earlier. At 3 s car1 knows nothing of car2 through its conflict
        # and car2 is informed: half the conflict time is exposed. At 5 s the conflict starts at 0.4 s, before car2
        # goes silent, so car1 is informed for a moment and the share is lower
        cams = {"car1": cams_of(self.tracks[2]), "car2": cams_of(self.tracks[3], silent=(0.5, 9))}
        c3, c5 = (receivers.conflicts(self.tracks, cams, self.vehicle_of, 1.0, [], extend, ttc_s=t) for t in (3.0, 5.0))
        self.assertEqual((c3["ttc_s"], c5["ttc_s"]), (3.0, 5.0))
        self.assertLess(c3["conflict_s"], c5["conflict_s"])
        self.assertEqual(c3["exposure_share"], 0.5)
        self.assertLess(c5["exposure_share"], c3["exposure_share"])

    def test_oncoming_vehicles_pass_in_their_lanes(self):
        # car1 east and car2 west along the same road: head-on on the centreline, no conflict on a real road
        tracks = {2: track((-60, 0), (10, 0), 10), 3: track((60, 0), (-10, 0), 10)}
        c = receivers.conflicts(tracks, {"car1": cams_of(tracks[2]), "car2": cams_of(tracks[3])},
                                self.vehicle_of, 1.0, [], extend)
        self.assertEqual((c["conflicts"], c["conflict_s"]), (0, 0.0))
        self.assertGreater(c["oncoming_s"], 2.0)
        # car2 catching up with car1 in the same direction is one (a rear-end conflict)
        tracks = {2: track((0, 0), (5, 0), 10), 3: track((-40, 0), (15, 0), 10)}
        c = receivers.conflicts(tracks, {"car1": cams_of(tracks[2]), "car2": cams_of(tracks[3])},
                                self.vehicle_of, 1.0, [], extend)
        self.assertEqual((c["conflicts"], c["oncoming_s"]), (2, 0.0))

    def lanes(self, tracks):
        return receivers.conflicts(tracks, {"car1": cams_of(tracks[2]), "car2": cams_of(tracks[3])},
                                   self.vehicle_of, 1.0, [], extend, road="lanes")

    def test_lanes_oncoming_is_no_conflict(self):
        # east in the southern lane, west in the northern one: footprints 1.7 m apart as they pass
        c = self.lanes({2: track((-60, -1.75), (10, 0), 10), 3: track((60, 1.75), (-10, 0), 10)})
        self.assertEqual((c["conflicts"], c["encounters"]), (0, 0))

    def test_lanes_left_turn_across_the_oncoming_lane(self):
        # car1 north in its lane, then left on an 11 m arc across the southbound lane (x = -1.75), where car2
        # comes straight down; they meet about 8 s in
        def turning(tau):
            if tau < 6.15:
                return 1.75, -40 + 5 * tau, 5.0, 0.0
            a = (tau - 6.15) * 5 / 11
            if a < math.pi / 2:
                return -9.25 + 11 * math.cos(a), -9.25 + 11 * math.sin(a), 5.0, (-math.degrees(a)) % 360
            return -9.25 - 5 * (tau - 6.15 - 11 * math.pi / 10), 1.75, 5.0, 270.0
        c = self.lanes({2: path_track(turning, 12), 3: track((-1.75, 62.5), (0, -8), 12)})
        self.assertEqual((c["conflicts"], c["encounters"]), (2, 1))
        self.assertGreater(c["conflict_s"], 6.0)   # 4 s and more each way

    def test_lanes_rear_end_and_crossing(self):
        rear = self.lanes({2: track((0, -1.75), (5, 0), 10), 3: track((-40, -1.75), (15, 0), 10)})
        self.assertEqual(rear["encounters"], 1)
        crossing = self.lanes({2: track((-60, -1.75), (10, 0), 10), 3: track((1.75, -60), (0, 10), 10)})
        self.assertEqual(crossing["encounters"], 1)
        self.assertEqual(crossing["missed"], 0)   # fresh CAMs: each saw the other coming
        self.assertEqual(crossing["road"], "lanes")

    def test_outage_ticks_left_out(self):
        cams = {"car1": cams_of(self.tracks[2]), "car2": cams_of(self.tracks[3], silent=(0.5, 9))}
        c = receivers.conflicts(self.tracks, cams, self.vehicle_of, 1.0, [(T0, T0 + 10)], extend)
        self.assertEqual(c["conflicts"], 0)

    def test_one_vehicle(self):
        self.assertIsNone(receivers.conflicts({2: self.tracks[2]}, {"car1": []}, self.vehicle_of, 1.0, [], extend))


if __name__ == "__main__":
    unittest.main()

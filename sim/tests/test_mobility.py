"""Mix zone and dynamic mix zone logic of the mobility client (sim/images/mobility/mobility.py)."""

import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
# the client imports paho-mqtt, which only its image has: the zone logic does not use it
paho = types.ModuleType("paho")
paho.mqtt = types.ModuleType("paho.mqtt")
paho.mqtt.client = types.ModuleType("paho.mqtt.client")
for name, module in (("paho", paho), ("paho.mqtt", paho.mqtt), ("paho.mqtt.client", paho.mqtt.client)):
    sys.modules.setdefault(name, module)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "images", "mobility"))
import math  # noqa: E402
from mobility import (CentrelineCrossingVehicle, CrossingVehicle, DynamicMixZone, HoldOff, MixZone,  # noqa: E402
                      distance, random_phases, zone_events)

IN, OUT = (40.0, -8.0), (40.01, -8.0)   # the zone's centre; about 1.1 km north of it


def zone(min_vehicles=None, stations=(2, 3, 4)):
    raw = {"name": "z", "center": list(IN), "radius_m": 40}
    if min_vehicles is not None:
        raw["min_vehicles"] = min_vehicles
    return MixZone(raw, [types.SimpleNamespace(station_id=s) for s in stations])


def tick(z, *inside):
    return z.update({s: IN if s in inside else OUT for s in z.stations})


class MixZoneTest(unittest.TestCase):
    def test_default_changes_each_vehicle_on_entry(self):
        z = zone()
        self.assertEqual(tick(z), ([], 0, []))
        self.assertEqual(tick(z, 2), ([2], 1, []))
        self.assertEqual(tick(z, 2), ([], 1, []))          # once per visit
        self.assertEqual(tick(z, 2, 3), ([3], 2, []))
        self.assertEqual(tick(z), ([], 0, []))
        self.assertEqual(tick(z, 2), ([2], 1, []))          # the next visit

    def test_a_vehicle_starting_inside_does_not_change(self):
        z = zone()
        self.assertEqual(tick(z, 2), ([], 1, []))

    def test_waiting_vehicles_change_together_at_the_threshold(self):
        z = zone(3)
        tick(z)
        self.assertEqual(tick(z, 2), ([], 1, []))
        self.assertEqual(tick(z, 2, 3), ([], 2, []))
        self.assertEqual(tick(z, 2, 3, 4), ([2, 3, 4], 3, []))
        self.assertEqual(tick(z, 2, 3, 4), ([], 3, []))

    def test_later_arrival_changes_on_entry_while_the_threshold_holds(self):
        z = zone(2)
        tick(z)
        tick(z, 2)
        self.assertEqual(tick(z, 2, 3), ([2, 3], 2, []))
        self.assertEqual(tick(z, 2, 3, 4), ([4], 3, []))

    def test_a_vehicle_that_never_meets_the_threshold_keeps_its_pseudonym(self):
        z = zone(2)
        tick(z)
        self.assertEqual(tick(z, 2), ([], 1, []))
        self.assertEqual(tick(z), ([], 0, [2]))             # left without a change
        self.assertEqual(tick(z, 3), ([], 1, []))           # 2 is no longer waiting
        self.assertEqual(tick(z, 3, 4), ([3, 4], 2, []))

    def test_a_vehicle_that_started_inside_counts_but_does_not_change(self):
        z = zone(2)
        tick(z, 2)
        self.assertEqual(tick(z, 2, 3), ([3], 2, []))

    def test_min_vehicles_must_fit_the_watched_stations(self):
        for bad in (0, 4):
            with self.assertRaises(ValueError):
                zone(bad)


if __name__ == "__main__":
    unittest.main()


NEAR = (40.0002, -8.0)   # about 22 m north of IN


def dynamic(stations, radius=50, cooldown=30):
    return DynamicMixZone({"radius_m": radius, "cooldown_s": cooldown,
                           "stations": [{"station_id": s, "min_vehicles": n} for s, n in stations.items()]},
                          [types.SimpleNamespace(station_id=s) for s in (2, 3, 4, 5)])


class DynamicMixZoneTest(unittest.TestCase):
    def test_changes_together_when_enough_are_near_and_again_after_the_cooldown(self):
        d = dynamic({2: 3, 3: 3, 4: 3})
        apart = {2: IN, 3: NEAR, 4: OUT, 5: IN}             # station 5 is near but does not take part
        together = {2: IN, 3: NEAR, 4: IN, 5: OUT}
        self.assertEqual(d.update(40.0, apart), [])
        self.assertEqual(d.update(40.2, together), [(2, 3), (3, 3), (4, 3)])
        self.assertEqual(d.update(50.0, together), [])      # cooldown
        self.assertEqual(d.update(70.2, together), [(2, 3), (3, 3), (4, 3)])
        self.assertEqual(d.update(110.0, apart), [])

    def test_no_change_before_the_first_cooldown(self):
        d = dynamic({2: 2, 3: 2})
        self.assertEqual(d.update(29.8, {2: IN, 3: IN, 4: OUT, 5: OUT}), [])
        self.assertEqual(d.update(30.0, {2: IN, 3: IN, 4: OUT, 5: OUT}), [(2, 2), (3, 2)])

    def test_each_station_has_its_own_threshold(self):
        d = dynamic({2: 2, 3: 3, 4: 1}, cooldown=10)
        self.assertEqual(d.update(10.0, {2: IN, 3: NEAR, 4: OUT, 5: OUT}), [(2, 2), (4, 1)])   # 3 needs three, 4 nobody
        self.assertEqual(d.update(12.0, {2: IN, 3: NEAR, 4: IN, 5: OUT}), [(3, 3)])

    def test_configuration_is_checked(self):
        for stations, kw in (({2: 4, 3: 2}, {}), ({9: 2}, {}), ({}, {}), ({2: 2, 3: 2}, {"radius": 0}), ({2: 2, 3: 2}, {"cooldown": 0})):
            with self.assertRaises(ValueError):
                dynamic(stations, **kw)


class HoldOffTest(unittest.TestCase):
    """A mix zone and the dynamic mix zone together: one change event per vehicle per cooldown_s."""

    def setUp(self):
        self.zone = zone(stations=(2, 3, 4, 5))
        self.dyn = dynamic({2: 3, 3: 3, 4: 3}, cooldown=30)
        self.hold = HoldOff(30)

    def events(self, t, positions):
        # vehicles not given are far from the zone and from each other
        apart = {s: (40.01 + 0.01 * s, -8.0) for s in (2, 3, 4, 5)}
        return zone_events(t, apart | positions, [self.zone], self.dyn, self.hold)

    def test_the_dynamic_zone_first_holds_off_the_mix_zone(self):
        self.events(39.0, {})
        # three near each other just outside the 40 m zone (about 44 m north of it)
        near = (40.0004, -8.0)
        self.assertEqual(self.events(40.0, {2: near, 3: near, 4: near}),
                         [(2, "dynamic", (3,)), (3, "dynamic", (3,)), (4, "dynamic", (3,))])
        held = self.events(40.8, {2: IN, 3: near, 4: near})
        self.assertEqual(len(held), 1)
        station, kind, (trigger, since, by) = held[0]
        self.assertEqual((station, kind, trigger, by), (2, "held", "mix zone z", "dynamic mix zone"))
        self.assertAlmostEqual(since, 0.8)

    def test_the_mix_zone_first_holds_off_the_dynamic_zone_and_restarts_its_cooldown(self):
        self.events(39.0, {})
        self.assertEqual(self.events(40.0, {2: IN}), [(2, "zone", ("z", 1, 1))])
        out = self.events(42.0, {2: NEAR, 3: NEAR, 4: (40.0001, -8.0)})
        self.assertEqual([(s, k) for s, k, _ in out], [(3, "zone"), (4, "zone"), (2, "held"), (3, "held"), (4, "held")])   # 3 and 4 just changed too
        self.assertEqual(self.dyn.last[2], 40.0)            # its cooldown counts from the change at 40 s
        # 30 s after the mix zone's change the dynamic zone may change it again
        self.assertEqual([(s, k) for s, k, _ in self.events(70.0, {2: NEAR, 3: NEAR, 4: NEAR})],
                         [(2, "dynamic")])

    def test_without_a_hold_off_both_triggers_send(self):
        self.hold = HoldOff(0)
        self.events(39.0, {})
        out = self.events(40.0, {2: IN, 3: NEAR, 4: IN})
        self.assertEqual(sorted(k for s, k, _ in out if s == 2), ["dynamic", "zone"])


class LanesTest(unittest.TestCase):
    CENTRE = (40.208106, -8.4197756)

    def vehicle(self, cls=CrossingVehicle, kmh=50, start=0.0):
        return cls({"station_id": 2, "crossing": list(self.CENTRE), "arm_m": 150, "start_arm": "east",
                    "speed_kmh": kmh, "start_s": start}, "x", 301)

    def xy(self, ll):
        return ((ll[1] - self.CENTRE[1]) * 111195 * math.cos(math.radians(self.CENTRE[0])), (ll[0] - self.CENTRE[0]) * 111195)

    def drive(self, v, seconds=600, dt=0.2):
        return [(k * dt, self.xy(v.state(k * dt)[0]), *v.state(k * dt)[1:]) for k in range(1, int(seconds / dt))]

    def test_in_the_right_lane_on_every_straight(self):
        for t, (x, y), speed, heading in self.drive(self.vehicle()):
            h = round(heading) % 360
            if h in (0, 180):
                road = min((0, 150, -150), key=lambda c: abs(x - c))
                self.assertAlmostEqual((x - road) * (1 if h == 0 else -1), 1.75, places=2)
            elif h in (90, 270):
                road = min((0, 150, -150), key=lambda c: abs(y - c))
                self.assertAlmostEqual((road - y) * (1 if h == 90 else -1), 1.75, places=2)

    def test_slows_for_turns_and_moves_smoothly(self):
        path = self.drive(self.vehicle())
        self.assertAlmostEqual(min(p[2] for p in path) * 3.6, math.sqrt(3.0 * 6.0) * 3.6, places=1)   # a right turn
        for (t0, a, s0, _), (t1, b, s1, _) in zip(path, path[1:]):
            self.assertLess(abs(math.dist(a, b) - (s0 + s1) / 2 * (t1 - t0)), 0.05)   # no jumps

    def test_same_route_as_the_centreline_model(self):
        lanes, centre = self.vehicle(), self.vehicle(CentrelineCrossingVehicle)
        lanes.state(600)
        centre.state(600)
        n = min(len(lanes.pending_log), len(centre.pending_log))
        self.assertEqual([x.split(": ", 1)[1] for x in lanes.pending_log[:n]],
                         [x.split(": ", 1)[1] for x in centre.pending_log[:n]])

    def test_negative_start_is_already_driving(self):
        v = self.vehicle(start=-30.0)
        self.assertGreater(v.state(0.0)[1], 0)
        self.assertEqual(self.vehicle(start=5.0).state(1.0)[1], 0.0)   # waiting at the start arm

    def test_random_start_phases(self):
        raws = [{"station_id": i + 2, "crossing": list(self.CENTRE), "start_arm": arm, "speed_kmh": 30 + 2 * i}
                for i, arm in enumerate(["east", "north", "west", "south"] * 3)]
        a, b = random_phases(raws, CrossingVehicle, "x", 501), random_phases(raws, CrossingVehicle, "x", 501)
        self.assertEqual(a, b)                                   # from the seed
        self.assertNotEqual(a, random_phases(raws, CrossingVehicle, "x", 502))
        self.assertTrue(all(v["start_s"] < 0 for v in a))
        at0 = [CrossingVehicle(v, "x", 501).state(0.0)[0] for v in a]
        self.assertGreaterEqual(min(distance(p, q) for i, p in enumerate(at0) for q in at0[i + 1:]), 20.0)


#!/usr/bin/env python3
"""Mobility client: moves V2X stations along routes.

Publishes each vehicle's position on the control channel broker, topic
<topic_prefix>/<station_id> (default vnap/position/<station_id>), as JSON
{"lat": deg, "lon": deg, "speed": m/s, "heading": deg from north}. socktap started with
--position-control-broker applies it to its CAMs and GeoNetworking position vector.

Configuration: JSON in the environment variable MOBILITY_CONFIG (or a file given as the only
argument):
  {"broker": "pseudo-broker", "port": 1883, "topic_prefix": "vnap/position", "rate_hz": 5,
   "vehicles": [{"station_id": 2, "route": [[40.208106, -8.4227848], [40.208106, -8.4167664]],
                 "speed_kmh": 50, "start_s": 0, "loop": true}]}
A vehicle waits at its first waypoint until start_s, then drives the route at constant speed.
With loop it drives back to the first waypoint and starts over; without, it stops at the end.

Random turns: instead of "route", {"crossing": [lat, lon], "arm_m": 150, "start_arm": "east"}
drives laps through a four-way crossing whose four roads (arms) end on a square ring road.
Each lap: from the end of the arrival arm to the crossing, a random turn there (left,
straight or right; no U-turn), out to the end of the exit arm, a random direction along the
ring to the next arm, and back in on that arm, which is the next lap's arrival arm. Every lap
is 4 x arm_m long, so vehicles keep their relative timing. "seed" (top level) makes the
choices reproducible; each lap's choices are logged. A negative start_s starts the vehicle as if
it had been driving for that long: so far along its laps, wherever its turns took it.
"road" (top level): "lanes" (default) drives each direction in its own lane, 1.75 m right of the
centreline (right-hand traffic), through every turn on a circular arc (6 m right, 11 m left: a left
turn sweeps across the oncoming lane), braking before a turn to what 3 m/s^2 of lateral
acceleration allows and speeding up after it at 2 m/s^2; "centreline" is the earlier model, on the
centrelines with turns at the corner points at full speed. The same seed drives the same route.
"start_phase" (top level): "random" starts each crossing vehicle at a random point of its laps (a
negative start_s up to one lap), drawn from the seed, at least 20 m from every other vehicle;
"layout" (default) keeps each vehicle's start_s.

Mix zones (optional): "mix_zones": [{"name": "x", "center": [lat, lon], "radius_m": 40,
"stations": [2, 3]}] sends a pseudonym change event to a vehicle each time it enters a zone
(topic <pseudonym_topic>/<station_id>/change, default vnap/pseudonym), so ID changes happen
where vehicles can be confused with each other. Without "stations", every vehicle is watched.
"min_vehicles": n (default 1) makes the change conditional on company: a vehicle that entered
changes only once at least n watched vehicles are inside the zone. Those waiting then change
together, and later arrivals change on entry while n or more are inside. A vehicle that leaves
before that keeps its pseudonym.

Dynamic mix zone (optional): "dynamic_mix_zone": {"radius_m": 50, "cooldown_s": 30,
"stations": [{"station_id": 2, "min_vehicles": 3}]} is a mix zone that travels with the
vehicles: a listed vehicle gets a pseudonym change event when at least its min_vehicles
listed vehicles (itself included) are within radius_m of it, at most once per cooldown_s.
The first change comes cooldown_s after the start at the earliest. Vehicles that meet with
the same threshold change in the same tick. The positions are the true ones (this client
knows them all), not what a vehicle heard on the radio.
With both, a vehicle gets at most one change event per cooldown_s from either: the first trigger
to fire changes it, and the others are held off (logged as "held off", no event sent).
Broker account (optional): CONTROL_USERNAME / CONTROL_PASSWORD.

Position recorder: every tick's true positions go to "record" (default /logs/positions.jsonl;
"" turns it off), one JSON line per tick: {"t": <Unix time>, "v": {"<station id>": [lat, lon,
speed m/s, heading]}}. The analysis of a run reads it for position error and distances (the
log above has a position only every 10 s). A tick much later than the rate asks for shows the
host stalled (a gap between two lines).
"""
import json
import math
import os
import random
import signal
import sys
import time

import paho.mqtt.client as mqtt

EARTH_RADIUS = 6371008.8  # m (mean radius)
LOG_EVERY = 10.0  # s
RECORD = "/logs/positions.jsonl"


def distance(a, b):
    """Great-circle distance in m between (lat, lon) points (haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_RADIUS * math.asin(math.sqrt(h))


def bearing(a, b):
    """Initial bearing in degrees (0 = north, clockwise) from a to b."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return math.degrees(math.atan2(y, x)) % 360.0


class Vehicle:
    def __init__(self, raw, prefix):
        self.station_id = int(raw["station_id"])
        points = [tuple(float(c) for c in p) for p in raw["route"]]
        if len(points) < 2:
            raise ValueError(f"vehicle {self.station_id}: a route needs at least two waypoints")
        for lat, lon in points:
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError(f"vehicle {self.station_id}: waypoint ({lat}, {lon}) out of range")
        self.loop = bool(raw.get("loop", False))
        if self.loop and points[0] != points[-1]:
            points.append(points[0])  # closing segment back to the start
        self.segments = []  # (start, end, length m, bearing deg)
        for a, b in zip(points, points[1:]):
            if a != b:
                self.segments.append((a, b, distance(a, b), bearing(a, b)))
        self.length = sum(s[2] for s in self.segments)
        if self.length <= 0:
            raise ValueError(f"vehicle {self.station_id}: route has zero length")
        self.speed = float(raw.get("speed_kmh", 50)) / 3.6
        if not (0 < self.speed <= 163.82):
            raise ValueError(f"vehicle {self.station_id}: speed_kmh must be in (0, 589.7]")
        self.start = float(raw.get("start_s", 0))
        self.topic = raw.get("topic") or f"{prefix}/{self.station_id}"

    def state(self, t):
        """Position, speed and heading t seconds after the client started."""
        driven = (t - self.start) * self.speed
        if driven <= 0:
            a, b, _, head = self.segments[0]
            return a, 0.0, head
        if driven >= self.length and not self.loop:
            a, b, _, head = self.segments[-1]
            return b, 0.0, head
        driven %= self.length
        for a, b, length, head in self.segments:
            if driven <= length:
                f = driven / length
                # linear interpolation is accurate enough for segments of a few km
                return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), self.speed, head
            driven -= length
        a, b, _, head = self.segments[-1]
        return b, self.speed, head


class MixZone:
    def __init__(self, raw, vehicles):
        self.name = str(raw.get("name", "zone"))
        self.center = tuple(float(c) for c in raw["center"])
        self.radius = float(raw.get("radius_m", 40))
        if self.radius <= 0:
            raise ValueError(f"mix zone {self.name}: radius_m must be > 0")
        ids = {v.station_id for v in vehicles}
        self.stations = set(int(s) for s in raw.get("stations", ids))
        if not self.stations <= ids:
            raise ValueError(f"mix zone {self.name}: stations {sorted(self.stations - ids)} have no route")
        self.min_vehicles = int(raw.get("min_vehicles", 1))
        if not 1 <= self.min_vehicles <= len(self.stations):
            raise ValueError(f"mix zone {self.name}: min_vehicles must be 1..{len(self.stations)} (the watched stations)")
        self.inside = {}  # station id -> inside at the last tick (None: not evaluated yet)
        self.waiting = set()  # entered and not changed yet in this visit

    def update(self, positions):
        """One tick, with every vehicle's position (station id -> (lat, lon)). Returns (stations
        to send a change event now, watched vehicles inside, stations that left unchanged).
        A vehicle waits from its entry (not when it starts inside) until min_vehicles are inside."""
        left = []
        for station_id in sorted(self.stations):
            inside = distance(positions[station_id], self.center) <= self.radius
            was = self.inside.get(station_id)
            self.inside[station_id] = inside
            if inside and was is False:
                self.waiting.add(station_id)
            elif not inside and station_id in self.waiting:
                self.waiting.discard(station_id)
                left.append(station_id)
        count = sum(self.inside.values())
        change = sorted(self.waiting) if count >= self.min_vehicles else []
        self.waiting.difference_update(change)
        return change, count, left


class DynamicMixZone:
    """Pseudonym changes when enough vehicles are near each other (see the module docstring)."""

    def __init__(self, raw, vehicles):
        self.radius = float(raw.get("radius_m", 50))
        if self.radius <= 0:
            raise ValueError("dynamic mix zone: radius_m must be > 0")
        self.cooldown = float(raw.get("cooldown_s", 30))
        if self.cooldown < 1:
            raise ValueError("dynamic mix zone: cooldown_s must be >= 1")
        self.members = {int(s["station_id"]): int(s.get("min_vehicles", 2)) for s in raw.get("stations", [])}
        ids = {v.station_id for v in vehicles}
        if not self.members or not set(self.members) <= ids:
            raise ValueError(f"dynamic mix zone: stations {sorted(set(self.members) - ids)} have no route"
                             if self.members else "dynamic mix zone: no stations")
        for station_id, minimum in self.members.items():
            if not 1 <= minimum <= len(self.members):
                raise ValueError(f"dynamic mix zone: station {station_id}: min_vehicles must be 1..{len(self.members)}")
        self.last = {}  # station id -> time of its last change here (none yet: the start)

    def update(self, t, positions):
        """One tick at time t (s since the start), with every vehicle's position. Returns
        [(station to send a change event now, participating vehicles within the radius)]."""
        change = []
        for station_id, minimum in sorted(self.members.items()):
            if t - self.last.get(station_id, 0.0) < self.cooldown:
                continue
            near = sum(1 for other in self.members if distance(positions[station_id], positions[other]) <= self.radius)
            if near >= minimum:
                self.last[station_id] = t
                change.append((station_id, near))
        return change


class HoldOff:
    """The last change event of each vehicle, from any trigger. With mix zones and a dynamic mix
    zone together, the first trigger to fire changes the vehicle and the others are held off for
    `seconds` (the dynamic zone's cooldown_s): a second event would otherwise be rejected by the
    station (min_interval_ms) or change the pseudonym again within the first change's silent
    period, spending a pseudonym for nothing."""

    def __init__(self, seconds):
        self.seconds = float(seconds)
        self.last = {}  # station id -> (time, trigger) of its last change event

    def held(self, station_id, t):
        """(seconds since, trigger) of the change that holds this one off, or None."""
        last = self.last.get(station_id)
        if last is not None and t - last[0] < self.seconds:
            return t - last[0], last[1]
        return None

    def changed(self, station_id, t, trigger):
        self.last[station_id] = (t, trigger)


def zone_events(t, positions, zones, dynamic, holdoff):
    """One tick of the mix zones and the dynamic mix zone. Returns [(station id, kind, detail)]:
    ("zone", (zone name, vehicles inside, its min_vehicles)) and ("dynamic", (vehicles near,))
    are change events to send; ("left", (zone name, min_vehicles)) a vehicle that left a zone
    unchanged; ("held", (trigger, seconds since, earlier trigger)) a change held off by holdoff."""
    out = []
    for z in zones:
        change, count, left = z.update(positions)
        out += [(s, "left", (z.name, z.min_vehicles)) for s in left]
        for station_id in change:
            trigger = f"mix zone {z.name}"
            if held := holdoff.held(station_id, t):
                out.append((station_id, "held", (trigger, *held)))
            else:
                holdoff.changed(station_id, t, trigger)
                out.append((station_id, "zone", (z.name, count, z.min_vehicles)))
    for station_id, near in (dynamic.update(t, positions) if dynamic else []):
        trigger = "dynamic mix zone"
        if held := holdoff.held(station_id, t):
            dynamic.last[station_id] = t - held[0]   # its cooldown counts from the change that held it off
            out.append((station_id, "held", (trigger, *held)))
        else:
            holdoff.changed(station_id, t, trigger)
            out.append((station_id, "dynamic", (near,)))
    return out


ARMS = {"north": (1, 0), "east": (0, 1), "south": (-1, 0), "west": (0, -1)}


class CentrelineCrossingVehicle:
    """Laps through a four-way crossing with random turns on the roads' centrelines, turning at the
    corner points at full speed: the model before lanes (road "centreline")."""

    def __init__(self, raw, prefix, seed):
        self.station_id = int(raw["station_id"])
        self.center = tuple(float(c) for c in raw["crossing"])
        self.arm = float(raw.get("arm_m", 150))
        if self.arm <= 0:
            raise ValueError(f"vehicle {self.station_id}: arm_m must be > 0")
        self.arrival = raw.get("start_arm", "east")
        if self.arrival not in ARMS:
            raise ValueError(f"vehicle {self.station_id}: start_arm must be one of {', '.join(ARMS)}")
        self.speed = float(raw.get("speed_kmh", 50)) / 3.6
        if not (0 < self.speed <= 163.82):
            raise ValueError(f"vehicle {self.station_id}: speed_kmh must be in (0, 589.7]")
        self.start = float(raw.get("start_s", 0))
        self.topic = raw.get("topic") or f"{prefix}/{self.station_id}"
        self.loop = True
        self.rng = random.Random(f"{seed}/{self.station_id}")
        self.segments, self.length, self.laps = [], 0.0, 0
        self.pending_log = []
        self._add_lap()

    def point(self, *arms):
        """Centre plus arm_m along each given arm (an arm end, or a ring corner for two arms)."""
        north = sum(ARMS[a][0] for a in arms) * self.arm
        east = sum(ARMS[a][1] for a in arms) * self.arm
        lat = self.center[0] + north / 111195.0
        lon = self.center[1] + east / (111195.0 * math.cos(math.radians(self.center[0])))
        return (lat, lon)

    @staticmethod
    def turn_name(arrival, exit_arm):
        """Turn seen by a driver coming in on 'arrival' and leaving on 'exit_arm'."""
        hn, he = (-ARMS[arrival][0], -ARMS[arrival][1])   # heading towards the centre
        en, ee = ARMS[exit_arm]
        if (en, ee) == (hn, he):
            return "straight"
        # z of heading x exit in (east, north) coordinates: negative = clockwise = right
        return "right" if he * en - hn * ee < 0 else "left"

    def _add_lap(self):
        a = self.arrival
        exit_arm = self.rng.choice([x for x in ARMS if x != a])              # no U-turn
        nxt = self.rng.choice([x for x in ARMS if ARMS[x][0] * ARMS[exit_arm][0] + ARMS[x][1] * ARMS[exit_arm][1] == 0])
        points = [self.point(a), self.center, self.point(exit_arm), self.point(exit_arm, nxt), self.point(nxt)]
        lap_start = self.start + self.length / self.speed
        for p, q in zip(points, points[1:]):
            self.segments.append((p, q, distance(p, q), bearing(p, q)))
            self.length += self.segments[-1][2]
        self.laps += 1
        self.pending_log.append(f"station {self.station_id} lap {self.laps} (from t={lap_start:.1f} s): in from {a}, "
                                f"{self.turn_name(a, exit_arm)} turn, out {exit_arm}, ring to {nxt}")
        self.arrival = nxt

    def state(self, t):
        driven = (t - self.start) * self.speed
        if driven <= 0:
            a, b, _, head = self.segments[0]
            return a, 0.0, head
        while driven > self.length:
            self._add_lap()
        for a, b, length, head in self.segments:
            if driven <= length:
                f = driven / length
                return (a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])), self.speed, head
            driven -= length
        a, b, _, head = self.segments[-1]
        return b, self.speed, head


LANE_OFFSET_M = 1.75    # right-hand traffic: a lane's centre is this far right of the road's centreline
TURN_RADIUS_M = {"right": 6.0, "left": 11.0}   # a left turn sweeps across the oncoming lane
LATERAL_ACCEL = 3.0     # m/s^2: the speed in a turn is at most sqrt(LATERAL_ACCEL * radius)
LONG_ACCEL = 2.0        # m/s^2: braking before a turn and speeding up after it


def _unit(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    return dx / n, dy / n


class CrossingVehicle:
    """Laps through a four-way crossing with random turns (see the module docstring), in lanes: each
    direction drives LANE_OFFSET_M right of the centreline, every turn (at the crossing, the arm ends and
    the ring's corners) follows a circular arc (TURN_RADIUS_M), and the vehicle brakes before a turn to
    sqrt(LATERAL_ACCEL * radius) and speeds up after it at LONG_ACCEL. The turns are drawn from the seed
    as by the centreline model, so a seed drives the same route in both."""

    def __init__(self, raw, prefix, seed):
        self.station_id = int(raw["station_id"])
        self.center = tuple(float(c) for c in raw["crossing"])
        self.arm = float(raw.get("arm_m", 150))
        if self.arm <= 2 * max(TURN_RADIUS_M.values()):
            raise ValueError(f"vehicle {self.station_id}: arm_m must be > {2 * max(TURN_RADIUS_M.values()):.0f}")
        self.arrival = raw.get("start_arm", "east")
        if self.arrival not in ARMS:
            raise ValueError(f"vehicle {self.station_id}: start_arm must be one of {', '.join(ARMS)}")
        self.speed = float(raw.get("speed_kmh", 50)) / 3.6
        if not (0 < self.speed <= 163.82):
            raise ValueError(f"vehicle {self.station_id}: speed_kmh must be in (0, 589.7]")
        self.start = float(raw.get("start_s", 0))
        self.topic = raw.get("topic") or f"{prefix}/{self.station_id}"
        self.loop = True
        self.rng = random.Random(f"{seed}/{self.station_id}")
        self.cos0 = math.cos(math.radians(self.center[0]))
        self.laps = 0
        self.pending_log = []
        self.vertices = [self._xy(self.arrival)]   # the centreline route, metres east and north of the centre
        self.pieces = []      # ("line", p0, p1, length) or ("arc", centre, radius, angle0, sweep, length)
        self.motion = []      # (t0, duration, piece, s0, length, v0, v1): constant acceleration
        self.cursor = 0
        self.built = 0        # the path is built up to this vertex
        self.line_start = None
        self.t_end, self.v_end = self.start, self.speed
        self._extend()

    def _xy(self, *arms):
        return (sum(ARMS[a][1] for a in arms) * self.arm, sum(ARMS[a][0] for a in arms) * self.arm)

    def _latlon(self, p):
        return (self.center[0] + p[1] / 111195.0, self.center[1] + p[0] / (111195.0 * self.cos0))

    def _add_lap(self):
        a = self.arrival
        exit_arm = self.rng.choice([x for x in ARMS if x != a])              # no U-turn
        nxt = self.rng.choice([x for x in ARMS if ARMS[x][0] * ARMS[exit_arm][0] + ARMS[x][1] * ARMS[exit_arm][1] == 0])
        self.laps += 1
        self.vertices += [(0.0, 0.0), self._xy(exit_arm), self._xy(exit_arm, nxt), self._xy(nxt)]
        self.pending_log.append(f"station {self.station_id} lap {self.laps}: in from {a}, "
                                f"{CentrelineCrossingVehicle.turn_name(a, exit_arm)} turn, out {exit_arm}, ring to {nxt}")
        self.arrival = nxt

    def _corner(self, i):
        """The turn at vertex i: (arc piece, tangent point in, tangent point out), or None straight on."""
        a, b, c = self.vertices[i - 1], self.vertices[i], self.vertices[i + 1]
        d0, d1 = _unit(a, b), _unit(b, c)
        cross = d0[0] * d1[1] - d0[1] * d1[0]   # > 0: a left turn
        if abs(cross) < 1e-9:
            return None
        side = "left" if cross > 0 else "right"
        r = TURN_RADIUS_M[side]
        # the lanes' corner: where the two lane lines (offset to the right of each direction) meet
        q = (b[0] + LANE_OFFSET_M * (d0[1] + d1[1]), b[1] - LANE_OFFSET_M * (d0[0] + d1[0]))
        theta = math.asin(max(-1.0, min(1.0, cross)))
        tan_len = r * math.tan(abs(theta) / 2)
        p_in = (q[0] - d0[0] * tan_len, q[1] - d0[1] * tan_len)
        p_out = (q[0] + d1[0] * tan_len, q[1] + d1[1] * tan_len)
        normal = (-d0[1], d0[0]) if side == "left" else (d0[1], -d0[0])
        centre = (p_in[0] + normal[0] * r, p_in[1] + normal[1] * r)
        angle0 = math.atan2(p_in[1] - centre[1], p_in[0] - centre[0])
        return ("arc", centre, r, angle0, theta, r * abs(theta)), p_in, p_out

    def _extend(self):
        """Build the path and its motion up to the next turn."""
        while True:
            while len(self.vertices) < self.built + 3:
                self._add_lap()
            i = self.built
            a, b = self.vertices[i], self.vertices[i + 1]
            d = _unit(a, b)
            if self.line_start is None:
                self.line_start = (a[0] + LANE_OFFSET_M * d[1], a[1] - LANE_OFFSET_M * d[0])
            self.built += 1
            corner = self._corner(i + 1)
            if corner is None:   # straight on: the line goes on through the next segment
                continue
            arc, p_in, p_out = corner
            v_arc = min(self.speed, math.sqrt(LATERAL_ACCEL * arc[2]))
            start, self.line_start = self.line_start, p_out
            self.pieces.append(("line", start, p_in, math.hypot(p_in[0] - start[0], p_in[1] - start[1])))
            self._line_motion(len(self.pieces) - 1, self.v_end, self.pieces[-1][-1], v_arc)
            self.pieces.append(arc)
            self._phase(len(self.pieces) - 1, 0.0, arc[-1], v_arc, v_arc)
            return

    def _phase(self, k, s0, length, v0, v1):
        dur = 2 * length / (v0 + v1)
        self.motion.append((self.t_end, dur, k, s0, length, v0, v1))
        self.t_end += dur
        self.v_end = v1

    def _line_motion(self, k, v_in, length, v_out):
        """Speed up from v_in to the cruising speed, cruise, brake to v_out (or a peak below the cruising
        speed when the line is too short)."""
        v = self.speed
        acc = (v * v - v_in * v_in) / (2 * LONG_ACCEL)
        dec = (v * v - v_out * v_out) / (2 * LONG_ACCEL)
        if acc + dec > length:
            v = math.sqrt((2 * LONG_ACCEL * length + v_in * v_in + v_out * v_out) / 2)
            acc = (v * v - v_in * v_in) / (2 * LONG_ACCEL)
            dec = length - acc
        s = 0.0
        for part, va, vb in ((acc, v_in, v), (length - acc - dec, v, v), (dec, v, v_out)):
            if part > 1e-9:
                self._phase(k, s, part, va, vb)
                s += part
        self.v_end = v_out

    def _at(self, k, s):
        """Point and heading s metres along piece k."""
        piece = self.pieces[k]
        if piece[0] == "line":
            _, p0, p1, length = piece
            f = s / length if length else 0.0
            p = (p0[0] + f * (p1[0] - p0[0]), p0[1] + f * (p1[1] - p0[1]))
            return p, math.degrees(math.atan2(p1[0] - p0[0], p1[1] - p0[1])) % 360.0
        _, centre, r, angle0, sweep, _ = piece
        a = angle0 + math.copysign(s / r, sweep)
        p = (centre[0] + r * math.cos(a), centre[1] + r * math.sin(a))
        tangent = (-math.sin(a), math.cos(a)) if sweep > 0 else (math.sin(a), -math.cos(a))
        return p, math.degrees(math.atan2(tangent[0], tangent[1])) % 360.0

    def state(self, t):
        if t <= self.start:   # waiting at the end of the start arm
            p, head = self._at(0, 0.0)
            return self._latlon(p), 0.0, head
        while t >= self.t_end:
            self._extend()
        k = self.cursor if self.motion[self.cursor][0] <= t else 0
        while t >= self.motion[k][0] + self.motion[k][1]:
            k += 1
        self.cursor = k
        t0, dur, piece, s0, _, v0, v1 = self.motion[k]
        tau = t - t0
        acc = (v1 - v0) / dur
        p, head = self._at(piece, s0 + v0 * tau + 0.5 * acc * tau * tau)
        return self._latlon(p), v0 + acc * tau, head


ROADS = {"lanes": CrossingVehicle, "centreline": CentrelineCrossingVehicle}
START_SPACING_M = 20.0   # random start phases: no two vehicles closer than this at the start
START_TRIES = 1000


def random_phases(raws, cls, prefix, seed):
    """Crossing vehicles at random points of their laps (start_s = -U(0, one lap)), drawn from the seed
    and drawn again until no two are within START_SPACING_M at the start. Route vehicles keep theirs."""
    rng = random.Random(f"{seed}/start-phase")
    laps = [v for v in raws if "crossing" in v]
    for _ in range(START_TRIES):
        trial = [dict(v, start_s=-rng.uniform(0, 4 * float(v.get("arm_m", 150)) / (float(v.get("speed_kmh", 50)) / 3.6)))
                 if "crossing" in v else v for v in raws]
        at0 = [cls(v, prefix, seed).state(0.0)[0] for v in trial if "crossing" in v]
        if all(distance(a, b) >= START_SPACING_M for i, a in enumerate(at0) for b in at0[i + 1:]):
            return trial
    raise ValueError(f"no random start phases with {len(laps)} vehicles {START_SPACING_M:.0f} m apart "
                     f"in {START_TRIES} tries")


def open_record(path):
    """The position recorder's file (line buffered by tick, flushed every second), or None."""
    if not path:
        return None
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        f = open(path, "a")
    except OSError as e:
        print(f"[MOBILITY] WARNING: no position recording ({e})")
        return None
    print(f"[MOBILITY] recording true positions in {path}")
    return f


def load_config():
    if len(sys.argv) > 1:
        with open(sys.argv[1]) as f:
            return json.load(f)
    raw = os.environ.get("MOBILITY_CONFIG")
    if not raw:
        sys.exit("mobility: set MOBILITY_CONFIG (JSON) or pass a config file")
    return json.loads(raw)


def main():
    cfg = load_config()
    prefix = cfg.get("topic_prefix", "vnap/position").rstrip("/")
    seed = cfg.get("seed", random.randrange(1 << 32))
    road = cfg.get("road", "lanes")
    if road not in ROADS:
        sys.exit(f"mobility: road must be one of {', '.join(ROADS)}")
    try:
        raws = cfg.get("vehicles", [])
        if cfg.get("start_phase", "layout") == "random":
            raws = random_phases(raws, ROADS[road], prefix, seed)
        vehicles = [ROADS[road](v, prefix, seed) if "crossing" in v else Vehicle(v, prefix) for v in raws]
    except (KeyError, TypeError, ValueError) as e:
        sys.exit(f"mobility: bad configuration: {e}")
    if not vehicles:
        sys.exit("mobility: no vehicles configured")
    try:
        zones = [MixZone(z, vehicles) for z in cfg.get("mix_zones", [])]
    except (KeyError, TypeError, ValueError) as e:
        sys.exit(f"mobility: bad mix zone: {e}")
    try:
        dynamic = DynamicMixZone(cfg["dynamic_mix_zone"], vehicles) if cfg.get("dynamic_mix_zone") else None
    except (KeyError, TypeError, ValueError) as e:
        sys.exit(f"mobility: bad dynamic mix zone: {e}")
    pseudonym_topic = cfg.get("pseudonym_topic", "vnap/pseudonym").rstrip("/")
    period = 1.0 / float(cfg.get("rate_hz", 5))
    broker, port = cfg.get("broker", "pseudo-broker"), int(cfg.get("port", 1883))

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="vnap-mobility")
    if os.environ.get("CONTROL_USERNAME"):
        client.username_pw_set(os.environ["CONTROL_USERNAME"], os.environ.get("CONTROL_PASSWORD", ""))
    client.on_connect = lambda c, u, f, rc, p: print(f"[MOBILITY] connected to {broker}:{port} ({rc})")
    client.on_disconnect = lambda c, u, f, rc, p: print(f"[MOBILITY] disconnected ({rc}), reconnecting")
    client.reconnect_delay_set(1, 30)
    client.connect_async(broker, port, 60)
    client.loop_start()

    running = True

    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    for v in vehicles:
        if isinstance(v, tuple(ROADS.values())):
            print(f"[MOBILITY] station {v.station_id}: random turns at {v.center[0]:.6f} {v.center[1]:.6f}, arms "
                  f"{v.arm:.0f} m, {v.speed * 3.6:.0f} km/h from t={v.start:.1f} s, road {road}, topic {v.topic}")
        else:
            print(f"[MOBILITY] station {v.station_id}: {len(v.segments)} segment(s), {v.length:.0f} m"
                  f"{' loop' if v.loop else ''}, {v.speed * 3.6:.0f} km/h from t={v.start:.0f} s, topic {v.topic}")
    if any(isinstance(v, tuple(ROADS.values())) for v in vehicles):
        print(f"[MOBILITY] random seed {seed}")
    for z in zones:
        print(f"[MOBILITY] mix zone {z.name}: {z.center[0]:.6f} {z.center[1]:.6f} radius {z.radius:.0f} m, "
              f"stations {sorted(z.stations)}: pseudonym change on entry"
              + (f", once {z.min_vehicles} vehicles are inside" if z.min_vehicles > 1 else ""))
    if dynamic:
        print(f"[MOBILITY] dynamic mix zone: radius {dynamic.radius:.0f} m, cooldown {dynamic.cooldown:.0f} s, "
              + ", ".join(f"station {s} (min {n})" for s, n in sorted(dynamic.members.items()))
              + ": pseudonym change when that many of these vehicles are within the radius")
    # one change per vehicle per cooldown_s, whichever trigger fires first (no hold-off with mix zones only)
    holdoff = HoldOff(dynamic.cooldown if dynamic and zones else 0)
    if holdoff.seconds:
        print(f"[MOBILITY] mix zones and the dynamic mix zone share a hold-off of {holdoff.seconds:.0f} s: "
              "after a change event from one, the others send none to that vehicle")

    record = open_record(cfg.get("record", RECORD))
    events = 0
    t0 = time.monotonic()
    next_tick, next_log, last_flush = t0, t0, 0.0
    while running:
        now = time.monotonic()
        t = now - t0
        log = now >= next_log
        positions, states = {}, {}
        for v in vehicles:
            (lat, lon), speed, heading = v.state(t)
            positions[v.station_id] = (lat, lon)
            states[v.station_id] = (speed, heading)
            payload = {"lat": round(lat, 7), "lon": round(lon, 7), "speed": round(speed, 2),
                       "heading": round(heading, 1)}
            # retained: a station that (re)connects gets its current position at once
            client.publish(v.topic, json.dumps(payload), qos=0, retain=True)
            for line in getattr(v, "pending_log", []):
                print(f"[MOBILITY] {line}")
            if getattr(v, "pending_log", None):
                v.pending_log.clear()
            if log:
                print(f"[MOBILITY] t={t:6.1f} s station {v.station_id}: {payload['lat']:.6f} {payload['lon']:.6f} "
                      f"{speed * 3.6:.0f} km/h heading {heading:.0f}")
        if record:
            record.write(json.dumps({"t": round(time.time(), 3), "v": {
                str(v.station_id): [round(positions[v.station_id][0], 7), round(positions[v.station_id][1], 7),
                                    round(states[v.station_id][0], 2), round(states[v.station_id][1], 1)]
                for v in vehicles}}, separators=(",", ":")) + "\n")
            if log or t - last_flush >= 1.0:
                record.flush()
                last_flush = t
        # zones after all positions of this tick: the number inside does not depend on the vehicle order
        for station_id, kind, detail in zone_events(t, positions, zones, dynamic, holdoff):
            if kind == "left":
                print(f"[MOBILITY] t={t:6.1f} s station {station_id} left mix zone {detail[0]} without a change: "
                      f"fewer than {detail[1]} vehicles inside")
            elif kind == "held":
                # not "station N in mix zone": the report counts those lines as change events
                trigger, since, by = detail
                print(f"[MOBILITY] t={t:6.1f} s station {station_id} held off ({trigger}): changed {since:.1f} s ago "
                      f"by {by}, hold-off {holdoff.seconds:.0f} s")
            else:
                events += 1
                event = {"event_id": f"mobility-{events}",
                         "reason": f"mix-zone {detail[0]}" if kind == "zone" else "dynamic-mix-zone"}
                client.publish(f"{pseudonym_topic}/{station_id}/change", json.dumps(event), qos=1)
                if kind == "zone":
                    print(f"[MOBILITY] t={t:6.1f} s station {station_id} in mix zone {detail[0]}"
                          + (f" ({detail[1]} inside)" if detail[2] > 1 else "") + f": change event {event['event_id']}")
                else:
                    print(f"[MOBILITY] t={t:6.1f} s station {station_id} in a dynamic mix zone ({detail[0]} within "
                          f"{dynamic.radius:.0f} m): change event {event['event_id']}")
        if log:
            next_log += LOG_EVERY
        next_tick += period
        time.sleep(max(0.0, next_tick - time.monotonic()))
    if record:
        record.close()
    client.loop_stop()
    client.disconnect()


if __name__ == "__main__":
    main()

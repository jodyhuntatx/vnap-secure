# Scenario format

One TOML file per scenario in `sim/scenarios/`: the five foundational scenarios, pass/fail
controls in `controls/`, and in `templates/` links to the scenarios the service's users may
start ([vnapctl](../operations/vnapctl.md#walkthrough)). `vnapctl up <name>` starts one,
`vnapctl up <name>:<variant>` one of its variants, `vnapctl scenarios` lists them,
`vnapctl schema` prints the whole format as JSON Schema, and `vnapctl validate --json`
reports errors by field.

Paths under `/vnap-certs/` refer to `certs_dir`: by default the repository's `certs/`; a
relative `certs_dir` is resolved from the scenario file. It is mounted read-only into every
station. Docker from snap can only mount directories under your home directory.

```toml
name = "example"                  # default: file name
description = "one line"
image = "vnap:latest"             # must exist locally
entrypoint = "native"             # "native": the image's patched entrypoint.sh
                                  # "stock": unpatched image, mounts sim/stock-entrypoint.sh
certs_dir = "/home/demo/pki-test-v2"   # optional

[network]                         # the V2X link
name = "vanetzalan0"
subnet = "192.168.98.0/24"

[defaults]                        # inherited by every station
security = "certs-v3"             # none | dummy[-v2|-v3] | certs-v2 | certs-v3
aa_cert = "/vnap-certs/c-its-pki/aa.cert"
root_cert = "/vnap-certs/c-its-pki/root_ca.cert"
env = { }                         # extra container environment
pseudonyms = { silent_min_ms = 3000, silent_max_ms = 13000 }   # optional: keys for every station that
                                  # has a pseudonyms table; the station's own keys win

# ip, station_id, mac and station_type are optional: left out, vnapctl assigns the next free
# station ID, address (.10, .20, ...), a MAC derived from the ID and type 5 (an RSU needs 15).
# Empty tables ([control], [eavesdropper], pseudonyms = {}) enable a feature with its defaults.
[[stations]]
name = "rsu"
ip = "192.168.98.10"
station_id = 1
station_type = 15
mac = "6e:06:e0:03:00:01"
at_cert = "/vnap-certs/c-its-pki/at.cert"     # static AT ...
at_key = "/vnap-certs/c-its-pki/at.der"

[[stations]]
name = "obu"
# ...
# ... or a pseudonym pool (TOML inline tables must stay on one line):
pseudonyms = { cert = "/vnap-certs/c-its-pki/bke_at_{i}.cert", key = "/vnap-certs/c-its-pki/bke_at_{i}_sign.der", count = 8, min_interval_ms = 1000, id_change = "full", silent_min_ms = 0, silent_max_ms = 0 }
#   id_change: "full" (ETSI ID change: GN address, MAC, stationId change too) or "certificate"
#   silent_min_ms/silent_max_ms: random radio silence after each full ID change (0 = off)
#   first: index of the first file ({i} = first .. first+count-1, default 0), so stations can
#          split one numbered set, e.g. first = 0, count = 4 and first = 4, count = 4
# a fixed position (default: 40.208106, -8.4197756, the crossing of Rua Alexandre Herculano and
# Rua Venancio Rodrigues in Coimbra, ORIGIN in sim/vnapsim/common.py; the example layouts are
# built around it):
env = { VANETZA_LATITUDE = "40.208106", VANETZA_LONGITUDE = "-8.4197756" }
# optional movement (needs [control]); the station starts at the first waypoint:
mobility = { route = [[40.208106, -8.4227848], [40.208106, -8.4167664]], speed_kmh = 50, start_s = 0, loop = true }
#   route: two or more [lat, lon] waypoints in degrees, driven at constant speed_kmh
#   start_s: seconds to wait at the first waypoint; loop: drive back to the first waypoint and
#   repeat (otherwise stop at the last one)
# ... or laps through a four-way crossing with random turns (instead of route and loop):
mobility = { crossing = [40.208106, -8.4197756], arm_m = 150, start_arm = "east", speed_kmh = 36, start_s = 0 }
#   arms of arm_m metres end on a square ring road; each lap: random turn at the crossing, random
#   way along the ring, back in on the next arm (4 x arm_m per lap); start_s: seconds to wait at
#   the end of start_arm, or if negative, how long the vehicle has already been driving its laps
#   at the start (it starts that far along them, wherever its turns took it). The laps are driven
#   as [control] road says: "lanes" (default) or "centreline"

[pki]                             # optional: the run's own certificate authority (needs [control])
initial = 8                       # butterfly ATs each pseudonym station starts with
refill_at = 2                     # request a new batch at this many unused ATs (0: no refill, pool wraps)
batch = 8                         # ATs per batch
validity_hours = 24
# etsi_version = "v3"             # default: from the stations' security (certs-v3 / certs-v2)
# ip = "192.168.99.5"             # PKI service on the control network
# key_derivation = "station"      # stations derive their ATs' private keys (default); "pki": the PKI returns them
# With [pki], stations take no certificate paths: pseudonym stations use
#   pseudonyms = { initial = 8, refill_at = 2, batch = 8, min_interval_ms = 1000, ... }
# (all optional), other stations with security certs-* get a regular AT.

[control]                         # optional control channel (pseudonym events, positions, refill)
network = "vnapctl0"
subnet = "192.168.99.0/24"
broker_ip = "192.168.99.2"
client_ip = "192.168.99.3"
mobility_ip = "192.168.99.4"      # mobility client, started when a station has mobility
mobility_rate_hz = 5              # position updates per second and vehicle
mobility_seed = 12345             # optional: repeat the random turns of a run (default: a new seed)
road = "lanes"                    # crossing laps: "lanes" (each direction 1.75 m right of the centreline,
                                  # turns on 6 m right / 11 m left arcs, braking to 3 m/s^2 lateral
                                  # acceleration) or "centreline" (the model before 2026-11-28)
auth = { username_env = "CTL_USER", password_env = "CTL_PASS" }   # optional; names of env vars, never values

[control.dynamic_mix_zone]         # optional: a change when enough vehicles are near each other (vehicle movement)
enabled = true                    # run scope: every station with mobility and pseudonyms takes part (default true)
min_vehicles = 2                  # vehicles within the radius, the vehicle itself included (default 2)
radius_m = 50
cooldown_s = 30                   # least time between two such changes of a vehicle

[[control.mix_zones]]              # optional, repeatable; needs stations with mobility and pseudonyms
name = "crossing"
center = [40.208106, -8.4197756]  # [lat, lon]
radius_m = 40                     # pseudonym change event when a vehicle enters this circle
stations = [2, 3]                 # default: every station with mobility and pseudonyms
min_vehicles = 2                  # optional (default 1): change only once this many of them are inside

[control.client]
mode = "periodic"                 # periodic | random | once | manual
interval = 30                     # periodic; random uses min_interval/max_interval; once uses delay/index
stations = [2]                    # default: all stations with a pseudonym pool

[eavesdropper]                    # optional passive tracking attacker on the message network
ip = "192.168.98.99"              # default: host .99 of the network
summary_interval = 30             # seconds between console summaries
link_by = ["position", "timing"]  # evidence beyond shared identifiers (default both; [] = identifiers only)
link_window = 3.0                 # position-continuity linking: max silence before a new pseudonym
link_distance = 50.0              #   and max distance (m, plus speed x gap)
timing_window = 20.0              # timing-phase linking: max silence over which CAM timing is extended
timing_tolerance_ms = 25.0        #   and max difference between predicted and actual CAM time
verbose = false                   # log every frame to the console

[collector]                       # on by default with [eavesdropper] or [probe]: records what every station
                                  # receives (sender, security report, size) from its embedded broker,
                                  # and samples the CPU time of the stations and the PKI (their cgroups,
                                  # mounted read-only)
enabled = true                    # false: no collector (no probe, no CPU samples)
ip = "192.168.98.98"              # default: host .98 of the network

[probe]                           # optional warning probe (in the collector): DENMs at random times
stations = ["obu1", "obu2"]       # default: the stations with mobility
interval_s = 10.0                 # mean time between two DENMs of a station (uniform, 0.5 to 1.5 times this)
repeat_interval_s = 1.0           # each DENM is repeated this often (DEN basic service) ...
repeat_duration_s = 10.0          #   ... for this long (0: sent once); a copy in a silent period is dropped
seed = 7                          # the trigger times (default: a new seed, recorded in the container's config)

[check]                           # used by "vnapctl check" while this scenario runs
defaults = true                   # include vnapctl's default expectations
expect = ["rsu.cam.rx_per_s>=0.8"]

[variants.silent]                 # optional, repeatable: a named set of overrides (see Variants)
description = "3-13 s silent period"
set = ["defaults.pseudonyms.silent_min_ms=3000", "defaults.pseudonyms.silent_max_ms=13000"]
```

## Overrides

Any value can be overridden at start, without editing the file:

```bash
./vnapctl up trust --set defaults.security=certs-v2 --set certs_dir=/home/demo/pki-test-v2 \
    --set stations.obu.root_cert=/vnap-certs/c-its-pki/tlm.cert
```

- **Values** are TOML (`--set 'stations.obu2.pseudonyms={initial=4}'`); a whole array too
  (`--set control.mix_zones=[]` removes the mix zones).
- **Entries of arrays of tables** are addressed by name or by index from 0:
  `stations.obu2.color`, `control.mix_zones.crossing.min_vehicles`,
  `control.mix_zones.0.radius_m`.
- **Every pseudonym station at once:** `defaults.pseudonyms.<key>`. This reaches only stations
  that do not set the key themselves, so the foundational scenarios keep shared pseudonym
  settings in `[defaults]`.

Overrides are stored in the container labels, so `vnapctl status` and `check` see them; the
service records them with the run.

## Variants

A variant is a named set of overrides kept in the scenario file, so that the settings studied
in the test summaries stay one name away:

```toml
[variants.min3]
description = "a car that entered changes only once 3 cars are inside the zone"
set = ["control.mix_zones.crossing.min_vehicles=3"]
```

- **Starting one:** `vnapctl up crossing:min3`; in the web UI, the Variant list under the
  scenario; in the API, `"variant": "min3"` next to the template or scenario.
- **Order:** the variant's overrides first, then `--set` or the run's overrides.
- **Recording:** the run is named `<scenario>:<variant>` (`<user>-crossing-min3-<n>` in the
  service). `vnapctl` records the variant in the container labels; the service stores the
  variant's overrides in front of the run's own, so a stored run starts and reloads without
  the scenario's variant table.
- **Checks:** `make test` loads every scenario with each of its variants, so a variant that
  no longer applies fails the tests.
- **User policy:** a variant's overrides are checked like any others: one that sets an
  administrator's field is refused for users.

## Validation

- **Field-level errors:** every validation error has a field path (e.g. `stations[obu1].ip`),
  a message and the text `vnapctl` prints. `vnapctl validate --json` and the service return
  them, and the web UI highlights the field.
- **Checked:**
  - unknown keys and invalid values;
  - duplicate station names, IPs, IDs or MACs;
  - addresses outside their subnet;
  - missing certificate files;
  - certificate combinations the entrypoint cannot use;
  - certificate paths together with `[pki]`;
  - mix zones without moving pseudonym stations;
  - a dynamic mix zone threshold above the number of stations taking part.
- **Colour:** a station's `color = "#rrggbb"` is the colour of the station and its route on the
  web UI's maps. The simulation does not use it.
- **Dynamic mix zone, station scope:** a station's `dynamic_mix_zone = { enabled = false }` or
  `{ min_vehicles = 3 }` takes it out of the run scope or gives it its own threshold; with
  `enabled = true` it takes part even when the run scope is off
  ([vehicle movement](../functional/vehicle-movement.md#dynamic-mix-zones)).
- **Assigned identities:** stations may leave out `ip`, `station_id`, `mac` and
  `station_type`. `vnapctl` assigns:
  - the next free station ID from 1;
  - the next free host (.10, .20, … .240, then the others; .1 and .99 are reserved);
  - a MAC derived from the station ID;
  - type 5 (passenger car). An RSU needs `station_type = 15`.

## User policy

Users of the service (and `vnapctl validate|up --as-user`) are restricted by the user policy.
Administrators, i.e. plain `vnapctl`, are not.

- **Admin fields:** the schema marks some fields `admin`: images, container environment,
  certificate files, networks, broker credentials. These are refused, except the images and
  environment variables `sim/policy.toml` allows:

  ```toml
  approved_images = ["vnap:latest", "vnap:r2-p21", "vnap:r2-p20", "vnap:r2-p19"]   # scenario key "image"
  allowed_env = ["VANETZA_LATITUDE", "VANETZA_LONGITUDE"]
  ```

- **Assigned fields:** fields the schema marks `assigned` (addresses, IDs) must be left out;
  the service fills them in.
- **Certificates:** user scenarios get their certificates from the run's own PKI (`[pki]`),
  or use none.

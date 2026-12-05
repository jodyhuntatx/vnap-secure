# Pseudonym Change Policies for V2X: Privacy against Safety (VNC paper outline)

Dec 5, 2026 · @Jody Hunt

The paper's claim: of the policies tested, a mix zone that waits for 2 vehicles, with a 3–13 s silent period, is the one candidate on the privacy–safety frontier at every density, and it beats periodic changes with the same silence everywhere. Its cost is silence where vehicles meet.

## Title and abstract

Working title: **Where Silence Costs: Pseudonym Change Policies on the Privacy–Safety Frontier in V2X**. Alternative: *Mix Zones, Silent Periods and Stale Neighbours: A Pre-registered Comparison of Pseudonym Change Policies*.

Draft abstract (about 150 words):

> Pseudonym changes protect a vehicle's location privacy only if an eavesdropper cannot link the old identity to the new one, and silent periods help at the cost of stale information for neighbours. We compare 15 pseudonym change policies on both sides at once, on a testbed of real ETSI ITS stations (Vanetza) with a per-run PKI and an eavesdropper replaying recorded CAMs. Privacy is tracking success against the stronger of a position-and-timing attacker and a guessing attacker; safety is the stale share and a new conflict exposure share, the share of near-conflict time in which a vehicle's information about the other is stale. A frontier rule with paired bootstrap tests, fixed before the runs, screens the policies at 12 vehicles (192 runs) and tests five across 4, 8 and 12 vehicles (432 runs). A mix zone waiting for 2 vehicles with 3–13 s silence is on the frontier everywhere and dominates periodic changes with the same silence, but its silence falls where vehicles meet.

## I. Introduction

The introduction argues that pseudonym change policies are usually judged on privacy alone, and that the silence they rely on has a safety cost that depends on where it falls.

- **Problem.** ETSI and IEEE 1609.2 vehicles sign every CAM with a short-term pseudonym certificate. Changing it is pointless if an eavesdropper links old and new identity by position and timing; a silent period before the change helps, but neighbours then lack the vehicle's position.
- **Gap.** Most studies report privacy (tracking success, anonymity set) and at most the silent time. Few measure the safety cost per policy on the same runs, and few check that a difference between policies is beyond the noise of the scenario.
- **Approach.** Measure both sides on the same runs, find the policies no other beats on both (the Pareto frontier), and fix the measures, rule and hypotheses before any run.
- **Contributions** (one bullet each in the paper):
  1. A safety measure for pseudonym silence: the conflict exposure share, from true footprints and the CAMs actually heard.
  2. A frontier comparison of 15 policies with a dominance rule on paired bootstrap intervals, fixed in advance.
  3. Results across 4, 8 and 12 vehicles: the 2-vehicle mix zone with 3–13 s is the one candidate at every density; periodic changes with silence are dominated everywhere.
  4. A testbed of unmodified ETSI stations (Vanetza) with real signing, a per-run PKI with butterfly key expansion, and a replaying eavesdropper.
- **Paper map.** One sentence on sections II to VIII.

## II. Related work

Prior work defines the policies and measures privacy well; the safety side is measured rarely, and never on a frontier with the privacy side. All nine references were checked against publisher metadata (Crossref) or the authors' repositories on 2026-12-05; the closest prior work, Lefevre et al., argues that silence longer than about 2 s hurts intersection collision avoidance, and the paper must answer it.

| Reference | What it contributes | How this paper differs |
| --- | --- | --- |
| J. Petit, F. Schaub, M. Feiri, F. Kargl, "Pseudonym schemes in vehicular networks: a survey," IEEE Commun. Surveys Tuts., vol. 17, no. 1, pp. 228–255, 2015, [doi:10.1109/COMST.2014.2345420](https://research.utwente.nl/en/publications/pseudonym-schemes-in-vehicular-networks-a-survey/) | pseudonym schemes (PKI, identity-based, group signatures, symmetric) and an abstract pseudonym lifecycle, including change | the reference for the scheme tested here (PKI with butterfly keys) |
| A. Boualouache, S.-M. Senouci, S. Moussaoui, "A survey on pseudonym changing strategies for vehicular ad-hoc networks," IEEE Commun. Surveys Tuts., vol. 20, no. 1, pp. 770–790, 2018, [doi:10.1109/COMST.2017.2771522](https://arxiv.org/abs/1704.00679) | change strategies classified, with their strengths and costs; an effective strategy is called an open issue | measures the strategies' safety cost on the same runs as their privacy |
| A. R. Beresford, F. Stajano, "Location privacy in pervasive computing," IEEE Pervasive Comput., vol. 2, no. 1, pp. 46–55, 2003, [doi:10.1109/MPRV.2003.1186725](https://www.cl.cam.ac.uk/~arb33/papers/BeresfordStajano-LocationPrivacy-IEEEPervasive2003.pdf) | the mix zone and anonymity metrics for it | mix zones at a crossing, triggered by vehicles meeting |
| J. Freudiger, M. Raya, M. Felegyhazi, P. Papadimitratos, J.-P. Hubaux, "Mix-zones for location privacy in vehicular networks," WiN-ITS, Vancouver, Aug. 2007, [EPFL](https://infoscience.epfl.ch/record/109437) | cryptographic mix zones at intersections: messages encrypted with a key from an RSU inside the zone | our zones use silence, not encryption, so their safety cost can be measured |
| L. Huang, K. Matsuura, H. Yamane, K. Sezaki, "Enhancing wireless location privacy using silent period," IEEE WCNC 2005, pp. 1187–1192, [doi:10.1109/WCNC.2005.1424677](https://doi.org/10.1109/WCNC.2005.1424677) | the silent period, a constant part against spatial and a variable part against temporal linking | silence measured as stale time and conflict exposure; 3–13 and 6–12 s |
| L. Buttyán, T. Holczer, I. Vajda, "On the effectiveness of changing pseudonyms to provide location privacy in VANETs," ESAS 2007, LNCS 4572, [doi:10.1007/978-3-540-73275-4\_10](https://doi.org/10.1007/978-3-540-73275-4_10) | privacy against adversary strength, with unobserved areas acting as mix zones | our attacker covers the whole crossing: the strong-adversary end |
| B. Wiedersheim, Z. Ma, F. Kargl, P. Papadimitratos, "Privacy in inter-vehicular networks: why simple pseudonym change is not enough," WONS 2010, pp. 176–183, [doi:10.1109/WONS.2010.5437115](https://people.kth.se/~papadim/publications/fulltext/privacy-vanet-pseudonyms-enough.pdf) | linking pseudonyms by multi-hypothesis tracking succeeds even across changes | our A0 links by position continuity and timing, weaker than MHT: name it as a limitation |
| S. Lefevre, J. Petit, R. Bajcsy, C. Laugier, F. Kargl, "Impact of V2X privacy strategies on intersection collision avoidance systems," IEEE VNC 2013, pp. 71–78, [doi:10.1109/VNC.2013.6737592](https://hal.archives-ouvertes.fr/hal-00905936) | collision avoidance at an intersection under pseudonym change schemes; silence must stay under about 2 s (per a later survey) | a frontier over 15 policies and 3 densities; our silences are 3–13 s, so discuss their finding directly |
| ETSI TR 103 415, "Pre-standardization study on pseudonym change management," V1.1.1, Apr. 2018; Release 2, V2.1.1, Mar. 2025, [ETSI](https://www.etsi.org/deliver/etsi_tr/103400_103499/103415/02.01.01_60/tr_103415v020101p.pdf) | the standards' survey of change approaches: fixed, random, silent periods, density-based, mix zones | the triggers tested follow it; cite Release 2 |

One paragraph closes the section: what is new is the joint measurement, the dominance rule beyond noise, and the result that the policy ranking holds across densities.

## III. System and attacker model

The testbed runs real ETSI ITS station software, so the CAMs, signatures and certificate handling are those of an implementation, not a model of one.

- **Stations.** Vanetza (socktap) per vehicle and one RSU, each in a container; CAM generation by EN 302 637-2 (heading 4°, position 4 m, speed 0.5 m/s, at most 1 s); a full certificate on the first CAM after every silence; the CAM timer restarts at a random phase on every change.
- **ID change.** Full: pseudonym certificate, MAC address and stationId together; a pool of 8 authorization tickets refilled at runtime from the run's own PKI with butterfly key expansion.
- **Road.** One crossing with lanes, turn arcs and random turns; 4, 8 or 12 vehicles at 36 km/h (equal) or 30 to 50 km/h (spread); 10-minute runs; a lossless link.
- **Warning probe.** DENMs repeated every second to measure warnings lost or late.
- **Attacker A0.** A passive eavesdropper at one receiver covering the whole crossing; it links a new pseudonym to a track gone silent by position continuity and by CAM timing, within a 15 s window.
- **Guessing attacker.** Links each new pseudonym to a random vehicle silent at that moment: the empirical chance level per run. A policy is scored against the stronger of the two.
- **Ground truth.** True positions recorded 5 times a second; each run's attackers are replayed on the same frames.

## IV. Method

Every measure, the frontier rule, the hypotheses and the precision rule were fixed before the runs; the paper says so and lists the three dated amendments.

- **Policies.** Change trigger (periodic every 30 s or 10 s from a random phase; mix zone with at least 1 or 2 vehicles; dynamic mix zone at its defaults: 2 vehicles within 50 m, at most every 30 s) × silent period (none, 3–13 s, 6–12 s): 15 policies and a baseline without changes.
- **Privacy.** Tracking success: correct links over changes made, for the stronger attacker.
- **Safety, two measures.** Stale share: the time a vehicle's latest CAM is older than 1 s. Conflict exposure share: of the time two vehicles' footprints would meet within 4 s (true TTC), the share in which one's information about the other was stale or showed no conflict; first 30 s left out.
- **Frontier.** A policy is dominated if another is better beyond chance on one measure and worse beyond chance on none; beyond chance means the 95 % bootstrap interval of the seed-paired difference excludes 0 (2,000 resamples). The exposure share takes part only with at least 200 encounters per cell.
- **Hard limit.** A policy that loses or delays warnings beyond what its silent periods explain is left out.
- **Design.** Stage A: all 15 policies and the baseline at 12 vehicles with spread speeds, 12 seeds, 192 runs. Stage B: 5 policies at 4, 8 and 12 vehicles with equal and spread speeds, 12 seeds, 432 runs. Seeds from a pilot for intervals of ± 0.1 on tracking, ± 0.02 on stale share, ± 0.05 on exposure share.
- **Stage B selection.** Practical policies only (stale at most half the time), each trigger once, within a trigger the most sensitivity frontiers.
- **Sensitivity.** TTC 3 and 5 s, staleness 0.5 and 2 s, each safety measure alone, each attacker alone.

## V. Results

Stage A puts 7 of 15 policies on the frontier at 12 vehicles; stage B shows the frontier's two ends hold at every density and speed.

**A. Screening at 12 vehicles (stage A, 192 runs).** The frontier, mean \[95 % interval\]:

| Policy | Tracking success | Stale share | Conflict exposure share |
| --- | --- | --- | --- |
| periodic 30 s, no silence | 0.73 \[0.71, 0.76\] | 0.0 % | 15.3 % |
| periodic 10 s, no silence | 0.77 \[0.76, 0.78\] | 0.0 % | 14.9 % |
| mix zone 2 vehicles, 3–13 s | 0.26 \[0.24, 0.27\] | 10.9 % | 34.5 % |
| mix zone 2 vehicles, 6–12 s | 0.22 \[0.21, 0.23\] | 12.4 % | 36.1 % |
| dynamic mix zone, 6–12 s | 0.21 \[0.20, 0.21\] | 23.8 % | 42.7 % |
| periodic 10 s, 3–13 s | 0.18 \[0.17, 0.19\] | 69.5 % | 75.4 % |
| periodic 10 s, 6–12 s | 0.13 \[0.12, 0.13\] | 80.8 % | 83.1 % |

- Without silence a change protects little (A0 follows 0.73 to 0.79 of changes) and costs nothing.
- The 2-vehicle mix zone with 3–13 s has under half the stale share of periodic 30 s with the same silence (10.9 against 24.3 %) at the same exposure share (34.5 against 35.2 %): it goes silent where vehicles meet.
- Periodic 10 s with silence tracks least by keeping vehicles silent 70 to 81 % of the time; 75 to 87 % of warnings lost or late. Practical criterion: excluded from stage B.

**B. Across densities (stage B, 432 runs).** Tracking success (stronger attacker):

| Policy | 4 eq | 4 spr | 8 eq | 8 spr | 12 eq | 12 spr | Stale share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| periodic 30 s, none | 0.75 | 0.75 | 0.76 | 0.74 | 0.76 | 0.73 | 0 % |
| periodic 30 s, 3–13 s | 0.55 | 0.60 | 0.43 | 0.41 | 0.32 | 0.28 | 24.1–24.6 % |
| mix zone 2 veh, 3–13 s | 0.46 | 0.45 | 0.36 | 0.32 | 0.27 | 0.27 | 7.5–10.8 % |
| mix zone 2 veh, 6–12 s | 0.44 | 0.44 | 0.32 | 0.29 | 0.24 | 0.22 | 8.3–12.5 % |
| dynamic zone, 6–12 s | 0.46 | 0.47 | 0.25 | 0.26 | 0.23 | 0.23 | 15.8–24.0 % |

- **Frontier ends hold:** periodic 30 s without silence and the 2-vehicle zone with 3–13 s are on all six frontiers.
- **Margins move:** the 6–12 s zone joins from 8 vehicles; the dynamic zone only at 8 vehicles with equal speeds.
- **Mix zone beats periodic with the same silence everywhere:** lower tracking (beyond chance in 5 of 6 conditions) at a third to half the stale share; same exposure share where measurable (33.9 against 35.0 %).
- **Density sets the level:** the 2-vehicle zone tracks 0.45 at 4 vehicles and 0.27 at 12; without silence 0.73 to 0.76 everywhere.
- **Reproduction:** the stage A condition on new seeds lands within stage A's intervals for every measure but the dynamic zone's tracking (0.23 against 0.21).
- **Sensitivity:** at 12 vehicles with spread speeds the frontier is unchanged under TTC 3 and 5 s and staleness 0.5 and 2 s.

## VI. Discussion

The practical answer is one policy, with its cost named: silence where vehicles meet.

- **Recommendation.** Among the policies tested, the 2-vehicle mix zone with 3–13 s is the only candidate with silence on the frontier at every density and speed. Report its cost as conflict exposure, not stale time alone: at 12 vehicles it misses 4.1 conflicts a run against 3.1 for periodic changes with the same silence, at under half the stale share.
- **Where vehicles change matters, not how many change together (H1).** Fixed mix zones bring A0 below the guessing level at every density; periodic changes do not, though all vehicles change at once. At the crossing paths branch; on the road A0 follows by position.
- **Silence costs what it lasts (H2, H3).** Stale time per change is the silent period less the 1 s threshold (7.1 to 7.8 s for 3–13 s); warnings lost or late track the stale share (8 to 14 % in the fixed zones, 26 to 27 % for periodic).
- **The dynamic zone at its defaults does not pay (H4).** Twice the fixed zone's stale share at every density; lower tracking beyond chance only at 8 vehicles with equal speeds.
- **One recommendation can hold across densities (H5).** The frontier's ends do not move; only its margins do.
- **The practicality criterion.** A frontier rule alone favours extreme policies that are hard to dominate but unusable (periodic 10 s with silence). Discuss excluding them by a bound fixed in advance, and why that is a design choice, not a result.
- **Against Lefevre et al. (VNC 2013).** They found intersection collision avoidance needs silence under about 2 s; every silence here is 3 s or longer. Answer with the conflict exposure share and conflicts missed, and say whether a sub-2 s silence would still bring tracking to the guessing level.

## VII. Limitations and threats to validity

The largest threat a VNC reviewer will raise is the lossless channel; the paper should say what it likely changes.

- **Channel.** No packet loss with distance or congestion: warnings are lost only to silence. Expected effect: losses add to every policy's gaps alike, so the ranking may hold while the levels rise.
- **Scenario.** One crossing, 10-minute runs, at most 12 vehicles; no road network or trips of hours.
- **Conflict exposure share.** Enough encounters (200 a cell) only at 12 vehicles with spread speeds; elsewhere the frontier is on tracking and stale share, which favours the mix zone.
- **Attackers.** Two, at one receiver covering the crossing; no learned or multi-receiver attacker, and none tracking by multiple hypotheses, which Wiedersheim et al. showed links pseudonyms across changes.
- **Dynamic zone untuned.** H4 is a result about its defaults.
- **Host artefacts.** Disk stalls of the host showed as 14 outages of 14 to 41 s, left out of every measure; all fell in mix-zone and dynamic-zone runs for a reason not yet found. Report it, with the exclusion rule.
- **Analysis amendments.** Three, dated, each changing only which gaps or stretches count as unexplained or as outages; none changed a frontier.

## VIII. Conclusion and future work

The conclusion restates the one candidate and its cost in two sentences, then names the next steps.

1. Carry the 2-vehicle mix zone with 3–13 s into Artery (Vanetza with OMNeT++ and SUMO) to add a radio channel and road networks.
2. Replay the strongest attacker of the adversarial archive on the stored runs.
3. Tune the dynamic mix zone (radius, cooldown, vehicle count) and test it again.
4. Give the conflict exposure share enough encounters at low density by longer runs or more crossings.
5. Note how the findings carry over to IEEE 1609.2 pseudonym certificates.

## Figures and tables

Six exhibits fit a 6-page VNC paper; every one comes from data already on the host.

| Exhibit | Shows | Data |
| --- | --- | --- |
| Fig. 1 | the testbed: stations, PKI, eavesdropper, recorder, probe | drawn from the architecture |
| Fig. 2 | stage A frontier: tracking against conflict exposure share, 15 policies with intervals, the frontier drawn through, guessing level marked | \~/vnap-sweeps/joint-stage-a2/frontier.json |
| Fig. 3 | stage B: tracking against stale share, one panel per condition (6), the 5 policies | \~/vnap-sweeps/joint-stage-b/frontier.json |
| Fig. 4 | tracking success against vehicle count, one line per policy, equal and spread | joint-stage-b/frontier.json |
| Table I | stage A frontier (section V-A) | joint-stage-a2/frontier.txt |
| Table II | frontier membership per condition, primary and sensitivity | joint-stage-b/frontier.json |

The existing frontier SVGs (frontier-\<condition>.svg) are a starting point for Figs. 2 and 3; they need IEEE column width and font sizes.

## Open questions

- [ ] Authors, affiliations and the VNC year and deadline to aim for.
- [ ] Include the first stage A design (4 vehicles, superseded conflict measure), or leave it to a footnote?
- [ ] Run Artery before submission, or submit on the lossless testbed and name it as future work?
- [ ] Replay the adversarial-archive attacker first, so the privacy side is not judged on A0 alone?
- [ ] Add IEEE 1609.2 / SCMS sources (the section II references were verified on 2026-12-05).
- [ ] Release the testbed and the run data with the paper?

# Pseudonym Change Policies for V2X: Privacy against Safety (Vehicular Communications paper outline)

Dec 6, 2026 · @Jody Hunt

The paper's claim: a pseudonym change without silence protects little, and silence buys privacy along a curve, not at a threshold. In a mix zone that waits for 2 vehicles, tracking falls from 0.76 without silence to 0.63 at 1–2 s and 0.27 at 3–13 s, while the safety cost stays small up to 3 s and then rises steeply. The results support no single policy; they give the trade-off, and the mix zone beats periodic changes at every silence. Separate authorities, with butterfly key expansion, keep the PKI from tracing which certificates it issued to which vehicle, short of collusion between them; that leaves linking over the air, which only the change policy can defend. The target is Elsevier's Vehicular Communications: a journal article reports all three stages in full, with the sensitivity analyses, all 15 stage A policies and the testbed in detail, where a 6-page conference paper could not.

## Title, abstract, highlights and keywords

Working title: **Where Silence Costs: Pseudonym Change Policies on the Privacy–Safety Frontier in Vehicular Networks**. Alternative: *Mix Zones, Silent Periods and Stale Neighbours: A Pre-registered Comparison of Pseudonym Change Policies*.

Draft abstract (about 220 words; the guide allows 250, asks for no citations, and wants any abbreviation defined at first use):

> Pseudonym changes protect a vehicle's location privacy only if an eavesdropper cannot link the old identity to the new one, and silent periods help at the cost of stale information for neighbours. We compare pseudonym change policies on both sides at once, on a testbed of real ETSI intelligent transport system (ITS) stations (Vanetza) with a per-run public key infrastructure (PKI) and an eavesdropper replaying recorded cooperative awareness messages (CAMs). With separate authorities and butterfly key expansion, the PKI cannot, short of collusion, trace which certificates went to which vehicle, so the threat left is linking on the air. Privacy is tracking success against the stronger of a position-and-timing attacker and a guessing attacker; safety is the stale share and a new conflict exposure share, the share of near-conflict time in which a vehicle's information about the other is stale. A frontier rule with paired bootstrap tests, fixed before the runs, screens 15 policies at 12 vehicles, tests five across 4, 8 and 12 vehicles, and maps silences from 0.5 to 12 s (708 runs). Without silence an attacker follows three changes in four. A mix zone waiting for 2 vehicles dominates periodic changes at every silence; along the silence, tracking falls from 0.76 to 0.22 while the safety cost stays small below 3 s and then rises steeply.

Highlights (3 to 5 bullets of at most 85 characters each including spaces, in a separate editable file with "highlights" in its name):

- Without silence, an eavesdropper follows three pseudonym changes in four
- A mix zone for 2 vehicles beats periodic changes at every density and silence
- Silence trades privacy for safety along a curve, not at a threshold
- New safety measure: near-conflict time with stale information about the other
- Real ETSI stations, a per-run PKI and a frontier test fixed before the runs

Keywords (1 to 7, in English; V2X is an established abbreviation): V2X; pseudonym change; location privacy; mix zone; silent period; cooperative awareness message; butterfly key expansion.

## 1. Introduction

The introduction argues that pseudonym change policies are usually judged on privacy alone, and that the silence they rely on has a safety cost that depends on where it falls.

- **Problem.** In vehicle-to-everything (V2X) communication, ETSI and IEEE 1609.2 vehicles sign every cooperative awareness message (CAM) with a short-term pseudonym certificate. Changing it is pointless if an eavesdropper links old and new identity by position and timing; a silent period helps: after the change the vehicle stays silent for a while before its first CAM under the new pseudonym, but neighbours then lack its position. A mix zone is a place where vehicles change pseudonyms together, so that an eavesdropper cannot tell which new pseudonym belongs to which vehicle.
- **Two places to link.** Pseudonyms can be linked where they are issued or where they are used. Separate authorities close the first: the one that knows the vehicle never sees its certificates, and the one that issues them never learns whose they are. Butterfly key expansion (Whyte et al., VNC 2013; IEEE 1609.2.1) adds to this: shuffled requests and a secret offset per key hide which certificates belong to one batch, and the private keys never leave the vehicle. Without separation, an issuer that records which vehicle got which certificate links every change, whatever the policy or the silence. With it, linking moves to the air, which is what this paper measures.
- **Gap.** Most studies report privacy (tracking success, anonymity set: the vehicles an attacker cannot tell apart at a change) and at most the silent time. Few measure the safety cost per policy on the same runs, and few check that a difference between policies is beyond the noise of the scenario.
- **Approach.** Measure both sides on the same runs, find the policies no other beats on both (the Pareto frontier), and fix the measures, rule and hypotheses before any run.
- **Contributions** (one bullet each in the paper):
  1. A safety measure for pseudonym silence: the conflict exposure share, from true footprints and the CAMs actually heard.
  2. A frontier comparison of 15 policies with a dominance rule on paired bootstrap intervals, fixed in advance.
  3. Results across 4, 8 and 12 vehicles and silences of 0.5 to 12 s: the 2-vehicle mix zone beats periodic changes at every density and every silence, and tracking and safety cost form a curve along the silence on which no single policy is best.
  4. A testbed of unmodified ETSI stations (Vanetza) with real signing, a per-run public key infrastructure (PKI) with butterfly key expansion in which each vehicle derives its own keys, so the PKI never holds them, and a replaying eavesdropper.
- **Paper map.** One sentence on Sections 2 to 8.

## 2. Related work

Prior work defines the policies and measures privacy well; the safety side is measured rarely, and never on a frontier with the privacy side. All eleven references were checked against publisher metadata (Crossref) or the authors' repositories on 2026-12-05 and 06; the closest prior work, Lefevre et al., argues that silence longer than about 2 s hurts intersection collision avoidance, and the paper answers it with silences of 0.5 to 3 s.

| Reference | What it contributes | How this paper differs |
| --- | --- | --- |
| J. Petit, F. Schaub, M. Feiri, F. Kargl, "Pseudonym schemes in vehicular networks: a survey," IEEE Commun. Surveys Tuts., vol. 17, no. 1, pp. 228–255, 2015, [doi:10.1109/COMST.2014.2345420](https://research.utwente.nl/en/publications/pseudonym-schemes-in-vehicular-networks-a-survey/) | pseudonym schemes (PKI, identity-based, group signatures, symmetric) and an abstract pseudonym lifecycle, including change | the reference for the scheme tested here (PKI with butterfly keys) |
| W. Whyte, A. Weimerskirch, V. Kumar, T. Hehn, "A security credential management system for V2V communications," IEEE VNC 2013, pp. 1–8, [doi:10.1109/VNC.2013.6737583](https://doi.org/10.1109/VNC.2013.6737583) | the security credential management system (SCMS) and butterfly key expansion: pseudonym certificates that neither the registration authority nor the certificate authority alone can link to the vehicle | takes issuance as unlinkable and measures the linking left on the air |
| A. Boldyreva, V. Kumar, J. Sun, "Provable security analysis of butterfly key mechanism protocol in IEEE 1609.2.1 standard," PoPETs, vol. 2024, no. 4, pp. 565–582, [doi:10.56553/popets-2024-0130](https://eprint.iacr.org/2024/1674) | the first provable security analysis of the protocol: defines vehicle privacy and authenticity, and proves the protocol meets them with small modifications | cited for the issuance side, not re-proved |
| A. Boualouache, S.-M. Senouci, S. Moussaoui, "A survey on pseudonym changing strategies for vehicular ad-hoc networks," IEEE Commun. Surveys Tuts., vol. 20, no. 1, pp. 770–790, 2018, [doi:10.1109/COMST.2017.2771522](https://arxiv.org/abs/1704.00679) | change strategies classified, with their strengths and costs; an effective strategy is called an open issue | measures the strategies' safety cost on the same runs as their privacy |
| A. R. Beresford, F. Stajano, "Location privacy in pervasive computing," IEEE Pervasive Comput., vol. 2, no. 1, pp. 46–55, 2003, [doi:10.1109/MPRV.2003.1186725](https://www.cl.cam.ac.uk/~arb33/papers/BeresfordStajano-LocationPrivacy-IEEEPervasive2003.pdf) | the mix zone and anonymity metrics for it | mix zones at a crossing, triggered by vehicles meeting |
| J. Freudiger, M. Raya, M. Felegyhazi, P. Papadimitratos, J.-P. Hubaux, "Mix-zones for location privacy in vehicular networks," WiN-ITS, Vancouver, Aug. 2007, [EPFL](https://infoscience.epfl.ch/record/109437) | cryptographic mix zones at intersections: messages encrypted with a key from a roadside unit (RSU) inside the zone | our zones use silence, not encryption, so their safety cost can be measured |
| L. Huang, K. Matsuura, H. Yamane, K. Sezaki, "Enhancing wireless location privacy using silent period," IEEE WCNC 2005, pp. 1187–1192, [doi:10.1109/WCNC.2005.1424677](https://doi.org/10.1109/WCNC.2005.1424677) | the silent period, a constant part against spatial and a variable part against temporal linking | silence measured as stale time and conflict exposure, from 0.5 to 12 s |
| L. Buttyán, T. Holczer, I. Vajda, "On the effectiveness of changing pseudonyms to provide location privacy in VANETs," ESAS 2007, LNCS 4572, [doi:10.1007/978-3-540-73275-4\_10](https://doi.org/10.1007/978-3-540-73275-4_10) | privacy against adversary strength, with unobserved areas acting as mix zones | our attacker covers the whole crossing: the strong-adversary end |
| B. Wiedersheim, Z. Ma, F. Kargl, P. Papadimitratos, "Privacy in inter-vehicular networks: why simple pseudonym change is not enough," WONS 2010, pp. 176–183, [doi:10.1109/WONS.2010.5437115](https://people.kth.se/~papadim/publications/fulltext/privacy-vanet-pseudonyms-enough.pdf) | linking pseudonyms by multi-hypothesis tracking (MHT) succeeds even across changes | our attacker A0 (Section 3) links by position continuity and timing, weaker than MHT: name it as a limitation |
| S. Lefevre, J. Petit, R. Bajcsy, C. Laugier, F. Kargl, "Impact of V2X privacy strategies on intersection collision avoidance systems," IEEE VNC 2013, pp. 71–78, [doi:10.1109/VNC.2013.6737592](https://hal.archives-ouvertes.fr/hal-00905936) | collision avoidance at an intersection under pseudonym change schemes; silence must stay under about 2 s (per a later survey) | a frontier over 15 policies and 3 densities, and silences under 2 s tested directly: they cost little and protect little (tracking 0.63 to 0.73) |
| ETSI TR 103 415, "Pre-standardization study on pseudonym change management," V1.1.1, Apr. 2018; Release 2, V2.1.1, Mar. 2025, [ETSI](https://www.etsi.org/deliver/etsi_tr/103400_103499/103415/02.01.01_60/tr_103415v020101p.pdf) | the standards' survey of change approaches: fixed, random, silent periods, density-based, mix zones | the triggers tested follow it; cite Release 2 |

One paragraph closes the section: what is new is the joint measurement, the dominance rule beyond noise, the result that the policy ranking holds across densities, and the trade-off mapped along the length of the silence.

A journal review is expected to be broader; widen it, checking each new reference as above. Areas to add: SCMS linkage values and revocation; cryptographic mix zones since Freudiger et al.; tracking attacks beyond multi-hypothesis tracking; safety effects of pseudonym schemes beyond intersections; V2X simulation frameworks (Artery, Veins); and CAM generation rules (ETSI EN 302 637-2).

## 3. System and attacker model

The testbed runs real ETSI ITS station software, so the CAMs, signatures and certificate handling are those of an implementation, not a model of one.

- **Stations.** Vanetza's example ITS station application (socktap) per vehicle and one RSU, each in a container; CAM generation by EN 302 637-2 (heading 4°, position 4 m, speed 0.5 m/s, at most 1 s); a full certificate (rather than its 8-byte digest) on the first CAM after every silence; the CAM timer restarts at a random phase on every change.
- **Identifier (ID) change.** Full: pseudonym certificate, medium access control (MAC) address and stationId (the station identifier in each CAM's header) together; a pool of 8 authorization tickets (ATs) refilled at runtime from the run's own PKI with butterfly key expansion.
- **PKI.** Per run: root certificate authority, enrolment authority (EA) and authorization authority (AA) in one service. Each station holds its base (caterpillar) private key a and expansion key k, and derives every AT's private key itself as a + f\_k(i, j) + r, where f\_k is the IEEE 1609.2.1 expansion function of the AT's period i and index j and r is the AA's random offset; so the PKI never holds them. The PKI logs which station got which AT: that log is the scoring ground truth, and exactly what separate authorities deny a real issuer.
- **Road.** One crossing with lanes, turn arcs and random turns; 4, 8 or 12 vehicles at 36 km/h (equal) or 30 to 50 km/h (spread); 10-minute runs; a lossless link.
- **Warning probe.** Decentralized environmental notification messages (DENMs) repeated every second to measure warnings lost or late (late: the first copy was missed and a later repetition delivered it).
- **Attacker A0.** A passive eavesdropper at one receiver covering the whole crossing; it links a new pseudonym to a track gone silent by position continuity (the new pseudonym appears where the silent vehicle could have driven) and by CAM timing (its CAM phase continues the old one), within a 15 s window.
- **Guessing attacker.** Links each new pseudonym to a random vehicle silent at that moment: the empirical chance level per run. A policy is scored against the stronger of the two.
- **Out of scope: the issuer.** The model takes issuance as unlinkable, as separate authorities with butterfly keys provide when they do not collude. An insider holding the issuance log would link every change it hears, at any policy and any silence.
- **Ground truth.** True positions recorded 5 times a second; each run's attackers are replayed on the same frames.

## 4. Method

Every measure, the frontier rule, the hypotheses and the precision rule (the interval widths the seed count was sized for, under Design) were fixed before the runs; the paper says so, lists the three dated amendments, and names the one decision made after the results (to recommend no single policy, Section 5.3).

- **Policies.** Change trigger (periodic every 30 s or 10 s from a random phase; mix zone with at least 1 or 2 vehicles, the 1- and 2-vehicle mix zones: a circle at the crossing where an entering vehicle waits until that many vehicles are inside, then they change together, and a vehicle that leaves first keeps its pseudonym; dynamic mix zone at its defaults: a change wherever 2 vehicles are within 50 m of each other, at most once every 30 s per vehicle) × silent period (none, 3–13 s, 6–12 s: the time after a change before the first CAM under the new pseudonym, drawn uniformly from the range): 15 policies and a baseline without changes. Stage C adds 0.5–1, 1–2 and 2–3 s for the 2-vehicle mix zone and periodic 30 s.
- **Privacy.** Tracking success: correct links over changes made, for the stronger attacker.
- **Safety, two measures.** Stale share: the time a vehicle's latest CAM is older than 1 s. Conflict exposure share: two vehicles are in conflict while their true time to collision (TTC), the time until their footprints (4.5 × 1.8 m) would overlap along the paths they actually drove, is below 4 s; an encounter is one such conflict of a pair, from start to end. The share is the conflict time in which one vehicle's information about the other was stale, or its estimate of the TTC from the latest CAM showed no conflict (above 4 s while the true TTC was below); the first 30 s of each run are left out. Conflicts missed: conflicts that begin and end entirely within a stale period at the receiver.
- **Frontier.** A policy is dominated if another is better beyond chance on one measure and worse beyond chance on none; beyond chance means the 95 % bootstrap interval of the seed-paired difference excludes 0 (2,000 resamples). The exposure share takes part in a condition's frontier (one vehicle count and speed mix) only if every policy there, the baseline included, has at least 200 encounters over its 12 seeds.
- **Hard limit.** A policy that loses or delays warnings beyond what its silent periods explain is left out.
- **Hypotheses (stages A and B).** H1: a silent period brings tracking success down to the chance level only when several vehicles change together (the 2-vehicle and dynamic mix zones); with periodic changes it adds stale time without that effect. H2: the stale share is close to changes per second × (mean silent period + two CAM intervals). H3: warning loss is close to the share of time spent silent. H4: a dynamic mix zone matches a fixed mix zone's tracking success at a lower conflict exposure share and stale share. H5: the policies on the frontier differ between densities (fixed for 2, 4 and 8 vehicles; stage B tested 4, 8 and 12). Stage C adds C1 to C4 (Section 5.3).
- **Design.** Stage A: all 15 policies and the baseline at 12 vehicles with spread speeds, 12 seeds, 192 runs. Stage B: 5 policies at 4, 8 and 12 vehicles with equal and spread speeds, 12 seeds, 432 runs. Stage C: short silences at 12 vehicles with spread speeds, 84 new runs and 60 of stage B's reused, with four hypotheses (C1 to C4) and a decision rule fixed in advance: if the 2-vehicle zone with a silence under 2 s meets C1 and is on the primary frontier, the shortest such silence replaces 3–13 s as the supported policy; otherwise 3–13 s stands; either way the paper reports the whole curve. Seeds from a pilot for intervals of ± 0.1 on tracking, ± 0.02 on stale share, ± 0.05 on exposure share.
- **Stage B selection.** Practical policies only (stale at most half the time), each trigger once, within a trigger the most sensitivity frontiers (see Sensitivity).
- **Sensitivity.** The primary frontier uses TTC 4 s and staleness 1 s; sensitivity frontiers use TTC 3 and 5 s, staleness 0.5 and 2 s, each safety measure alone, and each attacker alone.

## 5. Results

Stage A puts 7 of 15 policies on the frontier at 12 vehicles; stage B shows the frontier's two ends hold at every density and speed; stage C maps tracking and cost along the length of the silence.

**5.1 Screening at 12 vehicles (stage A, 192 runs).** The frontier, mean \[95 % interval\]:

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

**Journal version:** Fig. 2 shows all 15 policies with intervals, not only the 7 on the frontier; their full table goes to supplementary material (Table S1) so the article does not repeat it, and the first stage A design goes to Appendix A (Table A.1).

**5.2 Across densities (stage B, 432 runs).** Tracking success (stronger attacker) by vehicle count, with equal (eq) or spread (spr) speeds:

| Policy | 4 eq | 4 spr | 8 eq | 8 spr | 12 eq | 12 spr | Stale share |
| --- | --- | --- | --- | --- | --- | --- | --- |
| periodic 30 s, none | 0.75 | 0.75 | 0.76 | 0.74 | 0.76 | 0.73 | 0 % |
| periodic 30 s, 3–13 s | 0.55 | 0.60 | 0.43 | 0.41 | 0.32 | 0.28 | 24.1–24.6 % |
| mix zone 2 veh, 3–13 s | 0.46 | 0.45 | 0.36 | 0.32 | 0.27 | 0.27 | 7.5–10.8 % |
| mix zone 2 veh, 6–12 s | 0.44 | 0.44 | 0.32 | 0.29 | 0.24 | 0.22 | 8.3–12.5 % |
| dynamic zone, 6–12 s | 0.46 | 0.47 | 0.25 | 0.26 | 0.23 | 0.23 | 15.8–24.0 % |

The table has no conflict exposure share column because only 12 vehicles with spread speeds reach the 200 encounters per policy the share needs. The fewest encounters of any policy were 22 (4 eq), 26 (4 spr), 96 (8 eq), 146 (8 spr), 168 (12 eq) and 350 (12 spr), so the other five frontiers are on tracking success and stale share alone. At 12 spr the share is quoted below and in Section 5.3.

- **Frontier ends hold:** periodic 30 s without silence and the 2-vehicle zone with 3–13 s are on all six frontiers.
- **Margins move:** the 6–12 s zone joins from 8 vehicles; the dynamic zone only at 8 vehicles with equal speeds.
- **Mix zone beats periodic with the same silence everywhere:** lower tracking (beyond chance in 5 of 6 conditions) at a third to half the stale share; same exposure share where measurable (33.9 against 35.0 %).
- **Density sets the level:** the 2-vehicle zone tracks 0.45 at 4 vehicles and 0.27 at 12; without silence 0.73 to 0.76 everywhere.
- **Reproduction:** the stage A condition on new seeds lands within stage A's intervals for every measure but the dynamic zone's tracking (0.23 against 0.21).
- **Sensitivity:** at 12 vehicles with spread speeds the frontier is unchanged under TTC 3 and 5 s and staleness 0.5 and 2 s.

**5.3 Short silences (stage C, 144 runs at 12 vehicles, spread speeds).** Means over 12 seeds; \* on the primary frontier:

| Trigger, silence | A0 | Guessing | Stale share | Conflict exposure share | Conflicts missed per run |
| --- | --- | --- | --- | --- | --- |
| mix zone 2 veh, none \* | 0.75 | 0.76 | 0 % | 15.6 % | 0 |
| mix zone 2 veh, 0.5–1 s | 0.73 | 0.71 | 0.4 % | 16.3 % | 0 |
| mix zone 2 veh, 1–2 s \* | 0.62 | 0.63 | 1.4 % | 18.5 % | 0 |
| mix zone 2 veh, 2–3 s \* | 0.39 | 0.55 | 2.9 % | 21.9 % | 0.2 |
| mix zone 2 veh, 3–13 s \* | 0.19 | 0.27 | 10.8 % | 33.9 % | 4.1 |
| mix zone 2 veh, 6–12 s \* | 0.13 | 0.22 | 12.5 % | 35.5 % | 5.2 |
| periodic 30 s, none \* | 0.73 | 0.09 | 0 % | 15.4 % | 0 |
| periodic 30 s, 0.5–1 s | 0.80 | 0.08 | 0.6 % | 15.8 % | 0 |
| periodic 30 s, 1–2 s | 0.69 | 0.08 | 3.0 % | 17.7 % | 0 |
| periodic 30 s, 2–3 s | 0.57 | 0.08 | 6.2 % | 20.8 % | 0 |
| periodic 30 s, 3–13 s | 0.28 | 0.08 | 24.1 % | 35.0 % | 3.1 |

- **A curve, not a threshold:** in the mix zone each longer silence tracks less than the next shorter one beyond chance, at more stale time and exposure beyond chance, so every step but 0.5–1 s is on the frontier.
- **Cheap below 3 s:** no warning lost, at most 2.9 % stale in the mix zone; from 3–13 s, 10.8 % stale and 4 conflicts missed a run.
- **The guessing level moves:** in the mix zone it rises from 0.22 to 0.76 as the silence shortens. The guesser picks at random among the tracks silent when a new pseudonym appears, so its level is about one over that anonymity set. Short silences of the two vehicles in a zone rarely overlap, so the set shrinks to about one vehicle: 2.25 candidates on average at 6–12 s, 1.45 at 1–2 s, 1.22 without silence. With periodic changes all 12 vehicles go silent together, the set runs from 12 down to 1 (6.5 on average), and the level stays at 0.08, one in 12. A rising guessing level means short silences hide a vehicle among almost no others, not that the attacker got better.
- **Periodic changes with a short silence protect little:** A0 0.57 to 0.80, dominated by the mix zone at each silence. With 0.5–1 s they track more than without silence (0.80 against 0.73, beyond chance), an artefact of A0's candidate rule: without silence the new pseudonym's first CAM can come before the old track counts as silent.
- **Hypotheses:** C1 (mix zone under 2 s at the guessing level) holds at 1–2 s, not at 0.5–1 s; C2 (periodic above guessing) holds; C3 (stale time = silence less 1 s) holds with 0.5 to 0.8 s instead; C4 (no exposure cost at 0.5–1 s) fails by 0.4 to 0.7 percentage points.
- **Decision rule, reported as fixed:** the 1–2 s zone meets C1 and is on the frontier, so the rule picks it over 3–13 s. C1 was met because the guessing level rose to 0.63, not because 1–2 s protects as 3–13 s does (0.63 against 0.27). Decided after the results: the paper recommends no single policy and presents the curve.

## 6. Discussion

The practical answer is a trade-off, not one policy: where to change is settled (the mix zone), how long to stay silent is a choice of how much safety to give for how much privacy.

- **No single policy (decided after the results).** The 2-vehicle mix zone is the trigger to use: it beats periodic changes at every density and every silence. Its silence is a dial: 1–2 s cuts tracking only to 0.63, at 1.4 % stale time; 3–13 s brings tracking to 0.27 at 10.8 % stale and 4.1 conflicts missed a run. Report the cost as conflict exposure, not stale time alone, and report the pre-registered rule's outcome (1–2 s) with why C1 was met.
- **Where vehicles change matters, not how many change together (H1).** Fixed mix zones bring A0 below the guessing level at every density; periodic changes do not, though all vehicles change at once. At the crossing paths branch; on the road A0 follows by position.
- **Silence costs what it lasts (H2, H3).** Stale time per change is the silent period less 0.5 to 0.8 s at every length from 0.5 to 12 s (C3): the reception gap (from a vehicle's last CAM before a change to its first after) is the silence plus about 0.4 s, less the 1 s threshold; warnings lost or late track the stale share (8 to 14 % in the fixed zones, 26 to 27 % for periodic).
- **The dynamic zone at its defaults does not pay (H4).** Twice the fixed zone's stale share at every density; lower tracking beyond chance only at 8 vehicles with equal speeds.
- **One recommendation can hold across densities (H5).** The frontier's ends do not move; only its margins do.
- **The practicality criterion.** A frontier rule alone favours extreme policies that are hard to dominate but unusable (periodic 10 s with silence). Discuss excluding them by a bound fixed in advance, and why that is a design choice, not a result.
- **Against Lefevre et al. (VNC 2013).** They found intersection collision avoidance needs silence under about 2 s. Here a silence under 2 s does cost little (no warning lost, no conflict missed, 3 points of exposure share) but protects little (tracking 0.63 to 0.73 against 0.76 without silence). Their conflict holds, as a curve rather than a cliff.
- **Issuance unlinkability and change policies compose; neither replaces the other.** With separate authorities and butterfly keys the PKI cannot, short of collusion, trace which certificates it issued to which vehicle; without that a change policy protects nothing against the issuer, at any silence. With issuance closed, the results measure what is left: kinematic linking on the air, 0.73 to 0.76 of changes without silence. Issuance unlinkability is what makes a change policy worth having, and a policy with silence is what makes it count against an eavesdropper.
- **Unlinkable certificates alone do not prevent tracking.** Every change here is complete (certificate, MAC, stationId, CAM timer phase), yet without silence an attacker follows 0.73 to 0.76 of changes at every density: while CAMs stay readable, it links by kinematics. Only silences of about 2 s or more reduced tracking well below that. Mechanisms that hide CAMs instead of stopping them (cryptographic mix zones) were not evaluated, so this is not a claim that silence is necessary in general.
- **Outlook: post-quantum PKI and encrypted CAMs.** Post-quantum signatures make CAMs about ten times larger, which a lossless testbed cannot weigh, and encrypted CAMs would change the attacker from an outsider to a key holder. The privacy findings should hold while CAMs stay readable; the safety numbers will not. A follow-up study is proposed (Papers/study-proposal-v2.md).

## 7. Limitations and threats to validity

The largest threat a reviewer will raise is the lossless channel; the paper should say what it likely changes.

- **Channel.** No packet loss with distance or congestion: warnings are lost only to silence. Expected effect: losses add to every policy's gaps alike, so the ranking may hold while the levels rise.
- **Scenario.** One crossing, 10-minute runs, at most 12 vehicles; no road network or trips of hours. The short silences ran at 12 vehicles only; with fewer vehicles the curve is likely higher.
- **Conflict exposure share.** Enough encounters (200 for every policy over its seeds) only at 12 vehicles with spread speeds; elsewhere the frontier is on tracking and stale share, which favours the mix zone.
- **Attackers.** Two, at one receiver covering the crossing; no learned or multi-receiver attacker, and none tracking by multiple hypotheses, which Wiedersheim et al. showed links pseudonyms across changes.
- **PKI simplified.** One service plays EA and AA; there is no registration authority (the SCMS authority that receives certificate requests and shuffles them) and no encrypted responses (the IEEE 1609.2.1 protocol messages are not implemented). Issuance unlinkability is taken from the mechanism and its analysis, not measured. EA–AA collusion, linkage values (the SCMS mechanism that lets authorities link and revoke one vehicle's certificates), and the timing of refill requests as a side channel are outside the model.
- **Chance level.** The guessing attacker picks among the tracks silent at a new pseudonym; with short silences few are, so it sets the mix zone's tracking from 1–2 s and the chance level is itself a result of the policy.
- **Dynamic zone untuned.** H4 is a result about its defaults.
- **Host artefacts.** Disk stalls of the host showed as 17 outages in stages B and C, stretches of 10 to 41 s in which a station's log stopped, left out of every measure; all fell in mix-zone and dynamic-zone runs for a reason not yet found. Report it, with the exclusion rule.
- **Analysis amendments.** Three, dated, each changing only which gaps or stretches count as unexplained (a gap or lost warning its silent period does not account for) or as outages; none changed a frontier. One decision after the results: no single policy is recommended, because the pre-registered rule's C1 was met by a rising guessing level.

## 8. Conclusion and future work

The conclusion restates the trade-off in two sentences (the mix zone as the trigger, the silence as a dial between privacy and safety), then names the next steps.

1. Carry the 2-vehicle mix zone with 1–2, 2–3 and 3–13 s into Artery (Vanetza with OMNeT++ and SUMO) to add a radio channel and road networks.
2. Replay the strongest attacker from the archive of the project's adversarial agents design (Specs/VNAP-Secure-Adversarial-Agents-Design.docx) on the stored runs.
3. Tune the dynamic mix zone (radius, cooldown, vehicle count) and test it again.
4. Give the conflict exposure share enough encounters at low density by longer runs or more crossings.
5. Note how the findings carry over to IEEE 1609.2 pseudonym certificates.
6. Split the PKI into registration and certificate authorities with the IEEE 1609.2.1 messages, and test an attacker that joins the registration authority's request log to the eavesdropper's frames.
7. Map the short silences at 4 and 8 vehicles.

## Figures and tables

Eight exhibits in the article and one supplementary table, each number shown once: the guide asks that tables not repeat results given elsewhere. The tables in Section 5 of this outline are working notes; in the article their numbers appear in these exhibits. Every exhibit comes from data already on the host.

| Exhibit | Shows | Data |
| --- | --- | --- |
| Fig. 1 | the testbed: stations, PKI, eavesdropper, recorder, probe (Section 3) | drawn from the architecture |
| Fig. 2 | stage A frontier: tracking against conflict exposure share, 15 policies with intervals, the frontier drawn through, guessing level marked (Section 5.1) | \~/vnap-sweeps/joint-stage-a2/frontier.json |
| Fig. 3 | stage B: tracking success against vehicle count, one line per policy, equal and spread speeds (Section 5.2) | joint-stage-b/frontier.json |
| Table 1 | stage B: frontier membership per condition, primary and each sensitivity variant, with each policy's stale share (Section 5.2) | joint-stage-b/frontier.json |
| Fig. 4 | stage C: tracking (A0 and guessing), stale share and conflict exposure share against mean silence (0 to 9 s), one line per trigger, with intervals: the central figure (Section 5.3) | joint-stage-c/frontier.json, sweep.json |
| Table 2 | stage C: guessing candidates per change and conflicts missed per run, the two measures Fig. 4 does not show (Section 5.3) | overhead.json per run |
| Table A.1 | Appendix A: the first stage A design (4 vehicles, superseded conflict measure) and why it was replaced | \~/vnap-sweeps/joint-stage-a |
| Table S1 | supplementary material: all 15 stage A policies and the baseline on every measure, with intervals | joint-stage-a2/frontier.json |

Formats the guide asks for: each figure a separate vector file (EPS or PDF, fonts embedded) named Figure\_1, Figure\_2 and so on, with a caption (a brief title and a description), in colours readable with impaired colour vision; tables as editable text with captions, numbered in order of first citation, without vertical rules or shading. The earlier six-panel stage B plot is dropped: the guide discourages several graphs in one file, and Fig. 3 with Table 1 carries the same results. The existing frontier SVGs (frontier-\<condition>.svg) are a starting point for Fig. 2. The plots are drawn by scripts from the run data, which the guide's policy on AI and figures allows; a figure made with generative AI must say so in its caption.

## Submission requirements

From the journal's guide for authors (Papers/GuideForAuthors-VehicularCommunications-Elsevier.pdf). The article must carry the following.

- **Review:** single anonymized, so the author names and the testbed's repository link can stay in the manuscript.
- **Files:** LaTeX source (.tex; a PDF is not a source file); double-column layout is allowed for LaTeX. Elsevier's elsarticle class is the usual template.
- **Title page:** a concise title, avoiding abbreviations where possible; each author's given and family names; affiliations with full postal address and country; one corresponding author, with email address.
- **Abstract:** at most 250 words and able to stand alone: purpose, procedures, main findings with their statistical significance, conclusions. No references; abbreviations defined at first use.
- **Keywords:** 1 to 7, in English.
- **Highlights (encouraged):** 3 to 5 bullets of at most 85 characters each including spaces, in a separate editable file with "highlights" in its name.
- **Graphical abstract (encouraged):** a separate file at least 1328 pixels wide, readable at 13 cm, in TIFF, EPS, PDF or MS Office format; a reduced Fig. 4 is the candidate.
- **Structure:** numbered sections (1, 1.1, 1.1.1) and cross-references by number; the abstract unnumbered; appendices A, B with Table A.1, Fig. A.1; equations editable and numbered, displayed separately (the conflict exposure share as Eq. (1)).
- **References:** numbered in square brackets in order of first citation, in the guide's style ("J. van der Geer, T. Handgraaf, R.A. Lupton, title, J. Sci. Commun. 163 (2020) 51–59. https://doi.org/…"), journal names abbreviated by the List of Title Word Abbreviations (LTWA), DOIs where available, web references with the date last accessed. The related-work table's IEEE-style entries need reformatting.
- **Software and data references:** cite Vanetza, C-ITS-PKI and the testbed itself as software (creator, title, repository, version, persistent identifier), and the run data as a \[dataset\] reference.
- **Research data (required, Option C):** deposit the run data in a repository and link it at submission, or publish a statement of why it cannot be shared.
- **Declarations:** competing interests (the declarations tool, uploaded as .docx); funding, or the standard sentence "This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors."; author contributions by CRediT (Contributor Roles Taxonomy); acknowledgements in their own section directly before the references.
- **Generative AI:** a section titled "Declaration of generative AI and AI-assisted technologies in the manuscript preparation process", before the references, naming the tool and its purpose. This project used Claude (Anthropic) for analysis code, results write-ups and drafting; the authors review all of it and take responsibility. An AI tool cannot be an author.
- **Language:** British or American English, not both. The outline spells British (neighbours, favours, artefacts); keep that throughout.
- **Optional:** a free preprint on SSRN at submission; a co-submitted data article in Data in Brief or MethodsX describing the testbed and the run data.

## Open questions

- [ ] Authors, affiliations and the corresponding author, and when to submit (a journal sets no deadline).
- [ ] Keep the first stage A design (4 vehicles, superseded conflict measure) as an appendix (Table A.1), or drop it?
- [ ] Run Artery before submission, or submit on the lossless testbed and name it as future work? A journal review is more likely than a conference one to insist on a channel model.
- [ ] Replay the adversarial-archive attacker first, so the privacy side is not judged on A0 alone?
- [ ] Add the IEEE 1609.2 and 1609.2.1 standards themselves (Whyte et al. and Boldyreva et al. were added and verified on 2026-12-06).
- [ ] Which repository for the testbed and the run data (Zenodo gives DOIs), and how much of the run data to deposit? The guide requires a deposit or a published reason why not.
- [ ] Post a preprint on SSRN at submission, and co-submit a data article (Data in Brief) on the testbed and the run data?

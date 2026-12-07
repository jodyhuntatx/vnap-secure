# Study proposal v2: post-quantum PKI and encrypted CAMs

Dec 7, 2026 · @Jody Hunt

Version 2 asks how a quantum-ready PKI and encrypted CAMs change the trade-off between privacy and safety that version 1 mapped for pseudonym change policies. Most of the effect is expected on the safety side, through message size on a real radio channel, so v2 adds the channel before any post-quantum cryptography.

## Why version 1 cannot answer it

Version 1 ran classical ECDSA on a lossless link, so it measured silence, not message size; a post-quantum PKI changes size most.

- **No channel.** The v1 link has no loss, range or congestion. Larger messages would show there only as slower signing and verifying, not as the lost and late messages that matter for safety.
- **Message size.** v1 CAMs average 235 bytes, a certificate 135. An ML-DSA-44 signature is about 2.4 KB and its public key about 1.3 KB (approximate, FIPS 204 parameter sizes): a CAM grows about tenfold, more when it carries a certificate.
- **Size feeds back into privacy.** v1 sends a full certificate on the first CAM after every change. With post-quantum certificates each change costs more, which pushes towards fewer changes and less privacy.
- **Butterfly keys do not carry over directly.** They rely on elliptic-curve keys that can be shifted by an offset. Lattice schemes allow this only approximately and hash-based signatures not at all; a provably secure lattice version exists with modified Kyber and Dilithium (Eaton et al., IACR ePrint 2024/946, not yet checked), and IEEE 1609.2.1 has adopted none.
- **Encrypted CAMs change the attacker.** v1's attacker links pseudonyms by the positions CAMs carry. Encrypted CAMs hide them from outsiders, but not from key holders.

## Questions

Four questions, each with the expectation v2 tests:

1. **Does post-quantum message size cost safety on a real channel?** Expected: at 12 vehicles, CAMs about ten times larger raise channel load enough to lose or delay warnings without any silence.
2. **Does the cost of a change shift the best policy?** Expected: when each change carries a large certificate, policies that change less often move onto the frontier, and the mix zone's lead over periodic changes grows because it changes only where vehicles meet.
3. **Does a post-quantum butterfly scheme keep issuance unlinkable at a workable cost?** Expected: yes for a lattice scheme, at a higher issuance time and batch size than v1's 50 ms per ticket.
4. **Do encrypted CAMs remove the need for silence?** Expected: against an outsider, yes; against a key holder, v1's curve holds unchanged. The safety cost moves from silence to decryption delay and to vehicles that lack the current key.

## Plan

Four steps in order, each usable on its own; the cheap emulation comes before real post-quantum cryptography.

1. **Add the radio channel.** Move to Artery (Vanetza with OMNeT++ and SUMO) for loss, range and congestion, and rerun v1's frontier policies with ECDSA as the baseline.
2. **Emulate post-quantum cost.** Pad signatures and certificates to ML-DSA and Falcon sizes and add their signing and verifying times, without real post-quantum cryptography. This answers questions 1 and 2 at a fraction of the work.
3. **Run a real post-quantum PKI.** Add a lattice butterfly scheme to C-ITS-PKI and post-quantum signing to the stations; measure issuance time, batch size and refill starvation (question 3), and check step 2's emulation against it.
4. **Encrypted CAMs.** Test two ways to distribute the key, each wrapped with post-quantum key exchange: a regional group key the PKI delivers with each certificate batch (the simple baseline), and a zone key a roadside unit hands to vehicles entering v1's mix zone, which encrypt inside it instead of going silent. Score two attackers, an outsider and a key holder (question 4). Measure join delay and the share of conflicts in which one vehicle lacks the current key: the safety cost to set against v1's silence curve.

Each step keeps v1's measures (tracking success, stale share, conflict exposure share) and its frontier rule, fixed before its runs.

## What carries over, and what is out of scope

v1's privacy results should hold while CAMs stay readable, because the attacker links by position and timing, not by the signature algorithm. The mix zone beating periodic changes, a change without silence protecting little, and silence as a curve are the claims v2 expects to keep; its safety numbers are expected to change.

Why post-quantum matters sooner for encrypted CAMs than for signatures: a forged signature is a risk only once quantum computers exist, but encrypted CAMs recorded today could be decrypted later and give up location histories. CAM encryption would need post-quantum key exchange from the start.

Out of scope: a new pseudonym change policy, attackers beyond v1's (such as multiple-hypothesis tracking), and revocation.

## Open questions

- [ ] Which post-quantum signature to emulate first: ML-DSA-44 (standard, larger) or Falcon-512 (smaller, not yet a final standard)?
- [ ] Hybrid certificates (ECDSA plus post-quantum) or post-quantum alone?
- [ ] Which group-key scheme for encrypted CAMs, and who distributes the key (RSU, PKI)?
- [ ] Check Eaton et al. (ePrint 2024/946) and any newer post-quantum butterfly work before step 3.
- [ ] Keep butterfly keys in a post-quantum PKI, or only separate authorities? Separation alone keeps the PKI from tracing a vehicle's certificates, and has no post-quantum obstacle. Dropping butterfly keys loses two things: hiding which certificates belong to one batch, and provisioning many certificates from one small request.
- [ ] Effort and host capacity for Artery runs; the current host's disk is 94 % full.

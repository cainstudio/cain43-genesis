# Security Root-Cause Analysis — Self-Consistent Forgery (T6)

**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`
**Date:** 2026-12-11

## 1. What failed

The record-level verifier accepted a bundle after an attacker rewrote:

- the raw observations (`confirm/confirm.jsonl`);
- the published statistics (`KSR83_STATISTICS.json`);
- the manifest (`MANIFEST.sha256`);
- the Merkle root (`MERKLE_ROOT.txt`).

It returned **22/22 PASS**. The claim gate then returned
`ready_for_independent_review: true`.

This is not a coding slip in one check. It is a category error: the verifier
asked “are these bytes consistent with this manifest?” and reported the answer
as “is this scientific record true?” The manifest and the data came from the
same party, so consistency was guaranteed by construction.

## 2. Root causes

| # | Root cause | Consequence |
|---|---|---|
| RC-1 | The verifier recomputes statistics from **attacker-supplied raw rows**. | `f(attacker_data)` proves arithmetic, not provenance. |
| RC-2 | The manifest and Merkle root are **self-supplied**. | Rebuilding both makes any forgery internally consistent. |
| RC-3 | The signature is **optional** at the record level. | A bundle can pass with no authenticated publisher. |
| RC-4 | The key pin travels **inside the same repository** as the evidence and verifier. | A repository compromise replaces code, pin and evidence together. |
| RC-5 | The claim gate reads **bundle metadata**. | It checks whether external review is claimed, not whether the science is true. |
| RC-6 | The verifier conflates **artifact integrity**, **publisher authenticity**, **experimental provenance**, **statistical reproducibility**, and **independent replication**. | One `PASS` implies all five, which is false. |
| RC-7 | Presence checks are counted as verification. | 91/165 paid-review checks were “3 files exist, 0 hashes”. |
| RC-8 | There is no **pre-run timestamp** binding the preregistration. | Ordering of freeze vs run is operator-asserted. |
| RC-9 | There is no **independent replicator signature**. | A publisher can establish its own “scientific” verdict. |

## 3. What V2 changes

`FAIL_CLOSED_VERIFIER_V2/verify_v2.py` separates the five questions into
explicit stages and refuses to collapse them:

| Stage | Question | Required evidence |
|---|---|---|
| Structure | Do the bytes match a canonical manifest and domain-separated Merkle root? | `MANIFEST.json`, `MERKLE_ROOT.txt`, `INDEX.json` |
| Authenticity | Did an authorised, non-revoked identity sign the exact payload? | External key registry + Ed25519 signature over a recomputed payload |
| Provenance | Was the preregistration externally timestamped before the run? | TSA-signed prereg and run tokens; `prereg.time < run.time`; raw/stat hashes bound |
| Reproducibility | Does the declared statistic recompute from raw rows? | Prereg-declared recompute spec, independent recomputation |
| Replication | Did a different independent identity reproduce and sign? | `REPLICATION.json`, independent key, different organisation, report hash |
| Seal | Is the seal signed, ALLOWED and bound to the same root? | Seal signature by an authorised seal signer |

Fail-closed rules:

- unknown key, experiment, schema or mode -> **DENY**;
- missing signature, timestamp, report or raw file -> **DENY**;
- internal error -> **DENY**;
- a request for a lower mode than the bundle’s `required_mode` -> **DENY**;
- scientific mode without an independent replicator -> **DENY**.

## 4. Adversarial result

`ADVERSARIAL_FORGERY_TEST_SUITE/attack_suite.py` is a separately implemented
harness that does not import the verifier. It generates a signed test fixture
and 31 attacks.

```
tests: 31
passed: 31
failed: 0
unexpected_allows: []
```

Attacks include: fabricated bundles, recomputed manifests, recomputed Merkle
roots, replaced signers, revoked/compromised/expired keys, unauthorised
signers, replayed timestamps, missing and duplicate evidence, altered raw rows,
altered statistics, altered timestamps, signature substitution, manifest
substitution, cross-project substitution, forged seals, conflicting trust roots,
malformed serialization, mode downgrade, missing root signature, publisher
self-replication, and altered independent reports.

All unauthorised cases returned **DENY**. The three clean controls returned
**ALLOW** in their declared modes.

## 5. What is still not solved

- **Same-author testing.** The attack suite and verifier were written by the
  same team. Passing self-tests is not an external security review.
- **Production root.** The test trust root is generated at runtime. A production
  root must be published out of band, signed by a root key, and witnessed by at
  least one unaffiliated party.
- **Insider forgery.** A holder of the publisher key can still sign a false
  record. Only independent execution and independent signatures address this.
- **RFC 3161 integration.** V2 currently accepts a TSA-signed token record and
  documents how to replace it with a full RFC 3161 token. The KSR-92 reliability
  preregistration has a real Sectigo token; the V2 fixture uses a TSA key.
- **Deployment.** V2 is a prototype. The historical verifier is unchanged.

## 6. Disclosure boundary

This analysis does not claim that historical records were forged. It claims
that the historical record-level verifier cannot distinguish a self-consistent
forgery from a true record, and that V2 closes that specific gap under an
external trust root. It does not establish scientific truth.

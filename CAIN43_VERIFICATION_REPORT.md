# CAIN-43 Genesis — Verification Report

**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`
**Date:** 2026-12-11
**Environment:** Python 3.14.4, Linux x86_64, 8 cores, `numpy`, `cryptography`, `pytest`.

All results below were produced by executed commands. Raw data is in the named
`artifacts/` directories.

---

## 1. Adaptive discovery confirmatory experiment

**Command:** `python3 run_cain43.py run` (20 fresh drand-derived seeds, 11 arms,
10 generations, 220 jobs, 178.1 s wall).

**Preregistration:** `CAIN43_ADAPTIVE_DISCOVERY_ENGINE/artifacts/PREREGISTRATION.json`
(sha256 `9b2bc407…`), externally timestamped by Sectigo before the run
(`artifacts/PREREGISTRATION.tsr`, `artifacts/TSA_URL.txt`).

**Primary — ADAPTIVE − HUMAN:**

| Statistic | Value |
|---|---:|
| mean | **−0.051667** |
| 95% CI | **[−0.075122, −0.028212]** |
| one-sided p | **0.999998** |
| SESOI | 0.05 |
| verdict | **`NO_ADAPTIVE_GAIN_OVER_HUMAN`** |

**Arms:**

| Arm | solve rate | transfer | mean eval_ops |
|---|---:|---:|---:|
| ADAPTIVE | 0.7583 | 0.6150 | 26,628 |
| FULL | 0.7550 | 0.5900 | 27,808 |
| HUMAN | **0.8100** | **0.7050** | **9,396** |
| FROZEN_3X | 0.6967 | 0.5300 | 26,998 |
| FROZEN_4X | 0.7333 | 0.5750 | 31,730 |
| VERIFIED_MEMORY | 0.7617 | 0.5900 | 27,882 |
| NO_MEMORY | 0.7933 | 0.6850 | 48,588 |
| NO_DIAGNOSIS | 0.7883 | 0.6650 | 59,976 |
| RANDOM | 0.7733 | 0.6000 | 21,552 |
| SINGLE_GENERATION | 0.7333 | 0.6600 | 15,954 |
| COMPUTE_MATCHED | 0.5267 | 0.5700 | 46,984 |

**Secondary (selected):**

- ADAPTIVE − FULL: **+0.0033** (p=0.763) → null; the adaptive step does not
  improve the original recursive arm.
- ADAPTIVE − FROZEN_3X: **+0.0617** (95% CI +0.027 to +0.096, Holm p=0.0014) →
  first-order advantage over the compute-matched frozen control.
- ADAPTIVE − NO_MEMORY: **−0.035** (Holm p=0.0053) → removing memory is better.
- ADAPTIVE − SINGLE_GENERATION: **+0.025** (Holm p=0.087) → not significant.
- ADAPTIVE − COMPUTE_MATCHED: **+0.232** (p≈0) → large first-order advantage.

**Capability per 1k eval_ops:** HUMAN **0.0862**, ADAPTIVE **0.0285**,
FROZEN_3X **0.0258**. The human procedure is about **3×** more efficient.

---

## 2. Evidence-weighted memory factorial

**Command:** `python3 run_factorial.py run` (20 seeds, 5 arms, 3× budget, 100
jobs).

| Arm | solve rate | eval_ops |
|---|---:|---:|
| FULL_3X | 0.8117 | 50,775 |
| NO_MEMORY_3X | 0.7933 | 48,588 |
| NO_DIAGNOSIS_3X | 0.7883 | 59,976 |
| NO_DIAG_MEMORY_3X | 0.7850 | 58,318 |
| VERIFIED_MEMORY_3X | 0.8133 | 51,376 |

| Contrast | Effect | p |
|---|---:|---:|
| Memory (FULL − NO_MEMORY) | **+0.0183** | 0.216 |
| Diagnosis (FULL − NO_DIAGNOSIS) | **+0.0233** | 0.069 |
| Verified filter (VERIFIED − FULL) | **+0.0017** | 0.317 |
| Interaction | +0.0150 | 0.481 |

**Decision:** memory does **not** earn its place, diagnosis does **not** earn its
place, and the verified-only filter is **neutral** at the 0.05 SESOI. The
CAIN-42 "no-memory beats full" result was compute-confounded; at equal 3× compute
the direction is positive but below SESOI.

---

## 3. Meta-improvement levels

| Level | Contrast | Effect | Verdict |
|---|---|---:|---|
| L1 discover | ADAPTIVE − COMPUTE_MATCHED | +0.2317 | **PASS** |
| L2 inherit | ADAPTIVE − NO_MEMORY | −0.0350 | **FAIL** |
| L3 improve the improver | ADAPTIVE − HUMAN | −0.0517 (p=4e-6) | **FAIL** |
| L4 compound | ADAPTIVE − SINGLE_GENERATION | +0.0250 (Holm p=0.087) | **FAIL** |

`overall_second_order: NOT ESTABLISHED`.

---

## 4. Invention engine

**Command:** `python3 invention.py`.

- Guided pipeline: **3** validated inventions, **2** reused.
- Random proposal: **1** validated invention.
- The invented composition solves `filtered_sum` **26/26** but only **9/26** on
  `seq_sum`. It is family-specific; no general transfer claim.

---

## 5. Experimental intelligence engine

**Command:** `python3 experimental.py` → **8/8 tests pass**:
true positive, significant-below-SESOI, null, negative, underpowered, compute
mismatch, compute match, forged statistic.

---

## 6. Evidence-weighted memory tests

**Command:** `python3 memory.py` → **8/8 tests pass**:
verified knowledge authoritative, provisional not authoritative, verified
failure authoritative for avoidance, one-family transfer not authoritative,
two-family transfer authoritative, evidence mismatch rejected, retired inert,
expired not authoritative.

---

## 7. Eight-domain benchmark

**Command:** `python3 benchmark8.py` (12 tasks/domain).

| Domain | Domain solver | Random |
|---|---:|---:|
| formal math | 1.000 | 0.000 |
| algorithm design | 1.000 | 0.000 |
| software debugging | 1.000 | 0.250 |
| constraint solving | 1.000 | 0.333 |
| causal reasoning | **0.583** | **0.667** |
| program synthesis | 1.000 | 0.250 |
| planning | 0.750 | 0.000 |
| distributed systems | 1.000 | 0.583 |

**CAIN-43 is NOT TESTED** on these domains. The benchmark is ready for an
external evaluator. The causal and planning baseline failures are preserved.

---

## 8. Security review

- Fail-Closed Verifier V2: **31/31** adversarial cases, **720** fuzz mutations,
  **0** unexpected ALLOWs; T6 forgery **DENY**.
- Real RFC3161 provenance: **ALLOW**; scientific without replication: **DENY**.
- External security review: **BLOCKED**.
- Deployment: **NOT AUTHORIZED**.

See `CAIN43_SECURITY_REVIEW/REVIEW_STATUS.json`.


## 8A. SOC-1 powered confirmation

A 60-seed KSR-92 test (MDE80 0.006–0.009) also failed Gate F: P1 −0.000517
(p=0.821), P2 +0.006191, P3 +0.012098, L4 +0.007726, all below the 0.02 SESOI.
`gate_F: FAIL`, `SECOND_ORDER_NOT_ESTABLISHED`. Same team; not independent
replication.

---

## 9. Reproduction package

**Command:** `python3 CAIN43_REPRODUCTION_PACKAGE/run_reproduction.py` →
**`MATCH`** on all 11 checks. The package is 73 files / 1.7 MB with code,
results, engines, manifest and a checklist.

Independent replication: **0** (BLOCKED).

---

## 10. Artifact integrity

- `SHA256SUMS.txt` covers the package.
- `MERKLE_MANIFEST.json` records the file tree and Merkle root.
- `FINAL_OMEGA_SEAL_RECORD.json` is a **local remediation seal**, not an official
  OMEGA seal; `authorizes: false`.
- `VERIFY_PACKAGE.py` returns **PASS** (Merkle root, seal signature, SHA256SUMS).
- GitHub initial commit `63dad2a1…`; Hugging Face initial commit `6c642ff4…`;
  three live CAIN-43 pages return HTTP 200.

---

## 11. What is not verified

- AGI, general RSI and Level E.
- Independent replication.
- External security review.
- The claim that the adaptive engine is a general intelligence mechanism.
- Any transfer claim beyond the constructed benchmark.
- That the human baseline is optimal; it is only the strongest current control.

---

## 12. Final scientific statement

> **CAIN-43 implements and fairly tests an adaptive portfolio selector, an
> evidence-weighted memory and a diagnosis-guided invention pipeline. On the
> preregistered test, the adaptive selector is worse than the human-designed
> improver (−0.0517), no better than the original recursive arm (+0.0033), and
> only first-order better than a compute-matched frozen control (+0.0617).
> Memory and diagnosis do not earn their place at matched compute. Level 2–4 RSI
> is not established. Independent replication and external security review remain
> blocked.**

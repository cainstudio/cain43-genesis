# CAIN-42 Failure Diagnosis — causal map for CAIN-43

**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`
**Date:** 2026-12-11

This diagnosis uses the executed CAIN-42 record, including the 2026-12-11
second-order and reliability experiments. It separates **proven causes**
(measured) from **hypotheses** (plausible but not isolated).

---

## 1. The ten findings

| # | Finding | Proven? | What it means |
|---|---|---|---|
| F1 | Second-order +0.046667 < 0.05 SESOI at 1.011× compute | **Proven** | The recursive arm does not beat the fair frozen control by the preregistered margin. |
| F2 | HUMAN_DESIGNED_META 0.8300 vs FULL 0.7433 | **Proven** | A static human procedure is stronger. |
| F3 | Human uses far fewer eval_ops (9,786 vs 26,903) | **Proven** | The recursive arm spends compute on meta-work that does not pay back. |
| F4 | FROZEN_META_4X ties FULL (+0.0183, p=0.438) | **Proven** | More frozen search closes the gap; the recursive mechanism is not uniquely responsible. |
| F5 | NO_FAILURE_MEMORY_3X beats FULL (−0.065, Holm p=0.0438) | **Proven direction, confounded by compute** | The current failure-memory design is harmful or noisy; the arm had 49k ops vs FULL 27k. |
| F6 | Transfer +0.0500, p=0.171; KSR-83 H6 −0.047; KSR-92 H12 underpowered | **Proven null/underpowered** | No demonstrated cross-domain transfer. |
| F7 | KSR-92 1.43% > 1%; fresh 0.93% / 0.64% | **Proven** | The original failure is sample-specific; the calibration increment is not established. |
| F8 | Record-level verifier accepted T6 forgery 22/22 | **Proven** | Self-supplied manifest/raw/root made consistency vacuous. |
| F9 | Paid review, independence unverified; 91/165 presence-only; 3 private scripts | **Proven** | No independent security or scientific review. |
| F10 | Independent replications 0 | **Proven** | No unaffiliated execution. |

---

## 2. Causal dependency map

```mermaid
graph TD
  S[Search strategy: sampled micro-IR programs] --> P[Proposal quality]
  M[Meta-procedure: 7 levers] --> P
  P --> V[Validation: v checks per candidate]
  V --> F[False identifications]
  V --> C[Compute spent on probes]
  C --> E[Capability per unit compute]
  H[Human-designed lever configuration] --> P
  H --> C
  D[Failure memory] --> P
  D --> N[Noise / negative transfer]
  N --> P
  R[Representation: micro-IR] --> T[Transfer]
  T -->|representation-specific| X[No cross-domain gain]
  V -->|short v| F
  F -->|penalty| E
  S -->|search-space growth| C
  M -->|meta-probes| C
  C -->|diminishing returns| F4[4X control ties]
  P -->|no headroom| F1[+0.0467 < SESOI]
  H -->|strong prior| F2[human wins]
  N --> F5[no-memory ablation wins]
```

### 2.1 Proven causal chain for the second-order failure

1. The recursive arm changes its meta-procedure at gens 2, 4, 6 and 8.
2. Each change costs probe evaluations, charged to the arm.
3. The probe signal is noisy: 4 tasks, binary solve, no repeated measures.
4. The adopted procedure often converges toward the human configuration, but
   not reliably; the arm spends more compute to reach a similar or worse
   procedure.
5. At matched compute, the frozen control with its library kept reaches the same
   solve rate; the recursive advantage falls below the SESOI.

**Proven:** the effect is below SESOI at matched compute.
**Hypothesis:** the binding constraint is meta-probe **signal quality per op**,
not the size of the procedure space. The current probe set cannot distinguish
procedures, so meta-selection is close to random with overhead.

### 2.2 Proven causal chain for the reliability failure

1. A candidate polynomial passes `v` validation points.
2. On counterexample families (LAT5, CUB5, BOOL2), a wrong candidate can pass
   `v` points by chance.
3. The full arm declares it; the declaration is a false identification.
4. The original 20 seeds contained 20 false IDs (1.43%); fresh seeds contained
   13/1400 (0.93%) at the same target, and 9/1400 (0.64%) at a 4× stricter target.

**Proven:** the failure is seed-dependent and can be reduced by stricter
validation.
**Hypothesis:** the dominant cause is the validation length / class-expansion
order on counterexample families, not the discovery mechanism itself.

### 2.3 Proven causal chain for the verifier failure

1. The verifier reads raw rows, statistics, manifest and Merkle root from the
   same bundle.
2. It recomputes `f(attacker_data)` and compares to `attacker_claim`.
3. A self-consistent forgery passes.
4. There is no external key, no pre-run timestamp, no independent replicator.

**Proven:** integrity relative to a self-supplied root is not authenticity.
**Repair:** V2 separates the five questions and fails closed.

### 2.4 Social/structural causes

- A paid, scoped review was presented too close to "independent review."
- Presence checks were counted as verification.
- Public surfaces used "VERIFIED" for artifact integrity.
- No unaffiliated team was funded or invited with a signed protocol.

---

## 3. What CAIN-43 must change

| CAIN-42 weakness | CAIN-43 design response |
|---|---|
| Meta-probes too noisy | **Adaptive Discovery Engine**: portfolio selection with explicit utility, risk penalty, and evidence weight; larger probe sets where affordable. |
| Human prior dominates | Treat HUMAN as the primary benchmark, not a secondary control. |
| Memory harms | **Evidence-Weighted Memory**: verified-only, provenance, expiry, negative-transfer demotion; factorial test. |
| No transfer | **Cross-Domain Benchmark** with 8 independent domains and hidden keys. |
| Reliability seed-specific | Uncertainty-aware validation and abstention; fresh-seed evaluation. |
| Verifier forgery | Fail-closed V2, external root, RFC3161, independent replication stage. |
| Surface overclaim | Canonical registry + consistency checker; `ARTIFACT_VERIFIED` label. |
| No independent replication | Reproduction package; Gate H remains BLOCKED until a real team executes. |

---

## 4. Hypotheses CAIN-43 must test, not assume

- H1: A portfolio selector with a risk-penalised utility beats the human
  procedure at matched or greater compute.
- H2: Verified-only memory beats unfiltered memory under equal compute.
- H3: A diagnosis-guided invention pipeline produces at least one reusable
  primitive that transfers to a second family.
- H4: An adaptive meta-procedure produces a second-order gain above SESOI.
- H5: Any of the above survives an independent replication.

H1–H4 are tested in this programme. H5 is **BLOCKED** without an unaffiliated
team.

---

## 5. What would count as success

- H1: ADAPTIVE − HUMAN ≥ 0.05, one-sided p < 0.05, with adaptive eval_ops ≥
  human eval_ops (so the win is not bought with less compute).
- H2: verified-only memory > unfiltered memory by the SESOI at matched compute.
- H3: a discovered primitive is correct on held-out tasks and improves a second
  family.
- H4: Level-3/4 contrast ≥ SESOI at matched compute.
- H5: a signed, independent report.

Anything else is a null, a partial, or a failure. None is relabeled.

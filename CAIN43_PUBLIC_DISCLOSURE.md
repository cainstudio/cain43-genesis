# CAIN-43 Genesis — Public Scientific Disclosure

**Date:** 2026-12-11
**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`

CAIN-43 is the next architectural generation of the CAIN-42 research programme.
It was built to answer a narrower question than "is it AGI?":

> Can CAIN discover, test, inherit and improve its own improvement mechanisms
> under fair compute, and can an outsider check the answer?

The answer from the executed programme is **mostly no** — and that is the
scientific result.

---

## 1. What was built

Five cooperating engines, each separately ablatable:

1. **Discovery** — an adaptive portfolio selector over executable meta-procedures.
2. **Invention** — a diagnosis-guided primitive pipeline with adversarial tests.
3. **Experimental Intelligence** — fair controls, compute matching, decision
   classes and forged-statistic detection.
4. **Knowledge Inheritance** — evidence-weighted memory with five categories,
   provenance, confidence, scope, cost and expiry.
5. **Meta-Improvement** — evaluates the other four against the human baseline.

They are integrated only after individual evaluation. No engine certifies its
own improvement.

---

## 2. The central result

A preregistered, externally timestamped, 20-seed, 11-arm experiment compared the
adaptive engine with the strongest human-designed baseline and fair controls.

| Arm | solve rate | mean eval_ops |
|---|---:|---:|
| ADAPTIVE | 0.7583 | 26,628 |
| HUMAN_DESIGNED | **0.8100** | **9,396** |
| FULL_RECURSIVE (CAIN-42) | 0.7550 | 27,808 |
| FROZEN_META_3X (compute-matched) | 0.6967 | 26,998 |
| FROZEN_META_4X | 0.7333 | 31,730 |
| NO_MEMORY | 0.7933 | 48,588 |
| NO_DIAGNOSIS | 0.7883 | 59,976 |
| RANDOM | 0.7733 | 21,552 |
| SINGLE_GENERATION | 0.7333 | 15,954 |
| COMPUTE_MATCHED | 0.5267 | 46,984 |

**Primary — ADAPTIVE − HUMAN:** **−0.0517** (95% CI −0.075 to −0.028),
one-sided p ≈ 1.0. The adaptive engine is **worse** than the human procedure
while using **2.8×** more compute.

**Secondary:** ADAPTIVE − FULL = **+0.0033** (null); ADAPTIVE − FROZEN_3X =
**+0.0617** (first-order win at matched compute); ADAPTIVE − NO_MEMORY =
**−0.035** (removing memory is better).

---

## 3. Memory and diagnosis do not earn their place

A 3× compute-matched factorial:

| Contrast | Effect | p |
|---|---:|---:|
| Memory (FULL − NO_MEMORY) | +0.0183 | 0.216 |
| Diagnosis (FULL − NO_DIAGNOSIS) | +0.0233 | 0.069 |
| Verified-only filter | +0.0017 | 0.317 |
| Interaction | +0.0150 | 0.481 |

All effects are below the 0.05 SESOI. The earlier "no-memory beats full" result
was compute-confounded; at equal compute, memory is slightly positive but does
not earn its place. The verified-only filter is neutral.

---

## 4. The four RSI levels

| Level | Result |
|---|---|
| L1 discover | **PASS** (first-order: +0.2317 vs pooled nonrecursive) |
| L2 inherit | **FAIL** (removing memory is better, −0.035) |
| L3 improve the improver | **FAIL** (−0.0517 vs human, p≈4e-6) |
| L4 compound | **FAIL** (+0.025, Holm p=0.087) |

**Second-order RSI is not established.** The adaptive architecture did not
rescue the CAIN-42 null; it reproduced it with a different mechanism.

---

## 5. Invention and transfer

- Guided invention validated **3** primitives; random proposal validated **1**.
- The invented composition solves `filtered_sum` 26/26 but only 9/26 on
  `seq_sum`: **family-specific**, not general transfer.
- Eight-domain benchmark: domain solvers solve most domains, but the causal rule
  scores **0.583 < random 0.667** and planning **0.75**. CAIN-43 is **not
  tested** on these domains.

No general transfer claim is made.

---

## 6. Security

- Fail-Closed Verifier V2: **31/31** adversarial cases, **720** fuzz mutations,
  **0 unexpected ALLOWs**; the self-consistent forgery is **DENY**.
- Real RFC3161 provenance: **ALLOW**; scientific mode without independent
  replication: **DENY**.
- **External security review: BLOCKED.**
- **Deployment: NOT AUTHORIZED.**

A self-test is not an external security review.

---

## 7. Independent replication

The reproduction package is ready: frozen code, raw data, preregistration,
expected outputs, checklist, discrepancy template and a runner that returns
**MATCH** on all checks.

No unaffiliated team has executed it. **Independent replications: 0.**

---

## 8. Acceptance criteria

| Criterion | Outcome |
|---|---|
| Measurable improvement over CAIN-42 | **FAIL** (ADAPTIVE +0.015 vs CAIN-42 FULL, below SESOI) |
| Beats human-designed benchmark | **FAIL** (−0.0517) |
| Memory benefit under equal compute | **FAIL** (+0.0183 < 0.05) |
| Useful reusable inventions | **PARTIAL** (3 validated; family-specific transfer) |
| Genuine held-out transfer | **FAIL** |
| Second-order advantage above SESOI | **FAIL** (L2–L4) |
| External security review | **BLOCKED** |
| Independent reproducibility | **BLOCKED** |
| Public surface consistency | **PASS** at snapshot |
| Governed execution | **PARTIAL** |


## 8A. The 60-seed confirmation

A separate powered SOC-1 test on the KSR-92 engine (60 seeds, MDE 0.006–0.009)
also failed Gate F: P1 vs compute-matched **−0.0005** (p=0.82), P2 vs frozen
**+0.0062**, P3 vs reset **+0.0121**, Level 4 **+0.0077** — all below the 0.02
SESOI. Two engines, two seed sets, the same null.

---

## 9. What is still not true

- AGI is not established.
- General RSI is not established.
- Level E is not established.
- The adaptive engine is not better than the human baseline.
- Memory and diagnosis do not earn their place at matched compute.
- No independent replication exists.
- The security architecture is not externally reviewed or deployed.

---

## 10. Bottom line

> **CAIN-43 is a more honest research organism, not a more intelligent one. It
> fairly tested its own adaptive discovery mechanism and found that the human
> baseline remains stronger and cheaper. It preserved the null, diagnosed the
> causes, and made the result reproducible. That is scientific progress even
> though it is not an RSI breakthrough.**

AGI: NOT ESTABLISHED.
RSI: EXPERIMENTAL.
LEVEL E: NOT ESTABLISHED.

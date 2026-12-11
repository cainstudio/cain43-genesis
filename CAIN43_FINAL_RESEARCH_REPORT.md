# CAIN-43 Genesis — Final Research Report

**Date:** 2026-12-11
**Predecessor:** CAIN-42 (audit commit `19c08b36156357f66a409dc19f1e1cc9d40d5848`)
**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`

---

## 1. Executive result

CAIN-43 built and fairly tested a new modular research architecture: an adaptive
portfolio selector, an evidence-weighted memory, a diagnosis-guided invention
pipeline, an experimental intelligence engine and a meta-improvement evaluator.

The central RSI question was tested, not assumed. The result is a **clear null
for second-order RSI**:

- The adaptive engine is **worse than the human-designed meta-improver**
  (−0.0517, 95% CI −0.075 to −0.028, p≈4e-6) while using 2.8× more compute.
- It is **no better than the original CAIN-42 recursive arm** (+0.0033, p=0.763).
- It is **first-order better than a compute-matched frozen control**
  (+0.0617, Holm p=0.0014).
- Memory (+0.0183) and diagnosis (+0.0233) do **not** earn their place at
  matched 3× compute.
- L2 inheritance, L3 improve-the-improver and L4 compounding **fail**.
- Independent replication and external security review remain **blocked**.

This is a scientifically useful result: it locates the bottleneck at the
meta-procedure and memory design, not at "more search" or "more architecture."

---

## 2. Part I — diagnosis

The full causal map is in `CAIN42_FAILURE_DIAGNOSIS.md`. The main proven causes:

1. **Meta-probe signal is too noisy per op.** The recursive arm spends compute
   to select procedures, but the probe set cannot reliably distinguish them.
2. **The human prior is strong.** A static configuration of deduplication,
   fail-fast screening, diagnosis weight, adversarial screening and composition
   budget beats the learned procedure.
3. **Failure memory is not reliable enough.** At matched compute it is slightly
   positive but below SESOI; in the earlier unbalanced comparison it looked
   harmful.
4. **The representation is narrow.** Micro-IR primitives do not transfer to
   sequence-sum, causal reasoning or the other benchmark domains.
5. **The verifier was self-referential.** Integrity relative to a self-supplied
   root is not authenticity.
6. **The social layer overclaimed.** "VERIFIED" meant artifact integrity, not
   independent replication.

Hypotheses (not proven): the procedure space is exhausted; the probe tasks are
too easy; the memory schema is too coarse; the human procedure is near-optimal
for this substrate.

---

## 3. Part II — the five engines

| Engine | Implementation | Evaluation |
|---|---|---|
| Discovery | `CAIN43_ADAPTIVE_DISCOVERY_ENGINE/adaptive.py` | 20-seed confirmatory; loses to human, beats frozen |
| Invention | `CAIN43_INVENTION_ENGINE/invention.py` | 3 guided vs 1 random; family-specific transfer |
| Experimental | `CAIN43_EXPERIMENTAL_ENGINE/experimental.py` | 8/8 tests |
| Memory | `CAIN43_EVIDENCE_WEIGHTED_MEMORY/memory.py` | 8/8 tests; factorial below SESOI |
| Meta-improvement | `CAIN43_META_IMPROVEMENT_ENGINE/analyze.py` | L1 pass; L2–L4 fail |

Each engine is independently ablatable. No engine certifies its own improvement.

---

## 4. Part III — adaptive discovery

The adaptive engine evaluates a fixed portfolio of eight executable procedures
(incumbent, human, default, and four human variants plus an adversarial-screen
variant) on held-out probes. It scores each by mean utility, lower confidence
bound and risk, and adopts only with a margin.

**Primary result:** ADAPTIVE 0.7583 vs HUMAN 0.8100, **−0.0517** (p≈4e-6).
The adaptive engine is not better. It is better than the frozen control at
matched compute (+0.0617), so it is a real first-order mechanism, not noise.

The full arm table is in `CAIN43_COMPUTE_MATCHED_RESULTS.json`.

---

## 5. Part IV — evidence-weighted memory

Five categories: verified knowledge, verified failure knowledge, provisional
hypothesis, transferred capability, retired mechanism. Only verified knowledge,
verified failure and two-family transferred capability can be authoritative.
Provisional hypotheses are advisory; retired mechanisms are inert.

The 3× factorial:

| Contrast | Effect | p | Earns place? |
|---|---:|---:|---|
| Memory | +0.0183 | 0.216 | **No** (below 0.05) |
| Diagnosis | +0.0233 | 0.069 | **No** (below 0.05) |
| Verified filter | +0.0017 | 0.317 | **No** (neutral) |
| Interaction | +0.0150 | 0.481 | — |

The memory mechanism is not harmful at equal compute, but it does not meet the
preregistered benefit threshold. It is **not promoted**.

---

## 6. Part V — invention

The diagnosis-guided pipeline detects a limitation, proposes a primitive, tests
it on train and adversarial cases, rejects duplicates, and preserves verified
inventions.

- Guided: **3** validated, **2** reused.
- Random: **1** validated.
- The composition solves `filtered_sum` **26/26** but only **9/26** on
  `seq_sum`. It is useful within its family, not a general transfer.

The invention engine is **PARTIAL**: it produces useful, verified primitives,
but does not demonstrate cross-family reuse.

---

## 7. Part VI — cross-domain benchmark

Eight independent generators: formal math, algorithm design, software debugging,
constraint solving, causal reasoning, program synthesis, planning, distributed
systems.

Domain solvers solve most domains; the causal rule scores **0.583 < random
0.667**, and planning scores **0.75**. CAIN-43 is **NOT TESTED** on these
domains; it is not a general solver. The benchmark is a tool for external
evaluation, not evidence of transfer.

---

## 8. Part VII — the RSI programme

| Level | Contrast | Effect | Verdict |
|---|---|---:|---|
| L1 discover | ADAPTIVE − COMPUTE_MATCHED | +0.2317 | **PASS** |
| L2 inherit | ADAPTIVE − NO_MEMORY | −0.0350 | **FAIL** |
| L3 improve the improver | ADAPTIVE − HUMAN | −0.0517 | **FAIL** |
| L4 compound | ADAPTIVE − SINGLE_GENERATION | +0.0250 (Holm p=0.087) | **FAIL** |

`overall_second_order: NOT ESTABLISHED`.

The result is consistent with CAIN-42's +0.0467 < 0.05: two different
architectures, the same null. This strengthens the conclusion that the
substrate/procedure space, not the particular recursive implementation, is the
binding constraint.


## 8A. Powered SOC-1 confirmation (60 seeds, KSR-92 engine)

A separate parallel 60-seed test on the KSR-92 engine (drand round 6719521,
MDE80 0.006–0.009, below the 0.02 SESOI) also failed Gate F:

| Contrast | Effect | 95% CI | p | Decision |
|---|---:|---|---:|---|
| P1 vs compute-matched | −0.000517 | [−0.005057, +0.004023] | 0.821 | INFORMATIVE_NULL |
| P2 vs frozen | +0.006191 | [+0.000942, +0.011439] | 0.022 | SIGNIFICANT_BELOW_SESOI |
| P3 vs reset/single-gen | +0.012098 | [+0.005827, +0.018369] | 0.00028 | SIGNIFICANT_BELOW_SESOI |
| Level 4 | +0.007726 | [+0.000063, +0.015389] | 0.048 | SIGNIFICANT_BELOW_SESOI |
| S1 vs human shared model | +0.002180 | [−0.003253, +0.007614] | 0.425 | INFORMATIVE_NULL |

`gate_F: FAIL`, `verdict: SECOND_ORDER_NOT_ESTABLISHED`. This is a second
architecture/engine and a second seed set reaching the same conclusion. It
strengthens the null; it is not independent replication (same team).

---

## 9. Part VIII — security and governance

- V2 fail-closed verifier: 31/31 adversarial cases, 720 fuzz mutations, 0
  unexpected ALLOWs; T6 forgery DENY; real RFC3161 provenance ALLOW; scientific
  without replication DENY.
- External security review: **BLOCKED**.
- Deployment on the historical path: **NOT AUTHORIZED**.
- Key revocation, signature provenance and timestamp verification remain
  requirements for production.
- `AGENT PROPOSES → CAIN DECIDES → MCPGATE ENFORCES → SYSTEM EXECUTES →
  INDEPENDENT VERIFIER CHECKS → EVIDENCE REMEMBERS` is preserved; no agent
  authorized itself.

---

## 10. Part IX — the CAIN-43 organism

The five engines are implemented and individually evaluated. Integration is
**conditional**:

- Discovery: not promoted over the human baseline.
- Memory: not promoted (below SESOI).
- Invention: partial; family-specific.
- Experimental: promoted as a tool (8/8).
- Meta-improvement: not promoted (L2–L4 fail).

The organism is therefore a **research testbed with one validated tool**, not a
demonstrated intelligence-production engine. Promoting the other engines would
require new evidence, not more architecture.

---

## 11. Part X — deliverables

| # | Deliverable | Status |
|---|---|---|
| 1 | `CAIN43_ARCHITECTURE.md` | present |
| 2 | `CAIN42_FAILURE_DIAGNOSIS.md` | present |
| 3 | `CAIN43_ENGINE_SPECIFICATIONS.json` | present |
| 4 | `CAIN43_ADAPTIVE_DISCOVERY_ENGINE/` | present, executed |
| 5 | `CAIN43_EVIDENCE_WEIGHTED_MEMORY/` | present, executed |
| 6 | `CAIN43_INVENTION_ENGINE/` | present, executed |
| 7 | `CAIN43_EXPERIMENTAL_ENGINE/` | present, 8/8 |
| 8 | `CAIN43_META_IMPROVEMENT_ENGINE/` | present, executed |
| 9 | `CAIN43_CROSS_DOMAIN_BENCHMARK/` | present, 8 domains |
| 10 | `CAIN43_RSI_PREREGISTRATION.md` | present, timestamped |
| 11 | `CAIN43_COMPUTE_MATCHED_RESULTS.json` | present |
| 12 | `CAIN43_ABLATION_RESULTS.json` | present |
| 13 | `CAIN43_TRANSFER_RESULTS.json` | present |
| 14 | `CAIN43_SECURITY_REVIEW/` | present, external blocked |
| 15 | `CAIN43_REPRODUCTION_PACKAGE/` | present, MATCH |
| 16 | `CAIN43_FAILURE_REGISTER.json` | present |
| 17 | `CAIN43_EVIDENCE_REGISTRY.json` | present |
| 18 | `CAIN43_VERIFICATION_REPORT.md` | present |
| 19 | `CAIN43_PUBLIC_DISCLOSURE.md` | present |
| 20 | `CAIN43_FINAL_RESEARCH_REPORT.md` | this file |

---

## 12. Final acceptance criteria

| Criterion | Outcome | Basis |
|---|---|---|
| Measurable improvement over CAIN-42 | **FAIL** | ADAPTIVE +0.015 vs CAIN-42 FULL, below SESOI |
| Beat the human-designed benchmark | **FAIL** | −0.0517, p≈4e-6 |
| Memory benefit under equal compute | **FAIL** | +0.0183 < 0.05 |
| Useful reusable inventions | **PARTIAL** | 3 validated; transfer 9/26 |
| Genuine held-out transfer | **FAIL** | causal 0.583 < random; planning 0.75 |
| Second-order advantage above SESOI | **FAIL** | L2–L4 fail |
| External security review | **BLOCKED** | no unaffiliated reviewer |
| Independent reproducibility | **BLOCKED** | package ready; no external team |
| Public surface consistency | **PASS** | 31/31 at snapshot |
| Governed execution | **PARTIAL** | fail-closed policy tested; not deployed |

No scientific, engineering and security outcomes are merged into one score.

---

## 13. What is now materially better

- The RSI question was tested with a new architecture and a fair control.
- The human baseline is explicitly the primary benchmark, not a footnote.
- Memory and diagnosis are measured under equal compute, not confounded.
- The invention pipeline produces verified primitives and rejects syntactic
  duplicates.
- The experimental engine detects false breakthroughs and compute mismatch.
- The security verifier rejects the old forgery.
- The reproduction package returns MATCH.
- The negative results are preserved.

## 14. What is still not true

- AGI, general RSI and Level E are not established.
- The adaptive engine is not better than the human baseline.
- Memory and diagnosis do not earn their place.
- No independent replication exists.
- The security architecture is not externally reviewed or deployed.
- The invention engine does not demonstrate cross-family transfer.

---

## 15. Recommended next experiments

1. **Improve the probe signal, not the procedure space.** Use repeated,
   multi-domain probes with variance control; test whether meta-selection can
   then beat the human prior.
2. **Try a different memory schema.** The current counts-based memory is too
   coarse; test a causal, scope-aware memory with explicit negative-transfer
   demotion.
3. **Test a representation that can transfer.** Micro-IR is narrow; test a
   grammar with composition and abstraction over the eight-domain benchmark.
4. **Run the human baseline under the same meta-probe budget.** The human
   procedure is efficient; test whether giving it the adaptive probe budget
   changes the comparison.
5. **Obtain an independent replication.** The package is ready; the missing
   resource is an unaffiliated team.
6. **Obtain an external security review before deployment.**

---

## 16. Final statement

> **CAIN-43 built a more capable research architecture and tested it fairly. The
> adaptive discovery engine is a real first-order mechanism, but it does not
> beat the human-designed improver, and it does not produce second-order RSI.
> Memory and diagnosis do not earn their place at matched compute. The result is
> a preserved null, a diagnosed bottleneck, and a reproducible package — not a
> breakthrough.**

AGI: NOT ESTABLISHED.
RSI: EXPERIMENTAL.
LEVEL E: NOT ESTABLISHED.

## 17. Publication status

- GitHub: https://github.com/cainstudio/cain43-genesis (initial commit `63dad2a1…`)
- Hugging Face: https://huggingface.co/spaces/vicentenoriega/CAIN-42/tree/main/cain43-genesis (initial commit `6c642ff4…`)
- Live: https://cainstudio.online/cain43-genesis-2026-12-11.html · https://mcpgate.online/cain43-genesis-2026-12-11.html · https://clawx.click/cain43-genesis-2026-12-11.html (HTTP 200)
- Observatory and Cockpit banners: HTTP 200, present.
- Homepage banner: not observed in the server-rendered index; not claimed.

The package has 20/20 deliverables, a verified `SHA256SUMS.txt`, a Merkle
manifest, and a local remediation seal (`authorizes: false`, not an official
OMEGA seal).

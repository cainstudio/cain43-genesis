# CAIN-43 RSI Preregistration

**Experiment:** `CAIN43-AD-2026-12-11`
**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`
**Frozen:** before execution, externally timestamped by Sectigo RFC 3161.

## 1. Question

Does an adaptive portfolio selector over executable meta-procedures acquire more
capability per unit of compute than the **human-designed meta-improver**, the
frozen predecessor, and a compute-matched nonrecursive system?

## 2. Prior evidence (not reinterpreted)

- CAIN-42 second-order: **+0.046667**, below the 0.05 SESOI.
- HUMAN_DESIGNED_META **0.8300** vs FULL **0.7433**.
- HUMAN uses far fewer eval_ops.
- FROZEN_META_4X ties FULL.
- NO_FAILURE_MEMORY beats FULL in the CAIN-42 run (compute-confounded).

## 3. Primary hypothesis

**AD-1:** `ADAPTIVE − HUMAN ≥ 0.05` on `final_all_solve_rate`, one-sided paired
t, α=0.05, 20 fresh seeds. The human arm is the strongest baseline and uses
fewer actual eval_ops, so an adaptive win would have to survive a compute
disadvantage.

**Decision rule:** `ADAPTIVE_GAIN_OVER_HUMAN` only if mean ≥ 0.05 and one-sided
p < 0.05. Otherwise `NO_ADAPTIVE_GAIN_OVER_HUMAN`. A mean below SESOI is not a
win even if p < 0.05.

## 4. Secondary contrasts (exploratory, Holm within family)

ADAPTIVE vs FULL, FROZEN_3X, FROZEN_4X, VERIFIED_MEMORY, NO_MEMORY,
NO_DIAGNOSIS, RANDOM, SINGLE_GENERATION, COMPUTE_MATCHED.

## 5. Arms and budgets

| Arm | Engine arm | Nominal budget | Generations |
|---|---|---|---|
| ADAPTIVE | FULL_RECURSIVE_META + adaptive meta step | 1× | 10 |
| FULL | FULL_RECURSIVE_META | 1× | 10 |
| HUMAN | HUMAN_DESIGNED_META | 3× | 10 |
| FROZEN_3X / 4X | FROZEN_META | 3× / 4× | 10 |
| VERIFIED_MEMORY | FULL + verified-only memory filter | 1× | 10 |
| NO_MEMORY | NO_FAILURE_MEMORY | 3× | 10 |
| NO_DIAGNOSIS | NO_FAILURE_DIAGNOSIS | 3× | 10 |
| RANDOM | RANDOM_META_CHANGE | 3× | 10 |
| SINGLE_GENERATION | FULL, 1 generation at 10× | 10× | 1 |
| COMPUTE_MATCHED | COMPUTE_MATCHED_NONRECURSIVE | 2× | 10 |

Every probe op is charged to the arm. Actual `eval_ops` are reported; nominal
budget is not a substitute for compute matching.

## 6. Seeds

20 seeds derived from a public drand round via
`SHA256(randomness || counter)[:4] mod 90000 + 200000`. The derivation is fixed
before execution. The seed list is in `artifacts/PREREGISTRATION.json`.

## 7. Statistics

Paired t, one-sided for the primary, two-sided for secondaries, 95% t intervals,
Holm correction within the secondary family. SESOI 0.05 for the primary and
secondaries unless stated.

## 8. Stopping and exclusions

Exactly one run; no optional stopping; no arm added after results; no seed
excluded. If a run fails for technical reasons, the failure is reported and the
run is not silently repeated.

## 9. What would falsify the adaptive claim

- Mean below 0.05.
- One-sided p ≥ 0.05.
- Human remains better at lower compute.
- The adaptive advantage disappears at matched compute.
- The ablation (remove adaptive step) matches the adaptive arm.
- A separate implementation fails to reproduce.

## 10. What this does not establish

- AGI, general RSI or Level E.
- Independent replication.
- That a portfolio selector is a general intelligence mechanism.
- That the human baseline is optimal; it is only the strongest current control.

## 11. Timestamp

The preregistration file was submitted to Sectigo RFC 3161 before the run. The
verified token is `artifacts/PREREGISTRATION.tsr`; the TSA URL is recorded in
`artifacts/TSA_URL.txt`. The genTime precedes the run start.

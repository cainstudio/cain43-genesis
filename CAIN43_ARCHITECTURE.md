# CAIN-43 Genesis — Architecture

**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`
**Date:** 2026-12-11
**Predecessor:** CAIN-42 (audit commit `19c08b36…`)

CAIN-43 is a research architecture, not a claim of intelligence. It is designed
so that each engine can be measured and ablated independently, and so that no
engine can certify its own improvement.

---

## 1. Design principles

1. **Fair controls before claims.** Every proposed mechanism competes against
   the strongest human-designed baseline, a frozen predecessor, a compute-matched
   nonrecursive control, a single-generation control and a randomized control.
2. **Compute is charged, not asserted.** Every probe, validation and meta-step
   adds to the arm's `eval_ops` ledger.
3. **No self-certification.** The Experimental Engine evaluates the Discovery,
   Invention and Memory engines. The Meta-Improvement Engine evaluates the
   Experimental Engine. An independent verifier checks the evidence.
4. **Provenance-aware memory.** Only verified lessons are authoritative;
   provisional hypotheses are advisory; retired mechanisms are inert.
5. **Fail-closed security.** Unknown, missing, malformed or downgraded evidence
   is DENY.
6. **Reversible promotion.** An engine is promoted only after a preregistered
   comparison; rollback is a first-class operation.
7. **Negative results are deliverables.** A failed mechanism is preserved with
   its diagnosis.

---

## 2. The five engines

```
                    +---------------------------+
                    |   DISCOVERY ENGINE        |
                    |  limitation -> hypothesis |
                    |  -> opportunity + cost    |
                    +------------+--------------+
                                 |
                                 v
                    +---------------------------+
                    |   INVENTION ENGINE        |
                    |  primitive / procedure    |
                    |  + expected benefit       |
                    |  + failure conditions     |
                    +------------+--------------+
                                 |
                                 v
                    +---------------------------+
                    | EXPERIMENTAL ENGINE       |
                    |  fair controls, adversarial|
                    |  counterexamples, stats   |
                    +------------+--------------+
                       |                    |
                       v                    v
        +----------------------+   +----------------------+
        | KNOWLEDGE INHERITANCE|   | META-IMPROVEMENT     |
        | verified memory      |   | evaluates the other  |
        | provenance, expiry   |   | four engines         |
        +----------+-----------+   +----------+-----------+
                   |                          |
                   +------------+-------------+
                                v
                    +---------------------------+
                    | INDEPENDENT VERIFIER      |
                    | fail-closed evidence      |
                    +---------------------------+
```

### Engine 1 — Discovery

Inputs: task stream, failure records, current library, compute budget.
Outputs: ranked opportunities with a falsifiable hypothesis, expected gain,
success probability, investigation cost and generalization estimate.

The CAIN-43 implementation is the **Adaptive Discovery Engine**: a portfolio
selector over executable meta-procedures. It scores each candidate by expected
capability gain, risk, evidence weight and cost, and it adopts only with a margin.

### Engine 2 — Invention

Inputs: a diagnosed limitation, a representation, a primitive grammar.
Outputs: candidate primitives/procedures, an explanation, predicted benefit,
failure conditions, and adversarial tests.

Candidates are rejected if they are syntactic variants of an existing primitive,
if they fail a held-out test, or if they only help with more compute.

### Engine 3 — Experimental Intelligence

Inputs: a candidate and its claim.
Outputs: a fair-control result, adversarial counterexamples, effect size, CI,
decision class and a preserved negative result.

It enforces compute matching, checks for false positives, and refuses to promote
a candidate whose effect is below the preregistered SESOI.

### Engine 4 — Knowledge Inheritance

Inputs: verified successes, verified failures, provisional hypotheses, transferred
capabilities, retired mechanisms.
Outputs: an authoritative or advisory lesson, with provenance, version, evidence,
confidence, scope, cost, failure conditions and expiry.

Only verified knowledge can grant authority. A retired mechanism cannot be
resurrected without a new verification.

### Engine 5 — Meta-Improvement

Inputs: the logs of the other four engines.
Outputs: a proposed change to their strategies, a prediction, a fair test and a
rollback condition.

It may propose a better discovery policy, a better invention grammar, a better
experiment selector or a better memory rule. It cannot approve its own proposal.

---

## 3. Data flow and authority

```
AGENT PROPOSES
  -> CAIN DECIDES (policy + budget + scope)
  -> MCPGATE ENFORCES (authorization, isolation, kill switch)
  -> SYSTEM EXECUTES (bounded, logged)
  -> INDEPENDENT VERIFIER CHECKS (fail-closed)
  -> EVIDENCE REMEMBERS (append-only, hashed, signed)
```

No agent may authorize itself. No unverified memory may grant execution
authority. No self-generated code enters the active system without isolated
testing, security verification and evidence-bound promotion.

---

## 4. Promotion rules

An engine or mechanism is promoted only if **all** hold:

1. The primary hypothesis was preregistered before execution.
2. The primary effect meets its SESOI with a one-sided p < 0.05.
3. The strongest fair control received at least the same actual compute.
4. The effect survives at least one ablation that removes the proposed mechanism.
5. No false-positive or reliability regression beyond the gate.
6. The evidence bundle passes fail-closed verification.
7. A separate implementation reproduces it on fresh seeds.
8. An independent party can inspect it.

If any condition fails, the mechanism is `NOT PROMOTED` and the failure is kept.

---

## 5. What CAIN-43 is not

- It is not an AGI claim.
- It is not a claim that recursive self-improvement exists.
- It is not a claim that a larger architecture is more intelligent.
- It is not a claim that a signed artifact is true.
- It is not a claim that an internal rerun is independent replication.

The architecture exists to make those claims testable and, where the evidence
fails, to make the failure explicit.

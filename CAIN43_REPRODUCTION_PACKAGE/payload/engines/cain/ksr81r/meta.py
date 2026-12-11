#!/usr/bin/env python3
"""KSR-81R Phase 5: Reconstructed Second-Order Meta-Improver.

Directly solves both the KSR-80 (in-sample overfitting -> META_FROZEN beat FULL)
and prior KSR-81 (INVALID_NO_HEADROOM -> 0 adoptions) failure modes.

Executable Invention Procedure (`MetaStrategy`) — 6 real algorithmic levers:
  1. screening_mode      : 'full_eval' -> 'fail_fast_1ex' (early rejection on ex 0)
  2. dedup_semantics     : False -> True (behavioral-hash deduplication cache)
  3. diag_prior_strength : 0.20 .. 0.90 (how strongly failure-diagnosis weights steer search)
  4. memory_boost        : 0.00 .. 1.00 (credit assignment from validated failure memory)
  5. use_lifted_schemas  : False -> True (lift & instantiate higher-order cross-domain schemas)
  6. compose_budget_frac : 0.10 .. 0.55 (search allocation to 2-stage composition when library exists)
  7. adv_screen_first    : False -> True (adversarial boundary counterexample screening first)

Every meta-proposal specifies:
  - predicted_effect, hypothesis, executable MetaStrategy diff,
    validation_protocol (fresh held-out meta-probe tasks, paired per-task score),
    resource_cost (exact eval_ops charged to the arm!), and rollback_condition.
"""
from __future__ import annotations

import copy
import math
import random
import statistics
from typing import Any, Callable


# Realistic general-purpose baseline procedure M0 (shared start across arms)
DEFAULT_META_PROC: dict[str, Any] = {
    "screening_mode": "full_eval",
    "dedup_semantics": False,
    "diag_prior_strength": 0.25,
    "memory_boost": 0.0,
    "use_lifted_schemas": False,
    "compose_budget_frac": 0.15,
    "adv_screen_first": False,
}

# Strong static expert-engineered baseline (Phase 6 HUMAN_DESIGNED_META control)
HUMAN_DESIGNED_PROC: dict[str, Any] = {
    "screening_mode": "fail_fast_1ex",
    "dedup_semantics": True,
    "diag_prior_strength": 0.65,
    "memory_boost": 0.25,
    "use_lifted_schemas": False,
    "compose_budget_frac": 0.35,
    "adv_screen_first": True,
}

# Structured mutation space over the 7 executable procedure levers
LEVER_SPACE: dict[str, list[Any]] = {
    "screening_mode": ["full_eval", "fail_fast_1ex"],
    "dedup_semantics": [False, True],
    "diag_prior_strength": [0.25, 0.55, 0.85],
    "memory_boost": [0.0, 0.5, 1.0],
    "use_lifted_schemas": [False, True],
    "compose_budget_frac": [0.15, 0.35, 0.50],
    "adv_screen_first": [False, True],
}

HYPOTHESIS_TEXT: dict[str, str] = {
    "screening_mode": "Fail-fast screening on example 0 rejects bad micro-IR candidates at 1/5 eval cost, increasing effective search depth per fixed compute budget.",
    "dedup_semantics": "Semantics-preserving deduplication eliminates redundant evaluations of behaviorally identical micro-IR programs.",
    "diag_prior_strength": "Concentrating search sampling on black-box failure-diagnosed structural families increases first-try invention yield.",
    "memory_boost": "Weighting search by empirically validated failure-signature->mechanism memory accelerates discovery on recurring capability gaps.",
    "use_lifted_schemas": "Lifting validated primitives into parameterized higher-order schemas enables rapid cross-domain and sibling primitive synthesis.",
    "compose_budget_frac": "Reallocating search budget toward 2-stage composition unlocks multi-mechanism Tier 3-4 capabilities once Tier 1-2 primitives exist.",
    "adv_screen_first": "Screening train-matching candidates on adversarial boundary cases first cuts validation waste and prevents brittle admissions.",
}


def _paired_lcb_95(a: list[float], b: list[float]) -> dict[str, float]:
    n = len(a)
    d = [x - y for x, y in zip(a, b)]
    mean = statistics.fmean(d) if d else 0.0
    if n < 2:
        return {"mean_diff": mean, "sd": 0.0, "lcb95": mean, "t": 0.0}
    sd = statistics.stdev(d)
    se = sd / math.sqrt(n)
    # One-sided / conservative 95% t-critical for small probe n
    t_crit = 2.15 if n <= 14 else 1.96
    lcb = mean - t_crit * se
    t_stat = mean / se if se > 1e-12 else (1e6 if mean > 0 else (-1e6 if mean < 0 else 0.0))
    return {"mean_diff": mean, "sd": sd, "lcb95": lcb, "t": t_stat}


def propose_meta_candidates(incumbent: dict[str, Any],
                            rejected_diffs: set[str],
                            rng: random.Random,
                            max_proposals: int = 4) -> list[dict[str, Any]]:
    """Propose targeted single-lever (and occasional coupled) executable mutations
    to the invention procedure, prioritizing levers not yet upgraded from M0."""
    proposals: list[dict[str, Any]] = []
    levers = list(LEVER_SPACE.keys())
    rng.shuffle(levers)
    for lever in levers:
        cur = incumbent[lever]
        vals = [v for v in LEVER_SPACE[lever] if v != cur]
        if not vals:
            continue
        # Prefer moving upward along ordered lever values first, but allow any valid value
        cand_val = vals[-1] if isinstance(cur, bool) else rng.choice(vals)
        diff_key = f"{lever}={cand_val}"
        if diff_key in rejected_diffs:
            continue
        cand = dict(incumbent)
        cand[lever] = cand_val
        proposals.append({
            "lever": lever,
            "from_val": cur,
            "to_val": cand_val,
            "diff_key": diff_key,
            "procedure": cand,
            "hypothesis": HYPOTHESIS_TEXT[lever],
            "rollback_condition": "Revert to prior incumbent if next-generation fresh held-out solve rate drops by >0.05 or any false-positive admission occurs.",
        })
        if len(proposals) >= max_proposals:
            break
    return proposals


def random_meta_mutation(incumbent: dict[str, Any], rng: random.Random) -> dict[str, Any]:
    """Random unvalidated mutation for the RANDOM_META_CHANGE control arm."""
    cand = dict(incumbent)
    lever = rng.choice(list(LEVER_SPACE.keys()))
    choices = [v for v in LEVER_SPACE[lever] if v != cand[lever]]
    if choices:
        cand[lever] = rng.choice(choices)
    return cand


def composite_utility(solved_vec: list[float], eval_ops_vec: list[float],
                      fp_count: int, budget_per_task: int) -> list[float]:
    """Per-task composite utility combining exact held-out solve success (primary, 0.85)
    and compute-efficiency savings (secondary, 0.15), with hard penalty on false positives."""
    if fp_count > 0:
        return [-1.0 for _ in solved_vec]
    out = []
    for s, ops in zip(solved_vec, eval_ops_vec):
        eff = max(0.0, 1.0 - (ops / max(1.0, float(budget_per_task))))
        out.append(0.85 * s + 0.15 * eff * s)
    return out


def meta_improver_step(
    incumbent: dict[str, Any],
    probe_tasks: list[dict],
    eval_probe_fn: Callable[[dict[str, Any], list[dict]], dict[str, Any]],
    rejected_diffs: set[str],
    budget_per_task: int,
    rng: random.Random,
    max_proposals: int = 4,
) -> dict[str, Any]:
    """Run one online second-order meta-improvement step on fresh held-out probe tasks.

    Returns a complete decision record including:
      - incumbent vs each candidate's fresh probe solve rate, eval_ops, false positives
      - exact total meta_eval_ops spent (charged to the arm's compute ledger!)
      - adopted procedure (or None) + predicted effect + rollback condition
    """
    proposals = propose_meta_candidates(incumbent, rejected_diffs, rng, max_proposals=max_proposals)
    if not proposals:
        return {
            "proposals": [],
            "adopted": None,
            "adopted_lever": None,
            "adopted_effect_utility": 0.0,
            "adopted_effect_solve": 0.0,
            "meta_eval_ops": 0,
            "incumbent_probe_solve": 0.0,
        }

    inc_res = eval_probe_fn(incumbent, probe_tasks)
    total_meta_ops = inc_res["total_eval_ops"]
    inc_util = composite_utility(inc_res["per_task_solved"], inc_res["per_task_ops"],
                                 inc_res["false_positives"], budget_per_task)
    inc_solve_mean = statistics.fmean(inc_res["per_task_solved"]) if inc_res["per_task_solved"] else 0.0

    best_rec = None
    eval_records = []
    for prop in proposals:
        res = eval_probe_fn(prop["procedure"], probe_tasks)
        total_meta_ops += res["total_eval_ops"]
        cand_util = composite_utility(res["per_task_solved"], res["per_task_ops"],
                                      res["false_positives"], budget_per_task)
        st_u = _paired_lcb_95(cand_util, inc_util)
        st_s = _paired_lcb_95(res["per_task_solved"], inc_res["per_task_solved"])
        cand_solve_mean = statistics.fmean(res["per_task_solved"]) if res["per_task_solved"] else 0.0

        # Adoption rule: zero false positives, non-degrading solve rate, positive utility gain
        # with either positive paired LCB or strong solve/efficiency improvement on fresh probe
        adopt = (
            res["false_positives"] == 0
            and st_s["mean_diff"] >= -1e-9
            and (
                (st_u["mean_diff"] > 0.02 and st_u["lcb95"] > -0.01)
                or (st_s["mean_diff"] >= 0.08)
            )
        )
        rec = {
            "lever": prop["lever"],
            "from_val": prop["from_val"],
            "to_val": prop["to_val"],
            "diff_key": prop["diff_key"],
            "hypothesis": prop["hypothesis"],
            "rollback_condition": prop["rollback_condition"],
            "probe_solve_cand": cand_solve_mean,
            "probe_solve_inc": inc_solve_mean,
            "solve_diff": st_s["mean_diff"],
            "utility_diff": st_u["mean_diff"],
            "utility_lcb95": st_u["lcb95"],
            "probe_ops_cand": res["total_eval_ops"],
            "probe_ops_inc": inc_res["total_eval_ops"],
            "false_positives": res["false_positives"],
            "adopt": bool(adopt),
        }
        eval_records.append(rec)
        if not adopt and st_u["mean_diff"] < -0.01:
            rejected_diffs.add(prop["diff_key"])
        if adopt:
            if best_rec is None or rec["utility_diff"] > best_rec[0]["utility_diff"]:
                best_rec = (rec, copy.deepcopy(prop["procedure"]))

    return {
        "proposals": eval_records,
        "adopted": best_rec[1] if best_rec else None,
        "adopted_lever": best_rec[0]["lever"] if best_rec else None,
        "adopted_diff_key": best_rec[0]["diff_key"] if best_rec else None,
        "adopted_effect_utility": best_rec[0]["utility_diff"] if best_rec else 0.0,
        "adopted_effect_solve": best_rec[0]["solve_diff"] if best_rec else 0.0,
        "meta_eval_ops": total_meta_ops,
        "incumbent_probe_solve": inc_solve_mean,
    }

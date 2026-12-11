"""CAIN-43 adaptive discovery engine: portfolio meta-selection with explicit utility.

It replaces the single-lever online proposal step with a portfolio evaluation over
several executable procedures, including the human-designed benchmark. The engine
does not certify its own improvement: probes are held out, false positives are a
hard penalty, and the caller charges every probe's eval_ops to the arm.
"""
from __future__ import annotations
import copy, statistics
from cain.ksr81r import meta as M

HUMAN = M.HUMAN_DESIGNED_PROC
DEFAULT = M.DEFAULT_META_PROC


def _variant(base, **changes):
    p = copy.deepcopy(base); p.update(changes); return p


def portfolio(incumbent):
    """A fixed, auditable portfolio. No procedure is added after seeing outcomes."""
    return {
        "incumbent": copy.deepcopy(incumbent),
        "human": copy.deepcopy(HUMAN),
        "default": copy.deepcopy(DEFAULT),
        "human_diag85": _variant(HUMAN, diag_prior_strength=0.85),
        "human_compose50": _variant(HUMAN, compose_budget_frac=0.50),
        "human_memory50": _variant(HUMAN, memory_boost=0.50),
        "human_lift": _variant(HUMAN, use_lifted_schemas=True),
        "incumbent_adv": _variant(incumbent, adv_screen_first=True),
    }


def _utility(res, budget):
    u = M.composite_utility(res["per_task_solved"], res["per_task_ops"],
                            res["false_positives"], budget)
    return u


def adaptive_meta_step(incumbent, probe_tasks, eval_probe_fn, rejected_diffs,
                       budget_per_task, rng, max_proposals=4):
    cands = portfolio(incumbent)
    inc_res = eval_probe_fn(cands["incumbent"], probe_tasks)
    inc_u = _utility(inc_res, budget_per_task)
    inc_mean = statistics.fmean(inc_u) if inc_u else 0.0
    inc_solve = statistics.fmean(inc_res["per_task_solved"]) if inc_res["per_task_solved"] else 0.0
    total_ops = inc_res["total_eval_ops"]
    records = []
    best = None
    for name, proc in cands.items():
        if name == "incumbent":
            continue
        res = eval_probe_fn(proc, probe_tasks)
        total_ops += res["total_eval_ops"]
        u = _utility(res, budget_per_task)
        mean_u = statistics.fmean(u) if u else 0.0
        risk = statistics.pstdev(u) if len(u) > 1 else 0.0
        solve = statistics.fmean(res["per_task_solved"]) if res["per_task_solved"] else 0.0
        # evidence-weighted score: mean utility, lower confidence bound, risk penalty
        st = M._paired_lcb_95(u, inc_u)
        st_s = M._paired_lcb_95(res["per_task_solved"], inc_res["per_task_solved"])
        score = mean_u + 0.15 * st["lcb95"] - 0.10 * risk
        adopt = (res["false_positives"] == 0 and st_s["mean_diff"] >= -1e-9
                 and mean_u > inc_mean + 0.02
                 and (st["lcb95"] > -0.01 or st_s["mean_diff"] >= 0.08))
        rec = {"lever": f"portfolio:{name}", "from_val": "incumbent", "to_val": name,
               "diff_key": f"portfolio:{name}", "hypothesis": f"portfolio candidate {name}",
               "rollback_condition": "revert if next-generation fresh solve drops >0.05 or any FP",
               "probe_solve_cand": solve, "probe_solve_inc": inc_solve,
               "solve_diff": st_s["mean_diff"], "utility_diff": mean_u - inc_mean,
               "utility_lcb95": st["lcb95"], "risk": risk,
               "probe_ops_cand": res["total_eval_ops"], "probe_ops_inc": inc_res["total_eval_ops"],
               "false_positives": res["false_positives"], "adopt": bool(adopt)}
        records.append(rec)
        if adopt and (best is None or score > best[0]):
            best = (score, name, copy.deepcopy(proc), rec)
    if best is None:
        return {"proposals": records, "adopted": None, "adopted_lever": None,
                "adopted_effect_utility": 0.0, "adopted_effect_solve": 0.0,
                "meta_eval_ops": total_ops, "incumbent_probe_solve": inc_solve}
    score, name, proc, rec = best
    return {"proposals": records, "adopted": proc, "adopted_lever": f"portfolio:{name}",
            "adopted_diff_key": rec["diff_key"], "adopted_effect_utility": rec["utility_diff"],
            "adopted_effect_solve": rec["solve_diff"], "meta_eval_ops": total_ops,
            "incumbent_probe_solve": inc_solve}

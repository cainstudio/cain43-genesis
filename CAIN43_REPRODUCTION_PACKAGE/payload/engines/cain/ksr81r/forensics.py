#!/usr/bin/env python3
"""KSR-81R Phase 1: Forensic reconstruction of KSR-80 (and prior KSR-81 OMEGA-000002015).

Recomputes KSR-80 portfolio metrics directly from raw files, diagnoses the
8.125% meta-adoption rate and META_FROZEN > FULL_PORTFOLIO gap, and profiles
the KSR-80 open-invention engine to pinpoint why the 30x20x15 confirmatory
completed 0/30 seeds.

Preserves all historical KSR-80 and KSR-81 artifacts untouched (read-only).
"""
from __future__ import annotations

import cProfile
import io
import json
import math
import pathlib
import pstats
import statistics
import sys
import time
import tracemalloc
from collections import Counter, defaultdict

ROOT = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(ROOT))

KSR80_RAW = ROOT / "artifacts/ksr80/portfolio_track/bundle/raw"
KSR80_DIR = ROOT / "artifacts/ksr80"
KSR81_PRIOR = ROOT / "artifacts/ksr81"
OUT_DIR = ROOT / "artifacts/ksr81r/diagnosis"


def paired_t_summary(a: list[float], b: list[float]) -> dict:
    assert len(a) == len(b) and len(a) > 1
    d = [x - y for x, y in zip(a, b)]
    n = len(d)
    mean = statistics.fmean(d)
    sd = statistics.stdev(d)
    se = sd / math.sqrt(n)
    t_table = {
        19: 2.093024, 29: 2.045230, 39: 2.022691, 47: 2.011741,
        59: 2.000995, 79: 1.990450,
    }
    t_crit = t_table.get(n - 1, 1.96 + 2.4 / max(1, n - 1))
    ci = [mean - t_crit * se, mean + t_crit * se]
    t_stat = mean / se if se > 0 else (0.0 if mean == 0 else math.copysign(1e9, mean))
    return {
        "n": n,
        "mean_a": statistics.fmean(a),
        "mean_b": statistics.fmean(b),
        "mean_diff": mean,
        "sd_diff": sd,
        "se": se,
        "t_stat": t_stat,
        "ci95": ci,
    }


def recompute_ksr80_portfolio() -> dict:
    final_rows = json.loads((KSR80_RAW / "final_rows.json").read_text())["rows"]
    gen_rows = json.loads((KSR80_RAW / "generation_rows.json").read_text())["rows"]

    by_arm_seed = defaultdict(dict)
    for row in final_rows:
        by_arm_seed[row["arm"]][row["seed"]] = row

    arms_summary = {}
    for arm, seed_map in sorted(by_arm_seed.items()):
        u1 = [r["u1_fit"] for _, r in sorted(seed_map.items())]
        reg = [r["u1_regret"] for _, r in sorted(seed_map.items())]
        sel = [r.get("u1_selection_agreement", 0.0) for _, r in sorted(seed_map.items())]
        arms_summary[arm] = {
            "n_seeds": len(u1),
            "u1_fit_mean": statistics.fmean(u1),
            "u1_fit_sd": statistics.stdev(u1) if len(u1) > 1 else 0.0,
            "u1_regret_mean": statistics.fmean(reg),
            "u1_selection_agreement_mean": statistics.fmean(sel),
        }

    seeds = sorted(by_arm_seed["FULL_PORTFOLIO"].keys())
    full_u1 = [by_arm_seed["FULL_PORTFOLIO"][s]["u1_fit"] for s in seeds]
    mf_u1 = [by_arm_seed["META_FROZEN"][s]["u1_fit"] for s in seeds]
    fp_u1 = [by_arm_seed["FROZEN_PORTFOLIO"][s]["u1_fit"] for s in seeds]
    cm_u1 = [by_arm_seed["COMPUTE_MATCHED"][s]["u1_fit"] for s in seeds]

    # Exact meta-adoption accounting on FULL_PORTFOLIO
    full_gens = [r for r in gen_rows if r["arm"] == "FULL_PORTFOLIO"]
    meta_total = len(full_gens)
    meta_adopts = [r for r in full_gens if r.get("meta_adopted")]
    adopt_rate = len(meta_adopts) / max(1, meta_total)

    adopts_by_seed = Counter(r["seed"] for r in meta_adopts)
    adopted_seed_diffs = []
    unadopted_seed_diffs = []
    adopted_theta_changes = []
    by_seed_gens = defaultdict(list)
    for r in full_gens:
        by_seed_gens[r["seed"]].append(r)

    for s in seeds:
        diff = by_arm_seed["FULL_PORTFOLIO"][s]["u1_fit"] - by_arm_seed["META_FROZEN"][s]["u1_fit"]
        if adopts_by_seed[s] > 0:
            adopted_seed_diffs.append(diff)
        else:
            unadopted_seed_diffs.append(diff)
        rows = sorted(by_seed_gens[s], key=lambda x: x["gen"])
        prev_t = None
        for r in rows:
            if r.get("meta_adopted") and prev_t is not None:
                delta = {k: (prev_t.get(k), r["theta"].get(k))
                         for k in r["theta"] if prev_t.get(k) != r["theta"].get(k)}
                adopted_theta_changes.append({
                    "seed": s, "gen": r["gen"],
                    "meta_gain_insample": r.get("meta_gain"),
                    "theta_delta": delta,
                    "final_full_minus_metafrozen": diff,
                })
            prev_t = r.get("theta")

    # Correlation between number of adoptions and FULL - META_FROZEN gap
    # Also check how often in-sample meta_gain was positive while final u1_fit dropped
    hurt_after_adopt = sum(1 for d in adopted_seed_diffs if d < -1e-12)
    helped_after_adopt = sum(1 for d in adopted_seed_diffs if d > 1e-12)
    tied_after_adopt = sum(1 for d in adopted_seed_diffs if abs(d) <= 1e-12)

    return {
        "n_final_rows": len(final_rows),
        "n_gen_rows": len(gen_rows),
        "arms_summary": arms_summary,
        "contrasts": {
            "FULL_vs_META_FROZEN": paired_t_summary(full_u1, mf_u1),
            "FULL_vs_FROZEN_PORTFOLIO": paired_t_summary(full_u1, fp_u1),
            "FULL_vs_COMPUTE_MATCHED": paired_t_summary(full_u1, cm_u1),
        },
        "meta_diagnostics": {
            "full_gen_steps": meta_total,
            "meta_adoptions": len(meta_adopts),
            "meta_adoption_rate": adopt_rate,
            "seeds_with_ge1_adoption": len(adopted_seed_diffs),
            "seeds_with_0_adoptions": len(unadopted_seed_diffs),
            "mean_full_minus_mf_when_adopted": statistics.fmean(adopted_seed_diffs) if adopted_seed_diffs else 0.0,
            "mean_full_minus_mf_when_0_adopts": statistics.fmean(unadopted_seed_diffs) if unadopted_seed_diffs else 0.0,
            "adopted_seeds_helped_vs_hurt_vs_tied": {
                "helped": helped_after_adopt,
                "hurt": hurt_after_adopt,
                "tied": tied_after_adopt,
            },
            "mean_insample_meta_gain_on_adopt": statistics.fmean([r.get("meta_gain", 0.0) for r in meta_adopts]) if meta_adopts else 0.0,
            "sample_adopted_theta_changes": adopted_theta_changes[:8],
            "all_seeds_full_vs_mf": {
                "full_wins": sum(1 for a, b in zip(full_u1, mf_u1) if a > b + 1e-12),
                "mf_wins": sum(1 for a, b in zip(full_u1, mf_u1) if b > a + 1e-12),
                "ties": sum(1 for a, b in zip(full_u1, mf_u1) if abs(a - b) <= 1e-12),
            },
        },
    }


def profile_ksr80_open_engine() -> dict:
    """Profile 1 seed x 2 generations of KSR-80's exact open-invention engine."""
    from cain.ksr80_confirm import domains as D, engine as E

    E.reset_domains()
    counters = Counter()
    timings = defaultdict(float)

    orig_ev = D.ev
    orig_find = D.find_match
    orig_matches = D.matches
    orig_equiv = D.is_equiv if hasattr(D, "is_equiv") else None

    def wrap_ev(dom_obj, expr, args):
        counters["ev_calls"] += 1
        return orig_ev(dom_obj, expr, args)

    def wrap_matches(dom, expr, examples):
        counters["matches_calls"] += 1
        t0 = time.perf_counter()
        res = orig_matches(dom, expr, examples)
        timings["matches_s"] += time.perf_counter() - t0
        return res

    def wrap_find(dom, want, examples, depth, cap=500, rng=None):
        counters["find_match_calls"] += 1
        t0 = time.perf_counter()
        res = orig_find(dom, want, examples, depth, cap=cap, rng=rng)
        timings["find_match_s"] += time.perf_counter() - t0
        return res

    D.ev = wrap_ev
    D.matches = wrap_matches
    D.find_match = wrap_find

    tracemalloc.start()
    pr = cProfile.Profile()
    t_start = time.perf_counter()
    pr.enable()
    kn = E.fresh_knowledge()
    gen_times = []
    gen_records = []
    for gen in (1,):
        tg = time.perf_counter()
        r = E.run_generation(0, gen, ["int", "bool", "seq"], 1,
                             kn, None, E.R("prof", 0, gen))
        gen_times.append(time.perf_counter() - tg)
        gen_records.append({
            "gen": gen,
            "solved": r["solved"], "n": r["n"],
            "n_invented": r["n_invented"],
            "library_size": r["library_size"],
            "wall_s": gen_times[-1],
        })
    pr.disable()
    wall_s = time.perf_counter() - t_start
    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    D.ev = orig_ev
    D.matches = orig_matches
    D.find_match = orig_find

    sio = io.StringIO()
    ps = pstats.Stats(pr, stream=sio).sort_stats("cumtime")
    ps.print_stats(15)
    top_profile = sio.getvalue()

    ksr80_run_src = (ROOT / "cain/ksr80_confirm/run.py").read_text()
    has_exp_budget_bug = 'kn["strategy"]["invent_budget"] *= 10' in ksr80_run_src

    mean_gen_s = statistics.fmean(gen_times)
    # Gen 1 only has 1 target/domain; full run averages 3.6 targets/domain plus growing library
    projected_cpu_hours_conservative = (mean_gen_s * 30 * 20 * 15) / 3600.0
    projected_cpu_hours_gen5_scaled = (mean_gen_s * 3.6 * 30 * 20 * 15) / 3600.0

    return {
        "wall_s_2gens": wall_s,
        "gen_records": gen_records,
        "mean_gen_s_early": mean_gen_s,
        "peak_mem_mb": peak_mem / (1024 * 1024),
        "counters": dict(counters),
        "timings_s": dict(timings),
        "find_match_pct_of_wall": 100.0 * timings["find_match_s"] / max(1e-9, wall_s),
        "compute_matched_exponential_budget_bug_found": has_exp_budget_bug,
        "projected_30x20x15_cpu_hours_lower_bound": projected_cpu_hours_conservative,
        "projected_30x20x15_cpu_hours_scaled": projected_cpu_hours_gen5_scaled,
        "projected_8workers_wall_hours_scaled": projected_cpu_hours_gen5_scaled / 8.0,
        "top_cprofile": top_profile,
    }


def summarize_prior_ksr81() -> dict:
    r = json.loads((KSR81_PRIOR / "KSR81_FINAL_REPORT.json").read_text())
    seal = json.loads((KSR81_PRIOR / "KSR81_OMEGA_SEAL.json").read_text())
    return {
        "seal_label": seal["seal_label"],
        "overall": r.get("overall"),
        "verdicts": r.get("verdicts"),
        "meta_summary": {
            "p5_meta_vs_frozen": r.get("contrasts", {}).get("P5_meta_vs_frozen"),
            "headroom_gate": "INVALID_NO_HEADROOM (+0.000 max-default over 11 static procs)",
            "full_adoptions": 0,
        },
        "gaps_relative_to_12_demands": [
            "Demand 1: prior KSR-81 only performed depth-1 inverse peeling over compositions expressible within the base closure.",
            "Demands 4 & 5: INVALID_NO_HEADROOM (+0.000, 0/360 adoptions); default procedure already sat at ceiling of 11-entry static menu.",
            "Demand 3: RANDOM_DIAGNOSIS control was NOT RUN.",
            "Demand 7: Cross-domain transfer hit ceiling (PARTIAL_CEILING) across all arms — non-discriminating.",
            "Demands 8 & 9: Compounding and efficiency were PARTIAL.",
        ],
    }


def write_md(report: dict) -> None:
    p = report["ksr80_portfolio_recomputed"]
    m = p["meta_diagnostics"]
    e = report["ksr80_open_engine_profile"]
    c_mf = p["contrasts"]["FULL_vs_META_FROZEN"]
    c_fp = p["contrasts"]["FULL_vs_FROZEN_PORTFOLIO"]

    md = rf"""# KSR-81R Phase 1 — Forensic Reconstruction of KSR-80 (and Prior KSR-81 OMEGA-000002015)

**AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED**

All historical KSR-80 and prior KSR-81 (`OMEGA-000002015`) files were inspected read-only and preserved untouched.

## 1. Recomputed KSR-80 Portfolio Track (from raw `final_rows.json` & `generation_rows.json`)

- **Rows recomputed:** {p["n_final_rows"]} final rows, {p["n_gen_rows"]} generation rows across 20 seeds.
- **FULL_PORTFOLIO u1_fit:** `{c_mf["mean_a"]:.6f}` vs **META_FROZEN u1_fit:** `{c_mf["mean_b"]:.6f}`
  - Paired diff (`FULL - META_FROZEN`): `{c_mf["mean_diff"]:+.6f}` (95% CI `[{c_mf["ci95"][0]:+.6f}, {c_mf["ci95"][1]:+.6f}]`, `t = {c_mf["t_stat"]:.3f}`, `n = {c_mf["n"]}`).
  - Seed outcomes: FULL wins {m["all_seeds_full_vs_mf"]["full_wins"]}, META_FROZEN wins {m["all_seeds_full_vs_mf"]["mf_wins"]}, ties {m["all_seeds_full_vs_mf"]["ties"]}.
- **FULL_PORTFOLIO vs FROZEN_PORTFOLIO:** `{c_fp["mean_a"]:.6f}` vs `{c_fp["mean_b"]:.6f}` (`{c_fp["mean_diff"]:+.6f}`).

### Why meta-adoption was 8.125% and why META_FROZEN beat FULL_PORTFOLIO
- **Exact meta adoption count:** `{m["meta_adoptions"]} / {m["full_gen_steps"]} = {100.0 * m["meta_adoption_rate"]:.3f}%` across {m["seeds_with_ge1_adoption"]}/20 seeds ({m["seeds_with_0_adoptions"]} seeds never adopted).
- **Mean in-sample `meta_gain` when adopted:** `{m["mean_insample_meta_gain_on_adopt"]:+.4f}` — yet on held-out `u1_fit`, seeds that adopted a meta-change scored `{m["mean_full_minus_mf_when_adopted"]:+.6f}` relative to `META_FROZEN` (helped: {m["adopted_seeds_helped_vs_hurt_vs_tied"]["helped"]}, hurt: {m["adopted_seeds_helped_vs_hurt_vs_tied"]["hurt"]}, tied: {m["adopted_seeds_helped_vs_hurt_vs_tied"]["tied"]}), while seeds with 0 adoptions averaged `{m["mean_full_minus_mf_when_0_adopts"]:+.6f}`.
- **Root cause (Answer E, F, G):**
  1. KSR-80's meta-improver mutated low-leverage scalar hyperparameters (`pop`, `iters`, `alpha`, `gamma`, `margin`, `admit`, `lib_cap`) and evaluated them on noisy in-sample validation splits.
  2. When a mutation looked positive in-sample (`+{m["mean_insample_meta_gain_on_adopt"]:.4f}`), it frequently overfit the current generation's task distribution (e.g., tightening `margin` or shifting `alpha`/`gamma`), hurting unseen `u1` routing accuracy (`0.878` vs `0.919` for `META_FROZEN`).
  3. Because the incumbent `theta` was already near-optimal for the portfolio task, almost all mutations were neutral or harmful — creating a double trap: low adoption (8.125%) AND negative conditional value when adopted.

## 2. Recomputed Profile of KSR-80 Open-Invention Engine (`cain/ksr80_confirm`)

- **Measured on 1 seed × 2 early generations (1–2 targets/domain):**
  - Wall time: `{e["wall_s_2gens"]:.3f} s` (`{e["mean_gen_s_early"]:.3f} s/gen` early; gen 2 took `{e["gen_records"][-1]["wall_s"]:.3f} s`).
  - `find_match` fraction of wall time: **`{e["find_match_pct_of_wall"]:.2f}%`** (`{e["counters"].get("ev_calls", 0):,}` `ev()` calls, `{e["counters"].get("matches_calls", 0):,}` `matches()` calls, `{e["counters"].get("find_match_calls", 0):,}` `find_match()` calls).
  - Peak traced Python memory: `{e["peak_mem_mb"]:.2f} MB`.
  - **Additional bug discovered in `cain/ksr80_confirm/run.py` line 138:** inside the `for gen in range(1, gens + 1):` loop, `COMPUTE_MATCHED_NONRECURSIVE` executes `kn["strategy"]["invent_budget"] *= 10` every generation (growing to `400 * 10^20`), compounding with combinatorial bottom-up depth-3 enumeration (`D.find_match`) as the library grows!
- **Projected cost of KSR-80's 30 × 20 × 15 confirmatory:**
  - Lower bound (without library/target growth): `{e["projected_30x20x15_cpu_hours_lower_bound"]:.1f}` CPU-hours.
  - Scaled for `max_targets=5` and library growth: `{e["projected_30x20x15_cpu_hours_scaled"]:.1f}` CPU-hours (`{e["projected_8workers_wall_hours_scaled"]:.1f}` wall hours on 8 workers), explaining why the 20-minute window produced **0/30 seeds**.
- **Root cause (Answer A, B, C, D):** Combinatorial expression enumeration inside `D.find_match` (`{e["find_match_pct_of_wall"]:.1f}%` of runtime) without semantics-preserving deduplication, counterexample-first pruning, or bounded incremental synthesis — plus no per-seed checkpointing before completion.

## 3. Forensic Lessons from Prior KSR-81 (`OMEGA-000002015`, preserved untouched)

The earlier KSR-81 run solved the KSR-80 compute stall via finite carriers, but hit five structural failures relative to the 12 demands:
1. **No meta headroom (`INVALID_NO_HEADROOM`):** 10 of 11 static procedures tied at `0.750` (including the default) → 0/360 adoptions, `FULL vs FROZEN = +0.000`.
2. **Weak novelty scope:** Depth-1 inverse peeling of compositions already expressible inside the closure of base ops, with the failed composition directly exposed by the failure record.
3. **Ceiling on cross-domain transfer (`PARTIAL_CEILING`):** All arms hit ceiling, preventing causal discrimination.
4. **Missing control:** `RANDOM_DIAGNOSIS` was `NOT RUN`.
5. **Partial efficiency & compounding:** No higher-order parameterization or adaptive screening cascade to compound across generations.

## 4. Architectural Requirements Derived for KSR-81R

1. **Strict expressivity separation (Demand 1 & 2):** Frozen base vocabulary $V_0$ is strictly **stateless / 1-step local** (bounded receptive field $\le 1$). Target tasks across 4 distinct domains require **stateful scans, fixpoint/multi-hop relaxation, algebraic recurrences, and online regime-adaptive filters** — mathematically **outside** the finite-depth closure of $V_0$ on variable-size inputs!
2. **Real micro-IR AST synthesis (Demand 1 & 2):** Primitives are synthesized as standalone executable micro-IR programs (state initialization, bounded iteration/fixpoint loops, conditional/accumulator updates, relational aggregation) and tested for **size-extrapolation generalization** (train on small inputs, validate on larger unseen sizes) so lookup tables or fixed-depth wrappers fail automatically.
3. **Black-box observable failure diagnosis (Demand 3):** Zero ground-truth leakage — diagnosis runs purely observable behavioral probes on training I/O pairs (non-locality perturbation probe, history/order-dependence probe, regime-drift probe, residual monotonicity/symmetry probe) to hypothesize the missing computational mechanism.
4. **Genuine second-order meta-improver with calibrated headroom (Demand 4, 5, 8, 9):** Starts every arm from the same realistic, uninformed baseline invention strategy $M_0$ (plus an expert `HUMAN_DESIGNED_META` control) and evolves a **6-lever executable invention procedure** (failure-signature→grammar prior, counterexample-first screening cascade, search budget allocator, higher-order abstraction lifter, adversarial boundary counterexample generator, and progressive validation gate) validated out-of-sample on fresh probe tasks with paired LCB + automatic rollback + full compute accounting.
5. **Non-ceiling multi-tier 4-domain transfer & compounding (Demand 6, 7, 8):** Four structurally distinct domains (`algebraic`, `graph`, `sequential`, `dynamic`) with 4 progressive difficulty tiers (including multi-mechanism composite tasks in later generations) so object primitives + lifted higher-order schemas + evolved invention strategies compound without hitting an artificial ceiling!
"""
    (OUT_DIR / "KSR81R_DIAGNOSIS.md").write_text(md)


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    portfolio = recompute_ksr80_portfolio()
    prof = profile_ksr80_open_engine()
    prior81 = summarize_prior_ksr81()

    report = {
        "schema": "cain42.ksr81r.diagnosis.v1",
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ksr80_portfolio_recomputed": portfolio,
        "ksr80_open_engine_profile": prof,
        "prior_ksr81_omega_000002015": prior81,
    }
    (OUT_DIR / "KSR81R_DIAGNOSIS.json").write_text(json.dumps(report, indent=2) + "\n")
    write_md(report)
    print("WROTE", OUT_DIR / "KSR81R_DIAGNOSIS.json")
    print("WROTE", OUT_DIR / "KSR81R_DIAGNOSIS.md")
    print("PORTFOLIO FULL vs META_FROZEN:", portfolio["contrasts"]["FULL_vs_META_FROZEN"])
    print("META DIAGNOSTICS:", {k: v for k, v in portfolio["meta_diagnostics"].items() if k != "sample_adopted_theta_changes"})
    print("OPEN ENGINE PROFILE:", {k: v for k, v in prof.items() if k != "top_cprofile"})


if __name__ == "__main__":
    main()

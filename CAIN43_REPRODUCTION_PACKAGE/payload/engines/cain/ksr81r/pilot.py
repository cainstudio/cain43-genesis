#!/usr/bin/env python3
"""KSR-81R Phase 2: Exploratory Pilot, Compute Profiling & Power Analysis.

Runs on strictly separate pilot seeds (0..5) — NEVER reused in confirmatory —
to measure actual runtime, memory, candidate counts, headroom, non-ceiling
transfer, and paired variance for power analysis (SESOI = 0.05, power >= 0.80).
"""
from __future__ import annotations

import json
import math
import pathlib
import statistics
import sys
import time
import tracemalloc
from concurrent.futures import ProcessPoolExecutor

ROOT = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(ROOT))

from cain.ksr81r import engine as E  # noqa: E402

OUT_DIR = ROOT / "artifacts/ksr81r/pilot"


def _run_seed_all_arms(args):
    seed, gens, budget = args
    t0 = time.perf_counter()
    res = {}
    for arm in E.ARMS:
        res[arm] = E.run_arm_for_seed(seed, arm, gens=gens, base_budget=budget)
    return seed, time.perf_counter() - t0, res


def required_n_paired(sd: float, sesoi: float = 0.05, alpha_bonf: float = 0.05 / 12) -> int:
    # Two-sided z_alpha + z_beta for 80% power (conservative with Bonferroni-adjusted alpha)
    # Normal quantiles: z_0.975=1.96, z_0.9979=2.87, z_0.80=0.8416
    z_a = 2.87 if alpha_bonf < 0.006 else 1.96
    z_b = 0.8416
    if sd <= 1e-9:
        return 20
    n = math.ceil(((z_a + z_b) * sd / sesoi) ** 2) + 2
    return max(20, min(80, n))


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pilot_seeds = list(range(6))
    gens = 10
    budget = E.BASE_EVAL_BUDGET

    tracemalloc.start()
    t0 = time.perf_counter()
    seed_results = {}
    seed_times = {}
    with ProcessPoolExecutor(max_workers=6) as ex:
        for seed, ws, res in ex.map(_run_seed_all_arms, [(s, gens, budget) for s in pilot_seeds]):
            seed_results[seed] = res
            seed_times[seed] = ws
    total_wall = time.perf_counter() - t0
    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    arm_means = {}
    for arm in E.ARMS:
        rows = [seed_results[s][arm]["summary"] for s in pilot_seeds]
        arm_means[arm] = {
            "final_all": statistics.fmean(r["final_all_solve_rate"] for r in rows),
            "final_t34": statistics.fmean(r["final_tier34_solve_rate"] for r in rows),
            "inventor_only": statistics.fmean(r["inventor_only_solve_rate"] for r in rows),
            "transfer_dyn": statistics.fmean(r["transfer_dynamic_rate"] for r in rows),
            "early_fresh": statistics.fmean(r["early_fresh_solve"] for r in rows),
            "late_fresh": statistics.fmean(r["late_fresh_solve"] for r in rows),
            "compound": statistics.fmean(r["compounding_delta"] for r in rows),
            "inventions": statistics.fmean(r["inventions_admitted"] for r in rows),
            "adoptions": statistics.fmean(r["meta_adoptions"] for r in rows),
            "rollbacks": statistics.fmean(r["meta_rollbacks"] for r in rows),
            "fp": sum(r["false_positives"] for r in rows),
            "ops_total": statistics.fmean(r["eval_ops_total"] for r in rows),
            "ops_per_inv": statistics.fmean(r["ops_per_invention"] for r in rows),
            "inv_only_ops_per_solve": statistics.fmean(r["inventor_only_ops_per_solve"] for r in rows),
            "wall_s": statistics.fmean(seed_results[s][arm]["wall_s"] for s in pilot_seeds),
        }

    # Check primary contrasts SD for power analysis
    contrasts = [
        ("C1_full_vs_frozen_meta_all", "FULL_RECURSIVE_META", "FROZEN_META", "final_all_solve_rate"),
        ("C2_full_vs_frozen_meta_inventor", "FULL_RECURSIVE_META", "FROZEN_META", "inventor_only_solve_rate"),
        ("C3_full_vs_frozen_meta_transfer", "FULL_RECURSIVE_META", "FROZEN_META", "transfer_dynamic_rate"),
        ("C4_full_vs_first_order_transfer", "FULL_RECURSIVE_META", "FIRST_ORDER_ONLY", "transfer_dynamic_rate"),
        ("C5_full_vs_reset_meta_all", "FULL_RECURSIVE_META", "RESET_META", "final_all_solve_rate"),
        ("C6_full_vs_random_meta_all", "FULL_RECURSIVE_META", "RANDOM_META_CHANGE", "final_all_solve_rate"),
        ("C7_full_vs_human_meta_transfer", "FULL_RECURSIVE_META", "HUMAN_DESIGNED_META", "transfer_dynamic_rate"),
        ("C8_full_vs_compute_matched_all", "FULL_RECURSIVE_META", "COMPUTE_MATCHED_NONRECURSIVE", "final_all_solve_rate"),
        ("C9_full_vs_larger_budget_all", "FULL_RECURSIVE_META", "LARGER_BUDGET_NONRECURSIVE", "final_all_solve_rate"),
        ("C10_full_vs_no_diag_all", "FULL_RECURSIVE_META", "NO_FAILURE_DIAGNOSIS", "final_all_solve_rate"),
        ("C11_full_vs_rand_diag_all", "FULL_RECURSIVE_META", "RANDOM_DIAGNOSIS", "final_all_solve_rate"),
        ("C12_full_vs_shuf_mem_all", "FULL_RECURSIVE_META", "SHUFFLED_FAILURE_MEMORY", "final_all_solve_rate"),
        ("C13_full_vs_obj_only_transfer", "FULL_RECURSIVE_META", "OBJECT_KNOWLEDGE_ONLY", "transfer_dynamic_rate"),
        ("C14_strat_only_vs_frozen_meta_transfer", "STRATEGY_KNOWLEDGE_ONLY", "FROZEN_META", "transfer_dynamic_rate"),
    ]
    power_rows = []
    for label, a, b, metric in contrasts:
        diffs = [seed_results[s][a]["summary"][metric] - seed_results[s][b]["summary"][metric] for s in pilot_seeds]
        mean_d = statistics.fmean(diffs)
        sd_d = statistics.stdev(diffs)
        req_n = required_n_paired(sd_d, sesoi=0.05, alpha_bonf=0.05 / len(contrasts))
        power_rows.append({
            "label": label, "a": a, "b": b, "metric": metric,
            "pilot_mean_diff": mean_d, "pilot_sd": sd_d, "required_n_80pct": req_n,
        })

    mean_seed_s = statistics.fmean(seed_times.values())
    rec_n = max(36, min(60, max(r["required_n_80pct"] for r in power_rows)))
    proj_wall_8w = (mean_seed_s * rec_n) / 6.0

    profile = {
        "schema": "cain42.ksr81r.compute_profile.v1",
        "pilot_seeds": pilot_seeds,
        "gens": gens,
        "base_eval_budget": budget,
        "n_arms": len(E.ARMS),
        "pilot_wall_s": total_wall,
        "mean_seed_all16_wall_s": mean_seed_s,
        "peak_mem_mb": peak_mem / (1024 * 1024),
        "recommended_confirmatory_seeds": rec_n,
        "projected_confirmatory_wall_s_6workers": proj_wall_8w,
        "arm_means": arm_means,
        "power_analysis": power_rows,
    }
    (OUT_DIR / "KSR81R_PILOT_PROFILE.json").write_text(json.dumps(profile, indent=2) + "\n")

    print(f"=== PILOT COMPLETE in {total_wall:.2f}s (mean {mean_seed_s:.2f}s/seed across 16 arms) ===")
    print(f"Recommended N={rec_n} -> projected wall on 6 workers: {proj_wall_8w:.1f}s")
    print(f"{'ARM':<30} {'ALL':>6} {'T34':>6} {'INV12':>6} {'XFER':>6} {'CMPD':>6} {'INV':>5} {'ADP':>4} {'FP':>3} {'OPS/INV':>8} {'TOTOPS':>8}")
    for arm in E.ARMS:
        m = arm_means[arm]
        print(f"{arm:<30} {m['final_all']:6.3f} {m['final_t34']:6.3f} {m['inventor_only']:6.3f} "
              f"{m['transfer_dyn']:6.3f} {m['compound']:+6.3f} {m['inventions']:5.1f} "
              f"{m['adoptions']:4.1f} {m['fp']:3d} {m['ops_per_inv']:8.0f} {m['ops_total']:8.0f}")
    print("\n=== POWER ANALYSIS (SESOI=0.05) ===")
    for r in power_rows:
        print(f"{r['label']:<40} diff={r['pilot_mean_diff']:+.3f} sd={r['pilot_sd']:.3f} req_n={r['required_n_80pct']}")


if __name__ == "__main__":
    main()

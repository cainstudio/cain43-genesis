#!/usr/bin/env python3
"""KSR-81R Phase 2/10: Freeze Preregistration BEFORE Any Confirmatory Execution.

Hashes frozen V0 vocabulary and all KSR-81R engine source files, locks seed range
(1000..1039, completely disjoint from exploratory pilot seeds 0..5), locks all 14
primary contrasts, SESOI, Holm-Bonferroni alpha, and mechanical verdict rules.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time

ROOT = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(ROOT))

from cain.ksr81r import STATUS_LINE, domains as D, engine as E  # noqa: E402

OUT_DIR = ROOT / "artifacts/ksr81r"
SOURCE_FILES = (
    "__init__.py",
    "domains.py",
    "micro_ir.py",
    "diagnosis.py",
    "meta.py",
    "engine.py",
    "run_confirm.py",
)


def sha256_file(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_preregistration(n_seeds: int = 40, gens: int = 10) -> dict:
    src_dir = ROOT / "cain/ksr81r"
    src_hashes = {
        fn: sha256_file(src_dir / fn)
        for fn in SOURCE_FILES
        if (src_dir / fn).exists()
    }
    pilot_path = OUT_DIR / "pilot/KSR81R_PILOT_PROFILE.json"
    pilot_sha = sha256_file(pilot_path) if pilot_path.exists() else None
    v0 = D.frozen_v0_manifest()
    v0_check = D.verify_v0_cannot_solve_any_task()
    assert v0_check["boundary_verified"], f"V0 boundary violated: {v0_check}"

    prereg = {
        "schema": "cain42.ksr81r.preregistration.v1",
        "study": "KSR-81R",
        "supersedes_preserved_record": "KSR-81 (OMEGA-000002015, preserved untouched)",
        "status_line": STATUS_LINE,
        "frozen_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "design": {
            "confirmatory_seeds": list(range(1000, 1000 + n_seeds)),
            "pilot_seeds_excluded": [0, 1, 2, 3, 4, 5],
            "n_seeds": n_seeds,
            "generations": gens,
            "train_domains": list(E.TRAIN_DOMAINS),
            "held_out_transfer_domain": E.TRANSFER_DOMAIN,
            "arms": list(E.ARMS),
            "n_arms": len(E.ARMS),
            "base_eval_budget_ops": E.BASE_EVAL_BUDGET,
            "compute_matched_multiplier": 2,
            "larger_budget_multiplier": 3,
            "meta_step_schedule": [2, 4, 6, 8],
            "shared_task_draws_per_seed_gen": True,
            "sesoi_rate": 0.05,
            "sesoi_efficiency_ops": 100.0,
            "alpha": 0.05,
            "multiple_testing": "Holm-Bonferroni across all 14 primary contrasts",
            "test_statistic": "two-sided paired Student-t across 40 seeds (df=39)",
            "target_power": 0.80,
            "api_budget_ceiling_usd": 5.00,
            "expected_api_calls": 0,
        },
        "frozen_v0_manifest": v0,
        "v0_boundary_verification": v0_check,
        "source_sha256": src_hashes,
        "pilot_profile_sha256": pilot_sha,
        "primary_contrasts": [
            {"id": "P1_meta_vs_frozen_all", "a": "FULL_RECURSIVE_META", "b": "FROZEN_META", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P2_meta_vs_frozen_inventor", "a": "FULL_RECURSIVE_META", "b": "FROZEN_META", "metric": "inventor_only_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P3_meta_vs_frozen_transfer", "a": "FULL_RECURSIVE_META", "b": "FROZEN_META", "metric": "transfer_dynamic_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P4_meta_vs_first_order_all", "a": "FULL_RECURSIVE_META", "b": "FIRST_ORDER_ONLY", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P5_meta_vs_reset_meta_all", "a": "FULL_RECURSIVE_META", "b": "RESET_META", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P6_meta_vs_random_meta_all", "a": "FULL_RECURSIVE_META", "b": "RANDOM_META_CHANGE", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P7_full_vs_compute_matched_all", "a": "FULL_RECURSIVE_META", "b": "COMPUTE_MATCHED_NONRECURSIVE", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P8_full_vs_larger_budget_all", "a": "FULL_RECURSIVE_META", "b": "LARGER_BUDGET_NONRECURSIVE", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P9_diag_vs_no_diag_all", "a": "FULL_RECURSIVE_META", "b": "NO_FAILURE_DIAGNOSIS", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P10_diag_vs_rand_diag_all", "a": "FULL_RECURSIVE_META", "b": "RANDOM_DIAGNOSIS", "metric": "final_all_solve_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P11_transfer_full_vs_obj_only", "a": "FULL_RECURSIVE_META", "b": "OBJECT_KNOWLEDGE_ONLY", "metric": "transfer_dynamic_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P12_transfer_strat_only_vs_frozen", "a": "STRATEGY_KNOWLEDGE_ONLY", "b": "FROZEN_META", "metric": "transfer_dynamic_rate", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P13_compounding_vs_nonrec", "a": "FULL_RECURSIVE_META", "b": "COMPUTE_MATCHED_NONRECURSIVE", "metric": "compounding_delta", "sesoi": 0.05, "direction": "a>b"},
            {"id": "P14_efficiency_ops_per_inv_vs_frozen", "a": "FROZEN_META", "b": "FULL_RECURSIVE_META", "metric": "ops_per_invention", "sesoi": 100.0, "direction": "a>b"},
        ],
        "secondary_contrasts": [
            {"id": "S1_full_vs_human_meta_all", "a": "FULL_RECURSIVE_META", "b": "HUMAN_DESIGNED_META", "metric": "final_all_solve_rate"},
            {"id": "S2_full_vs_human_meta_transfer", "a": "FULL_RECURSIVE_META", "b": "HUMAN_DESIGNED_META", "metric": "transfer_dynamic_rate"},
            {"id": "S3_full_vs_shuffled_mem_all", "a": "FULL_RECURSIVE_META", "b": "SHUFFLED_FAILURE_MEMORY", "metric": "final_all_solve_rate"},
            {"id": "S4_full_vs_no_mem_all", "a": "FULL_RECURSIVE_META", "b": "NO_FAILURE_MEMORY", "metric": "final_all_solve_rate"},
            {"id": "S5_full_vs_strat_only_tier34", "a": "FULL_RECURSIVE_META", "b": "STRATEGY_KNOWLEDGE_ONLY", "metric": "final_tier34_solve_rate"},
            {"id": "S6_full_vs_no_meta_all", "a": "FULL_RECURSIVE_META", "b": "NO_META", "metric": "final_all_solve_rate"},
            {"id": "S7_full_vs_v0_all", "a": "FULL_RECURSIVE_META", "b": "FROZEN_V0_BASELINE", "metric": "final_all_solve_rate"},
            {"id": "S8_full_vs_no_diag_inventor", "a": "FULL_RECURSIVE_META", "b": "NO_FAILURE_DIAGNOSIS", "metric": "inventor_only_solve_rate"},
            {"id": "S9_full_vs_rand_diag_inventor", "a": "FULL_RECURSIVE_META", "b": "RANDOM_DIAGNOSIS", "metric": "inventor_only_solve_rate"},
            {"id": "S10_full_late_vs_early_fresh", "a": "FULL_RECURSIVE_META", "b": "FULL_RECURSIVE_META", "metric": "late_vs_early_fresh"},
            {"id": "S11_full_vs_frozen_tier34", "a": "FULL_RECURSIVE_META", "b": "FROZEN_META", "metric": "final_tier34_solve_rate"},
            {"id": "S12_full_vs_first_order_transfer", "a": "FULL_RECURSIVE_META", "b": "FIRST_ORDER_ONLY", "metric": "transfer_dynamic_rate"},
        ],
        "external_gates": {
            "12_independent_scientific_validation": "PENDING until an independent blinded external judge evaluates KSR81R_EXTERNAL_REVIEW_PACKAGE",
            "13_external_reproduction": "PENDING until an independent external party runs verify_ksr81r_offline.py and reproduces from raw code/seeds",
        },
    }
    return prereg


def write_preregistration(n_seeds: int = 40, gens: int = 10) -> str:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prereg = build_preregistration(n_seeds=n_seeds, gens=gens)
    blob = json.dumps(prereg, indent=2, sort_keys=True) + "\n"
    (OUT_DIR / "KSR81R_PREREGISTRATION.json").write_text(blob)
    h = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    (OUT_DIR / "prereg_sha256.txt").write_text(h + "\n")

    lines = [
        "# KSR-81R Preregistration (Frozen Prior to Confirmatory Execution)",
        "",
        f"**{STATUS_LINE}**",
        "",
        f"- **Frozen UTC:** `{prereg['frozen_at_utc']}`",
        f"- **Preregistration SHA-256:** `{h}`",
        f"- **Frozen V0 SHA-256:** `{prereg['frozen_v0_manifest']['v0_sha256']}` (`{prereg['frozen_v0_manifest']['total_v0_ops']}` ops; `0/40` tasks solvable by V0 or Cl_2(V0))",
        f"- **Design:** `{n_seeds}` fresh confirmatory seeds (`1000..{1000+n_seeds-1}`, disjoint from exploratory pilot seeds `0..5`) × `{gens}` generations × `{len(E.ARMS)}` executable arms.",
        f"- **Domains:** Evolution on `{', '.join(E.TRAIN_DOMAINS)}`; zero-prior cross-domain transfer on held-out `{E.TRANSFER_DOMAIN}`.",
        f"- **Compute Budgets:** Base `{E.BASE_EVAL_BUDGET}` eval_ops/task; `COMPUTE_MATCHED_NONRECURSIVE` = `{E.BASE_EVAL_BUDGET*2}` (2×); `LARGER_BUDGET_NONRECURSIVE` = `{E.BASE_EVAL_BUDGET*3}` (3×); meta-probes scheduled at gens `[2, 4, 6, 8]` and charged to total compute.",
        f"- **Statistics:** Two-sided paired Student-t across {n_seeds} seeds (df={n_seeds-1}), Holm-Bonferroni correction across 14 primary contrasts, `alpha = 0.05`, `SESOI = 0.05` (rate) / `100` eval_ops (efficiency).",
        "",
        "## Primary Contrasts (14 Holm-Corrected Gates)",
        "",
        "| ID | Treatment | Control | Metric | SESOI |",
        "|---|---|---|---|---|",
    ]
    for c in prereg["primary_contrasts"]:
        lines.append(f"| `{c['id']}` | `{c['a']}` | `{c['b']}` | `{c['metric']}` | `{c['sesoi']}` |")
    lines += [
        "",
        "## Secondary / Diagnostic Contrasts (12 — Always Reported, Never Suppressed)",
        "",
        "| ID | Arm A | Arm B | Metric |",
        "|---|---|---|---|",
    ]
    for c in prereg["secondary_contrasts"]:
        lines.append(f"| `{c['id']}` | `{c['a']}` | `{c['b']}` | `{c['metric']}` |")
    lines += [
        "",
        "## External Validation Gates",
        "- External blinded novelty assessment: **PENDING** (cannot be upgraded internally).",
        "- Independent external reproduction: **PENDING** (cannot be upgraded internally).",
        "",
        "## Frozen Source SHA-256",
        "",
    ]
    for fn, fh in sorted(prereg["source_sha256"].items()):
        lines.append(f"- `cain/ksr81r/{fn}`: `{fh}`")
    (OUT_DIR / "KSR81R_PREREGISTRATION.md").write_text("\n".join(lines) + "\n")
    return h


if __name__ == "__main__":
    h = write_preregistration()
    print("FROZEN PREREGISTRATION SHA-256:", h)

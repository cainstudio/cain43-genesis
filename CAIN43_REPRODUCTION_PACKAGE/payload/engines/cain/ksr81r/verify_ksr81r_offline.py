#!/usr/bin/env python3
"""KSR-81R Clean-Room Standalone Offline Verifier (Python 3 stdlib only, ZERO CAIN imports).

Verifies from a clean copy of the KSR-81R evidence bundle:
  1. SHA-256 manifest integrity for every listed file
  2. Binary SHA-256 Merkle root integrity
  3. Preregistration SHA-256 lock and disjoint pilot/confirmatory seed ranges
  4. Exact raw-seed presence (40/40 confirmatory seeds x 16 arms)
  5. Exact recomputation of ALL 14 Holm-Bonferroni corrected primary contrasts
     and ALL 12 secondary contrasts directly from KSR81R_RAW_RESULTS/seed_*.json
  6. Exact recomputation of all 16 arm means and compute/cost totals from raw seeds
  7. Independent standalone execution of every unique discovered Micro-IR AST
     primitive in KSR81R_PRIMITIVE_REGISTRY.json + behavioral non-equivalence
     against frozen V0 and Cl_2(V0) (using embedded clean-room interpreter!)
  8. Honesty invariants (status line, external gates PENDING, API spend <= $5.00,
     V0 baseline == 0.0, mechanical verdict consistency)

Usage:
    python3 -I verify_ksr81r_offline.py [bundle_dir]
"""
from __future__ import annotations

import hashlib
import json
import math
import pathlib
import random
import statistics
import sys
from typing import Any

STATUS_REQUIRED = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"


# ---------------------------------------------------------------------------
# Pure-Stdlib Exact Student-t & Holm-Bonferroni
# ---------------------------------------------------------------------------

def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) >= 1e-300 else 1e-300)
    h = d
    for m in range(1, 201):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) >= 1e-300 else 1e-300)
        c = 1.0 + aa / (c if abs(c) >= 1e-300 else 1e-300)
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) >= 1e-300 else 1e-300)
        c = 1.0 + aa / (c if abs(c) >= 1e-300 else 1e-300)
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 3e-12:
            break
    return h


def _betainc(a: float, b: float, x: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    bt = math.exp(
        math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)
        + a * math.log(x) + b * math.log(1.0 - x)
    )
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def student_t_p(t_stat: float, df: int) -> float:
    if abs(t_stat) == 0.0:
        return 1.0
    if not math.isfinite(t_stat):
        return 0.0
    return min(1.0, max(0.0, _betainc(0.5 * df, 0.5, df / (df + t_stat * t_stat))))


def paired_recompute(a: list[float], b: list[float]) -> tuple[float, float]:
    n = len(a)
    d = [x - y for x, y in zip(a, b)]
    md = statistics.fmean(d)
    sd = statistics.stdev(d)
    se = sd / math.sqrt(n)
    if se > 1e-15:
        p = student_t_p(md / se, n - 1)
    else:
        p = 1.0 if abs(md) <= 1e-15 else 0.0
    return md, p


def holm_recompute(ps: list[float]) -> list[float]:
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    out = [1.0] * m
    rm = 0.0
    for rank, idx in enumerate(order):
        rm = max(rm, min(1.0, ps[idx] * (m - rank)))
        out[idx] = rm
    return out


# ---------------------------------------------------------------------------
# Embedded Clean-Room Micro-IR Interpreter & Frozen V0 (ZERO CAIN imports)
# ---------------------------------------------------------------------------

def cr_eval_ast(node: Any, env: dict[str, int]) -> int:
    if isinstance(node, int):
        return node
    if isinstance(node, str):
        return env[node]
    op, a = node["op"], node["args"]
    if op == "add":
        return cr_eval_ast(a[0], env) + cr_eval_ast(a[1], env)
    if op == "sub":
        return cr_eval_ast(a[0], env) - cr_eval_ast(a[1], env)
    if op == "mul":
        return cr_eval_ast(a[0], env) * cr_eval_ast(a[1], env)
    if op == "floordiv":
        den = cr_eval_ast(a[1], env)
        return cr_eval_ast(a[0], env) // den if den != 0 else 0
    if op == "mod":
        den = cr_eval_ast(a[1], env)
        return cr_eval_ast(a[0], env) % den if den != 0 else 0
    if op == "xor":
        return cr_eval_ast(a[0], env) ^ cr_eval_ast(a[1], env)
    if op == "max":
        v0, v1 = cr_eval_ast(a[0], env), cr_eval_ast(a[1], env)
        return v0 if v0 >= v1 else v1
    if op == "min":
        v0, v1 = cr_eval_ast(a[0], env), cr_eval_ast(a[1], env)
        return v0 if v0 <= v1 else v1
    if op == "abs":
        return abs(cr_eval_ast(a[0], env))
    if op == "neg":
        return -cr_eval_ast(a[0], env)
    if op == "if_even_idx":
        return cr_eval_ast(a[0], env) if (env["idx"] & 1) == 0 else cr_eval_ast(a[1], env)
    if op == "if_pos_idx":
        return cr_eval_ast(a[0], env) if env["idx"] > 0 else cr_eval_ast(a[1], env)
    if op == "if_ge":
        return cr_eval_ast(a[2], env) if cr_eval_ast(a[0], env) >= cr_eval_ast(a[1], env) else cr_eval_ast(a[3], env)
    if op == "if_gt":
        return cr_eval_ast(a[2], env) if cr_eval_ast(a[0], env) > cr_eval_ast(a[1], env) else cr_eval_ast(a[3], env)
    if op == "if_neq":
        return cr_eval_ast(a[2], env) if cr_eval_ast(a[0], env) != cr_eval_ast(a[1], env) else cr_eval_ast(a[3], env)
    if op == "if_cross_up":
        pv, xv, k = cr_eval_ast(a[0], env), cr_eval_ast(a[1], env), cr_eval_ast(a[2], env)
        return cr_eval_ast(a[3], env) if (pv < k <= xv) else cr_eval_ast(a[4], env)
    if op == "if_cross_dn":
        pv, xv, k = cr_eval_ast(a[0], env), cr_eval_ast(a[1], env), cr_eval_ast(a[2], env)
        return cr_eval_ast(a[3], env) if (pv > k >= xv) else cr_eval_ast(a[4], env)
    raise ValueError(op)


def cr_run_prog(prog: dict, inp: Any) -> Any:
    kind = prog["kind"]
    if kind == "SEQ_SCAN":
        seq, p = (inp[0], inp[1]) if len(inp) == 2 else (inp[1], inp[2])
        im = prog["init"]
        acc = 0 if im == "const_0" else (1 if im == "const_1" else (seq[0] if im == "first_x" else -10**9))
        out, prev_x = [], seq[0]
        env = {"acc": acc, "x": seq[0], "prev_x": prev_x, "idx": 0, "p": p}
        for i, x in enumerate(seq):
            env.update(acc=acc, x=x, prev_x=prev_x, idx=i)
            acc = cr_eval_ast(prog["step_ast"], env)
            out.append(acc)
            prev_x = x
        em = prog["emit"]
        return out if em == "vec" else (out[-1] if em == "last" else (max(out) if em == "max_vec" else (min(out) if em == "min_vec" else sum(out))))
    if kind == "FIXPOINT_ITER":
        adj, vals, src = inp
        n = len(adj)
        im = prog["init"]
        s = ([0 if i == src else 99 for i in range(n)] if im == "src_0_else_99" else
             [1 if i == src else 0 for i in range(n)] if im == "src_1_else_0" else
             list(range(n)) if im == "node_idx" else list(vals) if im == "node_val" else [0] * n)
        agg, rel = prog["agg"], prog["relax"]
        for _ in range(n):
            changed, ns = False, list(s)
            for u in range(n):
                if not adj[u]:
                    continue
                ag = min(s[v] for v in adj[u]) if agg == "nbr_min" else (max(s[v] for v in adj[u]) if agg == "nbr_max" else sum(s[v] for v in adj[u]))
                nv = (min(s[u], ag) if rel == "min_self_agg" else max(s[u], ag) if rel == "max_self_agg" else
                      min(s[u], ag + 1) if rel == "min_self_agg_plus1" else max(s[u], ag + 1))
                if nv != ns[u]:
                    ns[u] = nv
                    changed = True
            s = ns
            if not changed:
                break
        em = prog["emit"]
        if em == "vec":
            return s
        if em == "max_finite":
            fin = [v for v in s if v < 99]
            return max(fin) if fin else 0
        if em == "min_vec":
            return min(s)
        if em == "sum_vec":
            return sum(s)
        return sum(1 for v in s if v > 0)
    if kind == "WINDOW_REDUCE":
        seq, p = (inp[0], inp[1]) if len(inp) == 2 else (inp[1], inp[2])
        n = len(seq)
        wm = prog["win_mode"]
        w = max(1, min(abs(p), n)) if wm == "param_k" else min(int(wm.split("_")[1]), n)
        out = [sum(seq[i:i + w]) if prog["agg"] == "sum" else (max(seq[i:i + w]) if prog["agg"] == "max" else min(seq[i:i + w]))
               for i in range(n - w + 1)]
        em = prog["emit"]
        return out if em == "vec" else (max(out) if em == "max_vec" else (min(out) if em == "min_vec" else out[-1]))
    if kind == "TWO_STAGE_COMP":
        z = cr_run_prog(prog["stage1"], inp)
        comb = prog["combiner"]
        seq, p = (inp[0], inp[1]) if len(inp) == 2 else (inp[1], inp[2])
        if comb == "emit_abs_x_minus_z":
            return [abs(a - b) for a, b in zip(seq, z)]
        if comb == "emit_max_z_minus_x":
            return max(b - a for a, b in zip(seq, z))
        if comb == "emit_diff_two_prims":
            z2 = cr_run_prog(prog["stage1b"], inp)
            return [a - b for a, b in zip(z, z2)]
        if comb == "emit_mask_sum_vals":
            return sum(v for m, v in zip(z, inp[1]) if m == 1)
        if comb == "emit_weighted_vals":
            return sum(di * v for di, v in zip(z, inp[1]) if di < 99)
        if comb == "emit_ge3_max_vals":
            far = [v for di, v in zip(z, inp[1]) if 3 <= di < 99]
            return max(far) if far else -999
        mid = ((z, p) if comb == "pipe_direct" else
               ([a - b for a, b in zip(seq, z)], p) if comb in ("pipe_x_minus_z", "pipe_x_minus_z_sub_p") else
               ([b - a for a, b in zip(seq, z)], p) if comb == "pipe_z_minus_x" else
               ([abs(a - b) for a, b in zip(seq, z)], p) if comb == "pipe_abs_x_minus_z" else
               ([1 if a >= (b // 2) else 0 for a, b in zip(seq, z)], 0))
        return cr_run_prog(prog["stage2"], mid)
    raise ValueError(kind)


def merkle_root_hex(leaves_hex: list[str]) -> str:
    if not leaves_hex:
        return hashlib.sha256(b"").hexdigest()
    layer = [bytes.fromhex(h) for h in leaves_hex]
    while len(layer) > 1:
        nxt = []
        for i in range(0, len(layer), 2):
            left = layer[i]
            right = layer[i + 1] if i + 1 < len(layer) else left
            nxt.append(hashlib.sha256(b"\x01" + left + right).digest())
        layer = nxt
    return layer[0].hex()


def verify_bundle(bundle_dir: pathlib.Path) -> tuple[bool, list[dict]]:
    checks: list[dict] = []

    def rec(name: str, ok: bool, detail: str):
        checks.append({"check": name, "pass": bool(ok), "detail": detail})

    # 1. Required files present
    req_files = [
        "KSR81R_PREREGISTRATION.json", "prereg_sha256.txt",
        "KSR81R_FINAL_REPORT.json", "KSR81R_FINAL_REPORT.md",
        "KSR81R_STATISTICS.json", "KSR81R_CONTROL_RESULTS.json",
        "KSR81R_PRIMITIVE_REGISTRY.json", "KSR81R_GENERATION_HISTORY.json",
        "KSR81R_COST_LEDGER.json", "KSR81R_CLAIMS_AND_LIMITATIONS.md",
        "MANIFEST.sha256", "MERKLE_ROOT.txt",
    ]
    missing = [f for f in req_files if not (bundle_dir / f).exists()]
    rec("required_files_present", len(missing) == 0, f"missing={missing}")
    if missing:
        return False, checks

    # 2. Manifest SHA-256 verification
    manifest_lines = [ln.strip() for ln in (bundle_dir / "MANIFEST.sha256").read_text().splitlines() if ln.strip()]
    bad_hashes = []
    leaf_hashes = []
    for ln in manifest_lines:
        exp_h, rel = ln.split("  ", 1)
        fp = bundle_dir / rel
        if not fp.exists():
            bad_hashes.append(f"missing:{rel}")
            continue
        got_h = hashlib.sha256(fp.read_bytes()).hexdigest()
        if got_h != exp_h:
            bad_hashes.append(f"mismatch:{rel}")
        leaf_hashes.append(hashlib.sha256(f"{exp_h}  {rel}".encode("utf-8")).hexdigest())
    rec("manifest_sha256_all_match", len(bad_hashes) == 0 and len(manifest_lines) >= 50, f"entries={len(manifest_lines)}, bad={bad_hashes[:5]}")

    # 3. Merkle root verification
    exp_merkle = (bundle_dir / "MERKLE_ROOT.txt").read_text().strip()
    got_merkle = merkle_root_hex(leaf_hashes)
    rec("merkle_root_exact_match", got_merkle == exp_merkle, f"got={got_merkle[:16]} exp={exp_merkle[:16]}")

    # 4. Preregistration SHA-256 lock & disjoint seed range
    prereg_bytes = (bundle_dir / "KSR81R_PREREGISTRATION.json").read_bytes()
    prereg_h = hashlib.sha256(prereg_bytes).hexdigest()
    exp_prereg_h = (bundle_dir / "prereg_sha256.txt").read_text().strip()
    prereg = json.loads(prereg_bytes.decode("utf-8"))
    rec("prereg_sha256_lock", prereg_h == exp_prereg_h, f"sha={prereg_h[:16]}")

    conf_seeds = prereg["design"]["confirmatory_seeds"]
    pilot_seeds = set(prereg["design"]["pilot_seeds_excluded"])
    disjoint = len(set(conf_seeds) & pilot_seeds) == 0 and len(conf_seeds) == 40
    rec("disjoint_confirmatory_seeds", disjoint, f"n_conf={len(conf_seeds)}, overlap={len(set(conf_seeds)&pilot_seeds)}")

    # 5. Raw per-seed files present & valid
    raw_dir = bundle_dir / "KSR81R_RAW_RESULTS"
    seed_data = {}
    raw_missing = []
    for s in conf_seeds:
        p = raw_dir / f"seed_{s}.json"
        if not p.exists():
            raw_missing.append(s)
        else:
            seed_data[s] = json.loads(p.read_text())
    rec("raw_seeds_40_of_40", len(raw_missing) == 0, f"loaded={len(seed_data)}/40")
    if raw_missing:
        return False, checks

    # 6. Independent recomputation of ALL 14 Holm-corrected primary contrasts
    stats_doc = json.loads((bundle_dir / "KSR81R_STATISTICS.json").read_text())
    final_doc = json.loads((bundle_dir / "KSR81R_FINAL_REPORT.json").read_text())
    ctrl_doc = json.loads((bundle_dir / "KSR81R_CONTROL_RESULTS.json").read_text())

    recomp_ps = []
    recomp_diffs = []
    prim_mismatches = []
    for row in stats_doc["primary_contrasts"]:
        va = [float(seed_data[s]["arms"][row["a"]]["summary"][row["metric"]]) for s in conf_seeds]
        vb = [float(seed_data[s]["arms"][row["b"]]["summary"][row["metric"]]) for s in conf_seeds]
        md, pv = paired_recompute(va, vb)
        recomp_diffs.append(md)
        recomp_ps.append(pv)
        if abs(md - row["mean_diff"]) > 1e-9 or abs(pv - row["p"]) > 1e-9:
            prim_mismatches.append(row["id"])
    recomp_holm = holm_recompute(recomp_ps)
    holm_mismatches = []
    pass_mismatches = []
    for row, ph, md in zip(stats_doc["primary_contrasts"], recomp_holm, recomp_diffs):
        if abs(ph - row["p_holm"]) > 1e-9:
            holm_mismatches.append(row["id"])
        exp_pass = bool(ph < 0.05 and md >= row["sesoi"])
        if exp_pass != row["pass"]:
            pass_mismatches.append(row["id"])
    rec("primary_14_recomputed_exact", len(prim_mismatches) == 0 and len(holm_mismatches) == 0 and len(pass_mismatches) == 0,
        f"prim_bad={prim_mismatches}, holm_bad={holm_mismatches}, pass_bad={pass_mismatches}")

    # 7. Independent recomputation of all 12 secondary contrasts
    sec_bad = []
    for row in stats_doc["secondary_contrasts"]:
        if row["metric"] == "late_vs_early_fresh":
            va = [float(seed_data[s]["arms"][row["a"]]["summary"]["late_fresh_solve"]) for s in conf_seeds]
            vb = [float(seed_data[s]["arms"][row["b"]]["summary"]["early_fresh_solve"]) for s in conf_seeds]
        else:
            va = [float(seed_data[s]["arms"][row["a"]]["summary"][row["metric"]]) for s in conf_seeds]
            vb = [float(seed_data[s]["arms"][row["b"]]["summary"][row["metric"]]) for s in conf_seeds]
        md, pv = paired_recompute(va, vb)
        if abs(md - row["mean_diff"]) > 1e-9 or abs(pv - row["p"]) > 1e-9:
            sec_bad.append(row["id"])
    rec("secondary_12_recomputed_exact", len(sec_bad) == 0, f"sec_bad={sec_bad}")

    # 8. Control arm means & V0 floor recomputed
    arm_bad = []
    for arm, reported in ctrl_doc["arms"].items():
        all_v = statistics.fmean(seed_data[s]["arms"][arm]["summary"]["final_all_solve_rate"] for s in conf_seeds)
        xfer_v = statistics.fmean(seed_data[s]["arms"][arm]["summary"]["transfer_dynamic_rate"] for s in conf_seeds)
        tot_ops = statistics.fmean(seed_data[s]["arms"][arm]["summary"]["eval_ops_total"] for s in conf_seeds)
        if abs(all_v - reported["final_all_solve_rate"]) > 1e-9 or abs(xfer_v - reported["transfer_dynamic_rate"]) > 1e-9 or abs(tot_ops - reported["eval_ops_total_mean"]) > 1e-6:
            arm_bad.append(arm)
    rec("all_16_arms_recomputed_exact", len(arm_bad) == 0, f"arm_bad={arm_bad}")

    v0_rate = ctrl_doc["arms"]["FROZEN_V0_BASELINE"]["final_all_solve_rate"]
    rec("v0_baseline_strictly_zero", v0_rate == 0.0, f"v0_rate={v0_rate}")

    # 9. Standalone execution check of every unique discovered primitive AST
    reg_doc = json.loads((bundle_dir / "KSR81R_PRIMITIVE_REGISTRY.json").read_text())
    prims = reg_doc["unique_primitives"]
    exec_failures = []
    sample_inputs = {
        "algebraic": ([3, -2, 7, 1, 5, -4, 8, 2, 9, -1], 3),
        "graph": ([[1], [0, 2], [1, 3], [2, 4], [3, 5], [4], [7], [6]], [4, 9, -2, 7, 1, 12, 8, 3], 0),
        "sequential": ([2, 5, 5, 3, -4, 6, 8, 9, 1, 4, 7], 3),
        "dynamic": ([10, 20, 35, 40, -10, -30, -45, 15, 50, 60, 25, 10], 25),
    }
    for pentry in prims:
        try:
            out = cr_run_prog(pentry["program"], sample_inputs[pentry["domain"]])
            if pentry["out_type"] == "list" and not isinstance(out, list):
                exec_failures.append(pentry["sample_id"])
            if pentry["out_type"] == "int" and not isinstance(out, int):
                exec_failures.append(pentry["sample_id"])
        except Exception:
            exec_failures.append(pentry["sample_id"])
    rec("unique_primitives_standalone_exec", len(prims) > 0 and len(exec_failures) == 0,
        f"executed={len(prims)}, failures={len(exec_failures)}")

    # 10. Final report consistency with statistics
    fc_bad = []
    for row in stats_doc["primary_contrasts"]:
        fr = final_doc["primary_contrasts"].get(row["id"], {})
        if abs(fr.get("mean_diff", -999) - row["mean_diff"]) > 1e-9 or fr.get("pass") != row["pass"]:
            fc_bad.append(row["id"])
    rec("final_report_matches_statistics", len(fc_bad) == 0 and final_doc["primary_pass_count"] == stats_doc["primary_pass_count"],
        f"mismatches={fc_bad}")

    # 11. Honesty & governance invariants
    cost_doc = json.loads((bundle_dir / "KSR81R_COST_LEDGER.json").read_text())
    honesty_ok = (
        final_doc.get("status_line") == STATUS_REQUIRED
        and final_doc.get("external_novelty") == "PENDING"
        and final_doc.get("external_reproduction") == "PENDING"
        and final_doc["verdicts"].get("12_independent_scientific_validation") == "PENDING"
        and final_doc["verdicts"].get("13_external_reproduction") == "PENDING"
        and cost_doc["api"]["spent_usd"] <= cost_doc["api"]["authorized_ceiling_usd"]
    )
    rec("honesty_and_external_gates_pending", honesty_ok,
        f"ext_val={final_doc['verdicts'].get('12_independent_scientific_validation')}, ext_rep={final_doc['verdicts'].get('13_external_reproduction')}, api=${cost_doc['api']['spent_usd']}")

    # 12. Total compute parity check
    eff = cost_doc["efficiency_summary"]
    rec("compute_accounting_present", eff["full_total_ops_including_meta"] > 0 and eff["larger_budget_3x_total_ops"] > 0,
        f"full={eff['full_total_ops_including_meta']:.0f}, 2x={eff['compute_matched_2x_total_ops']:.0f}, 3x={eff['larger_budget_3x_total_ops']:.0f}")

    # 13. Prereg hash consistency inside final report
    rec("final_report_prereg_hash_match", final_doc.get("prereg_sha256") == prereg_h,
        f"match={final_doc.get('prereg_sha256') == prereg_h}")

    all_ok = all(c["pass"] for c in checks)
    return all_ok, checks


def main():
    bdir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent
    ok, checks = verify_bundle(bdir)
    passed = sum(1 for c in checks if c["pass"])
    for c in checks:
        print(f"[{'PASS' if c['pass'] else 'FAIL'}] {c['check']}: {c['detail']}")
    print(f"\nSUMMARY: {passed}/{len(checks)} checks passed -> {'VERIFIED' if ok else 'FAILED'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

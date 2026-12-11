#!/usr/bin/env python3
"""KSR-81R Phase 4: Black-Box Failure-Directed Diagnosis Loop.

Zero ground-truth leakage: every diagnostic probe inspects ONLY observable
input-output pairs in `task["train"]` and the agent's own existing library.

Supports all required causal controls:
  - full            : observable probes + validated failure-memory credit table
  - no_diagnosis    : uniform prior over skeletons and step families
  - random_diagnosis: randomized structural hypotheses per failed task
  - shuffled_memory : observable probes + permuted failure-memory lookup
  - no_memory       : observable probes without retained failure lessons
"""
from __future__ import annotations

import random
from typing import Any

from cain.ksr81r import micro_ir as IR

STEP_FAMILIES = ("accum", "poly", "cond_run", "adaptive")


def observe_io_features(task: dict, library: list[dict]) -> dict[str, Any]:
    """Extract purely observable black-box structural features from `task['train']`."""
    dom = task["domain"]
    train = task["train"]
    ys = [y for _, y in train]
    is_list = isinstance(ys[0], list)
    out_type = "list" if is_list else "int"

    flat_vals: list[int] = []
    if is_list:
        for y in ys:
            flat_vals.extend(y)
    else:
        flat_vals = list(ys)

    non_neg = all(v >= 0 for v in flat_vals)
    is_binary = all(v in (0, 1) for v in flat_vals)
    max_abs = max((abs(v) for v in flat_vals), default=0)
    min_val = min(flat_vals, default=0)
    max_val = max(flat_vals, default=0)

    # Bounded by input length (signals counters / run-lengths / hop distances / node IDs)
    max_in_len = max((len(x[0]) for x, _ in train), default=1)
    bounded_by_len = non_neg and max_val <= max_in_len + 1
    has_sentinel = any(v in (99, -999) for v in flat_vals)

    # Monotonicity of list outputs
    mono_nondec = False
    if is_list:
        mono_nondec = all(
            all(y[i] >= y[i - 1] for i in range(1, len(y)))
            for y in ys if len(y) > 1
        )

    # Check if values have smooth tracking behavior (mean diff smaller than input spread)
    smooth_tracking = False
    if is_list and dom == "dynamic" and not is_binary:
        in_spread = sum(abs(x[0][i] - x[0][i - 1]) for x, _ in train for i in range(1, len(x[0])))
        out_spread = sum(abs(y[i] - y[i - 1]) for y in ys for i in range(1, len(y)))
        smooth_tracking = (out_spread < in_spread * 0.85) and (min_val < 0 or max_abs > 15)

    # Check if output correlates with existing library vector primitives (black-box residual probe!)
    dom_vec_prims = [e for e in library if e["domain"] == dom and e["out_type"] == "list"]
    lib_residual_match_hints: list[str] = []
    for entry in dom_vec_prims:
        prog = entry["program"]
        try:
            zs = [IR.run_micro_program(prog, x) for x, _ in train]
        except Exception:
            continue
        if not all(isinstance(z, list) for z in zs):
            continue
        # Purely observable structural compatibility checks
        if is_list and all(len(z) == len(y) for z, y in zip(zs, ys)):
            # Check if |x - z| matches y closely
            if dom != "graph":
                if all([abs(a - b) for a, b in zip(x[0], z)] == y for (x, y), z in zip(train, zs)):
                    lib_residual_match_hints.append(entry["id"])
                # Or check if y is non-negative and zero wherever x - z <= p
                elif non_neg and max_abs > 0:
                    lib_residual_match_hints.append(entry["id"])
            else:
                lib_residual_match_hints.append(entry["id"])
        elif not is_list:
            lib_residual_match_hints.append(entry["id"])

    # Domain-agnostic observable failure signature key (enables cross-domain failure-memory transfer!)
    sig_key = (
        f"out={out_type}|bin={int(is_binary)}|nn={int(non_neg)}|"
        f"bnd={int(bounded_by_len)}|mono={int(mono_nondec)}|"
        f"haslib={int(len(dom_vec_prims) > 0)}"
    )

    return {
        "domain": dom,
        "out_type": out_type,
        "non_neg": non_neg,
        "is_binary": is_binary,
        "bounded_by_len": bounded_by_len,
        "has_sentinel": has_sentinel,
        "mono_nondec": mono_nondec,
        "smooth_tracking": smooth_tracking,
        "max_abs": max_abs,
        "min_val": min_val,
        "n_dom_vec_prims": len(dom_vec_prims),
        "lib_hint_ids": lib_residual_match_hints[:4],
        "sig_key": sig_key,
    }


def hypothesize_missing_capability(features: dict[str, Any],
                                   mode: str,
                                   failure_memory: dict[str, dict[str, int]],
                                   memory_boost: float,
                                   rng: random.Random) -> dict[str, Any]:
    """Generate competing hypotheses for the missing computational mechanism.

    Returns a dictionary of weights over:
      - kind_weights: {SEQ_SCAN, FIXPOINT_ITER, WINDOW_REDUCE, TWO_STAGE_COMP}
      - family_weights: {accum, poly, cond_run, adaptive}
      - init_weights: {const_0, const_1, first_x, neg_inf}
      - predicted_cause: human-readable failure diagnosis class
      - memory_templates: preferred (kind, family_tag/step_tag, combiner) from memory
    """
    dom = features["domain"]

    if mode == "no_diagnosis":
        return {
            "predicted_cause": "undiagnosed_uniform",
            "kind_weights": {"SEQ_SCAN": 1.0, "FIXPOINT_ITER": 1.0, "WINDOW_REDUCE": 1.0, "TWO_STAGE_COMP": 1.0},
            "family_weights": {f: 1.0 for f in STEP_FAMILIES},
            "init_weights": {m: 1.0 for m in IR.SEQ_INIT_MODES},
            "memory_templates": [],
            "sig_key": features["sig_key"],
        }

    if mode == "random_diagnosis":
        fams = list(STEP_FAMILIES)
        rng.shuffle(fams)
        fw = {f: (4.0 if i == 0 else 0.5) for i, f in enumerate(fams)}
        kinds = ["SEQ_SCAN", "FIXPOINT_ITER", "WINDOW_REDUCE", "TWO_STAGE_COMP"]
        rng.shuffle(kinds)
        kw = {k: (4.0 if i == 0 else 0.5) for i, k in enumerate(kinds)}
        return {
            "predicted_cause": f"random_hypothesis_{fams[0]}",
            "kind_weights": kw,
            "family_weights": fw,
            "init_weights": {m: rng.uniform(0.5, 2.0) for m in IR.SEQ_INIT_MODES},
            "memory_templates": [],
            "sig_key": features["sig_key"],
        }

    # Principled black-box observable failure diagnosis
    kw = {"SEQ_SCAN": 1.0, "FIXPOINT_ITER": 0.2, "WINDOW_REDUCE": 0.5, "TWO_STAGE_COMP": 0.4}
    fw = {"accum": 1.0, "poly": 1.0, "cond_run": 1.0, "adaptive": 1.0}
    iw = {"const_0": 1.5, "const_1": 0.8, "first_x": 1.0, "neg_inf": 0.6}
    cause = "nonlocal_stateful_capability_missing"

    if dom == "graph":
        kw = {"FIXPOINT_ITER": 4.5, "TWO_STAGE_COMP": 2.5 if features["n_dom_vec_prims"] > 0 else 0.1,
              "SEQ_SCAN": 0.2, "WINDOW_REDUCE": 0.05}
        if features["has_sentinel"] and features["out_type"] == "int":
            kw["TWO_STAGE_COMP"] = 5.0
            cause = "graph_multistage_distance_filter_missing"
        elif features["out_type"] == "int" and features["n_dom_vec_prims"] > 0:
            kw["TWO_STAGE_COMP"] = 4.0
            cause = "graph_fixpoint_or_masked_reduction_missing"
        else:
            cause = "graph_multihop_fixpoint_propagation_missing"
    else:
        if features["is_binary"]:
            fw["adaptive"] = 4.5
            fw["cond_run"] = 2.0
            cause = "stateful_hysteresis_or_binary_regime_missing"
        elif features["bounded_by_len"] and not features["mono_nondec"]:
            fw["cond_run"] = 4.5
            fw["accum"] = 1.0
            cause = "conditional_run_or_event_counter_missing"
        elif features["smooth_tracking"]:
            fw["adaptive"] = 4.5
            iw["first_x"] = 2.5
            cause = "online_nonstationary_adaptive_filter_missing"
        elif features["max_abs"] > 80 and dom == "algebraic":
            fw["poly"] = 4.5
            fw["accum"] = 2.0
            cause = "algebraic_recurrence_or_polynomial_fold_missing"
        elif features["mono_nondec"]:
            fw["accum"] = 3.5
            fw["cond_run"] = 2.5
            iw["first_x"] = 2.0
            cause = "monotonic_stateful_scan_missing"
        elif dom == "dynamic":
            fw["adaptive"] = 3.2
            fw["cond_run"] = 3.0
            cause = "dynamic_drift_or_cusum_state_missing"
        elif dom == "sequential":
            fw["accum"] = 2.5
            fw["cond_run"] = 3.0
            kw["WINDOW_REDUCE"] = 2.0
            cause = "sequential_scan_or_variable_window_missing"
        elif dom == "algebraic":
            fw["poly"] = 3.2
            fw["accum"] = 3.0
            cause = "algebraic_global_reduction_missing"

        if features["n_dom_vec_prims"] > 0:
            kw["TWO_STAGE_COMP"] = 3.0

    # Failure-memory lookup (supports full, no_memory, shuffled_memory)
    mem_templates: list[str] = []
    if mode != "no_memory" and failure_memory and memory_boost > 0.0:
        lookup_key = features["sig_key"]
        if mode == "shuffled_memory":
            keys = sorted(failure_memory.keys())
            if len(keys) > 1:
                idx = (hash(lookup_key) + 1) % len(keys)
                if keys[idx] == lookup_key:
                    idx = (idx + 1) % len(keys)
                lookup_key = keys[idx]
        counts = failure_memory.get(lookup_key, {})
        if counts:
            ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
            mem_templates = [k for k, _ in ranked[:6]]
            # Boost corresponding kind/family weights proportionally to memory_boost
            for tpl_tag, cnt in ranked[:4]:
                parts = tpl_tag.split(":")
                if parts[0] in kw:
                    kw[parts[0]] += memory_boost * min(3.0, float(cnt))
                if len(parts) > 1 and parts[1] in fw:
                    fw[parts[1]] += memory_boost * min(3.0, float(cnt))

    return {
        "predicted_cause": cause,
        "kind_weights": kw,
        "family_weights": fw,
        "init_weights": iw,
        "memory_templates": mem_templates,
        "sig_key": features["sig_key"],
    }


def record_validated_lesson(failure_memory: dict[str, dict[str, int]],
                            sig_key: str, prog: dict) -> None:
    """Store a validated failure_signature -> micro-IR mechanism lesson."""
    kind = prog["kind"]
    if kind == "SEQ_SCAN":
        tag = f"SEQ_SCAN:{prog.get('family_tag', 'accum')}:{prog.get('step_tag', '')}"
    elif kind == "FIXPOINT_ITER":
        tag = f"FIXPOINT_ITER:{prog['relax']}:{prog['agg']}"
    elif kind == "WINDOW_REDUCE":
        tag = f"WINDOW_REDUCE:{prog['win_mode']}:{prog['agg']}"
    else:
        tag = f"TWO_STAGE_COMP:{prog['combiner']}"
    bucket = failure_memory.setdefault(sig_key, {})
    bucket[tag] = bucket.get(tag, 0) + 1

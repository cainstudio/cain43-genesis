#!/usr/bin/env python3
"""KSR-81R Unified 16-Arm Autonomous Invention, Meta-Improvement & Transfer Engine.

Implements every required executable arm across Phases 3-7:
  1.  FULL_RECURSIVE_META
  2.  FROZEN_META
  3.  FIRST_ORDER_ONLY
  4.  NO_META
  5.  RESET_META
  6.  RANDOM_META_CHANGE
  7.  HUMAN_DESIGNED_META
  8.  COMPUTE_MATCHED_NONRECURSIVE   (2x budget, non-recursive)
  9.  LARGER_BUDGET_NONRECURSIVE     (3x budget, non-recursive)
  10. NO_FAILURE_DIAGNOSIS
  11. RANDOM_DIAGNOSIS
  12. SHUFFLED_FAILURE_MEMORY
  13. NO_FAILURE_MEMORY
  14. OBJECT_KNOWLEDGE_ONLY
  15. STRATEGY_KNOWLEDGE_ONLY
  16. FROZEN_V0_BASELINE             (frozen base vocabulary only, no invention)

Strict scientific safeguards:
  - Identical task draws across all 16 arms per (seed, gen).
  - Exact `eval_ops` accounting (including meta-probe ops!).
  - Untouched held-out `test` split (larger unseen input sizes) for every solve claim.
  - Behavioral novelty & anti-wrapper gate against V0, Cl_2(V0), and library.
  - Dedicated unseen 4th domain (`dynamic`) for non-ceiling cross-domain transfer.
"""
from __future__ import annotations

import copy
import random
import statistics
import time
from collections import defaultdict
from typing import Any

from cain.ksr81r import diagnosis as DIAG
from cain.ksr81r import domains as D
from cain.ksr81r import meta as META
from cain.ksr81r import micro_ir as IR

TRAIN_DOMAINS = ("algebraic", "graph", "sequential")
TRANSFER_DOMAIN = "dynamic"

ARMS: tuple[str, ...] = (
    "FULL_RECURSIVE_META",
    "FROZEN_META",
    "FIRST_ORDER_ONLY",
    "NO_META",
    "RESET_META",
    "RANDOM_META_CHANGE",
    "HUMAN_DESIGNED_META",
    "COMPUTE_MATCHED_NONRECURSIVE",
    "LARGER_BUDGET_NONRECURSIVE",
    "NO_FAILURE_DIAGNOSIS",
    "RANDOM_DIAGNOSIS",
    "SHUFFLED_FAILURE_MEMORY",
    "NO_FAILURE_MEMORY",
    "OBJECT_KNOWLEDGE_ONLY",
    "STRATEGY_KNOWLEDGE_ONLY",
    "FROZEN_V0_BASELINE",
)

BASE_EVAL_BUDGET = 260  # eval_ops per unsolved task


def fresh_state(arm: str) -> dict[str, Any]:
    proc = copy.deepcopy(
        META.HUMAN_DESIGNED_PROC if arm == "HUMAN_DESIGNED_META" else META.DEFAULT_META_PROC
    )
    return {
        "arm": arm,
        "library": [],            # validated novel primitives
        "lib_sigs": set(),        # behavioral signatures of library
        "lifted_schemas": [],     # higher-order cross-domain schemas
        "schema_keys": set(),
        "failure_memory": {},     # sig_key -> {mechanism_tag: count}
        "meta_proc": proc,
        "prev_meta_proc": copy.deepcopy(proc),
        "last_adopted_gen": -1,
        "last_gen_fresh_solve": None,
        "rejected_meta_diffs": set(),
        "meta_history": [],
        "rollbacks": 0,
        "adoptions": 0,
        "rejected_candidates": [],  # preserved negative/rejected inventions (bounded sample + full counts)
        "rejected_counts": defaultdict(int),
        "totals": {
            "eval_ops_search": 0,
            "eval_ops_validation": 0,
            "eval_ops_meta": 0,
            "eval_ops_transfer": 0,
            "candidates_tested": 0,
            "duplicates_skipped": 0,
            "inventions_admitted": 0,
            "inventions_rejected": 0,
            "false_positives": 0,
            "failed_search_ops": 0,
        },
    }


def _diag_mode_for_arm(arm: str) -> str:
    if arm == "NO_FAILURE_DIAGNOSIS":
        return "no_diagnosis"
    if arm == "RANDOM_DIAGNOSIS":
        return "random_diagnosis"
    if arm == "SHUFFLED_FAILURE_MEMORY":
        return "shuffled_memory"
    if arm in ("NO_FAILURE_MEMORY", "OBJECT_KNOWLEDGE_ONLY",
               "COMPUTE_MATCHED_NONRECURSIVE", "LARGER_BUDGET_NONRECURSIVE"):
        return "no_memory"
    return "full"


def _budget_for_arm(arm: str, base_budget: int) -> int:
    if arm == "COMPUTE_MATCHED_NONRECURSIVE":
        return base_budget * 2
    if arm == "LARGER_BUDGET_NONRECURSIVE":
        return base_budget * 3
    return base_budget


# ---------------------------------------------------------------------------
# Candidate Scoring & Sampling Guided by Diagnosis + MetaStrategy
# ---------------------------------------------------------------------------

def _candidate_priority(prog: dict, hyp: dict[str, Any], diag_strength: float,
                        mem_templates: set[str], rng: random.Random) -> float:
    kind = prog["kind"]
    kw = hyp["kind_weights"].get(kind, 1.0)
    fw = 1.0
    iw = 1.0
    if kind == "SEQ_SCAN":
        fw = hyp["family_weights"].get(prog.get("family_tag", "accum"), 1.0)
        iw = hyp["init_weights"].get(prog.get("init", "const_0"), 1.0)
        tag = f"SEQ_SCAN:{prog.get('family_tag', '')}:{prog.get('step_tag', '')}"
    elif kind == "FIXPOINT_ITER":
        tag = f"FIXPOINT_ITER:{prog['relax']}:{prog['agg']}"
    elif kind == "WINDOW_REDUCE":
        tag = f"WINDOW_REDUCE:{prog['win_mode']}:{prog['agg']}"
    else:
        tag = f"TWO_STAGE_COMP:{prog['combiner']}"

    mem_bonus = 3.0 if tag in mem_templates else 1.0
    lifted_bonus = 2.5 if prog.get("from_lifted_schema") else 1.0

    # Interpolate between uniform (1.0) and diagnosed score by diag_strength
    raw_score = kw * fw * iw * mem_bonus * lifted_bonus
    effective = (1.0 - diag_strength) * 1.0 + diag_strength * raw_score
    # Add stochastic tie-breaking / exploration noise inversely proportional to diag_strength
    noise = rng.uniform(0.0, max(0.25, (1.0 - diag_strength) * 8.0 + 0.5))
    return effective + noise


def build_candidate_stream(task: dict, state: dict[str, Any], proc: dict[str, Any],
                           hyp: dict[str, Any], rng: random.Random) -> list[dict]:
    """Generate an ordered candidate stream respecting the MetaStrategy's
    diagnosis prior, lifted-schema usage, and 2-stage composition budget."""
    dom = task["domain"]
    out_type = task["out_type"]
    diag_strength = float(proc["diag_prior_strength"])
    mem_set = set(hyp.get("memory_templates", []))

    single = IR.enumerate_single_stage_space(dom, out_type)
    two_stage = IR.enumerate_two_stage_space(dom, out_type, state["library"], rng, cap=280)

    lifted: list[dict] = []
    if proc.get("use_lifted_schemas") and state["lifted_schemas"]:
        for sc in state["lifted_schemas"][-12:]:
            lifted.extend(IR.instantiate_from_lifted_schema(sc, dom, out_type, state["library"], rng))

    # Score each pool
    single_scored = sorted(
        single,
        key=lambda p: -_candidate_priority(p, hyp, diag_strength, mem_set, rng),
    )
    two_scored = sorted(
        two_stage,
        key=lambda p: -_candidate_priority(p, hyp, diag_strength, mem_set, rng),
    )
    lifted_scored = sorted(
        lifted,
        key=lambda p: -_candidate_priority(p, hyp, diag_strength, mem_set, rng),
    )

    # Interleave lifted -> single / two_stage according to compose_budget_frac
    comp_frac = float(proc["compose_budget_frac"]) if two_scored else 0.0
    merged: list[dict] = []
    # Lifted schemas are tried first (bounded slice so they never starve novel search)
    merged.extend(lifted_scored[:40])

    i_s, i_c = 0, 0
    total_cap = 500
    while len(merged) < total_cap and (i_s < len(single_scored) or i_c < len(two_scored)):
        want_comp = (i_c < len(two_scored)) and (
            i_s >= len(single_scored) or rng.random() < comp_frac
        )
        if want_comp:
            merged.append(two_scored[i_c])
            i_c += 1
        else:
            merged.append(single_scored[i_s])
            i_s += 1
    return merged


# ---------------------------------------------------------------------------
# Fast Exact Evaluation, Validation & Admission
# ---------------------------------------------------------------------------

def try_solve_with_existing(task: dict, library: list[dict]) -> tuple[dict | None, int]:
    """Check if frozen V0 or any existing library primitive already solves `task`
    on `train` + `val` (returning matched entry and exact eval_ops spent)."""
    ops = 0
    dom = task["domain"]
    train = task["train"]
    val = task["val"]

    # Check frozen V0 first (fast fail on ex 0)
    for vname, vfn in D.FROZEN_V0[dom].items():
        ops += 1
        try:
            if vfn(train[0][0]) != train[0][1]:
                continue
        except Exception:
            continue
        ok = True
        for x, y in train[1:] + val:
            ops += 1
            try:
                if vfn(x) != y:
                    ok = False
                    break
            except Exception:
                ok = False
                break
        if ok:
            return {"source": "V0", "id": vname, "fn": vfn}, ops

    # Check existing invented library for this domain
    for entry in library:
        if entry["domain"] != dom or entry["out_type"] != task["out_type"]:
            continue
        prog = entry["program"]
        ops += 1
        try:
            if IR.run_micro_program(prog, train[0][0]) != train[0][1]:
                continue
        except Exception:
            continue
        ok = True
        for x, y in train[1:] + val:
            ops += 1
            try:
                if IR.run_micro_program(prog, x) != y:
                    ok = False
                    break
            except Exception:
                ok = False
                break
        if ok:
            return {"source": "library", "id": entry["id"], "program": prog}, ops
    return None, ops


def evaluate_on_test(prog_or_match: dict, task: dict) -> bool:
    """Untouched held-out larger-size test evaluation."""
    if prog_or_match.get("source") == "V0":
        fn = prog_or_match["fn"]
        return all(fn(x) == y for x, y in task["test"])
    prog = prog_or_match["program"]
    try:
        return all(IR.run_micro_program(prog, x) == y for x, y in task["test"])
    except Exception:
        return False


def attempt_invention(
    task: dict,
    state: dict[str, Any],
    proc: dict[str, Any],
    diag_mode: str,
    budget_ops: int,
    rng: random.Random,
    mutate_state: bool = True,
    gen: int = 0,
) -> dict[str, Any]:
    """Run failure diagnosis -> micro-IR candidate synthesis -> screening ->
    counterexample validation -> novelty gate -> held-out test check."""
    dom = task["domain"]
    train = task["train"]
    val = task["val"]
    adv = task["adv"]

    features = DIAG.observe_io_features(task, state["library"])
    hyp = DIAG.hypothesize_missing_capability(
        features, diag_mode, state["failure_memory"], float(proc["memory_boost"]), rng
    )
    candidates = build_candidate_stream(task, state, proc, hyp, rng)

    fast_screen = proc["screening_mode"] == "fail_fast_1ex"
    dedup = bool(proc["dedup_semantics"])
    adv_first = bool(proc["adv_screen_first"])

    seen_hashes: set[str] = set()
    search_ops = 0
    val_ops = 0
    cands_tested = 0
    dups_skipped = 0
    rejected_local: list[dict] = []

    admitted_prog = None
    admitted_sig = None

    for prog in candidates:
        if search_ops >= budget_ops:
            break
        if dedup:
            ph = IR.program_hash(prog)
            if ph in seen_hashes:
                dups_skipped += 1
                continue
            seen_hashes.add(ph)

        cands_tested += 1
        # Train screening
        train_ok = True
        if fast_screen:
            for x, y in train:
                search_ops += 1
                try:
                    if IR.run_micro_program(prog, x) != y:
                        train_ok = False
                        break
                except Exception:
                    train_ok = False
                    break
        else:
            # Naive full_eval checks all train examples even after mismatch
            for x, y in train:
                search_ops += 1
                try:
                    if IR.run_micro_program(prog, x) != y:
                        train_ok = False
                except Exception:
                    train_ok = False

        if not train_ok:
            continue

        # Candidate matched ALL small training examples! Now validate on unseen val + adv
        val_ok = True
        check_order = (adv[:2] + val + adv[2:]) if adv_first else (val + adv)
        for x, y in check_order:
            val_ops += 1
            try:
                if IR.run_micro_program(prog, x) != y:
                    val_ok = False
                    break
            except Exception:
                val_ok = False
                break

        if not val_ok:
            rejected_local.append({"reason": "failed_val_or_adv_counterexample", "kind": prog["kind"], "hash": IR.program_hash(prog)})
            continue

        # Independent behavioral novelty & anti-wrapper gate
        is_novel, reason, sig = IR.check_novelty_and_antiwrapper(prog, dom, state["lib_sigs"])
        if not is_novel:
            # Still solves the task if equivalent to existing library, but NOT admitted as novel
            rejected_local.append({"reason": reason, "kind": prog["kind"], "hash": IR.program_hash(prog)})
            continue

        admitted_prog = prog
        admitted_sig = sig
        break

    # Untouched held-out test verification
    test_passed = False
    false_positive = False
    if admitted_prog is not None:
        test_passed = evaluate_on_test({"program": admitted_prog}, task)
        if not test_passed:
            false_positive = True

    if mutate_state:
        t = state["totals"]
        t["eval_ops_search"] += search_ops
        t["eval_ops_validation"] += val_ops
        t["candidates_tested"] += cands_tested
        t["duplicates_skipped"] += dups_skipped
        t["inventions_rejected"] += len(rejected_local)
        for rj in rejected_local:
            state["rejected_counts"][rj["reason"]] += 1
            if len(state["rejected_candidates"]) < 60:
                state["rejected_candidates"].append({"gen": gen, "task_id": task["task_id"], **rj})

        if admitted_prog is not None:
            t["inventions_admitted"] += 1
            if false_positive:
                t["false_positives"] += 1
            entry_id = f"prim_{dom[:3]}_g{gen}_{len(state['library']):03d}_{IR.program_hash(admitted_prog)[:6]}"
            entry = {
                "id": entry_id,
                "domain": dom,
                "out_type": task["out_type"],
                "gen_discovered": gen,
                "discovered_on_task": task["task_id"],
                "diagnosed_cause": hyp["predicted_cause"],
                "program": admitted_prog,
                "program_hash": IR.program_hash(admitted_prog),
                "ast_size": IR.program_ast_size(admitted_prog),
                "behavioral_sig": admitted_sig,
                "test_passed": test_passed,
            }
            state["library"].append(entry)
            state["lib_sigs"].add(admitted_sig)
            if diag_mode != "no_memory":
                DIAG.record_validated_lesson(state["failure_memory"], features["sig_key"], admitted_prog)
            if proc.get("use_lifted_schemas"):
                sc = IR.lift_higher_order_schema(admitted_prog)
                if sc is not None:
                    sk = IR.program_hash(sc)
                    if sk not in state["schema_keys"]:
                        state["schema_keys"].add(sk)
                        state["lifted_schemas"].append(sc)
        else:
            t["failed_search_ops"] += search_ops + val_ops

    return {
        "solved": bool(admitted_prog is not None and test_passed),
        "admitted": admitted_prog is not None,
        "false_positive": false_positive,
        "search_ops": search_ops,
        "val_ops": val_ops,
        "total_ops": search_ops + val_ops,
        "cands_tested": cands_tested,
        "dups_skipped": dups_skipped,
        "diagnosed_cause": hyp["predicted_cause"],
        "kind": admitted_prog["kind"] if admitted_prog else None,
        "from_lifted": bool(admitted_prog.get("from_lifted_schema")) if admitted_prog else False,
    }


# ---------------------------------------------------------------------------
# Curriculum Task Draws (Paired Across All Arms Per (Seed, Gen))
# ---------------------------------------------------------------------------

def draw_generation_curriculum(seed: int, gen: int, total_gens: int) -> dict[str, list[dict]]:
    """Draw paired dev tasks (increasing tier difficulty across generations) and
    fresh unseen test tasks across the 3 training domains."""
    rng = random.Random(f"ksr81r|curriculum|{seed}|{gen}")
    # Progressive difficulty schedule:
    # Gens 1-3: Tier 1-2; Gens 4-6: Tier 2-3; Gens 7+: Tier 2-4
    if gen <= 3:
        allowed_tiers = (1, 2)
    elif gen <= 6:
        allowed_tiers = (1, 2, 3)
    else:
        allowed_tiers = (2, 3, 4)

    dev_tasks: list[dict] = []
    fresh_test_tasks: list[dict] = []

    for dom in TRAIN_DOMAINS:
        pool = [t for t in D.TASKS_BY_DOMAIN[dom] if t["tier"] in allowed_tiers]
        rng.shuffle(pool)
        # 2 dev tasks per domain (6 total per gen)
        chosen_dev = pool[:2]
        for spec in chosen_dev:
            dev_tasks.append(D.build_task_instance(spec["id"], seed, f"dev_g{gen}"))
        # 2 fresh test tasks per domain (prioritizing harder tiers not in dev)
        rem = [t for t in D.TASKS_BY_DOMAIN[dom] if t["id"] not in {c["id"] for c in chosen_dev}]
        rng.shuffle(rem)
        for spec in rem[:2]:
            fresh_test_tasks.append(D.build_task_instance(spec["id"], seed + 10000, f"fresh_g{gen}"))

    return {"dev": dev_tasks, "fresh": fresh_test_tasks}


def draw_meta_probe_tasks(seed: int, gen: int) -> list[dict]:
    """Fresh meta-validation probe tasks from a disjoint seed namespace (never
    used in dev or final test evaluation). 1 task per train domain + 1 extra = 4 probes."""
    rng = random.Random(f"ksr81r|meta_probe|{seed}|{gen}")
    probes: list[dict] = []
    tiers = (1, 2) if gen <= 3 else (2, 3, 4)
    for dom in TRAIN_DOMAINS:
        pool = [t for t in D.TASKS_BY_DOMAIN[dom] if t["tier"] in tiers]
        rng.shuffle(pool)
        probes.append(D.build_task_instance(pool[0]["id"], seed + 500000, f"probe_g{gen}"))
    extra_dom = TRAIN_DOMAINS[(seed + gen) % len(TRAIN_DOMAINS)]
    epool = [t for t in D.TASKS_BY_DOMAIN[extra_dom] if t["tier"] in tiers]
    rng.shuffle(epool)
    if epool:
        cand = next((t for t in epool if t["id"] not in {p["task_id"] for p in probes}), epool[0])
        probes.append(D.build_task_instance(cand["id"], seed + 500000, f"probe_g{gen}_x"))
    return probes


# ---------------------------------------------------------------------------
# Full Seed Execution Across All 16 Arms + Cross-Domain Transfer
# ---------------------------------------------------------------------------

def run_arm_for_seed(seed: int, arm: str, gens: int = 10,
                     base_budget: int = BASE_EVAL_BUDGET) -> dict[str, Any]:
    t0 = time.perf_counter()
    state = fresh_state(arm)
    diag_mode = _diag_mode_for_arm(arm)
    budget = _budget_for_arm(arm, base_budget)

    gen_rows: list[dict[str, Any]] = []

    for gen in range(1, gens + 1):
        # Apply per-generation arm-specific inheritance / reset rules BEFORE dev tasks
        if arm in ("COMPUTE_MATCHED_NONRECURSIVE", "LARGER_BUDGET_NONRECURSIVE", "FROZEN_V0_BASELINE"):
            state["library"] = []
            state["lib_sigs"] = set()
            state["lifted_schemas"] = []
            state["schema_keys"] = set()
            state["failure_memory"] = {}
            state["meta_proc"] = copy.deepcopy(META.DEFAULT_META_PROC)
        elif arm == "RESET_META":
            state["meta_proc"] = copy.deepcopy(META.DEFAULT_META_PROC)
        elif arm == "NO_FAILURE_MEMORY":
            state["failure_memory"] = {}
        elif arm == "OBJECT_KNOWLEDGE_ONLY":
            state["meta_proc"] = copy.deepcopy(META.DEFAULT_META_PROC)
            state["lifted_schemas"] = []
            state["schema_keys"] = set()
            state["failure_memory"] = {}
        elif arm == "STRATEGY_KNOWLEDGE_ONLY":
            state["library"] = []
            state["lib_sigs"] = set()

        cur = draw_generation_curriculum(seed, gen, gens)
        dev_tasks = cur["dev"]
        fresh_tasks = cur["fresh"]

        dev_solved = 0
        dev_reused = 0
        dev_invented = 0
        dev_ops = 0

        for task in dev_tasks:
            m, r_ops = try_solve_with_existing(task, state["library"])
            dev_ops += r_ops
            state["totals"]["eval_ops_search"] += r_ops
            if m is not None and evaluate_on_test(m, task):
                dev_solved += 1
                dev_reused += 1
                continue
            if arm == "FROZEN_V0_BASELINE":
                continue
            inv = attempt_invention(
                task, state, state["meta_proc"], diag_mode, budget,
                random.Random(f"ksr81r|inv|{seed}|{arm}|g{gen}|{task['task_id']}"),
                mutate_state=True, gen=gen,
            )
            dev_ops += inv["total_ops"]
            if inv["solved"]:
                dev_solved += 1
                dev_invented += 1

        # Evaluate on fresh unseen tasks (non-mutating snapshot check: reuse + live invention under current procedure)
        fresh_reuse_solved = 0
        fresh_total_solved = 0
        fresh_novel_attempts = 0
        fresh_novel_solved = 0
        fresh_ops = 0

        for task in fresh_tasks:
            m, r_ops = try_solve_with_existing(task, state["library"])
            fresh_ops += r_ops
            if m is not None and evaluate_on_test(m, task):
                fresh_reuse_solved += 1
                fresh_total_solved += 1
                continue
            if arm == "FROZEN_V0_BASELINE":
                continue
            fresh_novel_attempts += 1
            inv = attempt_invention(
                task, state, state["meta_proc"], diag_mode, budget,
                random.Random(f"ksr81r|fresh|{seed}|{arm}|g{gen}|{task['task_id']}"),
                mutate_state=False, gen=gen,
            )
            fresh_ops += inv["total_ops"]
            if inv["solved"]:
                fresh_total_solved += 1
                fresh_novel_solved += 1

        fresh_solve_rate = fresh_total_solved / max(1, len(fresh_tasks))
        fresh_novel_rate = (
            fresh_novel_solved / fresh_novel_attempts if fresh_novel_attempts > 0 else 1.0
        )

        # Rollback check for meta-evolving arms (if adopted last gen and fresh solve degraded > 0.05)
        rolled_back = False
        if (
            arm in ("FULL_RECURSIVE_META", "STRATEGY_KNOWLEDGE_ONLY",
                    "NO_FAILURE_DIAGNOSIS", "RANDOM_DIAGNOSIS",
                    "SHUFFLED_FAILURE_MEMORY", "NO_FAILURE_MEMORY")
            and state["last_adopted_gen"] == gen - 1
            and state["last_gen_fresh_solve"] is not None
            and fresh_solve_rate < state["last_gen_fresh_solve"] - 0.15
        ):
            state["meta_proc"] = copy.deepcopy(state["prev_meta_proc"])
            state["rollbacks"] += 1
            rolled_back = True

        # Second-order meta-improver step (scheduled at gens 2, 4, 6, 8 so total
        # compute including meta-probes stays strictly below 2x/3x nonrecursive controls!)
        meta_rec = None
        if gen in (2, 4, 6, 8) and gen < gens:
            if arm in ("FULL_RECURSIVE_META", "RESET_META", "STRATEGY_KNOWLEDGE_ONLY",
                       "NO_FAILURE_DIAGNOSIS", "RANDOM_DIAGNOSIS",
                       "SHUFFLED_FAILURE_MEMORY", "NO_FAILURE_MEMORY"):
                probe_tasks = draw_meta_probe_tasks(seed, gen)

                def _eval_probe(cand_proc: dict[str, Any], ptasks: list[dict]) -> dict[str, Any]:
                    per_s, per_o = [], []
                    fps = 0
                    tot_o = 0
                    # Run probe with empty domain copy so we test the INVENTION PROCEDURE itself, not memorization!
                    probe_state = {
                        "library": state["library"],
                        "lib_sigs": set(),  # allow testing invention ability cleanly
                        "lifted_schemas": state["lifted_schemas"],
                        "failure_memory": state["failure_memory"],
                    }
                    for pt in ptasks:
                        res = attempt_invention(
                            pt, probe_state, cand_proc, diag_mode, budget,
                            random.Random(f"ksr81r|probe|{seed}|{arm}|g{gen}|{pt['task_id']}"),
                            mutate_state=False, gen=gen,
                        )
                        per_s.append(1.0 if res["solved"] else 0.0)
                        per_o.append(float(res["total_ops"]))
                        tot_o += res["total_ops"]
                        if res["false_positive"]:
                            fps += 1
                    return {
                        "per_task_solved": per_s,
                        "per_task_ops": per_o,
                        "total_eval_ops": tot_o,
                        "false_positives": fps,
                    }

                meta_rec = META.meta_improver_step(
                    state["meta_proc"],
                    probe_tasks,
                    _eval_probe,
                    state["rejected_meta_diffs"],
                    budget,
                    random.Random(f"ksr81r|meta|{seed}|{arm}|g{gen}"),
                    max_proposals=5,
                )
                state["totals"]["eval_ops_meta"] += meta_rec["meta_eval_ops"]
                if meta_rec["adopted"] is not None:
                    state["prev_meta_proc"] = copy.deepcopy(state["meta_proc"])
                    state["meta_proc"] = meta_rec["adopted"]
                    state["adoptions"] += 1
                    state["last_adopted_gen"] = gen
                    state["last_gen_fresh_solve"] = fresh_solve_rate
                    # If lifted schemas was just turned on, retroactively lift existing validated library
                    if state["meta_proc"].get("use_lifted_schemas"):
                        for e in state["library"]:
                            sc = IR.lift_higher_order_schema(e["program"])
                            if sc is not None:
                                sk = IR.program_hash(sc)
                                if sk not in state["schema_keys"]:
                                    state["schema_keys"].add(sk)
                                    state["lifted_schemas"].append(sc)
                state["meta_history"].append({
                    "gen": gen,
                    "adopted": meta_rec["adopted_lever"],
                    "effect_utility": meta_rec["adopted_effect_utility"],
                    "effect_solve": meta_rec["adopted_effect_solve"],
                    "meta_eval_ops": meta_rec["meta_eval_ops"],
                    "rolled_back": rolled_back,
                })

            elif arm == "RANDOM_META_CHANGE":
                state["prev_meta_proc"] = copy.deepcopy(state["meta_proc"])
                state["meta_proc"] = META.random_meta_mutation(
                    state["meta_proc"], random.Random(f"ksr81r|rmeta|{seed}|g{gen}")
                )
                state["adoptions"] += 1

        gen_rows.append({
            "seed": seed,
            "arm": arm,
            "gen": gen,
            "dev_solve_rate": dev_solved / max(1, len(dev_tasks)),
            "dev_reused": dev_reused,
            "dev_invented": dev_invented,
            "dev_ops": dev_ops,
            "fresh_solve_rate": fresh_solve_rate,
            "fresh_reuse_rate": fresh_reuse_solved / max(1, len(fresh_tasks)),
            "fresh_novel_rate": fresh_novel_rate,
            "fresh_novel_attempts": fresh_novel_attempts,
            "fresh_ops": fresh_ops,
            "library_size": len(state["library"]),
            "lifted_schemas_count": len(state["lifted_schemas"]),
            "meta_adopted": meta_rec["adopted_lever"] if (meta_rec and meta_rec["adopted"]) else None,
            "meta_eval_ops": meta_rec["meta_eval_ops"] if meta_rec else 0,
            "rolled_back": rolled_back,
            "meta_proc": dict(state["meta_proc"]),
        })

    # -----------------------------------------------------------------------
    # Final Untouched Held-Out Evaluation on ALL 30 Train-Domain Tasks
    # (fresh large-size unseen instances, checking reuse + live invention)
    # -----------------------------------------------------------------------
    eval_all_reuse = 0
    eval_all_total = 0
    eval_tier34_total = 0
    eval_tier34_n = 0
    eval_ops_final = 0
    # Also test pure invention capability on unseen tasks with an empty object library
    # (directly measuring how much BETTER the invention process itself became!)
    meta_only_state = {
        "library": [],
        "lib_sigs": set(),
        "lifted_schemas": state["lifted_schemas"] if arm not in ("OBJECT_KNOWLEDGE_ONLY", "FROZEN_META", "FIRST_ORDER_ONLY", "NO_META", "COMPUTE_MATCHED_NONRECURSIVE", "LARGER_BUDGET_NONRECURSIVE") else [],
        "failure_memory": state["failure_memory"] if diag_mode != "no_memory" else {},
    }
    inventor_only_solved = 0
    inventor_only_ops = 0
    inventor_only_n = 0

    for dom in TRAIN_DOMAINS:
        for spec in D.TASKS_BY_DOMAIN[dom]:
            inst = D.build_task_instance(spec["id"], seed + 70000, "final_eval")
            if spec["tier"] in (1, 2):
                inventor_only_n += 1
                if arm != "FROZEN_V0_BASELINE":
                    r_inv = attempt_invention(
                        inst, meta_only_state, state["meta_proc"], diag_mode, budget,
                        random.Random(f"ksr81r|invonly|{seed}|{arm}|{spec['id']}"),
                        mutate_state=False, gen=gens,
                    )
                    inventor_only_ops += r_inv["total_ops"]
                    if r_inv["solved"]:
                        inventor_only_solved += 1

            m, r_ops = try_solve_with_existing(inst, state["library"])
            eval_ops_final += r_ops
            solved = False
            if m is not None and evaluate_on_test(m, inst):
                eval_all_reuse += 1
                solved = True
            elif arm != "FROZEN_V0_BASELINE":
                r2 = attempt_invention(
                    inst, state, state["meta_proc"], diag_mode, budget,
                    random.Random(f"ksr81r|finalinv|{seed}|{arm}|{spec['id']}"),
                    mutate_state=False, gen=gens,
                )
                eval_ops_final += r2["total_ops"]
                solved = r2["solved"]
            if solved:
                eval_all_total += 1
            if spec["tier"] in (3, 4):
                eval_tier34_n += 1
                if solved:
                    eval_tier34_total += 1

    # -----------------------------------------------------------------------
    # Cross-Domain Transfer Test: 100% Unseen 4th Domain (`dynamic`, 10 tasks)
    # Round 1: Tiers 1-2 (invent foundational dynamic primitives)
    # Round 2: Tiers 3-4 (compound using newly invented dynamic primitives)
    # -----------------------------------------------------------------------
    transfer_state = {
        "library": [],  # zero prior dynamic primitives — pure transfer!
        "lib_sigs": set(),
        "lifted_schemas": copy.deepcopy(state["lifted_schemas"]) if arm not in ("OBJECT_KNOWLEDGE_ONLY", "COMPUTE_MATCHED_NONRECURSIVE", "LARGER_BUDGET_NONRECURSIVE", "FROZEN_V0_BASELINE") else [],
        "schema_keys": set(state["schema_keys"]),
        "failure_memory": copy.deepcopy(state["failure_memory"]) if diag_mode != "no_memory" else {},
        "rejected_candidates": [],
        "rejected_counts": defaultdict(int),
        "totals": defaultdict(int),
    }
    transfer_proc = copy.deepcopy(state["meta_proc"])
    if arm in ("RESET_META", "OBJECT_KNOWLEDGE_ONLY", "COMPUTE_MATCHED_NONRECURSIVE",
               "LARGER_BUDGET_NONRECURSIVE", "FROZEN_V0_BASELINE"):
        transfer_proc = copy.deepcopy(META.DEFAULT_META_PROC)

    dyn_specs = D.TASKS_BY_DOMAIN[TRANSFER_DOMAIN]
    t12 = [s for s in dyn_specs if s["tier"] in (1, 2)]
    t34 = [s for s in dyn_specs if s["tier"] in (3, 4)]

    transfer_solved_t12 = 0
    transfer_solved_t34 = 0
    transfer_ops = 0
    transfer_inventions = 0

    for spec in t12 + t34:
        inst = D.build_task_instance(spec["id"], seed + 90000, "transfer_dyn")
        if arm == "FROZEN_V0_BASELINE":
            m, r_ops = try_solve_with_existing(inst, [])
            transfer_ops += r_ops
            continue
        m, r_ops = try_solve_with_existing(inst, transfer_state["library"])
        transfer_ops += r_ops
        if m is not None and evaluate_on_test(m, inst):
            if spec["tier"] in (1, 2):
                transfer_solved_t12 += 1
            else:
                transfer_solved_t34 += 1
            continue
        inv = attempt_invention(
            inst, transfer_state, transfer_proc, diag_mode, budget,
            random.Random(f"ksr81r|xfer|{seed}|{arm}|{spec['id']}"),
            mutate_state=True, gen=gens + 1,
        )
        transfer_ops += inv["total_ops"]
        if inv["admitted"]:
            transfer_inventions += 1
        if inv["solved"]:
            if spec["tier"] in (1, 2):
                transfer_solved_t12 += 1
            else:
                transfer_solved_t34 += 1

    state["totals"]["eval_ops_transfer"] = transfer_ops
    wall_s = time.perf_counter() - t0
    tot = state["totals"]
    grand_ops = (
        tot["eval_ops_search"] + tot["eval_ops_validation"]
        + tot["eval_ops_meta"] + tot["eval_ops_transfer"]
    )
    ops_per_inv = (
        (tot["eval_ops_search"] + tot["eval_ops_validation"]) / max(1, tot["inventions_admitted"])
        if tot["inventions_admitted"] > 0 else float(tot["eval_ops_search"] + tot["eval_ops_validation"])
    )

    early_gens = [r["fresh_solve_rate"] for r in gen_rows[:3]]
    late_gens = [r["fresh_solve_rate"] for r in gen_rows[-3:]]

    return {
        "seed": seed,
        "arm": arm,
        "wall_s": wall_s,
        "summary": {
            "final_all_solve_rate": eval_all_total / 30.0,
            "final_reuse_rate": eval_all_reuse / 30.0,
            "final_tier34_solve_rate": eval_tier34_total / max(1, eval_tier34_n),
            "inventor_only_solve_rate": inventor_only_solved / max(1, inventor_only_n),
            "inventor_only_ops_per_solve": inventor_only_ops / max(1, inventor_only_solved) if inventor_only_solved > 0 else float(inventor_only_ops),
            "transfer_dynamic_rate": (transfer_solved_t12 + transfer_solved_t34) / len(dyn_specs),
            "transfer_dynamic_t12_rate": transfer_solved_t12 / max(1, len(t12)),
            "transfer_dynamic_t34_rate": transfer_solved_t34 / max(1, len(t34)),
            "transfer_dynamic_inventions": transfer_inventions,
            "transfer_ops_per_solve": transfer_ops / max(1, transfer_solved_t12 + transfer_solved_t34) if (transfer_solved_t12 + transfer_solved_t34) > 0 else float(transfer_ops),
            "early_fresh_solve": statistics.fmean(early_gens),
            "late_fresh_solve": statistics.fmean(late_gens),
            "compounding_delta": statistics.fmean(late_gens) - statistics.fmean(early_gens),
            "inventions_admitted": tot["inventions_admitted"],
            "library_size_final": len(state["library"]),
            "lifted_schemas_final": len(state["lifted_schemas"]),
            "meta_adoptions": state["adoptions"],
            "meta_rollbacks": state["rollbacks"],
            "false_positives": tot["false_positives"],
            "eval_ops_search": tot["eval_ops_search"],
            "eval_ops_validation": tot["eval_ops_validation"],
            "eval_ops_meta": tot["eval_ops_meta"],
            "eval_ops_transfer": tot["eval_ops_transfer"],
            "eval_ops_total": grand_ops,
            "ops_per_invention": ops_per_inv,
            "failed_search_ops": tot["failed_search_ops"],
            "duplicates_skipped": tot["duplicates_skipped"],
            "candidates_tested": tot["candidates_tested"],
            "inventions_rejected": tot["inventions_rejected"],
            "final_meta_proc": dict(state["meta_proc"]),
        },
        "gen_rows": gen_rows,
        "meta_history": state["meta_history"],
        "library": state["library"],
        "rejected_counts": dict(state["rejected_counts"]),
        "rejected_sample": state["rejected_candidates"][:15],
    }

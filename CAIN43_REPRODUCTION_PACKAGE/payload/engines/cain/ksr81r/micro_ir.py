#!/usr/bin/env python3
"""KSR-81R Executable Micro-IR AST Substrate, Novelty Gate & Abstraction Lifter.

Every invented primitive is a pure JSON-serializable Micro-IR AST program
compiled to a standalone Python callable. It has ZERO knowledge of task names
or ground-truth solutions.

Four structural control skeletons:
  1. SEQ_SCAN       — stateful sequential recurrence / scan over elements
  2. FIXPOINT_ITER  — synchronous multi-hop neighborhood fixpoint relaxation
  3. WINDOW_REDUCE  — variable-width sliding-window aggregation
  4. TWO_STAGE_COMP — general-purpose composition of inherited primitives
                      with residual/piped/dual-primitive combinators

Anti-wrapper & novelty verification:
  Every candidate must:
    (a) execute cleanly as a standalone compiled AST on arbitrary input sizes;
    (b) produce a behavioral signature strictly distinct from every frozen V0
        operator AND every depth-2 composition in Cl_2(V0) on a 24-input
        multi-size behavioral battery;
    (c) be behaviorally non-equivalent to every existing primitive in the
        agent's library;
    (d) pass unseen larger-size validation + adversarial boundary inputs.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Any, Callable

from cain.ksr81r import domains as D

# ---------------------------------------------------------------------------
# Low-level Micro-IR Expression Vocabulary (registers + ALU + branch ops)
# ---------------------------------------------------------------------------

SEQ_INIT_MODES = ("const_0", "const_1", "first_x", "neg_inf")
SEQ_EMIT_MODES = ("vec", "last", "max_vec", "min_vec", "sum_vec")

# Composable step-update AST atoms (low-level ALU & guard expressions)
# Each is represented as a pure AST dict {"op": ..., "args": [...]}
def make_expr(op: str, *args: Any) -> dict:
    return {"op": op, "args": list(args)}


# Rich, general micro-IR step-expression space (hundreds of distinct executable ASTs)
SEQ_STEP_TEMPLATES: list[tuple[str, str, dict]] = [
    # (family_tag, op_tag, ast_dict)
    ("accum", "add", make_expr("add", "acc", "x")),
    ("accum", "sub", make_expr("sub", "acc", "x")),
    ("accum", "xor", make_expr("xor", "acc", "x")),
    ("accum", "max", make_expr("max", "acc", "x")),
    ("accum", "min", make_expr("min", "acc", "x")),
    ("accum", "add_p", make_expr("add", "acc", make_expr("sub", "x", "p"))),
    ("accum", "add_plus_p", make_expr("add", "acc", make_expr("add", "x", "p"))),
    ("accum", "add_abs", make_expr("add", "acc", make_expr("abs", "x"))),
    ("accum", "mul_p_add", make_expr("add", make_expr("mul", "acc", "p"), "x")),
    ("poly", "horner_997", make_expr("mod", make_expr("add", make_expr("mul", "acc", "p"), "x"), 997)),
    ("poly", "horner_97", make_expr("mod", make_expr("add", make_expr("mul", "acc", "p"), "x"), 97)),
    ("poly", "mod_prod_97", make_expr("mod", make_expr("mul", "acc", make_expr("add", "x", "p")), 97)),
    ("poly", "mod_prod_997", make_expr("mod", make_expr("mul", "acc", make_expr("add", "x", "p")), 997)),
    ("poly", "alt_sum", make_expr("if_even_idx", make_expr("add", "acc", "x"), make_expr("sub", "acc", "x"))),
    ("poly", "weighted_idx", make_expr("add", "acc", make_expr("mul", make_expr("add", "idx", 1), "x"))),
    ("poly", "weighted_idx0", make_expr("add", "acc", make_expr("mul", "idx", "x"))),
    ("poly", "sq_diff_sum", make_expr("if_pos_idx", make_expr("add", "acc", make_expr("mul", make_expr("sub", "x", "prev_x"), make_expr("sub", "x", "prev_x"))), "acc")),
    ("poly", "abs_diff_sum", make_expr("if_pos_idx", make_expr("add", "acc", make_expr("abs", make_expr("sub", "x", "prev_x"))), "acc")),
    ("cond_run", "kadane", make_expr("max", 0, make_expr("add", "acc", "x"))),
    ("cond_run", "cusum_p", make_expr("max", 0, make_expr("sub", make_expr("add", "acc", "x"), "p"))),
    ("cond_run", "cusum_neg", make_expr("min", 0, make_expr("add", make_expr("sub", "acc", "x"), "p"))),
    ("cond_run", "nondec_run", make_expr("if_pos_idx", make_expr("if_ge", "x", "prev_x", make_expr("add", "acc", 1), 1), 1)),
    ("cond_run", "inc_run", make_expr("if_pos_idx", make_expr("if_gt", "x", "prev_x", make_expr("add", "acc", 1), 1), 1)),
    ("cond_run", "noninc_run", make_expr("if_pos_idx", make_expr("if_ge", "prev_x", "x", make_expr("add", "acc", 1), 1), 1)),
    ("cond_run", "debounce_gt_p", make_expr("if_gt", "x", "p", make_expr("add", "acc", 1), 0)),
    ("cond_run", "debounce_ge_p", make_expr("if_ge", "x", "p", make_expr("add", "acc", 1), 0)),
    ("cond_run", "cross_up_p", make_expr("if_pos_idx", make_expr("if_cross_up", "prev_x", "x", "p", make_expr("add", "acc", 1), "acc"), 0)),
    ("cond_run", "cross_dn_p", make_expr("if_pos_idx", make_expr("if_cross_dn", "prev_x", "x", "p", make_expr("add", "acc", 1), "acc"), 0)),
    ("cond_run", "count_changes", make_expr("if_pos_idx", make_expr("if_neq", "x", "prev_x", make_expr("add", "acc", 1), "acc"), 0)),
    ("cond_run", "count_gt_p", make_expr("if_gt", "x", "p", make_expr("add", "acc", 1), "acc")),
    ("adaptive", "ewma_100", make_expr("if_pos_idx", make_expr("floordiv", make_expr("add", make_expr("mul", "acc", make_expr("sub", 100, "p")), make_expr("mul", "x", "p")), 100), "x")),
    ("adaptive", "ewma_inv", make_expr("if_pos_idx", make_expr("floordiv", make_expr("add", make_expr("mul", "acc", "p"), make_expr("mul", "x", make_expr("sub", 100, "p"))), 100), "x")),
    ("adaptive", "peak_decay", make_expr("if_pos_idx", make_expr("max", "x", make_expr("sub", "acc", "p")), "x")),
    ("adaptive", "trough_rise", make_expr("if_pos_idx", make_expr("min", "x", make_expr("add", "acc", "p")), "x")),
    ("adaptive", "hysteresis", make_expr("if_ge", "x", "p", 1, make_expr("if_ge", make_expr("neg", "p"), "x", 0, "acc"))),
    ("adaptive", "hysteresis_inv", make_expr("if_ge", "x", "p", 0, make_expr("if_ge", make_expr("neg", "p"), "x", 1, "acc"))),
    ("adaptive", "clamp_acc", make_expr("max", make_expr("neg", "p"), make_expr("min", "p", make_expr("add", "acc", "x")))),
]

FIXPOINT_INITS = ("src_0_else_99", "src_1_else_0", "node_idx", "node_val", "const_0")
FIXPOINT_AGGS = ("nbr_min", "nbr_max", "nbr_sum")
FIXPOINT_RELAXS = ("min_self_agg", "max_self_agg", "min_self_agg_plus1", "max_self_agg_plus1")
FIXPOINT_EMITS = ("vec", "max_finite", "min_vec", "sum_vec", "count_pos")

WIN_MODES = ("param_k", "const_2", "const_3", "const_4")
WIN_AGGS = ("sum", "max", "min")
WIN_EMITS = ("vec", "max_vec", "min_vec", "last")

COMPOSE_COMBINERS = (
    "pipe_direct",          # feed z = prim1(inp) into stage2_prog as sequence/vec
    "pipe_x_minus_z",       # feed [x - z] into stage2_prog
    "pipe_z_minus_x",       # feed [z - x] into stage2_prog
    "pipe_abs_x_minus_z",   # feed [abs(x - z)] into stage2_prog (or return directly)
    "pipe_x_minus_z_sub_p", # feed [x - z] with param p into stage2_prog
    "pipe_above_half_z",    # feed [1 if x >= z//2 else 0] with p=0 into stage2_prog
    "emit_abs_x_minus_z",   # directly return [abs(x - z)]
    "emit_max_z_minus_x",   # directly return max(z[i] - x[i])
    "emit_diff_two_prims",  # directly return [p1[i] - p2[i]]
    "emit_mask_sum_vals",   # graph: sum(vals[i] for i if z[i] == 1)
    "emit_weighted_vals",   # graph: sum(z[i] * vals[i] for i if z[i] < 99)
    "emit_ge3_max_vals",    # graph: max(vals[i] for i if 3 <= z[i] < 99) else -999
)


# ---------------------------------------------------------------------------
# Pure AST Interpreter (standalone, zero external dependencies)
# ---------------------------------------------------------------------------

def eval_ast(node: Any, env: dict[str, int]) -> int:
    if isinstance(node, int):
        return node
    if isinstance(node, str):
        return env[node]
    op = node["op"]
    a = node["args"]
    if op == "add":
        return eval_ast(a[0], env) + eval_ast(a[1], env)
    if op == "sub":
        return eval_ast(a[0], env) - eval_ast(a[1], env)
    if op == "mul":
        return eval_ast(a[0], env) * eval_ast(a[1], env)
    if op == "floordiv":
        den = eval_ast(a[1], env)
        return eval_ast(a[0], env) // den if den != 0 else 0
    if op == "mod":
        den = eval_ast(a[1], env)
        return eval_ast(a[0], env) % den if den != 0 else 0
    if op == "xor":
        return eval_ast(a[0], env) ^ eval_ast(a[1], env)
    if op == "max":
        v0 = eval_ast(a[0], env)
        v1 = eval_ast(a[1], env)
        return v0 if v0 >= v1 else v1
    if op == "min":
        v0 = eval_ast(a[0], env)
        v1 = eval_ast(a[1], env)
        return v0 if v0 <= v1 else v1
    if op == "abs":
        return abs(eval_ast(a[0], env))
    if op == "neg":
        return -eval_ast(a[0], env)
    if op == "if_even_idx":
        return eval_ast(a[0], env) if (env["idx"] & 1) == 0 else eval_ast(a[1], env)
    if op == "if_pos_idx":
        return eval_ast(a[0], env) if env["idx"] > 0 else eval_ast(a[1], env)
    if op == "if_ge":
        return eval_ast(a[2], env) if eval_ast(a[0], env) >= eval_ast(a[1], env) else eval_ast(a[3], env)
    if op == "if_gt":
        return eval_ast(a[2], env) if eval_ast(a[0], env) > eval_ast(a[1], env) else eval_ast(a[3], env)
    if op == "if_neq":
        return eval_ast(a[2], env) if eval_ast(a[0], env) != eval_ast(a[1], env) else eval_ast(a[3], env)
    if op == "if_cross_up":
        pv = eval_ast(a[0], env)
        xv = eval_ast(a[1], env)
        k = eval_ast(a[2], env)
        return eval_ast(a[3], env) if (pv < k <= xv) else eval_ast(a[4], env)
    if op == "if_cross_dn":
        pv = eval_ast(a[0], env)
        xv = eval_ast(a[1], env)
        k = eval_ast(a[2], env)
        return eval_ast(a[3], env) if (pv > k >= xv) else eval_ast(a[4], env)
    raise ValueError(f"unknown micro-IR op: {op}")


def _extract_seq_and_param(inp: Any) -> tuple[list[int], int]:
    if len(inp) == 2:
        return inp[0], inp[1]
    # Graph fallback if sequential op applied to node values
    return inp[1], inp[2]


def run_micro_program(prog: dict, inp: Any, lib_map: dict[str, dict] | None = None) -> Any:
    """Execute a pure JSON Micro-IR AST program on `inp`."""
    kind = prog["kind"]

    if kind == "SEQ_SCAN":
        seq, p = _extract_seq_and_param(inp)
        if not seq:
            return [] if prog["emit"] == "vec" else 0
        im = prog["init"]
        if im == "const_0":
            acc = 0
        elif im == "const_1":
            acc = 1
        elif im == "first_x":
            acc = seq[0]
        elif im == "neg_inf":
            acc = -10**9
        else:
            acc = 0
        step_ast = prog["step_ast"]
        out = []
        prev_x = seq[0]
        env = {"acc": acc, "x": seq[0], "prev_x": prev_x, "idx": 0, "p": p}
        for i, x in enumerate(seq):
            env["acc"] = acc
            env["x"] = x
            env["prev_x"] = prev_x
            env["idx"] = i
            acc = eval_ast(step_ast, env)
            # Guard against runaway integer explosion in random ASTs
            if acc > 10**12 or acc < -10**12:
                raise OverflowError("micro-IR integer overflow")
            out.append(acc)
            prev_x = x
        em = prog["emit"]
        if em == "vec":
            return out
        if em == "last":
            return out[-1]
        if em == "max_vec":
            return max(out)
        if em == "min_vec":
            return min(out)
        if em == "sum_vec":
            return sum(out)
        raise ValueError(em)

    if kind == "FIXPOINT_ITER":
        if len(inp) != 3:
            raise TypeError("FIXPOINT_ITER requires graph input (adj, vals, src)")
        adj, vals, src = inp
        n = len(adj)
        im = prog["init"]
        if im == "src_0_else_99":
            s = [0 if i == src else 99 for i in range(n)]
        elif im == "src_1_else_0":
            s = [1 if i == src else 0 for i in range(n)]
        elif im == "node_idx":
            s = list(range(n))
        elif im == "node_val":
            s = list(vals)
        else:
            s = [0] * n
        agg = prog["agg"]
        rel = prog["relax"]
        for _ in range(n):
            changed = False
            ns = list(s)
            for u in range(n):
                nbs = adj[u]
                if not nbs:
                    continue
                if agg == "nbr_min":
                    ag = min(s[v] for v in nbs)
                elif agg == "nbr_max":
                    ag = max(s[v] for v in nbs)
                else:
                    ag = sum(s[v] for v in nbs)
                    if ag > 10**9 or ag < -10**9:
                        raise OverflowError("fixpoint sum overflow")
                if rel == "min_self_agg":
                    nv = s[u] if s[u] <= ag else ag
                elif rel == "max_self_agg":
                    nv = s[u] if s[u] >= ag else ag
                elif rel == "min_self_agg_plus1":
                    nv = s[u] if s[u] <= ag + 1 else ag + 1
                else:
                    nv = s[u] if s[u] >= ag + 1 else ag + 1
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
            return min(s) if s else 0
        if em == "sum_vec":
            return sum(s)
        if em == "count_pos":
            return sum(1 for v in s if v > 0)
        raise ValueError(em)

    if kind == "WINDOW_REDUCE":
        seq, p = _extract_seq_and_param(inp)
        n = len(seq)
        if n == 0:
            return [] if prog["emit"] == "vec" else 0
        wm = prog["win_mode"]
        if wm == "param_k":
            w = max(1, min(abs(p), n))
        elif wm == "const_2":
            w = min(2, n)
        elif wm == "const_3":
            w = min(3, n)
        else:
            w = min(4, n)
        ag = prog["agg"]
        out = []
        for i in range(n - w + 1):
            sl = seq[i:i + w]
            if ag == "sum":
                out.append(sum(sl))
            elif ag == "max":
                out.append(max(sl))
            else:
                out.append(min(sl))
        em = prog["emit"]
        if em == "vec":
            return out
        if em == "max_vec":
            return max(out)
        if em == "min_vec":
            return min(out)
        if em == "last":
            return out[-1]
        raise ValueError(em)

    if kind == "TWO_STAGE_COMP":
        # Standalone execution embeds stage1_prog (and optional stage1b_prog) directly inside the AST
        p1 = prog["stage1"]
        z = run_micro_program(p1, inp, lib_map)
        if not isinstance(z, list):
            raise TypeError("stage1 must output list")
        comb = prog["combiner"]
        if comb == "emit_abs_x_minus_z":
            seq, _ = _extract_seq_and_param(inp)
            return [abs(a - b) for a, b in zip(seq, z)]
        if comb == "emit_max_z_minus_x":
            seq, _ = _extract_seq_and_param(inp)
            return max(b - a for a, b in zip(seq, z)) if seq else 0
        if comb == "emit_diff_two_prims":
            z2 = run_micro_program(prog["stage1b"], inp, lib_map)
            if not isinstance(z2, list) or len(z2) != len(z):
                raise TypeError("stage1b mismatch")
            return [a - b for a, b in zip(z, z2)]
        if comb == "emit_mask_sum_vals":
            if len(inp) != 3:
                raise TypeError("graph input needed")
            _, vals, _ = inp
            return sum(v for m, v in zip(z, vals) if m == 1)
        if comb == "emit_weighted_vals":
            if len(inp) != 3:
                raise TypeError("graph input needed")
            _, vals, _ = inp
            return sum(di * v for di, v in zip(z, vals) if di < 99)
        if comb == "emit_ge3_max_vals":
            if len(inp) != 3:
                raise TypeError("graph input needed")
            _, vals, _ = inp
            far = [v for di, v in zip(z, vals) if 3 <= di < 99]
            return max(far) if far else -999

        seq, p = _extract_seq_and_param(inp)
        if comb == "pipe_direct":
            mid = (z, p)
        elif comb == "pipe_x_minus_z":
            mid = ([a - b for a, b in zip(seq, z)], p)
        elif comb == "pipe_z_minus_x":
            mid = ([b - a for a, b in zip(seq, z)], p)
        elif comb == "pipe_abs_x_minus_z":
            mid = ([abs(a - b) for a, b in zip(seq, z)], p)
        elif comb == "pipe_x_minus_z_sub_p":
            mid = ([a - b for a, b in zip(seq, z)], p)
        elif comb == "pipe_above_half_z":
            mid = ([1 if a >= (b // 2) else 0 for a, b in zip(seq, z)], 0)
        else:
            raise ValueError(comb)
        return run_micro_program(prog["stage2"], mid, lib_map)

    raise ValueError(f"unknown micro-IR kind: {kind}")


def canonical_program_json(prog: dict) -> str:
    return json.dumps(prog, sort_keys=True, separators=(",", ":"))


def program_hash(prog: dict) -> str:
    return hashlib.sha256(canonical_program_json(prog).encode("utf-8")).hexdigest()[:16]


def program_ast_size(prog: dict) -> int:
    """Count AST nodes in a micro-IR program."""
    def _count(x: Any) -> int:
        if isinstance(x, dict):
            return 1 + sum(_count(v) for v in x.values())
        if isinstance(x, list):
            return sum(_count(v) for v in x)
        return 1
    return _count(prog)


# ---------------------------------------------------------------------------
# Behavioral Signature Battery & Anti-Wrapper Novelty Gate
# ---------------------------------------------------------------------------

_BEHAVIOR_BATTERY_CACHE: dict[str, list[Any]] = {}
_V0_SIGS_CACHE: dict[str, set[str]] = {}


def behavioral_battery(domain: str) -> list[Any]:
    """24 deterministic multi-size + adversarial inputs per domain for exact
    behavioral equivalence checking."""
    if domain not in _BEHAVIOR_BATTERY_CACHE:
        rng = random.Random(f"ksr81r|behavior_battery|{domain}|v1")
        inps = [D.gen_input(domain, rng, "train") for _ in range(6)]
        inps += [D.gen_input(domain, rng, "val") for _ in range(6)]
        inps += [D.gen_input(domain, rng, "test") for _ in range(6)]
        inps += D.gen_adversarial_inputs(domain)
        _BEHAVIOR_BATTERY_CACHE[domain] = inps
    return _BEHAVIOR_BATTERY_CACHE[domain]


def behavioral_signature(fn: Callable[[Any], Any], domain: str) -> str | None:
    """Hash of exact outputs across the 24-input multi-size battery."""
    outs = []
    for inp in behavioral_battery(domain):
        try:
            outs.append(fn(inp))
        except Exception:
            return None
    # Reject trivial constant functions (same output on all 24 inputs)
    first = outs[0]
    if all(o == first for o in outs[1:]):
        return None
    # Reject trivial identity on input vector/vals
    if all(o == (inp[1] if domain == "graph" else inp[0]) for o, inp in zip(outs, behavioral_battery(domain))):
        return None
    blob = json.dumps(outs, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:24]


def v0_closure_signatures(domain: str) -> set[str]:
    """Precompute exact behavioral signatures of all V0 and Cl_2(V0) functions."""
    if domain not in _V0_SIGS_CACHE:
        sigs = set()
        for _, fn in D.eval_v0_depth2_candidates(domain):
            sig = behavioral_signature(fn, domain)
            if sig is not None:
                sigs.add(sig)
        _V0_SIGS_CACHE[domain] = sigs
    return _V0_SIGS_CACHE[domain]


def check_novelty_and_antiwrapper(prog: dict, domain: str,
                                  existing_sigs: set[str]) -> tuple[bool, str, str | None]:
    """Independent novelty gate: verifies standalone execution, non-triviality,
    behavioral non-equivalence vs V0 + Cl_2(V0) + existing library."""
    def _fn(inp):
        return run_micro_program(prog, inp)

    sig = behavioral_signature(_fn, domain)
    if sig is None:
        return False, "runtime_error_or_trivial_constant_or_identity", None
    if sig in v0_closure_signatures(domain):
        return False, "equivalent_to_frozen_V0_or_Cl2_V0", sig
    if sig in existing_sigs:
        return False, "equivalent_to_existing_library_primitive", sig
    return True, "genuinely_novel_outside_V0_and_library", sig


# ---------------------------------------------------------------------------
# Higher-Order Abstraction Lifter (Cross-Domain Parameterized Schema)
# ---------------------------------------------------------------------------

def lift_higher_order_schema(prog: dict) -> dict | None:
    """Lift a concrete discovered primitive into a domain-agnostic parameterized
    computational schema (e.g., SEQ_SCAN -> SCAN_SCHEMA(family, init, emit) or
    FIXPOINT_ITER -> FIXPOINT_SCHEMA(relax_family, emit)).

    When inherited and transferred to an unfamiliar domain, schemas instantiate
    novel domain-specific primitives by binding structural slots instead of
    searching the full micro-IR space from scratch.
    """
    kind = prog["kind"]
    if kind == "SEQ_SCAN":
        return {
            "schema_kind": "LIFTED_SEQ_SCAN",
            "family_tag": prog.get("family_tag", "accum"),
            "init": prog["init"],
            "emit": prog["emit"],
            "step_op_tag": prog.get("step_tag", ""),
            "step_ast": prog["step_ast"],
        }
    if kind == "FIXPOINT_ITER":
        return {
            "schema_kind": "LIFTED_FIXPOINT",
            "agg": prog["agg"],
            "relax": prog["relax"],
            "emit": prog["emit"],
        }
    if kind == "WINDOW_REDUCE":
        return {
            "schema_kind": "LIFTED_WINDOW",
            "agg": prog["agg"],
            "emit": prog["emit"],
        }
    if kind == "TWO_STAGE_COMP":
        return {
            "schema_kind": "LIFTED_TWO_STAGE",
            "combiner": prog["combiner"],
            "stage2_kind": prog["stage2"]["kind"] if "stage2" in prog else None,
            "stage2_family": prog["stage2"].get("family_tag") if "stage2" in prog else None,
        }
    return None


def instantiate_from_lifted_schema(schema: dict, domain: str, out_type: str,
                                   library: list[dict], rng: random.Random) -> list[dict]:
    """Generate concrete micro-IR candidate instantiations from a lifted
    cross-domain schema, adapting domain-compatible slots."""
    out: list[dict] = []
    sk = schema["schema_kind"]
    want_emits = ("vec",) if out_type == "list" else ("last", "max_vec", "min_vec", "sum_vec")

    if sk == "LIFTED_SEQ_SCAN" and domain != "graph":
        fam = schema["family_tag"]
        # Instantiate sibling ALU templates in the same structural family AND exact step_ast with adapted init/emit
        same_fam = [t for t in SEQ_STEP_TEMPLATES if t[0] == fam]
        for ftag, otag, ast in same_fam:
            for init in (schema["init"], "const_0", "first_x"):
                for em in want_emits:
                    out.append({
                        "kind": "SEQ_SCAN",
                        "init": init,
                        "step_ast": ast,
                        "emit": em,
                        "family_tag": ftag,
                        "step_tag": otag,
                        "from_lifted_schema": True,
                    })
    elif sk == "LIFTED_FIXPOINT" and domain == "graph":
        fp_emits = ("vec",) if out_type == "list" else ("max_finite", "sum_vec", "count_pos")
        for init in FIXPOINT_INITS:
            for agg in (schema["agg"], "nbr_min", "nbr_max"):
                for rel in (schema["relax"], "min_self_agg", "max_self_agg", "min_self_agg_plus1"):
                    for em in fp_emits:
                        out.append({
                            "kind": "FIXPOINT_ITER",
                            "init": init,
                            "agg": agg,
                            "relax": rel,
                            "emit": em,
                            "from_lifted_schema": True,
                        })
    elif sk == "LIFTED_TWO_STAGE":
        dom_vec_prims = [e["program"] for e in library if e["domain"] == domain and e["out_type"] == "list"]
        comb = schema["combiner"]
        for p1 in dom_vec_prims[:4]:
            if comb.startswith("emit_"):
                if comb == "emit_diff_two_prims":
                    for p2 in dom_vec_prims[:4]:
                        if p2 != p1:
                            out.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "stage1b": p2, "combiner": comb, "from_lifted_schema": True})
                else:
                    out.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "combiner": comb, "from_lifted_schema": True})
            else:
                fam = schema.get("stage2_family") or "cond_run"
                for ftag, otag, ast in [t for t in SEQ_STEP_TEMPLATES if t[0] == fam]:
                    for em in want_emits:
                        out.append({
                            "kind": "TWO_STAGE_COMP",
                            "stage1": p1,
                            "combiner": comb,
                            "stage2": {"kind": "SEQ_SCAN", "init": "const_0", "step_ast": ast, "emit": em, "family_tag": ftag, "step_tag": otag},
                            "from_lifted_schema": True,
                        })
    rng.shuffle(out)
    return out


# ---------------------------------------------------------------------------
# Candidate Generator (Guided by Diagnosis + Meta-Strategy + Library)
# ---------------------------------------------------------------------------

def enumerate_single_stage_space(domain: str, out_type: str | None = None) -> list[dict]:
    """Enumerate all valid single-stage micro-IR programs for a domain (for
    search-space profiling and structured sampling)."""
    progs: list[dict] = []
    if domain == "graph":
        emits = ("vec",) if out_type == "list" else (("max_finite", "min_vec", "sum_vec", "count_pos") if out_type == "int" else FIXPOINT_EMITS)
        for init in FIXPOINT_INITS:
            for agg in FIXPOINT_AGGS:
                for rel in FIXPOINT_RELAXS:
                    for em in emits:
                        progs.append({"kind": "FIXPOINT_ITER", "init": init, "agg": agg, "relax": rel, "emit": em})
        # Also allow SEQ_SCAN over node vals as distractors in unified search space
        semits = ("vec",) if out_type == "list" else (("last", "max_vec", "min_vec", "sum_vec") if out_type == "int" else SEQ_EMIT_MODES)
        for ftag, otag, ast in SEQ_STEP_TEMPLATES:
            for init in SEQ_INIT_MODES:
                for em in semits:
                    progs.append({"kind": "SEQ_SCAN", "init": init, "step_ast": ast, "emit": em, "family_tag": ftag, "step_tag": otag})
        return progs

    semits = ("vec",) if out_type == "list" else (("last", "max_vec", "min_vec", "sum_vec") if out_type == "int" else SEQ_EMIT_MODES)
    for ftag, otag, ast in SEQ_STEP_TEMPLATES:
        for init in SEQ_INIT_MODES:
            for em in semits:
                progs.append({"kind": "SEQ_SCAN", "init": init, "step_ast": ast, "emit": em, "family_tag": ftag, "step_tag": otag})
    wemits = ("vec",) if out_type == "list" else (("max_vec", "min_vec", "last") if out_type == "int" else WIN_EMITS)
    for wm in WIN_MODES:
        for agg in WIN_AGGS:
            for em in wemits:
                progs.append({"kind": "WINDOW_REDUCE", "win_mode": wm, "agg": agg, "emit": em})
    return progs


def enumerate_two_stage_space(domain: str, out_type: str, library: list[dict],
                              rng: random.Random, cap: int = 360) -> list[dict]:
    """Generate two-stage compositions combining inherited library primitives
    with a second micro-IR stage or generic combinator."""
    vec_prims = [e["program"] for e in library if e["domain"] == domain and e["out_type"] == "list"]
    if not vec_prims:
        return []
    progs: list[dict] = []

    if domain == "graph":
        if out_type == "int":
            for p1 in vec_prims:
                for comb in ("emit_mask_sum_vals", "emit_weighted_vals", "emit_ge3_max_vals"):
                    progs.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "combiner": comb})
        else:
            for i, p1 in enumerate(vec_prims):
                for j, p2 in enumerate(vec_prims):
                    if i != j:
                        progs.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "stage1b": p2, "combiner": "emit_diff_two_prims"})
        rng.shuffle(progs)
        return progs[:cap]

    # Non-graph domains: direct combinators + piped stage2 scans
    if out_type == "list":
        for p1 in vec_prims:
            progs.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "combiner": "emit_abs_x_minus_z"})
        for i, p1 in enumerate(vec_prims):
            for j, p2 in enumerate(vec_prims):
                if i != j:
                    progs.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "stage1b": p2, "combiner": "emit_diff_two_prims"})
        pipe_combs = ("pipe_direct", "pipe_x_minus_z", "pipe_z_minus_x")
        s2_emits = ("vec",)
    else:
        for p1 in vec_prims:
            progs.append({"kind": "TWO_STAGE_COMP", "stage1": p1, "combiner": "emit_max_z_minus_x"})
        pipe_combs = ("pipe_direct", "pipe_x_minus_z", "pipe_above_half_z")
        s2_emits = ("last", "max_vec", "sum_vec")

    for p1 in vec_prims:
        for comb in pipe_combs:
            for ftag, otag, ast in SEQ_STEP_TEMPLATES:
                for em in s2_emits:
                    progs.append({
                        "kind": "TWO_STAGE_COMP",
                        "stage1": p1,
                        "combiner": comb,
                        "stage2": {"kind": "SEQ_SCAN", "init": "const_0", "step_ast": ast, "emit": em, "family_tag": ftag, "step_tag": otag},
                    })
                    # Also allow first_x init for stage2 (e.g., running max over piped vec)
                    if otag in ("max", "min", "ewma_100"):
                        progs.append({
                            "kind": "TWO_STAGE_COMP",
                            "stage1": p1,
                            "combiner": comb,
                            "stage2": {"kind": "SEQ_SCAN", "init": "first_x", "step_ast": ast, "emit": em, "family_tag": ftag, "step_tag": otag},
                        })
    rng.shuffle(progs)
    return progs[:cap]


if __name__ == "__main__":
    # Quick sanity check: verify micro-IR space size and V0 novelty gate
    for dom in D.DOMAIN_NAMES:
        sp_l = enumerate_single_stage_space(dom, "list")
        sp_i = enumerate_single_stage_space(dom, "int")
        print(f"{dom}: single_stage list={len(sp_l)}, int={len(sp_i)}, V0_cl2_sigs={len(v0_closure_signatures(dom))}")

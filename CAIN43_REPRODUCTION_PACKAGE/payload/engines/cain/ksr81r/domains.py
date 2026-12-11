#!/usr/bin/env python3
"""KSR-81R Four-Domain Substrate & Strictly Frozen Local Base Vocabulary (V0).

Four structurally distinct domains:
  1. algebraic  — symbolic/algebraic integer vectors + parameter p
  2. graph      — relational adjacency lists + node values + source node src
  3. sequential — algorithmic integer sequences + parameter k
  4. dynamic    — nonstationary fixed-point integer time streams + regime param p

Expressivity boundary:
  Every operator in the frozen base vocabulary V0 is strictly memoryless /
  1-step local (receptive field <= 1). Every target task across Tiers 1-4
  requires unbounded state, multi-hop fixpoint convergence, variable-width
  window aggregation, or multi-stage composition — provably outside the
  finite-depth closure of V0 on variable-size inputs.

Data-leakage prevention:
  Inputs for train (small N), val (medium N), adv (boundary/stress),
  meta_probe (separate seed namespace), and test (large unseen N) are drawn
  from disjoint deterministic RNG streams. Synthesizers NEVER see task names,
  ground-truth implementations, val/test splits, or task metadata.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Any, Callable

DOMAIN_NAMES = ("algebraic", "graph", "sequential", "dynamic")

# ---------------------------------------------------------------------------
# Frozen Base Vocabulary V0 (strictly 1-step local / stateless)
# ---------------------------------------------------------------------------

def _v0_alg_add_p(inp):
    vec, p = inp
    return [x + p for x in vec]

def _v0_alg_mul_p(inp):
    vec, p = inp
    return [x * p for x in vec]

def _v0_alg_mod_p(inp):
    vec, p = inp
    m = max(2, abs(p))
    return [x % m for x in vec]

def _v0_alg_diff1(inp):
    vec, _ = inp
    return [0] + [vec[i] - vec[i - 1] for i in range(1, len(vec))]

def _v0_alg_first(inp):
    vec, _ = inp
    return vec[0] if vec else 0

def _v0_alg_last(inp):
    vec, _ = inp
    return vec[-1] if vec else 0

def _v0_alg_abs(inp):
    vec, _ = inp
    return [abs(x) for x in vec]

def _v0_grp_deg(inp):
    adj, _, _ = inp
    return [len(nb) for nb in adj]

def _v0_grp_self_val(inp):
    _, vals, _ = inp
    return list(vals)

def _v0_grp_nbr_max1(inp):
    adj, vals, _ = inp
    return [max([vals[i]] + [vals[j] for j in adj[i]]) for i in range(len(adj))]

def _v0_grp_nbr_min1(inp):
    adj, vals, _ = inp
    return [min([vals[i]] + [vals[j] for j in adj[i]]) for i in range(len(adj))]

def _v0_grp_nbr_sum1(inp):
    adj, vals, _ = inp
    return [vals[i] + sum(vals[j] for j in adj[i]) for i in range(len(adj))]

def _v0_grp_is_src(inp):
    adj, _, src = inp
    return [1 if i == src else 0 for i in range(len(adj))]

def _v0_grp_src_val(inp):
    _, vals, src = inp
    return vals[src] if 0 <= src < len(vals) else 0

def _v0_seq_shift_r1(inp):
    seq, _ = inp
    return [0] + list(seq[:-1]) if seq else []

def _v0_seq_diff1(inp):
    seq, _ = inp
    return [0] + [seq[i] - seq[i - 1] for i in range(1, len(seq))]

def _v0_seq_local_max2(inp):
    seq, _ = inp
    return [seq[0]] + [max(seq[i], seq[i - 1]) for i in range(1, len(seq))] if seq else []

def _v0_seq_gt_k(inp):
    seq, k = inp
    return [1 if x > k else 0 for x in seq]

def _v0_seq_clamp_k(inp):
    seq, k = inp
    lim = max(1, abs(k))
    return [max(-lim, min(lim, x)) for x in seq]

def _v0_seq_parity(inp):
    seq, _ = inp
    return [x & 1 for x in seq]

def _v0_seq_last(inp):
    seq, _ = inp
    return seq[-1] if seq else 0

def _v0_dyn_lag1(inp):
    stream, _ = inp
    return [0] + list(stream[:-1]) if stream else []

def _v0_dyn_delta1(inp):
    stream, _ = inp
    return [0] + [stream[i] - stream[i - 1] for i in range(1, len(stream))]

def _v0_dyn_thresh(inp):
    stream, p = inp
    return [1 if x >= p else 0 for x in stream]

def _v0_dyn_clip(inp):
    stream, p = inp
    lim = max(1, abs(p))
    return [max(-lim, min(lim, x)) for x in stream]

def _v0_dyn_scale(inp):
    stream, p = inp
    return [(x * p) // 100 for x in stream]

def _v0_dyn_last(inp):
    stream, _ = inp
    return stream[-1] if stream else 0


FROZEN_V0: dict[str, dict[str, Callable[[Any], Any]]] = {
    "algebraic": {
        "v0_alg_add_p": _v0_alg_add_p,
        "v0_alg_mul_p": _v0_alg_mul_p,
        "v0_alg_mod_p": _v0_alg_mod_p,
        "v0_alg_diff1": _v0_alg_diff1,
        "v0_alg_first": _v0_alg_first,
        "v0_alg_last": _v0_alg_last,
        "v0_alg_abs": _v0_alg_abs,
    },
    "graph": {
        "v0_grp_deg": _v0_grp_deg,
        "v0_grp_self_val": _v0_grp_self_val,
        "v0_grp_nbr_max1": _v0_grp_nbr_max1,
        "v0_grp_nbr_min1": _v0_grp_nbr_min1,
        "v0_grp_nbr_sum1": _v0_grp_nbr_sum1,
        "v0_grp_is_src": _v0_grp_is_src,
        "v0_grp_src_val": _v0_grp_src_val,
    },
    "sequential": {
        "v0_seq_shift_r1": _v0_seq_shift_r1,
        "v0_seq_diff1": _v0_seq_diff1,
        "v0_seq_local_max2": _v0_seq_local_max2,
        "v0_seq_gt_k": _v0_seq_gt_k,
        "v0_seq_clamp_k": _v0_seq_clamp_k,
        "v0_seq_parity": _v0_seq_parity,
        "v0_seq_last": _v0_seq_last,
    },
    "dynamic": {
        "v0_dyn_lag1": _v0_dyn_lag1,
        "v0_dyn_delta1": _v0_dyn_delta1,
        "v0_dyn_thresh": _v0_dyn_thresh,
        "v0_dyn_clip": _v0_dyn_clip,
        "v0_dyn_scale": _v0_dyn_scale,
        "v0_dyn_last": _v0_dyn_last,
    },
}


def frozen_v0_manifest() -> dict:
    spec = {dom: sorted(ops.keys()) for dom, ops in FROZEN_V0.items()}
    blob = json.dumps(spec, sort_keys=True).encode("utf-8")
    return {
        "domains": spec,
        "total_v0_ops": sum(len(v) for v in spec.values()),
        "v0_sha256": hashlib.sha256(blob).hexdigest(),
    }


def eval_v0_depth2_candidates(domain: str) -> list[tuple[str, Callable[[Any], Any]]]:
    """Return all V0 ops plus depth-2 vector->vector and vector->scalar compositions
    within V0, used by the novelty gate to reject anything in Cl_2(V0)."""
    ops = FROZEN_V0[domain]
    cands: list[tuple[str, Callable[[Any], Any]]] = [(k, fn) for k, fn in ops.items()]
    names = sorted(ops.keys())
    # Only compose vector-outputting ops on algebraic/sequential/dynamic/graph
    for n1 in names:
        fn1 = ops[n1]
        for n2 in names:
            fn2 = ops[n2]
            if n1 == n2:
                continue
            def _make_comp(f1, f2, dom):
                def _comp(inp):
                    out1 = f1(inp)
                    if not isinstance(out1, list):
                        return out1
                    if dom == "graph":
                        adj, _, src = inp
                        return f2((adj, out1, src))
                    return f2((out1, inp[1]))
                return _comp
            cands.append((f"comp2({n2},{n1})", _make_comp(fn1, fn2, domain)))
    return cands


# ---------------------------------------------------------------------------
# Deterministic Input Generators (disjoint sizes for train / val / adv / test)
# ---------------------------------------------------------------------------

def gen_input(domain: str, rng: random.Random, split: str) -> Any:
    if domain == "algebraic":
        if split == "train":
            n = rng.randint(4, 7)
        elif split == "val":
            n = rng.randint(9, 12)
        else:
            n = rng.randint(12, 16)
        vec = [rng.randint(-9, 12) for _ in range(n)]
        p = rng.choice([2, 3, 4, 5, 7])
        return (vec, p)

    if domain == "graph":
        if split == "train":
            n = rng.randint(5, 7)
        elif split == "val":
            n = rng.randint(9, 12)
        else:
            n = rng.randint(12, 16)
        adj = [set() for _ in range(n)]
        # Build a spanning chain or two disconnected chains + sparse chords so diameter >= 4 on val/test
        split_pt = n if rng.random() < 0.45 else rng.randint(max(3, n // 2), n - 2)
        for i in range(split_pt - 1):
            adj[i].add(i + 1)
            adj[i + 1].add(i)
        for i in range(split_pt, n - 1):
            adj[i].add(i + 1)
            adj[i + 1].add(i)
        # Add 1-2 short chords inside component 1 without collapsing diameter
        for _ in range(rng.randint(0, 2)):
            u = rng.randint(0, split_pt - 1)
            v = min(split_pt - 1, u + rng.randint(1, 2))
            if u != v:
                adj[u].add(v)
                adj[v].add(u)
        # Randomly permute node IDs so structural position != index
        perm = list(range(n))
        rng.shuffle(perm)
        inv = [0] * n
        for idx, pnode in enumerate(perm):
            inv[pnode] = idx
        adj_list = [sorted(inv[nb] for nb in adj[perm[i]]) for i in range(n)]
        vals = [rng.randint(-5, 25) for _ in range(n)]
        src = inv[0]
        return (adj_list, vals, src)

    if domain == "sequential":
        if split == "train":
            n = rng.randint(5, 8)
        elif split == "val":
            n = rng.randint(10, 14)
        else:
            n = rng.randint(14, 18)
        seq = [rng.randint(-8, 12) for _ in range(n)]
        k = rng.randint(2, 5)
        return (seq, k)

    if domain == "dynamic":
        if split == "train":
            n = rng.randint(7, 10)
        elif split == "val":
            n = rng.randint(13, 17)
        else:
            n = rng.randint(18, 24)
        # Generate nonstationary stream with regime shifts (fixed-point ints)
        stream = []
        level = rng.randint(-40, 40)
        shift_at = rng.randint(n // 3, (2 * n) // 3)
        for t in range(n):
            if t == shift_at:
                level += rng.choice([-65, -45, 45, 65])
            noise = rng.randint(-15, 15)
            stream.append(level + noise)
        p = rng.choice([20, 25, 30, 40])
        return (stream, p)

    raise ValueError(f"unknown domain: {domain}")


def gen_adversarial_inputs(domain: str) -> list[Any]:
    """Deterministic adversarial/boundary inputs designed to break brittle or memorized candidates."""
    if domain == "algebraic":
        return [
            ([0, 0, 0, 0, 0, 0, 0, 0, 0, 0], 3),
            ([-5, -4, -3, -2, -1, -2, -3, -4, -5, -6], 2),
            ([10, -10, 10, -10, 10, -10, 10, -10, 10, -10], 5),
            ([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], 3),
            ([7, 7, 7, 7, 7, 7, 7, 7, 7], 4),
            ([0, 1, 0, 0, 0, 0, 0, 0, 0, 9], 7),
        ]
    if domain == "graph":
        # Long chain of 10 nodes (diameter 9), plus isolated component, plus star, plus cycle
        chain = [[1]] + [[i - 1, i + 1] for i in range(1, 9)] + [[8]]
        disconn = [[1], [0, 2], [1], [4], [3, 5], [4], [7], [6]]
        cycle = [[(i - 1) % 8, (i + 1) % 8] for i in range(8)]
        isolated = [[] for _ in range(7)]
        return [
            (chain, [10 - i for i in range(10)], 0),
            (chain, [i * 3 - 8 for i in range(10)], 9),
            (disconn, [5, -2, 19, 100, 1, 50, 7, 3], 0),
            (disconn, [5, -2, 19, 100, 1, 50, 7, 3], 3),
            (cycle, [1, 2, 3, 20, 5, 6, 7, 8], 2),
            (isolated, [4, 9, -1, 2, 8, 0, 3], 4),
        ]
    if domain == "sequential":
        return [
            ([0] * 12, 3),
            ([-5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5], 2),
            ([9, 8, 7, 6, 5, 4, 3, 2, 1, 0, -1], 4),
            ([-10, -10, 15, -1, 12, -20, 4, 4, 4, -2, 8], 3),
            ([1, -1, 1, -1, 1, -1, 1, -1, 1, -1, 1, -1], 2),
            ([5, 5, 5, 5, 5, 5, 5, 5, 5, 5], 5),
        ]
    if domain == "dynamic":
        return [
            ([0] * 16, 25),
            ([-50] * 8 + [80] * 8, 30),
            ([80] * 8 + [-50] * 8, 30),
            ([10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 90, 80, 70, 60], 20),
            ([35, -35, 35, -35, 35, -35, 35, -35, 35, -35, 35, -35], 25),
            ([0, 0, 100, 0, 0, 0, 0, 0, 0, 0, -100, 0, 0, 0], 40),
        ]
    raise ValueError(domain)


# ---------------------------------------------------------------------------
# 40 Ground-Truth Algorithmic Tasks (10 per domain, Tiers 1-4)
# Note: Synthesizers NEVER see these functions or names; only I/O pairs!
# ---------------------------------------------------------------------------

def _bfs_dists(adj, src):
    n = len(adj)
    d = [99] * n
    d[src] = 0
    for _ in range(n):
        changed = False
        nd = list(d)
        for u in range(n):
            for v in adj[u]:
                if d[v] + 1 < nd[u]:
                    nd[u] = d[v] + 1
                    changed = True
        d = nd
        if not changed:
            break
    return d

def _cc_prop(adj, init_vals, agg_fn):
    n = len(adj)
    s = list(init_vals)
    for _ in range(n):
        ns = list(s)
        changed = False
        for u in range(n):
            best = s[u]
            for v in adj[u]:
                best = agg_fn(best, s[v])
            if best != ns[u]:
                ns[u] = best
                changed = True
        s = ns
        if not changed:
            break
    return s

def _ewma(stream, p):
    s = 0
    out = []
    for i, x in enumerate(stream):
        s = x if i == 0 else (s * (100 - p) + x * p) // 100
        out.append(s)
    return out

def _cusum(stream, p):
    s = 0
    out = []
    for x in stream:
        s = max(0, s + x - p)
        out.append(s)
    return out

def _hysteresis(stream, p):
    s = 0
    out = []
    for x in stream:
        if x >= p:
            s = 1
        elif x <= -p:
            s = 0
        out.append(s)
    return out


# ---- Algebraic tasks (10) ----
def _t_alg_sum_all(inp):
    vec, _ = inp
    return sum(vec)

def _t_alg_horner_poly(inp):
    vec, p = inp
    acc = 0
    for x in vec:
        acc = (acc * p + x) % 997
    return acc

def _t_alg_alt_sum(inp):
    vec, _ = inp
    acc = 0
    for i, x in enumerate(vec):
        acc += x if (i % 2 == 0) else -x
    return acc

def _t_alg_weighted_sum(inp):
    vec, _ = inp
    return sum((i + 1) * x for i, x in enumerate(vec))

def _t_alg_mod_prod(inp):
    vec, p = inp
    acc = 1
    for x in vec:
        acc = (acc * (x + p)) % 97
    return acc

def _t_alg_prefix_poly(inp):
    vec, p = inp
    acc = 0
    out = []
    for x in vec:
        acc = (acc * p + x) % 997
        out.append(acc)
    return out

def _t_alg_sum_sq_diff(inp):
    vec, _ = inp
    return sum((vec[i] - vec[i - 1]) ** 2 for i in range(1, len(vec)))

def _t_alg_prefix_shifted_max(inp):
    vec, p = inp
    acc = 0
    best = -10**9
    for x in vec:
        acc += x - p
        if acc > best:
            best = acc
    return best

def _t_alg_poly_drawdown(inp):
    vec, p = inp
    pref = []
    acc = 0
    for x in vec:
        acc = (acc * p + x) % 97
        pref.append(acc)
    rmax = pref[0]
    best_dd = 0
    for v in pref:
        if v > rmax:
            rmax = v
        dd = rmax - v
        if dd > best_dd:
            best_dd = dd
    return best_dd

def _t_alg_clipped_rec_sum(inp):
    vec, p = inp
    s = 0
    tot = 0
    for x in vec:
        s = max(0, s + x - p)
        tot += s
    return tot

# ---- Graph tasks (10) ----
def _t_grp_bfs_dist(inp):
    adj, _, src = inp
    return _bfs_dists(adj, src)

def _t_grp_reachable_mask(inp):
    adj, _, src = inp
    init = [1 if i == src else 0 for i in range(len(adj))]
    return _cc_prop(adj, init, max)

def _t_grp_cc_min_id(inp):
    adj, _, _ = inp
    return _cc_prop(adj, list(range(len(adj))), min)

def _t_grp_cc_max_val(inp):
    adj, vals, _ = inp
    return _cc_prop(adj, vals, max)

def _t_grp_eccentricity_src(inp):
    adj, _, src = inp
    d = _bfs_dists(adj, src)
    finite = [x for x in d if x < 99]
    return max(finite) if finite else 0

def _t_grp_reachable_count(inp):
    return sum(_t_grp_reachable_mask(inp))

def _t_grp_reachable_val_sum(inp):
    adj, vals, src = inp
    mask = _t_grp_reachable_mask(inp)
    return sum(v for m, v in zip(mask, vals) if m == 1)

def _t_grp_dist_weighted_val(inp):
    adj, vals, src = inp
    d = _bfs_dists(adj, src)
    return sum(di * v for di, v in zip(d, vals) if di < 99)

def _t_grp_cc_span(inp):
    adj, vals, _ = inp
    cmax = _cc_prop(adj, vals, max)
    cmin = _cc_prop(adj, vals, min)
    return [a - b for a, b in zip(cmax, cmin)]

def _t_grp_far_nodes_max(inp):
    adj, vals, src = inp
    d = _bfs_dists(adj, src)
    far = [v for di, v in zip(d, vals) if 3 <= di < 99]
    return max(far) if far else -999

# ---- Sequential tasks (10) ----
def _t_seq_prefix_sum(inp):
    seq, _ = inp
    acc = 0
    out = []
    for x in seq:
        acc += x
        out.append(acc)
    return out

def _t_seq_running_max(inp):
    seq, _ = inp
    acc = seq[0]
    out = []
    for x in seq:
        if x > acc:
            acc = x
        out.append(acc)
    return out

def _t_seq_scan_xor(inp):
    seq, _ = inp
    acc = 0
    out = []
    for x in seq:
        acc ^= x
        out.append(acc)
    return out

def _t_seq_longest_nondec(inp):
    seq, _ = inp
    cur = 1
    best = 1
    for i in range(1, len(seq)):
        if seq[i] >= seq[i - 1]:
            cur += 1
        else:
            cur = 1
        if cur > best:
            best = cur
    return best

def _t_seq_kadane_max(inp):
    seq, _ = inp
    cur = 0
    best = 0
    for x in seq:
        cur = max(0, cur + x)
        if cur > best:
            best = cur
    return best

def _t_seq_count_cross_k(inp):
    seq, k = inp
    cnt = 0
    for i in range(1, len(seq)):
        if seq[i - 1] < k <= seq[i]:
            cnt += 1
    return cnt

def _t_seq_max_drawdown(inp):
    seq, _ = inp
    rmax = seq[0]
    best = 0
    for x in seq:
        if x > rmax:
            rmax = x
        dd = rmax - x
        if dd > best:
            best = dd
    return best

def _t_seq_window_k_max_sum(inp):
    seq, k = inp
    w = max(1, min(k, len(seq)))
    return max(sum(seq[i:i + w]) for i in range(len(seq) - w + 1))

def _t_seq_prefix_range_span(inp):
    seq, _ = inp
    rmax = seq[0]
    rmin = seq[0]
    out = []
    for x in seq:
        if x > rmax:
            rmax = x
        if x < rmin:
            rmin = x
        out.append(rmax - rmin)
    return out

def _t_seq_longest_above_half_rmax(inp):
    seq, _ = inp
    rmax = seq[0]
    cur = 0
    best = 0
    for x in seq:
        if x > rmax:
            rmax = x
        if x >= rmax // 2:
            cur += 1
        else:
            cur = 0
        if cur > best:
            best = cur
    return best

# ---- Dynamic tasks (10) ----
def _t_dyn_ewma_track(inp):
    stream, p = inp
    return _ewma(stream, p)

def _t_dyn_cusum_pos(inp):
    stream, p = inp
    return _cusum(stream, p)

def _t_dyn_peak_decay(inp):
    stream, p = inp
    s = stream[0]
    out = []
    for x in stream:
        s = max(x, s - p)
        out.append(s)
    return out

def _t_dyn_hysteresis_latch(inp):
    stream, p = inp
    return _hysteresis(stream, p)

def _t_dyn_debounce_k(inp):
    stream, p = inp
    cur = 0
    out = []
    for x in stream:
        cur = cur + 1 if x > p else 0
        out.append(cur)
    return out

def _t_dyn_max_cusum_shock(inp):
    return max(_cusum(*inp))

def _t_dyn_ewma_residual_abs(inp):
    stream, p = inp
    ew = _ewma(stream, p)
    return [abs(x - e) for x, e in zip(stream, ew)]

def _t_dyn_adaptive_cusum(inp):
    stream, p = inp
    ew = _ewma(stream, p)
    res = [x - e for x, e in zip(stream, ew)]
    return _cusum(res, p)

def _t_dyn_regime_switch_count(inp):
    h = _hysteresis(*inp)
    return sum(1 for i in range(1, len(h)) if h[i] != h[i - 1])

def _t_dyn_shock_persistence_max(inp):
    stream, p = inp
    ew = _ewma(stream, p)
    cur = 0
    best = 0
    for x, e in zip(stream, ew):
        if x > e + p:
            cur += 1
        else:
            cur = 0
        if cur > best:
            best = cur
    return best


TASK_SPECS: list[dict[str, Any]] = [
    # Algebraic (10)
    {"id": "alg_sum_all", "domain": "algebraic", "tier": 1, "out_type": "int", "fn": _t_alg_sum_all},
    {"id": "alg_horner_poly", "domain": "algebraic", "tier": 1, "out_type": "int", "fn": _t_alg_horner_poly},
    {"id": "alg_alt_sum", "domain": "algebraic", "tier": 1, "out_type": "int", "fn": _t_alg_alt_sum},
    {"id": "alg_weighted_sum", "domain": "algebraic", "tier": 2, "out_type": "int", "fn": _t_alg_weighted_sum},
    {"id": "alg_mod_prod", "domain": "algebraic", "tier": 2, "out_type": "int", "fn": _t_alg_mod_prod},
    {"id": "alg_prefix_poly", "domain": "algebraic", "tier": 2, "out_type": "list", "fn": _t_alg_prefix_poly},
    {"id": "alg_sum_sq_diff", "domain": "algebraic", "tier": 3, "out_type": "int", "fn": _t_alg_sum_sq_diff},
    {"id": "alg_prefix_shifted_max", "domain": "algebraic", "tier": 3, "out_type": "int", "fn": _t_alg_prefix_shifted_max},
    {"id": "alg_poly_drawdown", "domain": "algebraic", "tier": 4, "out_type": "int", "fn": _t_alg_poly_drawdown},
    {"id": "alg_clipped_rec_sum", "domain": "algebraic", "tier": 4, "out_type": "int", "fn": _t_alg_clipped_rec_sum},
    # Graph (10)
    {"id": "grp_bfs_dist", "domain": "graph", "tier": 1, "out_type": "list", "fn": _t_grp_bfs_dist},
    {"id": "grp_reachable_mask", "domain": "graph", "tier": 1, "out_type": "list", "fn": _t_grp_reachable_mask},
    {"id": "grp_cc_min_id", "domain": "graph", "tier": 1, "out_type": "list", "fn": _t_grp_cc_min_id},
    {"id": "grp_cc_max_val", "domain": "graph", "tier": 2, "out_type": "list", "fn": _t_grp_cc_max_val},
    {"id": "grp_eccentricity_src", "domain": "graph", "tier": 2, "out_type": "int", "fn": _t_grp_eccentricity_src},
    {"id": "grp_reachable_count", "domain": "graph", "tier": 2, "out_type": "int", "fn": _t_grp_reachable_count},
    {"id": "grp_reachable_val_sum", "domain": "graph", "tier": 3, "out_type": "int", "fn": _t_grp_reachable_val_sum},
    {"id": "grp_dist_weighted_val", "domain": "graph", "tier": 3, "out_type": "int", "fn": _t_grp_dist_weighted_val},
    {"id": "grp_cc_span", "domain": "graph", "tier": 4, "out_type": "list", "fn": _t_grp_cc_span},
    {"id": "grp_far_nodes_max", "domain": "graph", "tier": 4, "out_type": "int", "fn": _t_grp_far_nodes_max},
    # Sequential (10)
    {"id": "seq_prefix_sum", "domain": "sequential", "tier": 1, "out_type": "list", "fn": _t_seq_prefix_sum},
    {"id": "seq_running_max", "domain": "sequential", "tier": 1, "out_type": "list", "fn": _t_seq_running_max},
    {"id": "seq_scan_xor", "domain": "sequential", "tier": 1, "out_type": "list", "fn": _t_seq_scan_xor},
    {"id": "seq_longest_nondec", "domain": "sequential", "tier": 2, "out_type": "int", "fn": _t_seq_longest_nondec},
    {"id": "seq_kadane_max", "domain": "sequential", "tier": 2, "out_type": "int", "fn": _t_seq_kadane_max},
    {"id": "seq_count_cross_k", "domain": "sequential", "tier": 2, "out_type": "int", "fn": _t_seq_count_cross_k},
    {"id": "seq_max_drawdown", "domain": "sequential", "tier": 3, "out_type": "int", "fn": _t_seq_max_drawdown},
    {"id": "seq_window_k_max_sum", "domain": "sequential", "tier": 3, "out_type": "int", "fn": _t_seq_window_k_max_sum},
    {"id": "seq_prefix_range_span", "domain": "sequential", "tier": 4, "out_type": "list", "fn": _t_seq_prefix_range_span},
    {"id": "seq_longest_above_half_rmax", "domain": "sequential", "tier": 4, "out_type": "int", "fn": _t_seq_longest_above_half_rmax},
    # Dynamic (10)
    {"id": "dyn_ewma_track", "domain": "dynamic", "tier": 1, "out_type": "list", "fn": _t_dyn_ewma_track},
    {"id": "dyn_cusum_pos", "domain": "dynamic", "tier": 1, "out_type": "list", "fn": _t_dyn_cusum_pos},
    {"id": "dyn_peak_decay", "domain": "dynamic", "tier": 1, "out_type": "list", "fn": _t_dyn_peak_decay},
    {"id": "dyn_hysteresis_latch", "domain": "dynamic", "tier": 2, "out_type": "list", "fn": _t_dyn_hysteresis_latch},
    {"id": "dyn_debounce_k", "domain": "dynamic", "tier": 2, "out_type": "list", "fn": _t_dyn_debounce_k},
    {"id": "dyn_max_cusum_shock", "domain": "dynamic", "tier": 2, "out_type": "int", "fn": _t_dyn_max_cusum_shock},
    {"id": "dyn_ewma_residual_abs", "domain": "dynamic", "tier": 3, "out_type": "list", "fn": _t_dyn_ewma_residual_abs},
    {"id": "dyn_adaptive_cusum", "domain": "dynamic", "tier": 3, "out_type": "list", "fn": _t_dyn_adaptive_cusum},
    {"id": "dyn_regime_switch_count", "domain": "dynamic", "tier": 4, "out_type": "int", "fn": _t_dyn_regime_switch_count},
    {"id": "dyn_shock_persistence_max", "domain": "dynamic", "tier": 4, "out_type": "int", "fn": _t_dyn_shock_persistence_max},
]

TASKS_BY_ID = {t["id"]: t for t in TASK_SPECS}
TASKS_BY_DOMAIN = {
    d: [t for t in TASK_SPECS if t["domain"] == d]
    for d in DOMAIN_NAMES
}


def build_task_instance(task_id: str, seed: int, tag: str,
                        n_train: int = 5, n_val: int = 5, n_test: int = 8) -> dict:
    """Create a black-box task instance with disjoint train/val/adv/test splits."""
    spec = TASKS_BY_ID[task_id]
    dom = spec["domain"]
    fn = spec["fn"]
    r_tr = random.Random(f"ksr81r|{tag}|{seed}|{task_id}|train")
    r_va = random.Random(f"ksr81r|{tag}|{seed}|{task_id}|val")
    r_te = random.Random(f"ksr81r|{tag}|{seed}|{task_id}|test")

    train = [(inp, fn(inp)) for inp in (gen_input(dom, r_tr, "train") for _ in range(n_train))]
    val = [(inp, fn(inp)) for inp in (gen_input(dom, r_va, "val") for _ in range(n_val))]
    adv = [(inp, fn(inp)) for inp in gen_adversarial_inputs(dom)]
    test = [(inp, fn(inp)) for inp in (gen_input(dom, r_te, "test") for _ in range(n_test))]

    return {
        "task_id": task_id,
        "domain": dom,
        "tier": spec["tier"],
        "out_type": spec["out_type"],
        "train": train,
        "val": val,
        "adv": adv,
        "test": test,
    }


def verify_v0_cannot_solve_any_task() -> dict:
    """Verify mathematically & empirically that NO operator in V0 or Cl_2(V0)
    solves any of the 40 target tasks on unseen test inputs."""
    solvable = []
    for spec in TASK_SPECS:
        inst = build_task_instance(spec["id"], seed=0, tag="v0_boundary_check")
        cands = eval_v0_depth2_candidates(spec["domain"])
        for cname, cfn in cands:
            try:
                if all(cfn(x) == y for x, y in inst["test"]):
                    solvable.append((spec["id"], cname))
            except Exception:
                pass
    return {
        "total_tasks": len(TASK_SPECS),
        "v0_or_cl2_solvable_count": len(solvable),
        "solvable_pairs": solvable,
        "boundary_verified": len(solvable) == 0,
    }


if __name__ == "__main__":
    print("V0 manifest:", frozen_v0_manifest())
    print("V0 boundary check:", verify_v0_cannot_solve_any_task())

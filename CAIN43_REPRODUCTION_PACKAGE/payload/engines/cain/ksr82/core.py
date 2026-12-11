#!/usr/bin/env python3
"""KSR-82 core: certified-impossible tasks, failure-directed invention, an invention procedure space and a
signature-conditioned meta-policy.

Invariants used to certify a k-ary target is outside the frozen clone Cl_k(B) (each is preserved by every
frozen operation and constant, so violating it is a proof of non-membership):
    ring  Z_p, GF(2): the clone of add/sub (xor/not) + constants is exactly the affine maps
    chain           : every lattice polynomial is monotone (sound, not complete)
    group S3        : every word map with identity constant commutes with inner automorphisms (sound)
Binary-operator novelty is checked exactly against the enumerated Cl_2(B).
"""
from __future__ import annotations

import hashlib
import itertools
import random

import numpy as np

from .algebra import Domain, S3_COMP, S3_INV, S3_SIGN, outside_binary_closure

COMPLETIONS = ["const", "symmetric", "poly", "rowcopy"]
POOLING = ["single", "pooled"]
PROBE_POLICIES = ["none", "random", "coverage", "maxdiff"]
PROBE_BUDGET = 8
# 16 invention procedures = completion class x evidence-acquisition policy.
# Pooling is fixed to 'pooled': it dominated 'single' on every completion class in the
# KSR-82 calibration (0.116->0.163, 0.121->0.169, 0.173->0.189, 0.127->0.171), so it is a
# strict improvement rather than a hypothesis to be selected. Probe allocation was declared
# in the design (S4) but never implemented; it is the axis this lineage tests.
PROCEDURES = [(c, "pooled", q) for c in COMPLETIONS for q in PROBE_POLICIES]
DEFAULT_PROC = ("const", "pooled", "none")


def rng_for(*parts):
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return random.Random(int.from_bytes(h[:8], "big"))


# ---------------------------------------------------------------- certificates
def _is_affine(dom, f):
    m, k, P = dom.m, dom.k, dom.points.astype(np.int64)
    c0 = int(f[0])
    idx = [int(np.where((P == np.eye(k, dtype=np.int64)[i]).all(1))[0][0]) for i in range(k)]
    c = [(int(f[j]) - c0) % m for j in idx]
    pred = (c0 + (P * np.array(c)).sum(1)) % m
    return bool((pred == f).all())


def _is_monotone(dom, f):
    P = dom.points.astype(np.int64)
    m, k = dom.m, dom.k
    pos = {tuple(p): i for i, p in enumerate(P.tolist())}
    for i, p in enumerate(P.tolist()):
        for d in range(k):
            if p[d] + 1 < m:
                q = list(p)
                q[d] += 1
                if f[pos[tuple(q)]] < f[i]:
                    return False
    return True


def _is_s3_equivariant(dom, f):
    P = dom.points
    pos = {tuple(p): i for i, p in enumerate(P.tolist())}
    for g in range(6):
        gi = S3_INV[g]
        cmap = np.array([S3_COMP[S3_COMP[g, x], gi] for x in range(6)], np.uint8)
        for i, p in enumerate(P.tolist()):
            if f[pos[tuple(int(cmap[x]) for x in p)]] != cmap[f[i]]:
                return False
    return True


def certified_outside_frozen(dom: Domain, f: np.ndarray) -> bool:
    if dom.family == "ring":
        return not _is_affine(dom, f)
    if dom.family == "chain":
        return not _is_monotone(dom, f)
    if dom.family == "group":
        return not _is_s3_equivariant(dom, f)
    raise ValueError(dom.family)


# ---------------------------------------------------------------- hidden operators
def hidden_op(dom_name: str, salt: str, gen: int) -> np.ndarray:
    dom = Domain(dom_name, 2)
    m = dom.m
    r = rng_for("hidden", salt, dom_name, gen)
    a = np.arange(m)[:, None]
    b = np.arange(m)[None, :]
    for _ in range(1000):
        if dom.family == "ring":
            c = [r.randrange(m) for _ in range(6)]
            if m == 2:
                c[3] = 1
            if not any(c[3:]):
                continue
            t = (c[0] + c[1] * a + c[2] * b + c[3] * a * b + c[4] * a * a + c[5] * b * b) % m
        elif dom.family == "chain":
            if r.random() < 0.5:
                th = r.randrange(1, m)
                t = np.where(b >= th, a, (m - 1) - a) + 0 * b
            else:
                cc = r.randrange(1, m)
                t = (a + cc * b) % m
        else:  # S3: products twisted by a fixed non-identity element (not conjugation-equivariant)
            tt = r.randrange(1, 6)
            A = np.arange(6)[:, None] + 0 * b
            B = np.arange(6)[None, :] + 0 * a
            mode = r.randrange(3)
            if mode == 0:
                t = S3_COMP[S3_COMP[A, tt], B]
            elif mode == 1:
                t = S3_COMP[S3_COMP[A, B], tt]
            else:
                t = S3_COMP[S3_COMP[tt, A], S3_INV[B]]
        t = t.astype(np.uint8)
        if outside_binary_closure(dom_name, t):
            return t
    raise RuntimeError("no hidden op")


# ---------------------------------------------------------------- terms
def depth1_terms(dom: Domain, binops):
    """Leaves, unary frozen ops on leaves, binary ops (frozen + given tables) on leaf pairs; dedup."""
    leaves = dom.leaves()
    out = list(leaves)
    for ar, tab in dom.ops.values():
        if ar == 1:
            out += [tab[x] for x in leaves]
    for ar, t in dom.ops.values():
        if ar == 2:
            for x in leaves:
                for y in leaves:
                    out.append(t[x, y])
    projs = [dom.proj(i) for i in range(dom.k)]
    for t in binops:                       # library operators on argument pairs (bounded growth)
        for x in projs:
            for y in projs:
                out.append(t[x, y])
    M = np.stack(out)
    v = np.ascontiguousarray(M).view(np.dtype((np.void, M.shape[1])))
    _, idx = np.unique(v, return_index=True)
    M = M[np.sort(idx)]
    nonconst = M.max(1) != M.min(1)
    return M[nonconst], M[~nonconst]


class Task:
    __slots__ = ("dom", "f", "obs", "u", "v", "gen", "tid")

    def __init__(self, dom, f, obs, u, v, gen, tid):
        self.dom, self.f, self.obs, self.u, self.v, self.gen, self.tid = dom, f, obs, u, v, gen, tid


def make_tasks(dom_name, salt, gen, hidden_tables, n_tasks, obs_frac, stream):
    """Targets f = h_gen(u, v), u,v depth-1 terms over B ∪ {true earlier hidden ops}; f certified outside Cl(B)."""
    dom = Domain(dom_name)
    r = rng_for("tasks", salt, dom_name, gen, stream)
    T, _ = depth1_terms(dom, hidden_tables[:gen])
    h = hidden_tables[gen]
    tasks = []
    tries = 0
    while len(tasks) < n_tasks and tries < 5000:
        tries += 1
        if gen > 0 and r.random() < 0.5:
            # compounding: one argument built from the previous hidden op
            prev = hidden_tables[gen - 1]
            i, j = r.sample(range(dom.k), 2)
            u = prev[dom.proj(i), dom.proj(j)]
        else:
            u = T[r.randrange(len(T))]
        v = T[r.randrange(len(T))]
        pairs = len(set(zip(u.tolist(), v.tolist())))
        if pairs < 0.6 * dom.m * dom.m:
            continue
        f = h[u, v]
        if not certified_outside_frozen(dom, f):
            continue
        n_obs = max(8, int(obs_frac * dom.n))
        obs = np.array(sorted(r.sample(range(dom.n), n_obs)))
        tasks.append(Task(dom_name, f, obs, u, v, gen, f"{dom_name}:{gen}:{stream}:{len(tasks)}"))
    return tasks


# ---------------------------------------------------------------- solver
class Cost:
    def __init__(self):
        self.units = 0
        self.solver_calls = 0
        self.diagnoses = 0
        self.fits = 0
        self.probe_tasks = 0
        self.probe_points = 0

    def as_dict(self):
        return dict(units=self.units, solver_calls=self.solver_calls, diagnoses=self.diagnoses,
                    fits=self.fits, probe_tasks=self.probe_tasks, probe_points=self.probe_points)


def solve(dom: Domain, library, task: Task, cost: Cost):
    """Return predicted full-carrier behaviour or None. Search: depth-1 terms, then g(u, v) for every binary op
    g in B ∪ library over depth-1 term pairs; first candidate consistent with the observations wins."""
    cost.solver_calls += 1
    T, C = depth1_terms(dom, library)
    allT = np.concatenate([T, C])
    o = task.obs
    y = task.f[o]
    hit = np.where((allT[:, o] == y).all(1))[0]
    cost.units += allT.shape[0] * len(o)
    if len(hit):
        return allT[hit[0]]
    tabs = [t for ar, t in dom.ops.values() if ar == 2] + list(library)
    To = T[:, o]
    for t in tabs:
        G = t[To[:, None, :], To[None, :, :]]          # (|T|, |T|, |o|)
        cost.units += G.size
        ok = np.where((G == y).all(2))
        if len(ok[0]):
            i, j = ok[0][0], ok[1][0]
            return t[T[i], T[j]]
    return None


def solved(dom, library, task, cost):
    p = solve(dom, library, task, cost)
    return bool(p is not None and (p == task.f).all())


# ---------------------------------------------------------------- diagnosis
def diagnose(dom: Domain, library, task: Task, cost: Cost, labels=None, rng=None, mode="consistency", top=6):
    """Find pairs (u, v) of depth-1 terms such that the observed labels are a function of (u(x), v(x)).
    mode='consistency' is the real diagnosis; 'random' picks pairs ignoring the labels (control)."""
    cost.diagnoses += 1
    T, _ = depth1_terms(dom, library)
    o = task.obs
    y = (task.f if labels is None else labels)[o].astype(np.int64)
    m = dom.m
    n = len(T)
    if mode == "random":
        return [(rng.randrange(n), rng.randrange(n)) for _ in range(top)], T
    To = T[:, o].astype(np.int64)
    key = To[:, None, :] * m + To[None, :, :]                  # (n, n, |o|)
    cost.units += key.size * 2
    K = np.sort(key, axis=2)
    dk = 1 + (np.diff(K, axis=2) != 0).sum(2)
    K2 = np.sort(key * m + y[None, None, :], axis=2)
    dk2 = 1 + (np.diff(K2, axis=2) != 0).sum(2)
    consistent = (dk == dk2)
    support = len(o) - dk                                       # confirmations: collisions that agree
    score = np.where(consistent, support, -1)
    flat = np.argsort(-score, axis=None)[:top]
    out = [(int(f // n), int(f % n)) for f in flat if score.flat[f] > 0]
    return out, T


def partial_table(dom, task, u, v, labels=None):
    m = dom.m
    P = -np.ones((m, m), np.int16)
    y = task.f if labels is None else labels
    for x in task.obs:
        P[u[x], v[x]] = y[x]
    return P


def merge(P, Q):
    both = (P >= 0) & (Q >= 0)
    if (P[both] != Q[both]).any():
        return None, int(both.sum())
    R = P.copy()
    R[R < 0] = Q[R < 0]
    return R, int(both.sum())


# ---------------------------------------------------------------- completion classes
def _solve_gf(A, b, p):
    """Gaussian elimination over GF(p). Returns (solution or None, rank)."""
    A = A.copy() % p
    b = b.copy() % p
    rows, cols = A.shape
    piv = []
    r = 0
    for c in range(cols):
        nz = [i for i in range(r, rows) if A[i, c] % p]
        if not nz:
            continue
        i = nz[0]
        A[[r, i]] = A[[i, r]]
        b[[r, i]] = b[[i, r]]
        inv = pow(int(A[r, c]), p - 2, p)
        A[r] = (A[r] * inv) % p
        b[r] = (b[r] * inv) % p
        for i2 in range(rows):
            if i2 != r and A[i2, c]:
                f = A[i2, c]
                A[i2] = (A[i2] - f * A[r]) % p
                b[i2] = (b[i2] - f * b[r]) % p
        piv.append(c)
        r += 1
        if r == rows:
            break
    if any(b[i] % p for i in range(r, rows)):
        return None, r
    if r < cols:
        return None, r
    x = np.zeros(cols, np.int64)
    for i, c in enumerate(piv):
        x[c] = b[i]
    return x, r


def _is_prime(m):
    return m > 1 and all(m % d for d in range(2, int(m ** 0.5) + 1))


def poly_fit(P, m):
    if not _is_prime(m):
        return None
    known = np.argwhere(P >= 0)
    if len(known) < 8:
        return None
    mons = lambda a, b: [1, a, b, a * b, a * a, b * b]
    A = np.array([mons(int(a), int(b)) for a, b in known], np.int64)
    bb = np.array([int(P[a, b]) for a, b in known], np.int64)
    x, rank = _solve_gf(A, bb, m)
    if x is None:
        return None
    a = np.arange(m)[:, None]
    b = np.arange(m)[None, :]
    return ((x[0] + x[1] * a + x[2] * b + x[3] * a * b + x[4] * a * a + x[5] * b * b) % m).astype(np.uint8)


def complete(P, m, cls):
    R = P.copy()
    if cls == "symmetric":
        R = np.where(R < 0, R.T, R)
    elif cls == "poly":
        t = poly_fit(P, m)
        if t is not None:
            return t
    elif cls == "rowcopy":
        for a in range(m):
            ks = np.where(P[a] >= 0)[0]
            for b in range(m):
                if R[a, b] < 0 and len(ks):
                    R[a, b] = P[a, ks[np.argmin(np.abs(ks - b))]]
        for a in range(m):
            if (R[a] < 0).all():
                ka = [x for x in range(m) if (R[x] >= 0).any()]
                if ka:
                    R[a] = R[min(ka, key=lambda x: abs(x - a))]
    R = np.where(R < 0, 0, R)
    return R.astype(np.uint8)


def signature(P, m):
    known = P >= 0
    poly_ok = poly_fit(P, m) is not None and known.sum() >= 10
    eq = tot = 0
    for a in range(m):
        ks = np.where(known[a])[0]
        for x, y in zip(ks[:-1], ks[1:]):
            tot += 1
            eq += int(P[a, x] == P[a, y])
    row_smooth = tot >= 4 and eq / tot >= 0.6
    s_eq = s_tot = 0
    for a in range(m):
        for b in range(a + 1, m):
            if known[a, b] and known[b, a]:
                s_tot += 1
                s_eq += int(P[a, b] == P[b, a])
    sym = s_tot >= 3 and s_eq == s_tot
    return (bool(poly_ok), bool(row_smooth), bool(sym))


# ---------------------------------------------------------------- one invention attempt
def _pool(dom, library, failed, P, lead_tid, cost, rng, diag_mode):
    used = [lead_tid]
    for other in failed:
        if other.tid == lead_tid:
            continue
        op, To = diagnose(dom, library, other, cost, rng=rng, mode=diag_mode)
        bestm = None
        for (a, b) in op[:4]:
            Q = partial_table(dom, other, To[a], To[b])
            R, ov = merge(P, Q)
            if R is not None and ov >= 2 and (bestm is None or ov > bestm[1]):
                bestm = (R, ov)
        if bestm:
            P = bestm[0]
            used.append(other.tid)
    return P, used


def select_probes(dom, task, T, pair, P, policy, budget, exclude=()):
    """Active evidence acquisition: choose unobserved carrier points to reveal before completion.

    The environment answers at a cost; the policy decides *which* points are worth buying. Points used to
    score admission (hold-back of the lead task) are excluded so the probe cannot leak the admission test.
    """
    m = dom.m
    banned = set(int(x) for x in task.obs.tolist()) | set(int(x) for x in exclude)
    cand = [x for x in range(dom.n) if x not in banned]
    if not cand or budget <= 0:
        return []
    u, v = T[pair[0]], T[pair[1]]
    if policy == "random":
        order = list(cand)
        random.Random(f"{task.tid}:{pair}:probe").shuffle(order)
        return order[:budget]
    if policy == "coverage":
        def key(x):
            a, b = int(u[x]), int(v[x])
            unknown = P[a, b] < 0
            support = int((P[a] >= 0).sum() + (P[:, b] >= 0).sum())
            return (0 if unknown else 1, support, x)
        return sorted(cand, key=key)[:budget]
    if policy == "maxdiff":
        gp = complete(P, m, "poly")
        gr = complete(P, m, "rowcopy")
        def key(x):
            a, b = int(u[x]), int(v[x])
            dis = abs(int(gp[a, b]) - int(gr[a, b]))
            return (-dis, 0 if P[a, b] < 0 else 1, x)
        return sorted(cand, key=key)[:budget]
    raise ValueError(policy)


def invent(dom, library, failed, proc, cost, rng, diag_mode="consistency", shuffled_labels=None):
    """Diagnose the lead failed task, optionally pool consistent evidence from the others, complete the table
    with the procedure's hypothesis class, then admit only if (a) held-back observation points of the lead task
    are predicted (>= 90%, >= 5 points), (b) the table is exactly outside Cl_2(B), (c) it is not a duplicate."""
    comp, pooling, probe = proc
    lead = failed[0]
    lab = None if shuffled_labels is None else shuffled_labels(lead)
    pairs, T = diagnose(dom, library, lead, cost, labels=lab, rng=rng, mode=diag_mode)
    rec = {"task": lead.tid, "proc": list(proc), "diag_mode": diag_mode, "admitted": False, "reason": None}
    if not pairs:
        rec["reason"] = "no_consistent_decomposition"
        return rec, None
    m = dom.m
    y = lead.f if lab is None else lab
    rr = rng_for("holdback", lead.tid, *proc)
    hb_mask = np.array([rr.random() < 0.3 for _ in lead.obs])
    fit_obs = lead.obs[~hb_mask]
    hb_obs = lead.obs[hb_mask]
    best = None
    for (i, j) in pairs[:3]:
        u, v = T[i], T[j]
        P = -np.ones((m, m), np.int16)
        conflict = False
        for x in fit_obs:
            if P[u[x], v[x]] >= 0 and P[u[x], v[x]] != y[x]:
                conflict = True
            P[u[x], v[x]] = y[x]
        if conflict:
            continue
        used = [lead.tid]
        if pooling == "pooled":
            P, used = _pool(dom, library, failed, P, lead.tid, cost, rng, diag_mode)
        cost.fits += 1
        g = complete(P, m, comp)
        acc = float((g[u[hb_obs], v[hb_obs]] == y[hb_obs]).mean()) if len(hb_obs) else 0.0
        cand = (acc, int((P >= 0).sum()), g, P, used, (i, j))
        if best is None or cand[:2] > best[:2]:
            best = cand
    if best is None:
        rec["reason"] = "conflict"
        return rec, None
    acc, cov, g, P, used, pair = best
    # --- probe allocation: buy labels on unobserved points, then refit (never on hold-back points)
    n_probes = 0
    if probe != "none" and len(hb_obs):
        u, v = T[pair[0]], T[pair[1]]
        pts = select_probes(dom, lead, T, pair, P, probe, PROBE_BUDGET, exclude=hb_obs.tolist())
        for x in pts:
            P[u[x], v[x]] = y[x]
        n_probes = len(pts)
        cost.probe_points += n_probes
        cost.units += 4 * n_probes
        g = complete(P, m, comp)
        acc = float((g[u[hb_obs], v[hb_obs]] == y[hb_obs]).mean()) if len(hb_obs) else 0.0
        cov = int((P >= 0).sum())
    rec.update(coverage=cov, pooled=len(used), holdback=int(len(hb_obs)), holdback_acc=acc,
               signature=list(signature(P, m)), probes=n_probes)
    if len(hb_obs) < 5 or acc < 0.9:
        rec["reason"] = "holdback_fail"
        return rec, None
    if not outside_binary_closure(dom.name, g):
        rec["reason"] = "inside_frozen_closure"
        return rec, None
    if any((g == L).all() for L in library):
        rec["reason"] = "duplicate"
        return rec, None
    rec["admitted"] = True
    rec["table_sha"] = hashlib.sha256(g.tobytes()).hexdigest()[:16]
    rec["table"] = g.tolist()
    return rec, g

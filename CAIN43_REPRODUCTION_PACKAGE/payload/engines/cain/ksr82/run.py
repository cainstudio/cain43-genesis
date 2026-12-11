#!/usr/bin/env python3
"""KSR-82 lineage runner, arms and calibration (pre-freeze gates G0a-G0c).

One lineage = one seed x one arm: G training generations over TRAIN_DOMAINS, then transfer generations on
held-out domains with an empty object library (only strategy can cross carriers).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import numpy as np

from .algebra import Domain, TRAIN_DOMAINS, NEAR_TRANSFER, FAR_TRANSFER
from . import core as C

N_TRAIN, N_HELD, N_PROBE = 6, 8, 4
OBS_TRAIN, OBS_TEST = 0.5, 0.35
ATTEMPTS = 2


class Bandit:
    """Signature-conditioned procedure policy learned from the inventor's own probe outcomes."""

    def __init__(self):
        self.stats = {}

    def choose(self, sig, rng):
        key = str(sig)
        st = self.stats.setdefault(key, {str(p): [1.0, 0.5] for p in C.PROCEDURES})
        tot = sum(v[0] for v in st.values())
        best = max(C.PROCEDURES, key=lambda p: (st[str(p)][1] / st[str(p)][0]
                                                 + 0.5 * math.sqrt(math.log(tot + 1) / st[str(p)][0]),
                                                 rng.random()))
        return best

    def update(self, sig, proc, reward):
        v = self.stats.setdefault(str(sig), {str(p): [1.0, 0.5] for p in C.PROCEDURES})[str(proc)]
        v[0] += 1
        v[1] += reward

    def snapshot(self):
        return json.loads(json.dumps(self.stats))


def cascade(sig):
    """Hand-written domain-agnostic rule (HUMAN_DESIGNED_META). Always buys evidence: a human engineer's
    obvious choice. This is the baseline the learned policy has to beat."""
    poly_ok, row_smooth, sym = sig
    if poly_ok:
        return ("poly", "pooled", "coverage")
    if row_smooth:
        return ("rowcopy", "pooled", "coverage")
    if sym:
        return ("symmetric", "pooled", "coverage")
    return ("const", "pooled", "coverage")


def lead_signature(dom, library, failed, cost, rng):
    pairs, T = C.diagnose(dom, library, failed[0], cost, rng=rng)
    if not pairs:
        return (False, False, False)
    i, j = pairs[0]
    return C.signature(C.partial_table(dom, failed[0], T[i], T[j]), dom.m)


def probe_score(dom, library, salt, seed, gen, H, cost, tag):
    pt = C.make_tasks(dom.name, f"{salt}:{seed}", gen, H, N_PROBE, OBS_TEST, f"probe-{tag}")
    cost.probe_tasks += len(pt)
    return sum(C.solved(dom, library, t, cost) for t in pt) / max(1, len(pt))


def run_domain_gen(arm, dom, H, gen, library, salt, seed, policy, cost, rng, fixed_proc, log,
                   oracle_table=False, attempts=ATTEMPTS):
    sseed = f"{salt}:{seed}"
    train = C.make_tasks(dom.name, sseed, gen, H, N_TRAIN, OBS_TRAIN, "train")
    failed = [t for t in train if not C.solved(dom, library, t, cost)]
    events = []
    for a in range(attempts):
        failed = [t for t in failed if not C.solved(dom, library, t, cost)]
        if not failed:
            break
        failed = failed[a % len(failed):] + failed[:a % len(failed)]
        diag_mode, shuf = "consistency", None
        if arm == "NO_DIAGNOSIS":
            diag_mode = "random"
        if arm == "SHUFFLED_FAILURE_MEMORY":
            others = [t for t in train if t.tid != failed[0].tid]
            src = others[rng.randrange(len(others))] if others else failed[0]
            shuf = lambda t, src=src: src.f
        sig = lead_signature(dom, library, failed, cost, rng)
        if arm in ("FULL_RECURSIVE_META", "RESET_META", "NO_INHERITANCE"):
            proc = policy.choose(sig, rng)
        elif arm == "RANDOM_META_CHANGE":
            proc = C.PROCEDURES[rng.randrange(len(C.PROCEDURES))]
        elif arm == "HUMAN_DESIGNED_META":
            proc = cascade(sig)
        elif arm == "ORACLE_PER_EVENT":
            best = None
            for p in C.PROCEDURES:
                c2 = C.Cost()
                rec, g = C.invent(dom, library, failed, p, c2, random.Random(1), diag_mode)
                r = probe_score(dom, library + ([g] if g is not None else []), salt, seed, gen, H, c2, f"o{a}") if g is not None else 0.0
                if best is None or r > best[0]:
                    best = (r, p)
            proc = best[1]
        else:
            proc = fixed_proc
        rec, g = C.invent(dom, library, failed, proc, cost, rng, diag_mode, shuf)
        ev = {"gen": gen, "domain": dom.name, "attempt": a, "signature": list(sig), **{k: v for k, v in rec.items() if k != "table"}}
        reward = 0.0
        if g is not None:
            library.append(g)
            ev["exact_match_hidden"] = bool((g == H[gen]).all())
        if arm in ("FULL_RECURSIVE_META", "RESET_META", "NO_INHERITANCE") or oracle_table:
            reward = probe_score(dom, library, salt, seed, gen, H, cost, f"m{a}") if g is not None else 0.0
            if policy is not None:
                policy.update(sig, proc, reward)
            ev["probe_reward"] = reward
        if oracle_table:
            tab = {}
            for p in C.PROCEDURES:
                c2 = C.Cost()
                base_lib = library[:-1] if g is not None else library
                r2, g2 = C.invent(dom, base_lib, failed, p, c2, random.Random(1), diag_mode)
                tab[str(p)] = probe_score(dom, base_lib + ([g2] if g2 is not None else []), salt, seed, gen, H, c2, f"t{a}") if g2 is not None else 0.0
            ev["oracle_table"] = tab
        events.append(ev)
    held = C.make_tasks(dom.name, sseed, gen, H, N_HELD, OBS_TEST, "held")
    succ = sum(C.solved(dom, library, t, cost) for t in held) / max(1, len(held))
    log.append({"gen": gen, "domain": dom.name, "train_failed_initial": N_TRAIN - 0, "held_success": succ,
                "library_size": len(library), "events": events})
    return succ


FIXED = {"FIRST_ORDER_ONLY": C.DEFAULT_PROC}


def run_lineage(arm, seed, salt, gens=6, transfer_gens=3, fixed_proc=None, oracle_table=False,
                attempts=ATTEMPTS):
    t0 = time.time()
    rng = random.Random(f"{salt}:{seed}:{arm}")
    cost = C.Cost()
    policy = Bandit() if arm in ("FULL_RECURSIVE_META", "RESET_META", "NO_INHERITANCE") else None
    fp = FIXED.get(arm, fixed_proc or C.DEFAULT_PROC)
    log, transfer_log = [], []
    hidden = {d: [C.hidden_op(d, f"{salt}:{seed}", g) for g in range(gens)] for d in TRAIN_DOMAINS}
    libs = {d: [] for d in TRAIN_DOMAINS}
    curve = []
    for g in range(gens):
        if arm == "RESET_META":
            policy = Bandit()
        if arm == "NO_INHERITANCE":
            libs = {d: [] for d in TRAIN_DOMAINS}
        row = []
        for d in TRAIN_DOMAINS:
            row.append(run_domain_gen(arm, Domain(d), hidden[d], g, libs[d], salt, seed, policy, cost, rng, fp, log,
                                      oracle_table, attempts))
        curve.append(float(np.mean(row)))
    tcurve = {}
    for d in NEAR_TRANSFER + FAR_TRANSFER:
        H = [C.hidden_op(d, f"{salt}:{seed}", g) for g in range(transfer_gens)]
        lib = []
        tpol = policy if arm == "FULL_RECURSIVE_META" else (Bandit() if policy is not None else None)
        tcurve[d] = [run_domain_gen(arm, Domain(d), H, g, lib, salt, seed, tpol, cost, rng, fp, transfer_log,
                                    oracle_table, attempts)
                     for g in range(transfer_gens)]
    return {"arm": arm, "seed": seed, "train_curve": curve, "transfer_curve": tcurve, "log": log,
            "transfer_log": transfer_log, "cost": cost.as_dict(), "wall_seconds": time.time() - t0,
            "policy": policy.snapshot() if policy else None}


def calibrate(seeds, salt, out):
    """Oracle-table lineages on calibration seeds: per invention event, the probe reward of all 8 procedures."""
    res = []
    for s in seeds:
        r = run_lineage("FIRST_ORDER_ONLY", s, salt, oracle_table=True)
        res.append(r)
        Path(out).write_text(json.dumps(res))
        print("calib seed", s, round(r["wall_seconds"], 1), flush=True)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--calibrate", nargs="*", type=int)
    ap.add_argument("--salt", default="ksr82-calibration")
    ap.add_argument("--out", default="artifacts/ksr82/calibration/calibration.json")
    a = ap.parse_args()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    if a.calibrate:
        calibrate(a.calibrate, a.salt, a.out)

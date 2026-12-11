#!/usr/bin/env python3
"""CAIN-43 compute-matched memory/diagnosis factorial (KSR-81R engine, 3x budget)."""
from __future__ import annotations
import hashlib, json, math, statistics, sys, pathlib
from multiprocessing import Pool
REPO = pathlib.Path("/root/cain-studio-platform"); sys.path.insert(0, str(REPO))
OUT = pathlib.Path(__file__).resolve().parent; ART = OUT / "artifacts"; ART.mkdir(exist_ok=True)
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
SESOI = 0.05
ARMS = {
 "FULL_3X": ("FULL_RECURSIVE_META", "full"),
 "NO_MEMORY_3X": ("NO_FAILURE_MEMORY", "full"),
 "NO_DIAGNOSIS_3X": ("NO_FAILURE_DIAGNOSIS", "full"),
 "NO_DIAG_MEMORY_3X": ("FULL_RECURSIVE_META", "no_diag_memory"),
 "VERIFIED_MEMORY_3X": ("FULL_RECURSIVE_META", "verified"),
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 16), b""): h.update(c)
    return h.hexdigest()


def seeds():
    # reuse the CAIN-43 adaptive prereg seeds (fresh and disjoint from CAIN-42)
    p = REPO / "CAIN43_GENESIS_2026-12-11/CAIN43_ADAPTIVE_DISCOVERY_ENGINE/artifacts/PREREGISTRATION.json"
    return json.loads(p.read_text())["seeds"]


def _job(args):
    arm, seed = args
    from cain.ksr81r import engine as E, diagnosis as DIAG
    engine_arm, mode = ARMS[arm]
    orig = DIAG.hypothesize_missing_capability
    try:
        if mode == "verified":
            def f(features, mode2, failure_memory, memory_boost, rng):
                if failure_memory:
                    failure_memory = {k: v for k, v in failure_memory.items()
                                      if max(v.values(), default=0) >= 2}
                return orig(features, mode2, failure_memory, memory_boost, rng)
            DIAG.hypothesize_missing_capability = f
        elif mode == "no_diag_memory":
            def f(features, mode2, failure_memory, memory_boost, rng):
                res = orig(features, "no_diagnosis", failure_memory, memory_boost, rng)
                if failure_memory and memory_boost > 0:
                    counts = failure_memory.get(features["sig_key"], {})
                    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
                    res["memory_templates"] = [k for k, _ in ranked[:6]]
                    for tpl, cnt in ranked[:4]:
                        parts = tpl.split(":")
                        if parts[0] in res["kind_weights"]:
                            res["kind_weights"][parts[0]] += memory_boost * min(3.0, float(cnt))
                        if len(parts) > 1 and parts[1] in res["family_weights"]:
                            res["family_weights"][parts[1]] += memory_boost * min(3.0, float(cnt))
                return res
            DIAG.hypothesize_missing_capability = f
        r = E.run_arm_for_seed(seed, engine_arm, gens=10, base_budget=E.BASE_EVAL_BUDGET * 3)
        return {"seed": seed, "arm": arm, "summary": r["summary"], "wall_s": r["wall_s"]}
    finally:
        DIAG.hypothesize_missing_capability = orig


def run():
    ss = seeds()
    jobs = [(a, s) for s in ss for a in ARMS]
    with Pool(6) as p:
        rows = p.map(_job, jobs, chunksize=1)
    (ART / "RAW_RESULTS.json").write_text(json.dumps({"seeds": ss, "rows": rows}, indent=1) + "\n")
    print("done", len(rows))


def paired(d):
    n = len(d); m = statistics.fmean(d); sd = statistics.stdev(d) if n > 1 else 0
    se = sd / math.sqrt(n) if n else 0; t = m / se if se else 0
    p2 = math.erfc(abs(t) / math.sqrt(2)) if se else 0
    return {"n": n, "mean": round(m, 6), "sd": round(sd, 6), "p_two_sided": round(p2, 8)}


def analyse():
    raw = json.loads((ART / "RAW_RESULTS.json").read_text()); ss = raw["seeds"]
    L = {}
    for r in raw["rows"]: L.setdefault(r["arm"], {})[r["seed"]] = r
    def vec(a): return [L[a][s]["summary"]["final_all_solve_rate"] for s in ss]
    def ops(a): return statistics.mean([L[a][s]["summary"]["eval_ops_total"] for s in ss])
    out = {"schema": "cain42.cain43.factorial.results.v1", "status_line": STATUS,
           "seeds": len(ss), "arms": {a: {"solve_rate": round(statistics.fmean(vec(a)), 6),
                                          "eval_ops": round(ops(a), 1),
                                          "false_positives": sum(L[a][s]["summary"]["false_positives"] for s in ss)}
                                      for a in L},
           "contrasts": {}}
    def diff(a, b):
        d = [x - y for x, y in zip(vec(a), vec(b))]
        return paired(d)
    out["contrasts"]["memory_effect_FULL_minus_NO_MEMORY"] = diff("FULL_3X", "NO_MEMORY_3X")
    out["contrasts"]["diagnosis_effect_FULL_minus_NO_DIAGNOSIS"] = diff("FULL_3X", "NO_DIAGNOSIS_3X")
    out["contrasts"]["verified_memory_minus_FULL"] = diff("VERIFIED_MEMORY_3X", "FULL_3X")
    # interaction: (FULL - NO_MEM) - (NO_DIAG - NO_DIAG_MEM)
    inter = [(f - nm) - (nd - ndm) for f, nm, nd, ndm in
             zip(vec("FULL_3X"), vec("NO_MEMORY_3X"), vec("NO_DIAGNOSIS_3X"), vec("NO_DIAG_MEMORY_3X"))]
    out["contrasts"]["interaction"] = paired(inter)
    out["decision"] = {
        "memory_earns_place": out["contrasts"]["memory_effect_FULL_minus_NO_MEMORY"]["mean"] >= SESOI,
        "diagnosis_earns_place": out["contrasts"]["diagnosis_effect_FULL_minus_NO_DIAGNOSIS"]["mean"] >= SESOI,
        "verified_filter_improves": out["contrasts"]["verified_memory_minus_FULL"]["mean"] >= SESOI,
        "sesoi": SESOI,
        "note": ("A negative memory effect means removing memory improves performance; the memory does not "
                 "earn its place. The NO_DIAGNOSIS cell in the historical engine also removes memory; the "
                 "NO_DIAG_MEMORY cell adds it back without diagnosis, which separates the two factors."),
    }
    (ART / "FACTORIAL_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["decision"], indent=1)); print(json.dumps(out["arms"], indent=1))


if __name__ == "__main__":
    {"run": run, "analyse": analyse}[sys.argv[1]]()

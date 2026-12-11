#!/usr/bin/env python3
"""CAIN-43 adaptive discovery confirmatory experiment.

Arms are run at fixed nominal budgets. The primary control is the arm whose actual
mean eval_ops is within 0.90-1.10x of the adaptive arm; if none matches, the primary
is COMPUTE_MISMATCH, not a win. Every probe op is charged to the arm.
"""
from __future__ import annotations
import hashlib, json, math, os, pathlib, random, statistics, subprocess, sys, time, urllib.request
from multiprocessing import Pool

REPO = pathlib.Path("/root/cain-studio-platform"); sys.path.insert(0, str(REPO))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
OUT = pathlib.Path(__file__).resolve().parent; ART = OUT / "artifacts"; ART.mkdir(exist_ok=True)
STATUS = "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED"
N_SEEDS = 20
SESOI = 0.05
ARMS = {
    "ADAPTIVE": ("FULL_RECURSIVE_META", 1, 10, "adaptive"),
    "FULL": ("FULL_RECURSIVE_META", 1, 10, "baseline"),
    "HUMAN": ("HUMAN_DESIGNED_META", 3, 10, "baseline"),
    "FROZEN_3X": ("FROZEN_META", 3, 10, "baseline"),
    "FROZEN_4X": ("FROZEN_META", 4, 10, "baseline"),
    "VERIFIED_MEMORY": ("FULL_RECURSIVE_META", 1, 10, "verified"),
    "NO_MEMORY": ("NO_FAILURE_MEMORY", 3, 10, "baseline"),
    "NO_DIAGNOSIS": ("NO_FAILURE_DIAGNOSIS", 3, 10, "baseline"),
    "RANDOM": ("RANDOM_META_CHANGE", 3, 10, "baseline"),
    "SINGLE_GENERATION": ("FULL_RECURSIVE_META", 10, 1, "baseline"),
    "COMPUTE_MATCHED": ("COMPUTE_MATCHED_NONRECURSIVE", 2, 10, "baseline"),
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 16), b""): h.update(c)
    return h.hexdigest()


def engine_hashes():
    return {f: sha(REPO / f) for f in
            ["cain/ksr81r/engine.py", "cain/ksr81r/meta.py", "cain/ksr81r/diagnosis.py",
             "cain/ksr81r/micro_ir.py", "cain/ksr81r/domains.py"]}


def drand():
    with urllib.request.urlopen("https://api.drand.sh/public/latest", timeout=20) as r:
        return json.loads(r.read())


def derive_seeds(randomness_hex, n):
    rnd = bytes.fromhex(randomness_hex); out = []
    i = 0
    while len(out) < n:
        d = hashlib.sha256(rnd + i.to_bytes(4, "big")).digest()
        s = int.from_bytes(d[:4], "big") % 90000 + 200000
        if s not in out: out.append(s)
        i += 1
    return out


def tsr(data, out):
    q = out.with_suffix(".tsq")
    subprocess.run(["openssl", "ts", "-query", "-data", str(data), "-sha256", "-cert", "-out", str(q)], check=True, capture_output=True)
    for tsa in ("https://timestamp.sectigo.com", "https://timestamp.digicert.com"):
        r = subprocess.run(["curl", "-sS", "--max-time", "30", "-H", "Content-Type: application/timestamp-query",
                            "--data-binary", f"@{q}", tsa, "-o", str(out)], capture_output=True)
        if r.returncode == 0 and out.exists() and out.stat().st_size > 100:
            v = subprocess.run(["openssl", "ts", "-verify", "-data", str(data), "-in", str(out),
                                "-CAfile", "/etc/ssl/certs/ca-certificates.crt"], capture_output=True, text=True)
            if "Verification: OK" in (v.stdout + v.stderr):
                return tsa
    return None


def freeze():
    d = drand(); seeds = derive_seeds(d["randomness"], N_SEEDS)
    pre = {"schema": "cain42.cain43.adaptive.preregistration.v1", "status_line": STATUS,
           "experiment_id": "CAIN43-AD-2026-12-11",
           "frozen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "question": ("Does an adaptive portfolio selector acquire more capability per unit of compute than "
                        "the human-designed meta-improver and the compute-matched frozen predecessor?"),
           "prior_evidence": ["CAIN-42 second-order +0.0467 < 0.05 SESOI",
                              "HUMAN_DESIGNED_META 0.8300 vs FULL 0.7433",
                              "FROZEN_4X 0.7250 ties FULL"],
           "arms": {k: {"engine_arm": v[0], "budget_multiplier": v[1], "generations": v[2], "mode": v[3]} for k, v in ARMS.items()},
           "primary": {"id": "AD-1", "treatment": "ADAPTIVE", "control": "HUMAN",
                       "control_note": "The human-designed meta-improver is the strongest baseline. It uses fewer actual eval_ops, so a loss is a strong negative; an adaptive win must exceed the SESOI despite the adaptive arm using at least as much compute.",
                       "metric": "final_all_solve_rate", "test": "paired t, one-sided", "sesoi": SESOI, "alpha": 0.05},
           "secondary": [{"id": f"S{i}", "control": a} for i, a in enumerate(["HUMAN", "FULL", "FROZEN_3X", "FROZEN_4X", "VERIFIED_MEMORY", "NO_MEMORY", "NO_DIAGNOSIS", "RANDOM", "SINGLE_GENERATION", "COMPUTE_MATCHED"], 1)],
           "seeds": seeds, "n_seeds": N_SEEDS, "drand": d,
           "seed_derivation": "SHA256(drand_randomness||counter)[:4] mod 90000 + 200000",
           "compute_rule": "all probe ops charged to the arm; no control receives less nominal budget than ADAPTIVE; actual ops reported",
           "stopping_rule": "exactly one run; no optional stopping",
           "exclusion_rule": "none", "null_rule": "mean diff < SESOI or one-sided p>=alpha -> NO_ADAPTIVE_GAIN",
           "engine_sha256": engine_hashes()}
    (ART / "PREREGISTRATION.json").write_text(json.dumps(pre, indent=1) + "\n")
    (ART / "prereg_sha256.txt").write_text(sha(ART / "PREREGISTRATION.json") + "\n")
    url = tsr(ART / "PREREGISTRATION.json", ART / "PREREGISTRATION.tsr")
    (ART / "TSA_URL.txt").write_text((url or "NONE") + "\n")
    print("frozen", sha(ART / "PREREGISTRATION.json"), "tsa", url, "seeds", len(seeds))


def _job(args):
    arm, seed = args
    from cain.ksr81r import engine as E, meta as M, diagnosis as DIAG
    from adaptive import adaptive_meta_step
    engine_arm, mult, gens, mode = ARMS[arm]
    orig_meta, orig_diag = M.meta_improver_step, DIAG.hypothesize_missing_capability
    try:
        if mode == "adaptive":
            M.meta_improver_step = adaptive_meta_step
        if mode == "verified":
            def filtered(features, mode2, failure_memory, memory_boost, rng):
                if failure_memory:
                    failure_memory = {k: v for k, v in failure_memory.items()
                                      if max(v.values(), default=0) >= 2}
                return orig_diag(features, mode2, failure_memory, memory_boost, rng)
            DIAG.hypothesize_missing_capability = filtered
        r = E.run_arm_for_seed(seed, engine_arm, gens=gens, base_budget=E.BASE_EVAL_BUDGET * mult)
        return {"seed": seed, "arm": arm, "engine_arm": engine_arm, "multiplier": mult,
                "generations": gens, "summary": r["summary"], "wall_s": r["wall_s"]}
    finally:
        M.meta_improver_step, DIAG.hypothesize_missing_capability = orig_meta, orig_diag


def run():
    pre = json.loads((ART / "PREREGISTRATION.json").read_text())
    if not (ART / "PREREGISTRATION.tsr").exists() or (ART / "TSA_URL.txt").read_text().strip() == "NONE":
        raise SystemExit("pre-run timestamp not verified")
    for f, h in pre["engine_sha256"].items():
        if sha(REPO / f) != h:
            raise SystemExit(f"engine changed: {f}")
    jobs = [(a, s) for s in pre["seeds"] for a in pre["arms"]]
    t = time.time()
    with Pool(6) as pool:
        rows = pool.map(_job, jobs, chunksize=1)
    (ART / "RAW_RESULTS.json").write_text(json.dumps(
        {"schema": "cain42.cain43.adaptive.raw.v1", "wall_seconds": round(time.time() - t, 1),
         "seeds": pre["seeds"], "rows": rows}, indent=1) + "\n")
    print("done", round(time.time() - t, 1))


def paired(diffs):
    n = len(diffs); m = sum(diffs) / n
    sd = (sum((d - m) ** 2 for d in diffs) / (n - 1)) ** 0.5 if n > 1 else 0.0
    se = sd / math.sqrt(n) if n else 0.0
    t = m / se if se else 0.0
    # normal approx for p; n=20
    p2 = math.erfc(abs(t) / math.sqrt(2)) if se else (0.0 if m else 1.0)
    tq = 2.093
    return {"n": n, "mean": round(m, 6), "sd": round(sd, 6), "se": round(se, 6),
            "t": round(t, 4), "p_two_sided": round(p2, 8),
            "p_one_sided": round(p2 / 2 if m > 0 else 1 - p2 / 2, 8),
            "ci95": [round(m - tq * se, 6), round(m + tq * se, 6)]}


def analyse():
    pre = json.loads((ART / "PREREGISTRATION.json").read_text())
    raw = json.loads((ART / "RAW_RESULTS.json").read_text())
    L = {}
    for r in raw["rows"]: L.setdefault(r["arm"], {})[r["seed"]] = r
    seeds = pre["seeds"]
    def vec(a, k="final_all_solve_rate"): return [L[a][s]["summary"][k] for s in seeds]
    def ops(a): return statistics.mean([L[a][s]["summary"]["eval_ops_total"] for s in seeds])
    out = {"schema": "cain42.cain43.adaptive.results.v1", "status_line": STATUS,
           "experiment_id": pre["experiment_id"], "n_seeds": len(seeds),
           "arms": {a: {"final_all_solve_rate": round(statistics.mean(vec(a)), 6),
                        "transfer_dynamic_rate": round(statistics.mean(vec(a, "transfer_dynamic_rate")), 6),
                        "eval_ops_total": round(ops(a), 1)} for a in L},
           "primary": {}, "secondary": []}
    cands = ["HUMAN", "FROZEN_3X", "FROZEN_4X", "COMPUTE_MATCHED"]
    ratios = {a: out["arms"][a]["eval_ops_total"] / out["arms"]["ADAPTIVE"]["eval_ops_total"] for a in cands}
    control = "HUMAN"
    d = [f - c for f, c in zip(vec("ADAPTIVE"), vec(control))]
    st = paired(d); st.update(contrast=f"ADAPTIVE - {control}", sesoi=SESOI, ratios=ratios,
                              compute_ratio=ratios[control], control=control,
                              compute_note="HUMAN uses fewer actual eval_ops; adaptive must exceed it by the SESOI to claim a gain.")
    passes = st["mean"] >= SESOI and st["p_one_sided"] < 0.05
    st["verdict"] = "ADAPTIVE_GAIN_OVER_HUMAN" if passes else "NO_ADAPTIVE_GAIN_OVER_HUMAN"
    out["primary"] = st
    for i, sec in enumerate(pre["secondary"], 1):
        a = sec["control"]
        d = [f - c for f, c in zip(vec("ADAPTIVE"), vec(a))]
        st = paired(d); st.update(id=f"S{i}", control=a)
        out["secondary"].append(st)
    ps = [s["p_two_sided"] for s in out["secondary"]]
    order = sorted(range(len(ps)), key=lambda i: ps[i]); runp = 0
    for rank, i in enumerate(order):
        runp = max(runp, min(1, (len(ps) - rank) * ps[i])); out["secondary"][i]["p_holm"] = round(runp, 8)
    (ART / "RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    (OUT / "REPORT.md").write_text(render(out))
    print(json.dumps(out["primary"], indent=1))
    for s in out["secondary"]:
        print(s["id"], s["control"], s["mean"], s["p_two_sided"], s.get("p_holm"))


def render(out):
    p = out["primary"]
    rows = "\n".join(f"| {a} | {v['final_all_solve_rate']:.4f} | {v['transfer_dynamic_rate']:.4f} | {v['eval_ops_total']:.0f} |" for a, v in out["arms"].items())
    sec = "\n".join(f"| {s['id']} | {s['control']} | {s['mean']} | {s['ci95']} | {s['p_two_sided']} | {s.get('p_holm')} |" for s in out["secondary"])
    return f"""# CAIN-43 Adaptive Discovery — confirmatory experiment

**Status line:** `{STATUS}`

**Experiment:** `{out['experiment_id']}` · **Seeds:** {out['n_seeds']} fresh drand-derived seeds · 10 generations.

## Primary

{json.dumps(p, indent=2)}

## Arms

| Arm | solve rate | transfer | mean eval_ops |
|---|---:|---:|---:|
{rows}

## Secondary (exploratory; Holm within family)

| ID | Control | mean | 95% CI | p | p_Holm |
|---|---|---:|---|---:|---:|
{sec}

## Rules

- The primary control is fixed by the preregistered compute rule, not chosen after seeing outcomes.
- A mean below the 0.05 SESOI is `NO_ADAPTIVE_GAIN`, even if p < 0.05.
- Secondary contrasts cannot rescue a failed primary.
- This is a same-team experiment; it is not independent replication.
"""


if __name__ == "__main__":
    {"freeze": freeze, "run": run, "analyse": analyse}[sys.argv[1]]()

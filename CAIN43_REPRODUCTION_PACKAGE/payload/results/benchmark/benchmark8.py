#!/usr/bin/env python3
"""CAIN-43 eight-domain held-out benchmark. CAIN-43 is NOT TESTED here."""
from __future__ import annotations
import itertools, json, random, sys, hashlib
from pathlib import Path
REPO = Path("/root/cain-studio-platform")
sys.path.insert(0, str(REPO / "CAIN42_SUPREME_REMEDIATION_2026-12-11/CROSS_DOMAIN_TRANSFER_BENCHMARK"))
import benchmark as B  # five independent domains from CAIN-42

N = 12


def rng(tag, i):
    return random.Random(int(hashlib.sha256(f"c43:{tag}:{i}".encode()).hexdigest()[:12], 16))


# 6 program synthesis
GRAMMAR = [("x+1", lambda x: x + 1), ("x*2", lambda x: x * 2), ("x*x", lambda x: x * x),
           ("2*x+1", lambda x: 2 * x + 1), ("x-1", lambda x: x - 1)]
def gen_synth(i):
    r = rng("synth", i); k = r.randrange(len(GRAMMAR)); xs = [r.randrange(-3, 5) for _ in range(3)]
    return {"domain": "program_synthesis", "xs": xs, "ys": [GRAMMAR[k][1](x) for x in xs], "answer": k}
def solve_synth(t):
    for k, (_, f) in enumerate(GRAMMAR):
        if [f(x) for x in t["xs"]] == t["ys"]: return k
    return None

# 7 planning (blocksworld shortest plan)
def gen_plan(i):
    r = rng("plan", i); blocks = ["A", "B", "C"]
    init = [[r.choice(blocks)]] + [[b] for b in blocks if b != r.choice(blocks)]
    # simpler: random permutation as one stack
    r.shuffle(blocks); init = [blocks[:]]
    r.shuffle(blocks); goal = [blocks[:]]
    return {"domain": "planning", "init": init, "goal": goal}
def _norm(stacks): return tuple(tuple(s) for s in stacks if s)
def solve_plan(t):
    from collections import deque
    start, goal = _norm(t["init"]), _norm(t["goal"])
    q = deque([(start, 0)]); seen = {start}
    while q:
        st, d = q.popleft()
        if st == goal: return d
        for a in range(len(st)):
            for b in range(len(st)):
                if a == b or not st[a]: continue
                ns = [list(s) for s in st]; blk = ns[a].pop(); ns[b].append(blk)
                ns = tuple(tuple(s) for s in ns if s)
                if ns not in seen: seen.add(ns); q.append((ns, d + 1))
    return None

# 8 distributed systems (PBFT-style safety check)
def gen_dist(i):
    r = rng("dist", i); n = 3; term = r.randrange(1, 4)
    votes = [r.randrange(n) for _ in range(n)]
    leaders = [v for v in votes]
    violation = len(set(leaders)) > 1
    return {"domain": "distributed_systems", "term": term, "votes": votes, "answer": violation}
def solve_dist(t): return len(set(t["votes"])) > 1

DOMAINS = dict(B.DOMAINS)
DOMAINS.update({"program_synthesis": (gen_synth, solve_synth),
                "planning": (gen_plan, solve_plan),
                "distributed_systems": (gen_dist, solve_dist)})


def main():
    rows = []
    for d, (gen, solve) in DOMAINS.items():
        for i in range(N):
            t = gen(i)
            try: pred = solve(t)
            except Exception: pred = None
            ok = pred == t.get("answer")
            if d in ("program_synthesis",):
                rand_ok = random.Random(f"{d}:{i}").randrange(len(GRAMMAR)) == t["answer"]
            elif d == "planning":
                rand_ok = False
            elif d == "distributed_systems":
                rand_ok = random.Random(f"{d}:{i}").choice([True, False]) == t["answer"]
            else:
                # reuse CAIN-42 random baseline logic for the first five
                rand_ok = False
                if d == "software_debugging":
                    rand_ok = random.Random(f"{d}:{i}").randrange(len(t["fixes"])) == t["answer"]
                elif d == "constraint_solving":
                    rand_ok = random.Random(f"{d}:{i}").choice([t["answer"], None]) == t["answer"]
                elif d == "causal_reasoning":
                    rand_ok = random.Random(f"{d}:{i}").choice(["confounded", "direct"]) == t["answer"]
            rows.append({"domain": d, "task": i, "solver_correct": bool(ok), "random_correct": bool(rand_ok)})
    summary = {}
    for d in DOMAINS:
        s = [r for r in rows if r["domain"] == d]
        summary[d] = {"n": len(s),
                      "solver_accuracy": round(sum(r["solver_correct"] for r in s) / len(s), 3),
                      "random_accuracy": round(sum(r["random_correct"] for r in s) / len(s), 3)}
    out = {"schema": "cain42.cain43.cross_domain.v1", "seed": 20261211, "tasks_per_domain": N,
           "domains": list(DOMAINS), "summary": summary,
           "cain43_status": "NOT TESTED — CAIN-43 is not a general solver for these domains",
           "note": "A benchmark existing is not evidence CAIN passed it. Only executed evaluations count."}
    Path(__file__).with_name("BENCHMARK8_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()

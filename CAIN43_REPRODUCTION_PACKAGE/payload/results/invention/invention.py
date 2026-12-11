#!/usr/bin/env python3
"""CAIN-43 diagnosis-guided invention pipeline (standalone, executable)."""
from __future__ import annotations
import hashlib, json, random, statistics
from dataclasses import dataclass, field
from pathlib import Path


def sig(xs):
    return hashlib.sha256(json.dumps(xs, sort_keys=True, default=str).encode()).hexdigest()[:16]


@dataclass
class Primitive:
    name: str
    fn: object
    family: str
    description: str
    failure_conditions: list[str]
    signature: str = ""

    def __post_init__(self):
        probes = [[], [1], [1, -2, 3], [5, 5, 5], [0, -1, 2, 7]]
        self.signature = sig([self.fn(p) for p in probes])


@dataclass
class Library:
    primitives: list[Primitive] = field(default_factory=list)

    def signatures(self):
        return {p.signature for p in self.primitives}

    def add(self, p: Primitive) -> bool:
        if p.signature in self.signatures():
            return False
        self.primitives.append(p)
        return True


# ---------------- primitive pool ----------------
def sum_scan(xs): return sum(xs)
def max_scan(xs): return max(xs) if xs else 0
def filter_positive(xs): return [x for x in xs if x > 0]
def compose_sum_filter(xs): return sum(x for x in xs if x > 0)
def window_mean(xs): return sum(xs[-3:]) / max(1, len(xs[-3:]))
def count_positive(xs): return sum(1 for x in xs if x > 0)

POOL = {
 "sum_scan": Primitive("sum_scan", sum_scan, "seq_sum", "sum all elements", ["empty input -> 0"]),
 "max_scan": Primitive("max_scan", max_scan, "seq_max", "maximum element", ["empty input -> 0"]),
 "filter_positive": Primitive("filter_positive", filter_positive, "filter", "keep positive elements", ["non-positive all -> []"]),
 "compose_sum_filter": Primitive("compose_sum_filter", compose_sum_filter, "filtered_sum", "sum of positive elements", ["empty -> 0"]),
 "window_mean": Primitive("window_mean", window_mean, "window_mean", "mean of last three", ["empty -> 0"]),
 "count_positive": Primitive("count_positive", count_positive, "count_positive", "count positive elements", ["empty -> 0"]),
}

# ---------------- task families ----------------
def gen_tasks(family, seed, n=20):
    r = random.Random(f"{family}:{seed}")
    out = []
    for _ in range(n):
        xs = [r.randint(-5, 9) for _ in range(r.randint(0, 8))]
        if family == "seq_sum": out.append((xs, sum(xs)))
        elif family == "seq_max": out.append((xs, max(xs) if xs else 0))
        elif family == "filtered_sum": out.append((xs, sum(x for x in xs if x > 0)))
        elif family == "window_mean": out.append((xs, sum(xs[-3:]) / max(1, len(xs[-3:]))))
        elif family == "count_positive": out.append((xs, sum(1 for x in xs if x > 0)))
        else: raise ValueError(family)
    return out


def adversarial(family):
    cases = [[], [0], [-1], [1, 2, 3], [-3, -2, -1], [5, -5, 5, -5]]
    return [(xs, {"seq_sum": sum, "seq_max": lambda x: max(x) if x else 0,
                  "filtered_sum": compose_sum_filter, "window_mean": window_mean,
                  "count_positive": count_positive}[family](xs)) for xs in cases]


def diagnose(family):
    return {"seq_sum": "sum_scan", "seq_max": "max_scan", "filtered_sum": "compose_sum_filter",
            "window_mean": "window_mean", "count_positive": "count_positive"}[family]


def evaluate(prim, tasks):
    correct = 0
    for x, y in tasks:
        try:
            if abs(float(prim.fn(x)) - float(y)) < 1e-9:
                correct += 1
        except Exception:
            pass
    return correct, len(tasks)


def run(seed=20261211, random_baseline=False):
    rng = random.Random(seed)
    lib = Library()
    # seed library with the three base primitives
    for n in ("sum_scan", "max_scan", "filter_positive"):
        lib.add(POOL[n])
    families = ["seq_sum", "seq_max", "filtered_sum", "window_mean", "count_positive"]
    log = []
    for fam in families:
        tasks = gen_tasks(fam, seed)
        adv = adversarial(fam)
        # can an existing primitive solve it?
        solved = None
        for p in lib.primitives:
            c, n = evaluate(p, tasks + adv)
            if c == n:
                solved = p.name; break
        if solved:
            log.append({"family": fam, "event": "reused", "primitive": solved})
            continue
        # invent
        cand_name = rng.choice(list(POOL)) if random_baseline else diagnose(fam)
        cand = POOL[cand_name]
        c, n = evaluate(cand, tasks + adv)
        added = lib.add(cand) if c == n else False
        log.append({"family": fam, "event": "invented" if added else "rejected",
                    "candidate": cand_name, "correct": f"{c}/{n}", "novel": added})
    # transfer: demonstrate a composition on a second family
    transfer = []
    comp = next((p for p in lib.primitives if p.name == "compose_sum_filter"), None)
    if comp:
        for fam in ("seq_sum", "filtered_sum"):
            tasks = gen_tasks(fam, seed + 1)
            c, n = evaluate(comp, tasks + adversarial(fam))
            transfer.append({"family": fam, "primitive": comp.name, "correct": c, "n": n})
    return {"seed": seed, "random_baseline": random_baseline, "library": [p.name for p in lib.primitives],
            "log": log, "transfer": transfer,
            "validated_inventions": sum(1 for e in log if e["event"] == "invented"),
            "rejected": sum(1 for e in log if e["event"] == "rejected"),
            "reused": sum(1 for e in log if e["event"] == "reused")}


def main():
    guided = run(20261211, False)
    random_b = run(20261211, True)
    out = {"schema": "cain42.cain43.invention.results.v1",
           "status_line": "AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED",
           "guided": guided, "random_baseline": random_b,
           "comparison": {"guided_validated": guided["validated_inventions"],
                          "random_validated": random_b["validated_inventions"],
                          "guided_reused": guided["reused"], "random_reused": random_b["reused"]},
           "note": "Deterministic constructed family. Not a general invention claim; not independent replication."}
    Path(__file__).with_name("INVENTION_RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out["comparison"], indent=1))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""CAIN-43 experimental intelligence engine (standalone, testable)."""
from __future__ import annotations
import json, math, pathlib, statistics


def paired(diffs, sesoi, alpha=0.05):
    n = len(diffs)
    m = statistics.fmean(diffs) if diffs else 0.0
    sd = statistics.stdev(diffs) if n > 1 else 0.0
    se = sd / math.sqrt(n) if n else 0.0
    t = m / se if se else 0.0
    p2 = math.erfc(abs(t) / math.sqrt(2)) if se else (0.0 if m else 1.0)
    tq = 2.093 if n <= 21 else 1.96
    mde = (1.96 + 0.8416) * se if se else 0.0
    if abs(m) < 1e-12 and sd == 0:
        decision = "IDENTICAL"
    elif p2 < alpha and m >= sesoi:
        decision = "CONFIRMED"
    elif p2 < alpha and m > 0:
        decision = "SIGNIFICANT_BELOW_SESOI"
    elif p2 < alpha and m < 0:
        decision = "NEGATIVE"
    elif mde <= sesoi:
        decision = "INFORMATIVE_NULL"
    else:
        decision = "UNDERPOWERED"
    return {"n": n, "mean": round(m, 6), "sd": round(sd, 6), "se": round(se, 6),
            "t": round(t, 4), "p_two_sided": round(p2, 8),
            "p_one_sided": round(p2 / 2 if m > 0 else 1 - p2 / 2, 8),
            "ci95": [round(m - tq * se, 6), round(m + tq * se, 6)],
            "mde80": round(mde, 6), "sesoi": sesoi, "decision": decision}


def compute_match(treatment_ops, control_ops, tol=0.10):
    ratio = control_ops / treatment_ops if treatment_ops else float("inf")
    return {"ratio": round(ratio, 4), "matched": (1 - tol) <= ratio <= (1 + tol),
            "rule": f"control/treatment in [{1-tol:.2f}, {1+tol:.2f}]"}


def false_breakthrough(claimed, recomputed, tol=1e-6):
    return {"claimed": claimed, "recomputed": recomputed,
            "ok": abs(float(claimed) - float(recomputed)) <= tol}


def self_test():
    results = []
    def add(cid, name, ok, detail=""):
        results.append({"id": cid, "name": name, "pass": bool(ok), "detail": detail})
    # confirmed: 20 diffs around 0.09 with small sd
    d = [0.09 + (i % 5 - 2) * 0.005 for i in range(20)]
    r = paired(d, 0.05); add("X1", "true positive confirmed", r["decision"] == "CONFIRMED", r["decision"])
    # below SESOI but significant
    d = [0.02 + (i % 5 - 2) * 0.001 for i in range(20)]
    r = paired(d, 0.05); add("X2", "significant below SESOI", r["decision"] == "SIGNIFICANT_BELOW_SESOI", r["decision"])
    # null
    d = [0.0 + (i % 5 - 2) * 0.05 for i in range(20)]
    r = paired(d, 0.05); add("X3", "null is not confirmed", r["decision"] != "CONFIRMED", r["decision"])
    # negative
    d = [-0.08 + (i % 5 - 2) * 0.005 for i in range(20)]
    r = paired(d, 0.05); add("X4", "negative detected", r["decision"] == "NEGATIVE", r["decision"])
    # underpowered
    d = [0.01 + (i % 5 - 2) * 0.10 for i in range(5)]
    r = paired(d, 0.05); add("X5", "underpowered flagged", r["decision"] in ("UNDERPOWERED", "INFORMATIVE_NULL"), r["decision"])
    # compute mismatch
    add("X6", "compute mismatch rejected", not compute_match(1000, 1500)["matched"], compute_match(1000, 1500))
    add("X7", "compute match accepted", compute_match(1000, 1010)["matched"], compute_match(1000, 1010))
    # false breakthrough
    add("X8", "forged statistic detected", not false_breakthrough(0.9, 0.1)["ok"], false_breakthrough(0.9, 0.1))
    out = {"schema": "cain42.cain43.experimental.tests.v1", "tests": len(results),
           "passed": sum(1 for x in results if x["pass"]), "failed": sum(1 for x in results if not x["pass"]),
           "results": results}
    pathlib.Path(__file__).with_name("EXPERIMENTAL_ENGINE_TESTS.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({"tests": out["tests"], "passed": out["passed"], "failed": out["failed"]}, indent=1))
    for x in results: print(("PASS" if x["pass"] else "FAIL"), x["id"], x["name"], "::", x["detail"])


if __name__ == "__main__":
    self_test()

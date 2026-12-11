# CAIN-43 Evidence-Weighted Memory

`memory.py` implements five categories (verified knowledge, verified failure,
provisional hypothesis, transferred capability, retired mechanism) with
provenance, confidence, scope, cost, failure conditions and expiry. Run
`python3 memory.py` — **8/8 tests pass**.

`run_factorial.py` runs a 3× budget factorial on the frozen KSR-81R engine:
FULL, no-memory, no-diagnosis, no-diagnosis+memory, verified-only memory. The
result is in `artifacts/FACTORIAL_RESULTS.json`. A memory mechanism must earn
its place; a negative effect is preserved.

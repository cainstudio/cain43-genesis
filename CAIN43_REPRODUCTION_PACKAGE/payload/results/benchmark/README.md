# CAIN-43 Eight-Domain Benchmark

Eight independent generators: formal math, algorithm design, software debugging,
constraint solving, causal reasoning, program synthesis, planning, distributed
systems. Run `python3 benchmark8.py`.

`BENCHMARK8_RESULTS.json` reports a domain solver and a random baseline. CAIN-43
is **NOT TESTED** on these domains; it is not a general solver. The causal rule
scores 0.583 < random 0.667; planning scores 0.75. Both are preserved baseline
failures. A benchmark existing is not evidence CAIN passed it.

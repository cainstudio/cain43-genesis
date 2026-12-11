# CAIN-43 Genesis — Independent Reproduction Package

**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`

This package contains the frozen code, results, preregistration, raw data and
checklists for the CAIN-43 adaptive discovery experiment, the memory factorial,
the invention pipeline, the experimental engine and the 8-domain benchmark.

Run:

```bash
python3 run_reproduction.py
```

Expected: **MATCH** on all checks, including:

- ADAPTIVE loses to HUMAN (−0.0517) and beats FROZEN_3X (+0.0617);
- memory and diagnosis do not earn their place at matched compute;
- guided invention 3 vs random 1;
- experimental engine 8/8; memory tests 8/8;
- 8-domain benchmark present;
- L1 pass, L2–L4 fail;
- security partial and not deployed.

## What this proves

- The published results match the code and the preregistered analysis.
- The negative results are reproducible by the same team.

## What this does not prove

- Independent replication.
- External security review.
- AGI, general RSI or Level E.
- General transfer.

## Independence requirements

No employment, equity, contract, advisory, co-authorship, payment or close
personal relationship with CAIN-42/CAIN-43 or FIRME AI CORPORATION. Publish a
signed COI, your own key, exact commits, raw logs, a signed report and what you
did not verify. A download is not independence.

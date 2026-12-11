# CAIN-43 Adaptive Discovery — confirmatory experiment

**Status line:** `AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED`

**Experiment:** `CAIN43-AD-2026-12-11` · **Seeds:** 20 fresh drand-derived seeds · 10 generations.

## Primary

{
  "n": 20,
  "mean": -0.051667,
  "sd": 0.050117,
  "se": 0.011206,
  "t": -4.6104,
  "p_two_sided": 4.02e-06,
  "p_one_sided": 0.99999799,
  "ci95": [
    -0.075122,
    -0.028212
  ],
  "contrast": "ADAPTIVE - HUMAN",
  "sesoi": 0.05,
  "ratios": {
    "HUMAN": 0.3528738006271476,
    "FROZEN_3X": 1.0138573333082974,
    "FROZEN_4X": 1.1915804495183733,
    "COMPUTE_MATCHED": 1.7644403552584638
  },
  "compute_ratio": 0.3528738006271476,
  "control": "HUMAN",
  "compute_note": "HUMAN uses fewer actual eval_ops; adaptive must exceed it by the SESOI to claim a gain.",
  "verdict": "NO_ADAPTIVE_GAIN_OVER_HUMAN"
}

## Arms

| Arm | solve rate | transfer | mean eval_ops |
|---|---:|---:|---:|
| ADAPTIVE | 0.7583 | 0.6150 | 26628 |
| FULL | 0.7550 | 0.5900 | 27808 |
| HUMAN | 0.8100 | 0.7050 | 9396 |
| FROZEN_3X | 0.6967 | 0.5300 | 26998 |
| FROZEN_4X | 0.7333 | 0.5750 | 31730 |
| VERIFIED_MEMORY | 0.7617 | 0.5900 | 27882 |
| NO_MEMORY | 0.7933 | 0.6850 | 48588 |
| NO_DIAGNOSIS | 0.7883 | 0.6650 | 59976 |
| RANDOM | 0.7733 | 0.6000 | 21552 |
| SINGLE_GENERATION | 0.7333 | 0.6600 | 15954 |
| COMPUTE_MATCHED | 0.5267 | 0.5700 | 46984 |

## Secondary (exploratory; Holm within family)

| ID | Control | mean | 95% CI | p | p_Holm |
|---|---|---:|---|---:|---:|
| S1 | HUMAN | -0.051667 | [-0.075122, -0.028212] | 4.02e-06 | 3.618e-05 |
| S2 | FULL | 0.003333 | [-0.019806, 0.026472] | 0.7630246 | 1 |
| S3 | FROZEN_3X | 0.061667 | [0.027236, 0.096097] | 0.00017779 | 0.00142232 |
| S4 | FROZEN_4X | 0.025 | [0.003601, 0.046399] | 0.01447704 | 0.08686224 |
| S5 | VERIFIED_MEMORY | -0.003333 | [-0.027554, 0.020887] | 0.77331294 | 1 |
| S6 | NO_MEMORY | -0.035 | [-0.056755, -0.013245] | 0.00075925 | 0.00531475 |
| S7 | NO_DIAGNOSIS | -0.03 | [-0.058587, -0.001413] | 0.02805879 | 0.11223516 |
| S8 | RANDOM | -0.015 | [-0.038995, 0.008995] | 0.19073877 | 0.57221631 |
| S9 | SINGLE_GENERATION | 0.025 | [0.003601, 0.046399] | 0.01447704 | 0.08686224 |
| S10 | COMPUTE_MATCHED | 0.231667 | [0.19868, 0.264653] | 0.0 | 0 |

## Rules

- The primary control is fixed by the preregistered compute rule, not chosen after seeing outcomes.
- A mean below the 0.05 SESOI is `NO_ADAPTIVE_GAIN`, even if p < 0.05.
- Secondary contrasts cannot rescue a failed primary.
- This is a same-team experiment; it is not independent replication.

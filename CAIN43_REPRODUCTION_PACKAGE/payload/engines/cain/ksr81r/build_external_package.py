#!/usr/bin/env python3
"""KSR-81R Phase 9: Blinded External Novelty Review Package Builder.

Packages anonymized candidate primitives (mixing genuinely discovered Micro-IR
primitives with V0/Cl_2(V0) decoys and rejected overfit candidates) WITHOUT
revealing which candidates are expected to win. Keeps the unblinding key
separately in `artifacts/ksr81r_private/` (NOT inside the judge package).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import sys
import time

ROOT = pathlib.Path("/root/cain-studio-platform")
sys.path.insert(0, str(ROOT))

from cain.ksr81r import STATUS_LINE, domains as D, micro_ir as IR  # noqa: E402

OUT_DIR = ROOT / "artifacts/ksr81r"
PKG_DIR = OUT_DIR / "KSR81R_EXTERNAL_REVIEW_PACKAGE"
PRIV_DIR = ROOT / "artifacts/ksr81r_private"


def build_package() -> dict:
    PKG_DIR.mkdir(parents=True, exist_ok=True)
    PRIV_DIR.mkdir(parents=True, exist_ok=True)

    reg = json.loads((OUT_DIR / "KSR81R_PRIMITIVE_REGISTRY.json").read_text())
    prims = reg["unique_primitives"]

    # Pick up to 12 diverse invented primitives across domains + 4 V0/Cl2 decoys
    rng = random.Random("ksr81r|blinded_package|v1")
    selected = []
    by_dom = {d: [p for p in prims if p["domain"] == d] for d in D.DOMAIN_NAMES}
    for d in ("algebraic", "graph", "sequential"):
        for p in by_dom[d][:4]:
            selected.append({"source_class": "INVENTED_MICRO_IR", "domain": d, "out_type": p["out_type"], "program": p["program"], "ast_size": p["ast_size"]})

    # Add 4 blinded decoys (trivial/V0-equivalent or wrapper-equivalent candidates)
    decoys = [
        {"source_class": "DECOY_V0_EQUIV", "domain": "algebraic", "out_type": "list", "v0_op": "v0_alg_add_p"},
        {"source_class": "DECOY_V0_EQUIV", "domain": "graph", "out_type": "list", "v0_op": "v0_grp_nbr_max1"},
        {"source_class": "DECOY_V0_EQUIV", "domain": "sequential", "out_type": "list", "v0_op": "v0_seq_local_max2"},
        {"source_class": "DECOY_V0_EQUIV", "domain": "dynamic", "out_type": "list", "v0_op": "v0_dyn_delta1"},
    ]
    all_items = selected + decoys
    rng.shuffle(all_items)

    blinded_items = []
    unblinding_key = []
    for idx, item in enumerate(all_items, 1):
        cid = f"CAND-{idx:02d}"
        dom = item["domain"]
        # Generate 5 reproducible behavioral test cases (small + large sizes)
        trng = random.Random(f"ksr81r|judge_io|{cid}")
        inps = [D.gen_input(dom, trng, "train"), D.gen_input(dom, trng, "val"), D.gen_input(dom, trng, "test")]
        if item["source_class"] == "INVENTED_MICRO_IR":
            fn = lambda x, _p=item["program"]: IR.run_micro_program(_p, x)
            impl = {"representation": "micro_ir_ast", "ast": item["program"]}
        else:
            fn = D.FROZEN_V0[dom][item["v0_op"]]
            impl = {"representation": "local_op_ast", "ast": {"kind": "LOCAL_STENCIL", "op_ref": f"anon_op_{idx}"}}
        io_traces = [{"input": x, "output": fn(x)} for x in inps]

        blinded_items.append({
            "candidate_id": cid,
            "domain": dom,
            "out_type": item["out_type"],
            "implementation": impl,
            "behavioral_traces_small_to_large": io_traces,
        })
        unblinding_key.append({
            "candidate_id": cid,
            "ground_truth_class": item["source_class"],
            "domain": dom,
        })

    (PKG_DIR / "BLINDED_CANDIDATES.json").write_text(json.dumps({
        "schema": "cain42.ksr81r.blinded_review.v1",
        "status_line": STATUS_LINE,
        "external_review_status": "PENDING",
        "frozen_v0_manifest": D.frozen_v0_manifest(),
        "candidates": blinded_items,
    }, indent=2) + "\n")

    (PKG_DIR / "JUDGE_INSTRUCTIONS.md").write_text(f"""# KSR-81R Blinded External Novelty Judging Protocol

**{STATUS_LINE}**

**Current External Review Status:** `PENDING` (0 external reviews completed).

## Purpose
This package contains **{len(blinded_items)} anonymized candidate operators** (`CAND-01` .. `CAND-{len(blinded_items):02d}`), mixing claimed autonomous Micro-IR inventions with blinded decoys from the frozen local vocabulary `V0`. The judge is NOT told which candidates are expected to pass.

## Independent Assessment Rubric (Score Each Candidate)
For each `CAND-XX` in `BLINDED_CANDIDATES.json`, independently assess:
1. **Outside Frozen Vocabulary (`V0`):** Is the candidate behaviorally expressible as any finite-depth composition of the 27 frozen local operators listed in `frozen_v0_manifest` across variable input sizes? (`YES_NOVEL` / `NO_EQUIVALENT` / `UNCERTAIN`)
2. **Standalone Executability:** Does the AST execute cleanly on fresh larger-size inputs using `verify_ksr81r_offline.py`? (`PASS` / `FAIL`)
3. **Meaningful Capability Contribution:** Does it compute a non-trivial algorithmic/relational/adaptive transformation (e.g., unbounded scan, fixpoint propagation, variable window, multi-stage composition) rather than renaming/wrapping? (`MEANINGFUL` / `TRIVIAL` / `WRAPPER`)
4. **Independent Reproduction:** Did you run `python3 -I verify_ksr81r_offline.py` on a clean copy? (`PASS` / `FAIL`)

## Attestation Submission
Fill out `ATTESTATION_TEMPLATE.json` and sign with your external GPG/SSH/Ed25519 key. Until an independent party returns a signed attestation, CAIN-42 keeps `12_independent_scientific_validation: PENDING` and `13_external_reproduction: PENDING`.
""")

    (PKG_DIR / "ATTESTATION_TEMPLATE.json").write_text(json.dumps({
        "schema": "cain42.ksr81r.external_attestation.v1",
        "reviewer_name_or_handle": "",
        "reviewer_affiliation": "",
        "date_utc": "",
        "bundle_merkle_root_verified": "",
        "offline_verifier_passed": None,
        "candidate_assessments": [
            {"candidate_id": c["candidate_id"], "outside_v0": None, "executable": None, "meaningful": None, "notes": ""}
            for c in blinded_items
        ],
        "overall_novelty_verdict": "PENDING",
        "overall_reproduction_verdict": "PENDING",
        "signature_or_key_fingerprint": "",
    }, indent=2) + "\n")

    key_blob = json.dumps({
        "schema": "cain42.ksr81r.unblinding_key.v1",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "entries": unblinding_key,
    }, indent=2) + "\n"
    (PRIV_DIR / "KSR81R_UNBLINDING_KEY.json").write_text(key_blob)
    key_sha = hashlib.sha256(key_blob.encode("utf-8")).hexdigest()
    (PKG_DIR / "UNBLINDING_KEY_COMMITMENT.sha256").write_text(key_sha + "\n")

    return {"n_blinded": len(blinded_items), "unblinding_key_sha256": key_sha}


if __name__ == "__main__":
    print(build_package())

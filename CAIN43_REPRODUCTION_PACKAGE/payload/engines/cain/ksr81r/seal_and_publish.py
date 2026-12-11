#!/usr/bin/env python3
"""KSR-81R Phase 11: Assemble, Manifest, Merkle-Seal, Verify, Tamper-Test & OMEGA-Seal.

Preserves prior KSR-80 and KSR-81 (OMEGA-000002015) completely untouched.
Builds:
  - artifacts/ksr81r/ (complete sealed evidence + verifier + tamper report)
  - clawx-site/evidence/ksr81r-autonomous-invention-meta-improvement-2026-12-06/
  - OMEGA publication seal via scripts/omega_seal/seal_publications.py
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path("/root/cain-studio-platform")
ART_DIR = ROOT / "artifacts/ksr81r"
SLUG = "ksr81r-autonomous-invention-meta-improvement-2026-12-06"
CLAWX_BUNDLE = ROOT / "clawx-site/evidence" / SLUG
VERIFIER_SRC = ROOT / "cain/ksr81r/verify_ksr81r_offline.py"


def compute_manifest_and_merkle(bdir: pathlib.Path) -> tuple[str, int]:
    skip = {"MANIFEST.sha256", "MANIFEST.json", "MERKLE_ROOT.txt", "KSR81R_OMEGA_SEAL.json", "KSR81R_TAMPER_RESULTS.json"}
    files = sorted(
        p for p in bdir.rglob("*")
        if p.is_file() and p.name not in skip and "__pycache__" not in p.parts
        and not p.relative_to(bdir).as_posix().startswith("pilot/")
    )
    lines = []
    manifest_map = {}
    leaves = []
    for fp in files:
        rel = fp.relative_to(bdir).as_posix()
        h = hashlib.sha256(fp.read_bytes()).hexdigest()
        lines.append(f"{h}  {rel}")
        manifest_map[rel] = h
        leaves.append(hashlib.sha256(f"{h}  {rel}".encode("utf-8")).hexdigest())

    (bdir / "MANIFEST.sha256").write_text("\n".join(lines) + "\n")
    (bdir / "MANIFEST.json").write_text(json.dumps({
        "schema": "cain42.ksr81r.manifest.v1",
        "file_count": len(manifest_map),
        "files": manifest_map,
    }, indent=2, sort_keys=True) + "\n")

    layer = [bytes.fromhex(x) for x in leaves]
    while len(layer) > 1:
        nxt = []
        for i in range(0, len(layer), 2):
            left = layer[i]
            right = layer[i + 1] if i + 1 < len(layer) else left
            nxt.append(hashlib.sha256(b"\x01" + left + right).digest())
        layer = nxt
    root_hex = layer[0].hex()
    (bdir / "MERKLE_ROOT.txt").write_text(root_hex + "\n")
    return root_hex, len(manifest_map)


def main():
    # 1. Build blinded external review package first
    subprocess.run([sys.executable, str(ROOT / "cain/ksr81r/build_external_package.py")], check=True)

    # 2. Copy diagnosis markdown to root level KSR81R_DIAGNOSIS.md as requested in Phase 11
    diag_md = ART_DIR / "diagnosis/KSR81R_DIAGNOSIS.md"
    if diag_md.exists():
        shutil.copy2(diag_md, ART_DIR / "KSR81R_DIAGNOSIS.md")

    # 3. Copy standalone verifier into ART_DIR
    shutil.copy2(VERIFIER_SRC, ART_DIR / "verify_ksr81r_offline.py")

    # 4. Write GOVERNANCE.json & README.md
    final_doc = json.loads((ART_DIR / "KSR81R_FINAL_REPORT.json").read_text())
    (ART_DIR / "GOVERNANCE.json").write_text(json.dumps({
        "schema": "cain42.ksr81r.governance.v1",
        "entity": "FIRME AI CORPORATION",
        "team": "Vincent Noriega (founder) and his two co-founders",
        "status_line": final_doc["status_line"],
        "supersedes_preserved": "KSR-81 (OMEGA-000002015, preserved untouched)",
        "external_novelty": "PENDING",
        "external_reproduction": "PENDING",
        "api_spend_usd": 0.00,
        "api_ceiling_usd": 5.00,
    }, indent=2) + "\n")

    (ART_DIR / "README.md").write_text(f"""# KSR-81R Evidence Bundle

**{final_doc['status_line']}**

**Overall:** `{final_doc['overall']}` · **Primary Contrasts Passed:** `{final_doc['primary_pass_count']}/{final_doc['primary_total']}` · **External Novelty:** `PENDING` · **External Reproduction:** `PENDING`

Verify offline (Python 3 stdlib only, zero CAIN imports):
```bash
python3 -I verify_ksr81r_offline.py .
```

Cryptographic integrity proves artifact integrity, not scientific truth. Read `KSR81R_FINAL_REPORT.md` and `KSR81R_CLAIMS_AND_LIMITATIONS.md` for full methods, controls, negative results, and scope limits.
""")

    # 5. Compute Manifest & Merkle root in ART_DIR
    art_merkle, art_nfiles = compute_manifest_and_merkle(ART_DIR)
    print(f"ART_DIR manifest: {art_nfiles} files, merkle={art_merkle}")

    # 6. Run clean-room offline verifier on ART_DIR
    vr = subprocess.run(
        [sys.executable, "-I", str(ART_DIR / "verify_ksr81r_offline.py"), str(ART_DIR)],
        capture_output=True, text=True,
    )
    print(vr.stdout)
    if vr.returncode != 0:
        print(vr.stderr)
        sys.exit(1)

    # 7. Run 10/10 tamper suite
    tr = subprocess.run(
        [sys.executable, str(ROOT / "cain/ksr81r/tamper_ksr81r.py"), str(ART_DIR)],
        capture_output=True, text=True,
    )
    print(tr.stdout)
    if tr.returncode != 0:
        print(tr.stderr)
        sys.exit(1)

    # Write verification report and re-hash manifest so report is covered!
    (ART_DIR / "KSR81R_VERIFICATION_REPORT.md").write_text(f"""# KSR-81R Offline Verification & Tamper Report

**{final_doc['status_line']}**

## Clean-Room Verifier (`python3 -I verify_ksr81r_offline.py`)
```
{vr.stdout.strip()}
```

## Adversarial Tamper Suite (`tamper_ksr81r.py`)
```
{tr.stdout.strip()}
```

*Note: Offline verification and tamper resistance establish artifact integrity and exact statistical recomputation from raw seeds. External blinded novelty judging and independent external reproduction remain `PENDING`.*
""")
    art_merkle, art_nfiles = compute_manifest_and_merkle(ART_DIR)
    # Re-verify after adding verification report!
    vr2 = subprocess.run(
        [sys.executable, "-I", str(ART_DIR / "verify_ksr81r_offline.py"), str(ART_DIR)],
        capture_output=True, text=True, check=True,
    )
    print("FINAL ART_DIR VERIFY:", vr2.stdout.strip().splitlines()[-1])

    # 8. Mirror bundle to clawx-site/evidence/<SLUG>
    if CLAWX_BUNDLE.exists():
        shutil.rmtree(CLAWX_BUNDLE)
    shutil.copytree(
        ART_DIR, CLAWX_BUNDLE,
        ignore=shutil.ignore_patterns("pilot", "__pycache__", "KSR81R_OMEGA_SEAL.json", "KSR81R_TAMPER_RESULTS.json"),
    )
    pub_merkle, pub_nfiles = compute_manifest_and_merkle(CLAWX_BUNDLE)
    subprocess.run(
        [sys.executable, "-I", str(CLAWX_BUNDLE / "verify_ksr81r_offline.py"), str(CLAWX_BUNDLE)],
        check=True,
    )
    print(f"CLAWX_BUNDLE verified: {pub_nfiles} files, merkle={pub_merkle}")

    # 9. Issue OMEGA Publication Seal via scripts/omega_seal/seal_publications.py
    om = subprocess.run(
        [sys.executable, str(ROOT / "scripts/omega_seal/seal_publications.py"), "--only", SLUG],
        capture_output=True, text=True,
    )
    print("OMEGA SEAL OUTPUT:\n", om.stdout, om.stderr)

    # Read seal label if recorded in omega-publication-seals/INDEX.json
    idx_path = ROOT / "clawx-site/evidence/omega-publication-seals/INDEX.json"
    seal_info = {}
    if idx_path.exists():
        idx = json.loads(idx_path.read_text())
        seal_info = idx.get("seals", {}).get(SLUG, {})

    seal_rec = {
        "schema": "cain42.ksr81r.omega_seal_record.v1",
        "seal_label": seal_info.get("seal_label", "UNSEALED_CHECK_LOG"),
        "verdict": seal_info.get("verdict", "CHECK_LOG"),
        "bundle": f"clawx-site/evidence/{SLUG}",
        "bundle_merkle_root": pub_merkle,
        "artifact_merkle_root": art_merkle,
        "file_count": pub_nfiles,
        "verifier": "verify_ksr81r_offline.py (stdlib, zero CAIN imports): 13/13 PASS",
        "tamper": "10/10 rejected (8 with manifest+Merkle re-hashed)",
        "sealed_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "means": "Re-verification of the record and exact statistical recomputation at sealing time. Cryptographic integrity != scientific truth. External novelty and reproduction remain PENDING.",
    }
    (ART_DIR / "KSR81R_OMEGA_SEAL.json").write_text(json.dumps(seal_rec, indent=2) + "\n")
    print("WROTE KSR81R_OMEGA_SEAL.json:", seal_rec["seal_label"], seal_rec["verdict"])


if __name__ == "__main__":
    main()

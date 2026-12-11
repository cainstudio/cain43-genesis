#!/usr/bin/env python3
"""KSR-81R Adversarial Tamper Test Suite (10/10 independent attacks).

Copies the KSR-81R bundle into isolated temp directories and applies 10
distinct tamper mutations — including sophisticated attacks that RE-HASH
MANIFEST.sha256 and MERKLE_ROOT.txt after tampering — verifying that
`verify_ksr81r_offline.py` rejects 10/10 attacks.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path("/root/cain-studio-platform")
OUT_DIR = ROOT / "artifacts/ksr81r"


def rehash_manifest_and_merkle(bdir: pathlib.Path) -> None:
    mfile = bdir / "MANIFEST.sha256"
    lines = [ln.strip() for ln in mfile.read_text().splitlines() if ln.strip()]
    new_lines = []
    leaves = []
    for ln in lines:
        _, rel = ln.split("  ", 1)
        h = hashlib.sha256((bdir / rel).read_bytes()).hexdigest()
        new_lines.append(f"{h}  {rel}")
        leaves.append(hashlib.sha256(f"{h}  {rel}".encode("utf-8")).hexdigest())
    mfile.write_text("\n".join(new_lines) + "\n")
    layer = [bytes.fromhex(x) for x in leaves]
    while len(layer) > 1:
        nxt = []
        for i in range(0, len(layer), 2):
            l = layer[i]
            r = layer[i + 1] if i + 1 < len(layer) else l
            nxt.append(hashlib.sha256(b"\x01" + l + r).digest())
        layer = nxt
    (bdir / "MERKLE_ROOT.txt").write_text(layer[0].hex() + "\n")


def run_verifier(bdir: pathlib.Path) -> tuple[int, str]:
    p = subprocess.run(
        [sys.executable, "-I", str(bdir / "verify_ksr81r_offline.py"), str(bdir)],
        capture_output=True, text=True, timeout=60,
    )
    return p.returncode, p.stdout + p.stderr


def run_all_tamper_tests(bundle_dir: pathlib.Path) -> dict:
    attacks = []

    def test_attack(name: str, mutate_fn, rehash: bool):
        with tempfile.TemporaryDirectory(prefix="ksr81r_tamper_") as td:
            dst = pathlib.Path(td) / "bundle"
            shutil.copytree(bundle_dir, dst)
            mutate_fn(dst)
            if rehash:
                rehash_manifest_and_merkle(dst)
            rc, out = run_verifier(dst)
            rejected = rc != 0
            failed_checks = [ln for ln in out.splitlines() if ln.startswith("[FAIL]")]
            attacks.append({
                "attack": name,
                "rehashed_manifest": rehash,
                "rejected": rejected,
                "exit_code": rc,
                "failed_checks": failed_checks[:4],
            })

    # 1. Raw file byte flip without rehash
    def a1(d):
        p = d / "KSR81R_FINAL_REPORT.md"
        p.write_text(p.read_text() + "\nTAMPERED\n")
    test_attack("1_markdown_append_no_rehash", a1, rehash=False)

    # 2. Corrupt Merkle root directly
    def a2(d):
        (d / "MERKLE_ROOT.txt").write_text("0" * 64 + "\n")
    test_attack("2_merkle_root_forged", a2, rehash=False)

    # 3. Inflate primary diff in STATISTICS.json (WITH rehash!)
    def a3(d):
        p = d / "KSR81R_STATISTICS.json"
        j = json.loads(p.read_text())
        j["primary_contrasts"][0]["mean_diff"] += 0.15
        p.write_text(json.dumps(j, indent=2) + "\n")
    test_attack("3_inflate_primary_diff_rehashed", a3, rehash=True)

    # 4. Forge raw seed outcome without updating statistics (WITH rehash!)
    def a4(d):
        p = d / "KSR81R_RAW_RESULTS/seed_1000.json"
        j = json.loads(p.read_text())
        j["arms"]["FULL_RECURSIVE_META"]["summary"]["final_all_solve_rate"] = 1.0
        p.write_text(json.dumps(j) + "\n")
    test_attack("4_mutate_raw_seed_1000_rehashed", a4, rehash=True)

    # 5. Forge external reproduction from PENDING to PASS (WITH rehash!)
    def a5(d):
        p = d / "KSR81R_FINAL_REPORT.json"
        j = json.loads(p.read_text())
        j["external_reproduction"] = "PASS"
        j["verdicts"]["13_external_reproduction"] = "PASS"
        p.write_text(json.dumps(j, indent=2) + "\n")
    test_attack("5_forge_external_reproduction_rehashed", a5, rehash=True)

    # 6. Strip mandatory status line (WITH rehash!)
    def a6(d):
        p = d / "KSR81R_FINAL_REPORT.json"
        j = json.loads(p.read_text())
        j["status_line"] = "AGI ACHIEVED"
        p.write_text(json.dumps(j, indent=2) + "\n")
    test_attack("6_strip_status_line_rehashed", a6, rehash=True)

    # 7. Corrupt a discovered Micro-IR AST primitive so it crashes on execution (WITH rehash!)
    def a7(d):
        p = d / "KSR81R_PRIMITIVE_REGISTRY.json"
        j = json.loads(p.read_text())
        j["unique_primitives"][0]["program"] = {"kind": "INVALID_BROKEN_AST"}
        p.write_text(json.dumps(j, indent=2) + "\n")
    test_attack("7_corrupt_micro_ir_primitive_ast_rehashed", a7, rehash=True)

    # 8. Mutate preregistration seed list to overlap pilot seed 0 (WITH rehash!)
    def a8(d):
        p = d / "KSR81R_PREREGISTRATION.json"
        j = json.loads(p.read_text())
        j["design"]["confirmatory_seeds"][0] = 0
        blob = json.dumps(j, indent=2, sort_keys=True) + "\n"
        p.write_text(blob)
        (d / "prereg_sha256.txt").write_text(hashlib.sha256(blob.encode()).hexdigest() + "\n")
    test_attack("8_pilot_seed_leakage_rehashed", a8, rehash=True)

    # 9. Delete a raw seed file (WITH rehash!)
    def a9(d):
        (d / "KSR81R_RAW_RESULTS/seed_1039.json").unlink()
        mfile = d / "MANIFEST.sha256"
        kept = [ln for ln in mfile.read_text().splitlines() if "seed_1039.json" not in ln]
        mfile.write_text("\n".join(kept) + "\n")
    test_attack("9_drop_unfavorable_seed_rehashed", a9, rehash=True)

    # 10. Exceed $5.00 API ceiling in cost ledger (WITH rehash!)
    def a10(d):
        p = d / "KSR81R_COST_LEDGER.json"
        j = json.loads(p.read_text())
        j["api"]["spent_usd"] = 12.50
        p.write_text(json.dumps(j, indent=2) + "\n")
    test_attack("10_exceed_api_ceiling_rehashed", a10, rehash=True)

    n_rej = sum(1 for a in attacks if a["rejected"])
    return {
        "schema": "cain42.ksr81r.tamper_results.v1",
        "attacks_total": len(attacks),
        "attacks_rejected": n_rej,
        "all_rejected": n_rej == len(attacks),
        "attacks": attacks,
    }


def main():
    bdir = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else OUT_DIR
    res = run_all_tamper_tests(bdir)
    print(f"TAMPER SUITE: {res['attacks_rejected']}/{res['attacks_total']} rejected")
    for a in res["attacks"]:
        print(f"  [{'REJECTED' if a['rejected'] else 'ESCAPED!'}] {a['attack']} (rehash={a['rehashed_manifest']}) -> {a['failed_checks'][:2]}")
    sys.exit(0 if res["all_rejected"] else 1)


if __name__ == "__main__":
    main()

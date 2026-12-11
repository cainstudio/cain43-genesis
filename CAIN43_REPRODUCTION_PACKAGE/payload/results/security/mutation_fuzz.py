#!/usr/bin/env python3
"""Second, separately implemented adversarial harness for Verifier V2.

attack_suite.py runs 27 hand-written attacks. This harness instead applies
seeded *random* mutations to valid bundles and requires that no mutation that
changes a signed or hashed byte is ever ALLOWed. It also exercises real RFC 3161
timestamps from an external TSA (Sectigo) and the residual-risk case of a
compromised but not-yet-revoked publisher key.

It reuses only the fixture builders (Key, make_bundle) from attack_suite.py; the
mutation logic, oracle and RFC 3161 cases are new. It never imports the verifier.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import attack_suite as A  # noqa: E402  (fixture builders only)

VERIFIER = A.VERIFIER
SEED = int(__import__("os").environ.get("FUZZ_SEED", "20261211"))
N_MUT = int(__import__("os").environ.get("FUZZ_N", "240"))
TSA_URL = "https://timestamp.sectigo.com"


def run(bundle: Path, trust: Path, mode: str) -> str:
    cmd = [sys.executable, "-I", str(VERIFIER), str(bundle), "--trust-root", str(trust / "TRUST_ROOT.json"),
           "--key-registry", str(trust / "KEY_REGISTRY.json"), "--root-pubkey", str(trust / "ROOT_PUBKEY.txt"),
           "--mode", mode]
    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    try:
        return json.loads(cp.stdout)["verdict"]
    except Exception:
        return "PARSE_ERROR"


def write_trust(dirp: Path, keys: dict, rootkey, rfc3161: dict | None = None) -> None:
    dirp.mkdir(parents=True, exist_ok=True)
    registry = {"schema": "cain42.key_registry.v2", "keys": {k.meta["key_id"]: k.meta for k in keys.values()}}
    rb = A.canon(registry) + b"\n"
    (dirp / "KEY_REGISTRY.json").write_bytes(rb)
    doc = {"schema": "cain42.trust_root.v2", "issued_at": "2026-12-11T00:00:00Z", "now": "2026-12-11T00:00:00Z",
           "allowed_experiments": ["TEST-EXP"], "key_registry_sha256": A.sha(rb),
           "root_key_id": rootkey.meta["key_id"]}
    if rfc3161:
        doc["rfc3161"] = rfc3161
    doc["root_signature_b64"] = rootkey.sign(doc)
    (dirp / "TRUST_ROOT.json").write_text(json.dumps(doc, indent=1) + "\n")
    (dirp / "ROOT_PUBKEY.txt").write_text(A.b64(rootkey.pub) + "\n")


def mutate_bytes(rng: random.Random, d: Path) -> str:
    files = sorted(p for p in d.rglob("*") if p.is_file())
    f = rng.choice(files)
    kind = rng.choice(["flip", "json_scalar", "json_delete", "delete_file", "add_file", "truncate", "dup_ws"])
    rel = f.relative_to(d).as_posix()
    data = f.read_bytes()
    if kind == "flip" and data:
        i = rng.randrange(len(data)); b = bytearray(data); b[i] ^= 1 << rng.randrange(8)
        f.write_bytes(bytes(b))
    elif kind in ("json_scalar", "json_delete") and f.suffix == ".json":
        try:
            obj = json.loads(data)
        except Exception:
            f.write_bytes(data + b" "); return f"{kind}->ws:{rel}"
        paths = []

        def walk(o, path):
            if isinstance(o, dict):
                for k, v in o.items():
                    paths.append(path + [k]); walk(v, path + [k])
            elif isinstance(o, list):
                for i, v in enumerate(o):
                    paths.append(path + [i]); walk(v, path + [i])
        walk(obj, [])
        if not paths:
            f.write_bytes(data + b"\n\n"); return f"{kind}->nl:{rel}"
        pth = rng.choice(paths)
        parent = obj
        for k in pth[:-1]:
            parent = parent[k]
        if kind == "json_delete":
            del parent[pth[-1]]
        else:
            v = parent[pth[-1]]
            parent[pth[-1]] = (v + 1) if isinstance(v, (int, float)) and not isinstance(v, bool) else (
                (not v) if isinstance(v, bool) else ("X" + v if isinstance(v, str) else None))
        f.write_text(json.dumps(obj))
    elif kind == "delete_file":
        f.unlink()
    elif kind == "add_file":
        (d / "payload" / f"injected_{rng.randrange(10**6)}.json").write_text("{}")
    elif kind == "truncate" and data:
        f.write_bytes(data[: len(data) // 2])
    else:
        f.write_bytes(data + b" ")
        kind = "dup_ws"
    return f"{kind}:{rel}"


def tsa_token(data: Path, out: Path) -> str:
    q = out.with_suffix(".tsq")
    subprocess.run(["openssl", "ts", "-query", "-data", str(data), "-sha256", "-cert", "-out", str(q)],
                   check=True, capture_output=True)
    req = urllib.request.Request(TSA_URL, data=q.read_bytes(),
                                 headers={"Content-Type": "application/timestamp-query"})
    with urllib.request.urlopen(req, timeout=30) as r:
        out.write_bytes(r.read())
    q.unlink()
    txt = subprocess.run(["openssl", "ts", "-reply", "-in", str(out), "-text"], capture_output=True, text=True).stdout
    line = [l for l in txt.splitlines() if l.startswith("Time stamp:")][0]
    t = datetime.strptime(line.split(": ", 1)[1].replace(" GMT", "").strip(), "%b %d %H:%M:%S %Y")
    return t.replace(tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def rewrap(d: Path, keys: dict) -> None:
    """Re-issue manifest/index/signature/seal after editing provenance files (owner of keys)."""
    entries = [{"name": n, "sha256": A.sha_file(d / n), "bytes": (d / n).stat().st_size}
               for n in sorted(["PREREGISTRATION.json", "RUN_RECORD.json", "payload/raw_results.json",
                                "payload/statistics.json"] + [p.relative_to(d).as_posix()
                                for p in (d / "payload").glob("*.tsr")])]
    (d / "MANIFEST.json").write_text(json.dumps({"schema": "cain42.manifest.v2", "experiment_id": "TEST-EXP",
                                                 "files": entries}, indent=1))
    leaves = [hashlib.sha256(b"\x00" + A.canon(e)).digest() for e in entries]
    lvl = leaves
    while len(lvl) > 1:
        if len(lvl) % 2:
            lvl = lvl + [lvl[-1]]
        lvl = [hashlib.sha256(b"\x01" + lvl[i] + lvl[i + 1]).digest() for i in range(0, len(lvl), 2)]
    root = lvl[0].hex()
    (d / "MERKLE_ROOT.txt").write_text(root + "\n")
    idx = json.loads((d / "INDEX.json").read_text())
    idx.update({"merkle_root": root, "manifest_sha256": A.sha_file(d / "MANIFEST.json"),
                "files": [e["name"] for e in entries]})
    (d / "INDEX.json").write_text(json.dumps(idx, indent=1))
    payload = {"domain": "cain42.evidence.v2", "experiment_id": "TEST-EXP", "merkle_root": root,
               "index_sha256": A.sha_file(d / "INDEX.json"), "prereg_sha256": A.sha_file(d / "PREREGISTRATION.json"),
               "raw_sha256": idx["raw_sha256"], "statistics_sha256": idx["statistics_sha256"],
               "run_record_sha256": A.sha_file(d / "RUN_RECORD.json"), "required_mode": idx["required_mode"]}
    (d / "SIGNATURES.json").write_text(json.dumps({"schema": "cain42.signatures.v2", "signatures": [
        {"key_id": "publisher", "role": "publisher", "payload": payload,
         "signature_b64": keys["publisher"].sign(payload)}]}, indent=1))
    seal = json.loads((d / "OMEGA_SEAL.json").read_text()); seal["bundle_merkle_root"] = root
    seal["signature_b64"] = keys["seal_signer"].sign({k: seal[k] for k in
                                                      ("seal_label", "verdict", "authorizes",
                                                       "bundle_merkle_root", "experiment_id")})
    (d / "OMEGA_SEAL.json").write_text(json.dumps(seal, indent=1))


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="cain-v2-fuzz-"))
    rng = random.Random(SEED)
    keys = {n: A.Key(n, n, f"ORG-{n}", independent=(n == "replicator"),
                     roles=(["independent_replicator"] if n == "replicator" else
                            ["seal_signer"] if n == "seal_signer" else [n]))
            for n in ("publisher", "tsa", "seal_signer", "replicator", "attacker")}
    rootkey = A.Key("root/2026-12", "root", "CAIN-TEST", roles=["root"])
    trust = tmp / "trust"
    write_trust(trust, {k: v for k, v in keys.items() if k != "attacker"}, rootkey)
    results = {"random_mutations": [], "rfc3161": [], "residual_risk": []}

    clean = {m: A.make_bundle(tmp / f"clean_{m}", keys, independent=(m == "scientific"), required_mode=m)
             for m in ("artifact", "provenance", "scientific")}
    for m, b in clean.items():
        assert run(b, trust, m) == "ALLOW", f"clean {m} fixture must ALLOW"

    unexpected = 0
    for i in range(N_MUT):
        mode = ("artifact", "provenance", "scientific")[i % 3]
        d = tmp / f"mut_{i}"
        shutil.copytree(clean[mode], d)
        before = {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}
        desc = mutate_bytes(rng, d)
        after = {p.relative_to(d).as_posix(): p.read_bytes() for p in d.rglob("*") if p.is_file()}
        changed = before != after
        v = run(d, trust, mode)
        semantic_noop = False
        if changed and v == "ALLOW":
            # JSON whitespace-only change in an envelope file that the signature does not cover
            # would be acceptable only if the parsed content is identical.
            diffs = [k for k in set(before) | set(after) if before.get(k) != after.get(k)]
            def _same(k):
                try:
                    return json.loads(before[k]) == json.loads(after[k])
                except Exception:
                    return False
            semantic_noop = all(k.endswith(".json") and k in before and k in after and
                                _same(k) and
                                k not in ("PREREGISTRATION.json", "RUN_RECORD.json", "INDEX.json",
                                          "MANIFEST.json") and not k.startswith("payload/")
                                for k in diffs)
        by_design = (mode == "artifact" and desc == "delete_file:TIMESTAMPS.json")
        # By design: an artifact-mode bundle makes no timing claim. Removing its timestamps
        # removes a claim it never asserted; a bundle whose required_mode is provenance or
        # scientific is denied when its timestamps are stripped (checked in the strip test below).
        bad = changed and v == "ALLOW" and not semantic_noop and not by_design
        unexpected += bad
        results["random_mutations"].append({"i": i, "mode": mode, "mutation": desc, "changed": changed,
                                            "verdict": v, "semantic_noop": semantic_noop, "by_design": by_design,
                                            "unexpected_allow": bad})
        shutil.rmtree(d)

    # --- RFC 3161: real external TSA ---------------------------------------
    chain = tmp / "tsa_chain.pem"
    rfc_ok = True
    try:
        base = tmp / "rfc_base"
        shutil.copytree(clean["provenance"], base)
        t1 = tsa_token(base / "PREREGISTRATION.json", base / "payload" / "prereg.tsr")
        time.sleep(2)
        run_rec = json.loads((base / "RUN_RECORD.json").read_text())
        run_rec["started_at"] = run_rec["finished_at"] = "2026-12-12T00:00:00Z"
        (base / "RUN_RECORD.json").write_text(json.dumps(run_rec, indent=1))
        prereg = json.loads((base / "PREREGISTRATION.json").read_text())
        t2 = tsa_token(base / "RUN_RECORD.json", base / "payload" / "run.tsr")
        tok = subprocess.run(["openssl", "ts", "-reply", "-in", str(base / "payload/run.tsr"), "-token_out"],
                             capture_output=True).stdout
        pem = subprocess.run(["openssl", "pkcs7", "-inform", "DER", "-print_certs"], input=tok,
                             capture_output=True).stdout
        chain.write_bytes(pem)
        (base / "TIMESTAMPS.json").write_text(json.dumps({"tokens": [
            {"kind": "prereg", "format": "rfc3161", "time": t1, "token_file": "payload/prereg.tsr",
             "experiment_id": "TEST-EXP"},
            {"kind": "run", "format": "rfc3161", "time": t2, "token_file": "payload/run.tsr",
             "experiment_id": "TEST-EXP"}]}, indent=1))
        rewrap(base, keys)
        rtrust = tmp / "rtrust"
        rtrust.mkdir()
        shutil.copy(chain, rtrust / "TSA_CHAIN.pem")
        write_trust(rtrust, {k: v for k, v in keys.items() if k != "attacker"}, rootkey,
                    {"enabled": True, "require_external_tsa": True, "chain_file": "TSA_CHAIN.pem",
                     "chain_sha256": A.sha_file(rtrust / "TSA_CHAIN.pem"),
                     "allowed_tsa_names": ["Sectigo Public Time Stamping Signer"]})

        def rcase(cid, name, d, expect, tr=rtrust):
            v = run(d, tr, "provenance")
            results["rfc3161"].append({"id": cid, "case": name, "expected": expect, "observed": v,
                                       "pass": v == expect})

        # The fixture's prereg frozen_at (2026-12-01) is before the run: positive control
        rcase("R0", "valid RFC 3161 prereg + run tokens (Sectigo), pinned chain", base, "ALLOW")

        def variant(cid, name, fn, tr=rtrust):
            d = tmp / f"r_{cid}"; shutil.copytree(base, d); fn(d); rcase(cid, name, d, "DENY", tr)

        def swap(d):
            a, b = d / "payload/prereg.tsr", d / "payload/run.tsr"
            x = a.read_bytes(); a.write_bytes(b.read_bytes()); b.write_bytes(x); rewrap(d, keys)
        variant("R1", "tokens swapped between prereg and run (re-signed by publisher)", swap)

        def edit_prereg(d):
            p = json.loads((d / "PREREGISTRATION.json").read_text()); p["sesoi"] = 0.0
            (d / "PREREGISTRATION.json").write_text(json.dumps(p, indent=1)); rewrap(d, keys)
        variant("R2", "prereg edited after it was timestamped (re-signed by publisher)", edit_prereg)

        def lie_time(d):
            t = json.loads((d / "TIMESTAMPS.json").read_text()); t["tokens"][0]["time"] = "2026-11-01T00:00:00Z"
            (d / "TIMESTAMPS.json").write_text(json.dumps(t, indent=1))
        variant("R3", "declared time differs from the token's genTime", lie_time)

        def ed_tsa(d):
            t = json.loads((d / "TIMESTAMPS.json").read_text())
            tp = {"kind": "prereg", "time": "2026-11-01T00:00:00Z",
                  "payload_sha256": A.sha_file(d / "PREREGISTRATION.json"), "experiment_id": "TEST-EXP"}
            t["tokens"][0] = {**tp, "tsa_key_id": "tsa", "signature_b64": keys["tsa"].sign(tp)}
            (d / "TIMESTAMPS.json").write_text(json.dumps(t, indent=1))
        variant("R4", "operator-held Ed25519 'TSA' token when the root requires an external TSA", ed_tsa)

        def corrupt_tok(d):
            p = d / "payload/prereg.tsr"; b = bytearray(p.read_bytes()); b[-20] ^= 0xFF; p.write_bytes(bytes(b))
            rewrap(d, keys)
        variant("R5", "corrupted RFC 3161 token bytes (re-signed by publisher)", corrupt_tok)

        def traversal(d):
            t = json.loads((d / "TIMESTAMPS.json").read_text()); t["tokens"][0]["token_file"] = "../prereg.tsr"
            (d / "TIMESTAMPS.json").write_text(json.dumps(t, indent=1))
        variant("R6", "token path traversal", traversal)

        btrust = tmp / "btrust"; shutil.copytree(rtrust, btrust)
        (btrust / "TSA_CHAIN.pem").write_text("-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n")
        rcase("R7", "TSA chain file swapped after root signing", base, "DENY", btrust)

        def run_before_prereg(d):
            # Timestamp the run first, then a later prereg: the external clock orders them.
            r2 = json.loads((d / "RUN_RECORD.json").read_text())
            p = json.loads((d / "PREREGISTRATION.json").read_text())
            r2["started_at"] = "2026-12-12T00:00:00Z"
            p["frozen_at"] = "2026-12-01T00:00:00Z"  # backdated claim
            (d / "RUN_RECORD.json").write_text(json.dumps(r2, indent=1))
            tr_ = tsa_token(d / "RUN_RECORD.json", d / "payload/run.tsr"); time.sleep(2)
            p["note"] = "written after the run"
            (d / "PREREGISTRATION.json").write_text(json.dumps(p, indent=1))
            tp_ = tsa_token(d / "PREREGISTRATION.json", d / "payload/prereg.tsr")
            t = {"tokens": [{"kind": "prereg", "format": "rfc3161", "time": tp_, "token_file": "payload/prereg.tsr",
                             "experiment_id": "TEST-EXP"},
                            {"kind": "run", "format": "rfc3161", "time": tr_, "token_file": "payload/run.tsr",
                             "experiment_id": "TEST-EXP"}]}
            (d / "TIMESTAMPS.json").write_text(json.dumps(t, indent=1)); rewrap(d, keys)
        variant("R8", "backdated prereg: external clock shows prereg timestamped after the run", run_before_prereg)
    except Exception as exc:  # network or openssl failure: record as BLOCKED, never as pass
        rfc_ok = False
        results["rfc3161"].append({"id": "BLOCKED", "case": f"{type(exc).__name__}: {exc}", "pass": False})

    # --- strip test: timestamps removed from bundles that require them -------
    results["strip_timestamps"] = []
    for m in ("provenance", "scientific"):
        d = tmp / f"strip_{m}"; shutil.copytree(clean[m], d); (d / "TIMESTAMPS.json").unlink()
        for req in ("artifact", "provenance", "scientific"):
            v = run(d, trust, req)
            results["strip_timestamps"].append({"bundle_required_mode": m, "requested_mode": req,
                                                "verdict": v, "pass": v == "DENY"})

    # --- residual risk: compromised, not-yet-revoked publisher key ---------
    forged = A.make_bundle(tmp / "forged_by_stolen_key", keys, independent=False, required_mode="artifact",
                           raw_score=0.99, stat_reported=-0.5)
    results["residual_risk"].append({
        "case": "attacker holds the unrevoked publisher private key and forges a new bundle",
        "artifact_mode": run(forged, trust, "artifact"),
        "scientific_mode": run(forged, trust, "scientific"),
        "interpretation": ("ALLOW in artifact mode is inherent: a valid signature from an authorised, "
                           "unrevoked key is what artifact mode checks. Mitigations are revocation, an "
                           "external transparency log, and scientific mode, which additionally requires "
                           "an independent replicator key the publisher does not hold.")})

    rr = results["residual_risk"][0]
    summary = {"random_mutations": N_MUT, "seed": SEED,
               "unexpected_allows": unexpected,
               "rfc3161_cases": len(results["rfc3161"]),
               "rfc3161_passed": sum(1 for r in results["rfc3161"] if r.get("pass")),
               "rfc3161_blocked": not rfc_ok,
               "residual_risk_scientific_mode": rr["scientific_mode"],
               "strip_timestamps_all_denied": all(x["pass"] for x in results["strip_timestamps"]),
               "residual_risk_artifact_mode": rr["artifact_mode"],
               "ok": unexpected == 0 and rfc_ok and all(r.get("pass") for r in results["rfc3161"])
               and rr["scientific_mode"] == "DENY" and all(x["pass"] for x in results["strip_timestamps"])}
    doc = {"schema": "cain42.v2.mutation_fuzz.v1",
           "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "verifier": str(VERIFIER), "verifier_sha256": A.sha_file(VERIFIER),
           "summary": summary, "results": results}
    (HERE / "MUTATION_FUZZ_RESULTS.json").write_text(json.dumps(doc, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

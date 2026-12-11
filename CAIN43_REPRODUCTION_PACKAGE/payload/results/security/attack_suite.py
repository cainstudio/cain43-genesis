#!/usr/bin/env python3
"""Independent adversarial harness for CAIN-42 Fail-Closed Verifier V2.

This harness does NOT import the verifier. It builds signed fixtures, mutates
them, invokes the verifier as a subprocess, and records the observed verdict.
Every unauthorised or unverifiable case must be DENY. A single ALLOW on a
mutation is a failure of the suite.

Test keys are generated at runtime and never published. The fixture is a
synthetic TEST-EXP, not a CAIN experiment.
"""
from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

ROOT = Path(__file__).resolve().parent.parent
VERIFIER = ROOT / "FAIL_CLOSED_VERIFIER_V2" / "verify_v2.py"
OUT = Path(__file__).resolve().parent


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha(Path(p).read_bytes())


def b64(b):
    return base64.b64encode(b).decode()


class Key:
    def __init__(self, kid, role, org, independent=False, roles=None, **extra):
        self.priv = ed25519.Ed25519PrivateKey.generate()
        self.pub = self.priv.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.meta = {"key_id": kid, "public_key_b64": b64(self.pub), "role": role,
                     "roles": roles or [role], "org": org, "status": "active",
                     "independent": independent, "scope": ["TEST-EXP"]}
        self.meta.update(extra)

    def sign(self, payload):
        return b64(self.priv.sign(canon(payload)))


def build_trust(keys, allowed=("TEST-EXP",), root=None):
    rootkey = root or Key("root/2026-12", "root", "CAIN-TEST", roles=["root"])
    registry = {"schema": "cain42.key_registry.v2", "generated_at": "2026-12-11T00:00:00Z",
                "keys": {k.meta["key_id"]: k.meta for k in keys}}
    reg_bytes = canon(registry) + b"\n"
    reg_path = Path("KEY_REGISTRY.json")
    reg_path.write_bytes(reg_bytes)
    root_doc = {"schema": "cain42.trust_root.v2", "issued_at": "2026-12-11T00:00:00Z",
                "expires_at": "2027-12-11T00:00:00Z", "now": "2026-12-11T00:00:00Z",
                "allowed_experiments": list(allowed),
                "key_registry_sha256": sha(reg_bytes),
                "root_key_id": rootkey.meta["key_id"]}
    root_doc["root_signature_b64"] = rootkey.sign(root_doc)
    Path("TRUST_ROOT.json").write_text(json.dumps(root_doc, indent=1) + "\n")
    Path("ROOT_PUBKEY.txt").write_text(b64(rootkey.pub) + "\n")
    return root_doc, registry


def make_bundle(dirpath, keys, *, independent=False, experiment="TEST-EXP",
                required_mode="scientific", raw_score=0.40, stat_reported=0.10,
                prereg_time="2026-12-01T00:00:00Z", run_time="2026-12-02T00:00:00Z"):
    d = Path(dirpath); d.mkdir(parents=True, exist_ok=True)
    (d / "payload").mkdir(exist_ok=True)
    publisher = keys["publisher"]; tsa = keys["tsa"]; sealer = keys["seal_signer"]
    rep = keys["replicator"]
    rows = [{"arm": "FULL", "score": raw_score}, {"arm": "FULL", "score": raw_score},
            {"arm": "CONTROL", "score": raw_score + stat_reported},
            {"arm": "CONTROL", "score": raw_score + stat_reported}]
    raw = {"schema": "test.raw.v1", "rows": rows}
    (d / "payload/raw_results.json").write_text(json.dumps(raw, indent=1) + "\n")
    (d / "payload/statistics.json").write_text(json.dumps({"reported": stat_reported}, indent=1) + "\n")
    if independent:
        (d / "payload/replication_report.md").write_text(
            "# Independent replication report (TEST-EXP)\n\nSynthetic fixture. Not a CAIN result.\n")
    prereg = {"experiment_id": experiment, "frozen_at": prereg_time,
              "hypothesis": "CONTROL - FULL >= 0.05 on the synthetic score",
              "sesoi": 0.05, "seed_commitment_sha256": "0" * 64,
              "recompute": {"raw_file": "payload/raw_results.json", "rows_key": "rows",
                            "group_field": "arm", "group_a": "FULL", "group_b": "CONTROL",
                            "metric": "score", "reported": stat_reported, "tolerance": 1e-9,
                            "sesoi": 0.05},
              "required_mode": required_mode}
    (d / "PREREGISTRATION.json").write_text(json.dumps(prereg, indent=1) + "\n")
    run = {"experiment_id": experiment, "started_at": run_time,
           "finished_at": run_time, "seeds": [1, 2], "arms": ["FULL", "CONTROL"],
           "raw_sha256": sha_file(d / "payload/raw_results.json"),
           "statistics_sha256": sha_file(d / "payload/statistics.json")}
    (d / "RUN_RECORD.json").write_text(json.dumps(run, indent=1) + "\n")
    tokens = []
    for kind, time, fp in (("prereg", prereg_time, d / "PREREGISTRATION.json"),
                           ("run", run_time, d / "RUN_RECORD.json")):
        tp = {"kind": kind, "time": time, "payload_sha256": sha_file(fp), "experiment_id": experiment}
        tokens.append({**tp, "tsa_key_id": tsa.meta["key_id"], "signature_b64": tsa.sign(tp)})
    (d / "TIMESTAMPS.json").write_text(json.dumps({"tokens": tokens}, indent=1) + "\n")
    if independent:
        rp = {"experiment_id": experiment,
              "merkle_root": "",  # filled after manifest
              "report_file": "replication_report.md",
              "report_sha256": sha_file(d / "payload/replication_report.md"),
              "signed_at": "2026-12-03T00:00:00Z", "independent": True,
              "replicator_id": rep.meta["key_id"]}
        (d / "REPLICATION.json").write_text(json.dumps(rp, indent=1) + "\n")
    # manifest over evidence payload (not envelope)
    names = ["PREREGISTRATION.json", "RUN_RECORD.json", "payload/raw_results.json",
             "payload/statistics.json"]
    if independent:
        names.append("payload/replication_report.md")
    entries = [{"name": n, "sha256": sha_file(d / n), "bytes": (d / n).stat().st_size} for n in sorted(names)]
    manifest = {"schema": "cain42.manifest.v2", "experiment_id": experiment, "files": entries}
    (d / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    # merkle
    leaves = [hashlib.sha256(b"\x00" + canon(e)).digest() for e in entries]
    level = leaves
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]
        level = [hashlib.sha256(b"\x01" + level[i] + level[i + 1]).digest()
                 for i in range(0, len(level), 2)]
    root = level[0].hex()
    (d / "MERKLE_ROOT.txt").write_text(root + "\n")
    # replication root binding
    if independent:
        rp = json.loads((d / "REPLICATION.json").read_text())
        rp["merkle_root"] = root
        sig = rep.sign({k: rp.get(k) for k in
                        ("experiment_id", "merkle_root", "report_sha256", "signed_at", "independent")})
        rp["signature_b64"] = sig
        (d / "REPLICATION.json").write_text(json.dumps(rp, indent=1) + "\n")
    index = {"schema": "cain42.index.v2", "experiment_id": experiment,
             "merkle_root": root, "manifest_sha256": sha_file(d / "MANIFEST.json"),
             "raw_sha256": sha_file(d / "payload/raw_results.json"),
             "statistics_sha256": sha_file(d / "payload/statistics.json"),
             "required_mode": required_mode,
             "files": [e["name"] for e in entries]}
    (d / "INDEX.json").write_text(json.dumps(index, indent=1) + "\n")
    payload = {"domain": "cain42.evidence.v2", "experiment_id": experiment,
               "merkle_root": root, "index_sha256": sha_file(d / "INDEX.json"),
               "prereg_sha256": sha_file(d / "PREREGISTRATION.json"),
               "raw_sha256": index["raw_sha256"], "statistics_sha256": index["statistics_sha256"],
               "run_record_sha256": sha_file(d / "RUN_RECORD.json"),
               "required_mode": required_mode}
    sigs = [{"key_id": publisher.meta["key_id"], "role": "publisher",
             "payload": payload, "signature_b64": publisher.sign(payload)}]
    (d / "SIGNATURES.json").write_text(json.dumps({"schema": "cain42.signatures.v2",
                                                   "signatures": sigs}, indent=1) + "\n")
    seal = {"seal_label": "TEST-OMEGA-000000", "verdict": "ALLOWED", "authorizes": True,
            "bundle_merkle_root": root, "experiment_id": experiment,
            "signed_by": sealer.meta["key_id"]}
    seal["signature_b64"] = sealer.sign({k: seal[k] for k in
                                         ("seal_label", "verdict", "authorizes",
                                          "bundle_merkle_root", "experiment_id")})
    (d / "OMEGA_SEAL.json").write_text(json.dumps(seal, indent=1) + "\n")
    return d


def run(bundle, root="TRUST_ROOT.json", registry="KEY_REGISTRY.json",
        pub="ROOT_PUBKEY.txt", mode="artifact"):
    cmd = [sys.executable, "-I", str(VERIFIER), str(bundle),
           "--trust-root", str(root), "--key-registry", str(registry),
           "--root-pubkey", str(pub), "--mode", mode]
    cp = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    try:
        doc = json.loads(cp.stdout)
    except Exception:
        doc = {"verdict": "PARSE_ERROR", "stderr": cp.stderr[-500:]}
    return cp.returncode, doc


def main():
    tmp = Path(tempfile.mkdtemp(prefix="cain-v2-attack-", dir="/tmp/opencode"))
    old = os.getcwd(); os.chdir(tmp)
    try:
        keys = {name: Key(name, name, f"ORG-{name}",
                          independent=(name == "replicator"),
                          roles=["independent_replicator"] if name == "replicator"
                          else (["seal_signer"] if name == "seal_signer" else [name]))
                for name in ("publisher", "tsa", "seal_signer", "replicator",
                             "unauthorised", "revoked", "compromised", "expired")}
        keys["revoked"].meta["status"] = "revoked"
        keys["compromised"].meta["status"] = "compromised"
        keys["expired"].meta["not_after"] = "2026-01-01T00:00:00Z"
        rootkey = Key("root/2026-12", "root", "CAIN-TEST", roles=["root"])
        build_trust(list(keys.values()), root=rootkey)
        clean_art = make_bundle(tmp / "clean_art", keys, independent=False,
                                required_mode="artifact")
        clean_prov = make_bundle(tmp / "clean_prov", keys, independent=False,
                                 required_mode="provenance")
        clean_sci = make_bundle(tmp / "clean_sci", keys, independent=True,
                                required_mode="scientific")

        results = []

        def case(cid, name, bundle, mode, expect="DENY", **kw):
            if not Path(bundle).is_dir():
                results.append({"id": cid, "attack": name, "mode": mode, "expected": expect,
                                "observed": "FIXTURE_MISSING", "exit_code": None, "pass": False,
                                "reasons": ["fixture directory does not exist; test would be vacuous"]})
                return
            rc, doc = run(bundle, mode=mode, **kw)
            observed = doc.get("verdict", "PARSE_ERROR")
            results.append({"id": cid, "attack": name, "mode": mode, "expected": expect,
                            "observed": observed, "exit_code": rc,
                            "pass": observed == expect,
                            "reasons": doc.get("reasons", [])[:6]})

        def mutate(src, dst, fn):
            shutil.copytree(src, dst)
            fn(Path(dst))

        # controls
        case("C1", "clean artifact bundle", clean_art, "artifact", "ALLOW")
        case("C2", "clean provenance bundle", clean_prov, "provenance", "ALLOW")
        case("C3", "clean scientific bundle with independent replication", clean_sci, "scientific", "ALLOW")
        case("C4", "scientific mode refuses a publisher-only bundle", clean_prov, "scientific", "DENY")

        # structural / integrity
        def del_raw(d): (d / "payload/raw_results.json").unlink()
        mutate(clean_art, tmp / "a01", del_raw)
        case("A01", "missing raw evidence", tmp / "a01", "artifact", "DENY")

        def dup_manifest(d):
            m = json.loads((d / "MANIFEST.json").read_text()); m["files"].append(m["files"][0])
            (d / "MANIFEST.json").write_text(json.dumps(m))
        mutate(clean_art, tmp / "a02", dup_manifest)
        case("A02", "duplicate manifest entry", tmp / "a02", "artifact", "DENY")

        def alt_raw(d):
            r = json.loads((d / "payload/raw_results.json").read_text()); r["rows"][0]["score"] = 0.99
            (d / "payload/raw_results.json").write_text(json.dumps(r))
        mutate(clean_art, tmp / "a03", alt_raw)
        case("A03", "altered raw observations", tmp / "a03", "artifact", "DENY")

        def alt_stats(d):
            (d / "payload/statistics.json").write_text('{"reported": 0.99}\n')
        mutate(clean_art, tmp / "a04", alt_stats)
        case("A04", "altered statistics", tmp / "a04", "artifact", "DENY")

        def alt_root(d): (d / "MERKLE_ROOT.txt").write_text("0" * 64 + "\n")
        mutate(clean_art, tmp / "a05", alt_root)
        case("A05", "rewritten Merkle root", tmp / "a05", "artifact", "DENY")

        def malformed(d): (d / "INDEX.json").write_text("{not json")
        mutate(clean_art, tmp / "a06", malformed)
        case("A06", "malformed INDEX.json", tmp / "a06", "artifact", "DENY")

        def extra(d): (d / "payload/extra.json").write_text("{}\n")
        mutate(clean_art, tmp / "a07", extra)
        case("A07", "unlisted payload file", tmp / "a07", "artifact", "DENY")

        # self-consistent forgery, no re-sign
        def forge(d):
            r = json.loads((d / "payload/raw_results.json").read_text())
            for row in r["rows"]:
                row["score"] = 0.99 if row["arm"] == "FULL" else 0.0
            (d / "payload/raw_results.json").write_text(json.dumps(r))
            # rebuild manifest + merkle + index to be internally consistent
            entries = []
            for n in ["PREREGISTRATION.json", "RUN_RECORD.json", "payload/raw_results.json",
                      "payload/statistics.json"]:
                entries.append({"name": n, "sha256": sha_file(d / n), "bytes": (d / n).stat().st_size})
            m = {"schema": "cain42.manifest.v2", "experiment_id": "TEST-EXP", "files": entries}
            (d / "MANIFEST.json").write_text(json.dumps(m))
            leaves = [hashlib.sha256(b"\x00" + canon(e)).digest() for e in entries]
            level = leaves
            while len(level) > 1:
                if len(level) % 2: level = level + [level[-1]]
                level = [hashlib.sha256(b"\x01" + level[i] + level[i + 1]).digest()
                         for i in range(0, len(level), 2)]
            root = level[0].hex(); (d / "MERKLE_ROOT.txt").write_text(root + "\n")
            idx = json.loads((d / "INDEX.json").read_text())
            idx["merkle_root"] = root; idx["manifest_sha256"] = sha_file(d / "MANIFEST.json")
            idx["raw_sha256"] = sha_file(d / "payload/raw_results.json")
            (d / "INDEX.json").write_text(json.dumps(idx))
        mutate(clean_art, tmp / "a08", forge)
        case("A08", "fully self-consistent forgery, signature stale", tmp / "a08", "artifact", "DENY")

        # identity / keys
        def swap_key(d):
            s = json.loads((d / "SIGNATURES.json").read_text())
            s["signatures"][0]["key_id"] = "unauthorised"
            s["signatures"][0]["signature_b64"] = keys["unauthorised"].sign(s["signatures"][0]["payload"])
            (d / "SIGNATURES.json").write_text(json.dumps(s))
        mutate(clean_art, tmp / "a09", swap_key)
        case("A09", "replaced signer identity", tmp / "a09", "artifact", "DENY")

        def sig_sub(d):
            s = json.loads((d / "SIGNATURES.json").read_text())
            other = make_bundle(tmp / "other_sig", keys, required_mode="artifact", raw_score=0.41)  # must differ, else Ed25519 gives the same signature
            so = json.loads((other / "SIGNATURES.json").read_text())
            s["signatures"][0]["signature_b64"] = so["signatures"][0]["signature_b64"]
            (d / "SIGNATURES.json").write_text(json.dumps(s))
        mutate(clean_art, tmp / "a10", sig_sub)
        case("A10", "signature substitution", tmp / "a10", "artifact", "DENY")

        # revoked / compromised / expired keys: build roots that mark them
        def key_state_case(cid, name, state, mode):
            kk = copy.deepcopy(keys)
            if state == "expired":
                kk["publisher"].meta["not_after"] = "2026-01-01T00:00:00Z"
            else:
                kk["publisher"].meta["status"] = state
            sub = tmp / f"root_{cid}"; sub.mkdir()
            os.chdir(sub); build_trust(list(kk.values()), root=rootkey)
            b = make_bundle(sub / "b", kk, required_mode="artifact")
            case(cid, name, b, mode, "DENY", root=sub / "TRUST_ROOT.json",
                 registry=sub / "KEY_REGISTRY.json", pub=sub / "ROOT_PUBKEY.txt")
            os.chdir(tmp)
        key_state_case("A11", "revoked publisher key", "revoked", "artifact")
        key_state_case("A12", "compromised publisher key", "compromised", "artifact")
        key_state_case("A13", "expired publisher key", "expired", "artifact")

        # timestamps / provenance
        def alt_ts(d):
            t = json.loads((d / "TIMESTAMPS.json").read_text())
            t["tokens"][0]["time"] = "2026-12-05T00:00:00Z"
            (d / "TIMESTAMPS.json").write_text(json.dumps(t))
        mutate(clean_prov, tmp / "a14", alt_ts)
        case("A14", "altered prereg timestamp", tmp / "a14", "provenance", "DENY")

        def drop_ts(d):
            t = json.loads((d / "TIMESTAMPS.json").read_text()); t["tokens"] = t["tokens"][:1]
            (d / "TIMESTAMPS.json").write_text(json.dumps(t))
        mutate(clean_prov, tmp / "a15", drop_ts)
        case("A15", "missing run timestamp", tmp / "a15", "provenance", "DENY")

        def swap_times(d):
            t = json.loads((d / "TIMESTAMPS.json").read_text())
            t["tokens"][0]["time"], t["tokens"][1]["time"] = "2026-12-09T00:00:00Z", "2026-12-08T00:00:00Z"
            (d / "TIMESTAMPS.json").write_text(json.dumps(t))
        mutate(clean_prov, tmp / "a16", swap_times)
        case("A16", "replayed/ordered timestamps reversed", tmp / "a16", "provenance", "DENY")

        # mode downgrade
        case("A17", "scientific bundle downgraded to artifact mode", clean_sci, "artifact", "DENY")

        # trust root attacks
        shutil.copytree(clean_art, tmp / "a18")
        for n in ("TRUST_ROOT.json", "KEY_REGISTRY.json", "ROOT_PUBKEY.txt"):
            shutil.copy(n, tmp / "a18" / n)
        case("A18", "trust root inside the bundle", tmp / "a18", "artifact", "DENY",
             root=tmp / "a18/TRUST_ROOT.json", registry=tmp / "a18/KEY_REGISTRY.json",
             pub=tmp / "a18/ROOT_PUBKEY.txt")
        (tmp / "a19root").mkdir()
        for n in ("TRUST_ROOT.json", "KEY_REGISTRY.json", "ROOT_PUBKEY.txt"):
            shutil.copy(n, tmp / "a19root" / n)
        r = json.loads((tmp / "a19root/TRUST_ROOT.json").read_text()); r.pop("root_signature_b64", None)
        (tmp / "a19root/TRUST_ROOT.json").write_text(json.dumps(r))
        case("A19", "unsigned trust root", clean_art, "artifact", "DENY",
             root=tmp / "a19root/TRUST_ROOT.json", registry=tmp / "a19root/KEY_REGISTRY.json",
             pub=tmp / "a19root/ROOT_PUBKEY.txt")

        # seal
        def deny_seal(d):
            s = json.loads((d / "OMEGA_SEAL.json").read_text()); s["verdict"] = "DENIED"; s["authorizes"] = False
            s["signature_b64"] = keys["seal_signer"].sign({k: s[k] for k in
                ("seal_label", "verdict", "authorizes", "bundle_merkle_root", "experiment_id")})
            (d / "OMEGA_SEAL.json").write_text(json.dumps(s))
        mutate(clean_art, tmp / "a20", deny_seal)
        case("A20", "denied seal", tmp / "a20", "artifact", "DENY")

        def forge_seal(d):
            s = json.loads((d / "OMEGA_SEAL.json").read_text()); s["signature_b64"] = keys["unauthorised"].sign(
                {k: s[k] for k in ("seal_label", "verdict", "authorizes", "bundle_merkle_root", "experiment_id")})
            (d / "OMEGA_SEAL.json").write_text(json.dumps(s))
        mutate(clean_art, tmp / "a21", forge_seal)
        case("A21", "forged seal signer", tmp / "a21", "artifact", "DENY")

        # cross-project
        def cross_project(d):
            for name in ("PREREGISTRATION.json", "RUN_RECORD.json"):
                x = json.loads((d / name).read_text()); x["experiment_id"] = "OTHER-EXP"
                (d / name).write_text(json.dumps(x))
        mutate(clean_art, tmp / "a22", cross_project)
        case("A22", "cross-project experiment id substitution", tmp / "a22", "artifact", "DENY")

        # scientific replication attacks
        def drop_replication(d): (d / "REPLICATION.json").unlink()
        mutate(clean_sci, tmp / "a23", drop_replication)
        case("A23", "scientific bundle without replication", tmp / "a23", "scientific", "DENY")

        def fake_replication(d):
            r = json.loads((d / "REPLICATION.json").read_text())
            r["replicator_id"] = keys["unauthorised"].meta["key_id"]
            (d / "REPLICATION.json").write_text(json.dumps(r))
        mutate(clean_sci, tmp / "a24", fake_replication)
        case("A24", "replication by unauthorised identity", tmp / "a24", "scientific", "DENY")

        def same_org(d):
            # re-sign replication with publisher key (same org)
            r = json.loads((d / "REPLICATION.json").read_text())
            r["replicator_id"] = keys["publisher"].meta["key_id"]; r["independent"] = True
            r["signature_b64"] = keys["publisher"].sign({k: r.get(k) for k in
                ("experiment_id", "merkle_root", "report_sha256", "signed_at", "independent")})
            (d / "REPLICATION.json").write_text(json.dumps(r))
        mutate(clean_sci, tmp / "a25", same_org)
        case("A25", "publisher self-replication", tmp / "a25", "scientific", "DENY")

        def alt_report(d):
            (d / "payload/replication_report.md").write_text("# forged report\n")
        mutate(clean_sci, tmp / "a26", alt_report)
        case("A26", "altered independent report", tmp / "a26", "scientific", "DENY")

        # statistics
        def wrong_stat(d):
            p = json.loads((d / "PREREGISTRATION.json").read_text())
            p["recompute"]["reported"] = 0.99
            (d / "PREREGISTRATION.json").write_text(json.dumps(p))
        mutate(clean_sci, tmp / "a27", wrong_stat)
        case("A27", "declared statistic does not recompute", tmp / "a27", "scientific", "DENY")

        summary = {"tests": len(results), "passed": sum(1 for r in results if r["pass"]),
                   "failed": sum(1 for r in results if not r["pass"]),
                   "unexpected_allows": [r for r in results if r["expected"] == "DENY" and r["observed"] == "ALLOW"]}
        (OUT / "ATTACK_RESULTS.json").write_text(json.dumps(
            {"schema": "cain42.adversarial.v2", "generated_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
             "verifier": str(VERIFIER), "fixture": "synthetic TEST-EXP, TEST keys",
             "results": results, "summary": summary}, indent=1) + "\n")
        print(json.dumps(summary, indent=1))
        for r in results:
            print(f"{r['id']:>4} {r['observed']:>9} expected {r['expected']:>4} "
                  f"{'OK' if r['pass'] else 'FAIL'}  {r['attack']}")
        return 0 if summary["failed"] == 0 and not summary["unexpected_allows"] else 1
    finally:
        os.chdir(old)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

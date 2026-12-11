#!/usr/bin/env python3
"""CAIN-42 Fail-Closed Verifier V2 (clean-room prototype).

Design goals
------------
* Never import CAIN application code.
* Never trust a key, manifest, timestamp or seal supplied by the bundle alone.
* Separate five questions that the old verifier conflated:

  1. ARTIFACT INTEGRITY   - do the bytes match the manifest and Merkle root?
  2. PUBLISHER AUTHENTICITY - did an authorised, non-revoked identity sign it?
  3. EXPERIMENTAL PROVENANCE - was the preregistration externally timestamped
     before the run, and is the run record bound to the raw data?
  4. STATISTICAL REPRODUCIBILITY - does the declared statistic recompute from
     the raw rows?
  5. INDEPENDENT REPLICATION - did a different, independent identity reproduce
     it and sign its own report?

Modes
-----
artifact      requires stages 1-2 and seal integrity
provenance    requires 1-3
scientific    requires 1-5; a publisher cannot establish its own scientific
              truth. Without an independent replicator the verdict is DENY.

Fail-closed rules
-----------------
UNKNOWN -> DENY. ERROR -> DENY. INCOMPLETE -> DENY. MISSING -> DENY.
A lower requested mode than the bundle's declared required_mode -> DENY.
Exit 0 only for ALLOW. Exit 1 for DENY. Exit 2 for usage/blocked.

This is a prototype. It is not a substitute for an external security review.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric import ed25519
except Exception:  # pragma: no cover
    print("BLOCKED: the 'cryptography' package is required", file=sys.stderr)
    raise SystemExit(2)

DOMAIN = "cain42.evidence.v2"
ENVELOPE_FIELDS = {
    "SIGNATURES.json": {"schema", "signatures"},
    "TIMESTAMPS.json": {"schema", "tokens"},
    "REPLICATION.json": {"experiment_id", "merkle_root", "report_file", "report_sha256", "signed_at",
                         "independent", "replicator_id", "signature_b64"},
    "OMEGA_SEAL.json": {"seal_label", "verdict", "authorizes", "bundle_merkle_root", "experiment_id",
                        "signed_by", "signature_b64"},
}
SIG_FIELDS = {"key_id", "role", "payload", "signature_b64"}
MODES = {"artifact": 1, "provenance": 2, "scientific": 3}
ENVELOPE = {"MANIFEST.json", "MERKLE_ROOT.txt", "INDEX.json", "SIGNATURES.json",
            "TIMESTAMPS.json", "REPLICATION.json", "OMEGA_SEAL.json"}
ALLOWED_TOP = {"MANIFEST.json", "MERKLE_ROOT.txt", "INDEX.json", "SIGNATURES.json",
               "TIMESTAMPS.json", "REPLICATION.json", "OMEGA_SEAL.json",
               "PREREGISTRATION.json", "RUN_RECORD.json", "RECOMPUTE.json", "payload"}


def canonical(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_rel(name: str) -> bool:
    if not name or name.startswith(("/", "\\")):
        return False
    parts = Path(name).parts
    return ".." not in parts and "" not in parts


def merkle_root(entries: list[dict[str, Any]]) -> str:
    """Domain-separated binary Merkle root over canonical manifest entries."""
    leaves = [hashlib.sha256(b"\x00" + canonical(e)).digest() for e in entries]
    if not leaves:
        return sha256_bytes(b"")
    level = leaves
    while len(level) > 1:
        if len(level) % 2:
            level = level + [level[-1]]
        level = [hashlib.sha256(b"\x01" + level[i] + level[i + 1]).digest()
                 for i in range(0, len(level), 2)]
    return level[0].hex()


class Result:
    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.stages: dict[str, dict[str, Any]] = {}
        self.reasons: list[str] = []

    def stage(self, name: str, ok: bool, detail: str = "", required: bool = True) -> bool:
        self.stages[name] = {"ok": bool(ok), "detail": detail, "required": required}
        if not ok and required:
            self.reasons.append(f"{name}: {detail}")
        return ok

    @property
    def allowed(self) -> bool:
        return not self.reasons

    def document(self) -> dict[str, Any]:
        return {
            "schema": "cain42.fail_closed_verifier.v2.result",
            "domain": DOMAIN,
            "mode": self.mode,
            "verdict": "ALLOW" if self.allowed else "DENY",
            "stages": self.stages,
            "reasons": self.reasons,
            "notice": ("ALLOW means the requested evidence class passed under the supplied "
                       "external trust root. It is not scientific truth, and a scientific "
                       "ALLOW additionally requires an independent replicator."),
        }


def load_json(path: Path, label: str) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def key_usable(meta: dict[str, Any], now: str | None = None) -> tuple[bool, str]:
    status = str(meta.get("status", "active")).lower()
    if status in {"revoked", "compromised", "suspended", "expired"}:
        return False, f"key status is {status}"
    if meta.get("revoked") is True:
        return False, "key is revoked"
    if meta.get("not_before") and now and now < meta["not_before"]:
        return False, "key not yet valid"
    if meta.get("not_after") and now and now > meta["not_after"]:
        return False, "key expired"
    return True, ""


def verify_ed25519(pub_b64: str, sig_b64: str, payload: bytes) -> tuple[bool, str]:
    try:
        pub = ed25519.Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64, validate=True))
        pub.verify(base64.b64decode(sig_b64, validate=True), payload)
        return True, "signature valid"
    except InvalidSignature:
        return False, "Ed25519 signature does not verify"
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"


SYSTEM_CA = os.environ.get("CAIN_V2_SYSTEM_CA", "/etc/ssl/certs/ca-certificates.crt")


def verify_rfc3161(tsr: Path, data: Path, chain: Path | None,
                   allowed_cn: list[str]) -> tuple[bool, str, str | None]:
    """Verify an RFC 3161 reply with OpenSSL against the operating-system CA store.

    The CA store and the intermediate chain come from outside the bundle. Returns
    (ok, detail, gen_time_iso). Any error is a failure (fail-closed).
    """
    try:
        cmd = ["openssl", "ts", "-verify", "-data", str(data), "-in", str(tsr),
               "-CAfile", SYSTEM_CA]
        if chain is not None:
            cmd += ["-untrusted", str(chain)]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if "Verification: OK" not in (out.stdout + out.stderr):
            return False, "RFC 3161 verification failed", None
        txt = subprocess.run(["openssl", "ts", "-reply", "-in", str(tsr), "-text"],
                             capture_output=True, text=True, timeout=30).stdout
        m = re.search(r"Time stamp: (.+?) GMT", txt)
        if not m:
            return False, "no genTime in token", None
        t = datetime.strptime(m.group(1).strip(), "%b %d %H:%M:%S %Y").replace(tzinfo=timezone.utc)
        iso = t.strftime("%Y-%m-%dT%H:%M:%SZ")
        tsa = re.search(r"TSA: (.+)", txt)
        name = tsa.group(1) if tsa else ""
        if allowed_cn and not any(cn in name for cn in allowed_cn):
            return False, f"TSA name not allowed: {name!r}", None
        return True, f"RFC 3161 OK genTime={iso}", iso
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}", None


def load_trust_root(bundle: Path, root_path: Path, registry_path: Path,
                    root_pubkey_path: Path) -> tuple[dict[str, Any] | None, str]:
    try:
        root_path = root_path.resolve()
        registry_path = registry_path.resolve()
        bundle = bundle.resolve()
        for p in (root_path, registry_path):
            try:
                p.relative_to(bundle)
                return None, f"trust material inside the bundle: {p}"
            except ValueError:
                pass
        root = load_json(root_path, "trust root")
        registry = load_json(registry_path, "key registry")
        pub = root_pubkey_path.read_text().strip()
        if not root.get("root_signature_b64"):
            return None, "trust root is unsigned"
        unsigned = {k: v for k, v in root.items() if k != "root_signature_b64"}
        ok, why = verify_ed25519(pub, root["root_signature_b64"], canonical(unsigned))
        if not ok:
            return None, f"trust-root signature invalid: {why}"
        if root.get("key_registry_sha256") != sha256_file(registry_path):
            return None, "key registry hash does not match the trust root"
        if root.get("schema") != "cain42.trust_root.v2":
            return None, "unexpected trust-root schema"
        chain = None
        if (root.get("rfc3161") or {}).get("chain_file"):
            chain = (root_path.parent / root["rfc3161"]["chain_file"]).resolve()
            try:
                chain.relative_to(bundle)
                return None, "TSA chain inside the bundle"
            except ValueError:
                pass
            if sha256_file(chain) != root["rfc3161"].get("chain_sha256"):
                return None, "TSA chain hash does not match the trust root"
        return {"root": root, "registry": registry, "root_pubkey": pub, "rfc3161_chain": chain}, ""
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"


def verify(bundle: Path, trust: dict[str, Any], requested_mode: str) -> dict[str, Any]:
    r = Result(requested_mode)
    root, registry = trust["root"], trust["registry"]
    keys = registry.get("keys", {})
    # Key validity is judged at the verifier's clock, not at a time the trust root asserts.
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    if root.get("expires_at") and now > root["expires_at"]:
        r.stage("trust_root_not_expired", False, f"expired {root['expires_at']}")
        return r.document()

    if not r.stage("trust_root_loaded", bool(keys), f"{len(keys)} keys"):
        return r.document()

    # -- structure ---------------------------------------------------------
    try:
        if not bundle.is_dir():
            r.stage("bundle_exists", False, str(bundle)); return r.document()
        syms = [str(p.relative_to(bundle)) for p in bundle.rglob("*") if p.is_symlink()]
        r.stage("no_symlinks", not syms, str(syms))
        for name in ("MANIFEST.json", "MERKLE_ROOT.txt", "INDEX.json", "SIGNATURES.json",
                     "PREREGISTRATION.json", "RUN_RECORD.json", "OMEGA_SEAL.json"):
            if not r.stage(f"required:{name}", (bundle / name).is_file(), name):
                return r.document()
        manifest = load_json(bundle / "MANIFEST.json", "manifest")
        index = load_json(bundle / "INDEX.json", "index")
        entries = manifest.get("files")
        if not r.stage("manifest_wellformed", isinstance(entries, list) and bool(entries), "files[]"):
            return r.document()
        names = [e.get("name") for e in entries if isinstance(e, dict)]
        r.stage("manifest_no_duplicates", len(names) == len(set(names)), str(len(names)))
        r.stage("manifest_no_traversal", all(safe_rel(n or "") for n in names), str(names))
        missing, bad = [], []
        for e in entries:
            n = e.get("name")
            p = bundle / n
            if not p.is_file():
                missing.append(n); continue
            if sha256_file(p) != e.get("sha256"):
                bad.append(n)
        r.stage("listed_files_present", not missing, str(missing))
        r.stage("listed_hashes_match", not bad, str(bad))
        listed = set(names)
        extra = []
        for p in bundle.rglob("*"):
            if not p.is_file() or p.name in ENVELOPE:
                continue
            rel = str(p.relative_to(bundle))
            if rel not in listed:
                extra.append(rel)
        r.stage("no_unlisted_payload", not extra, str(sorted(extra)))
        # top-level allow-list (defence in depth)
        top = {p.name for p in bundle.iterdir()}
        r.stage("no_unexpected_top_level", top <= ALLOWED_TOP, str(sorted(top - ALLOWED_TOP)))
        computed = merkle_root(entries)
        raw_root = (bundle / "MERKLE_ROOT.txt").read_bytes()
        r.stage("merkle_root_canonical", raw_root in (computed.encode(), computed.encode() + b"\n"),
                "MERKLE_ROOT.txt must be exactly the lowercase hex root, optionally one newline")
        claimed = raw_root.decode("utf-8", "replace").strip().lower()
        r.stage("merkle_root_matches", computed == claimed, f"computed={computed} claimed={claimed}")
        # Every envelope file that is present must parse and use only known fields.
        for env, known in ENVELOPE_FIELDS.items():
            ep = bundle / env
            if not ep.is_file():
                continue
            try:
                ed = load_json(ep, env)
            except Exception as exc:  # noqa: BLE001
                r.stage(f"envelope_parse:{env}", False, f"{type(exc).__name__}: {exc}"); continue
            r.stage(f"envelope_object:{env}", isinstance(ed, dict), type(ed).__name__)
            if isinstance(ed, dict):
                unknown = sorted(set(ed) - known)
                r.stage(f"envelope_fields:{env}", not unknown, str(unknown))
        r.stage("index_merkle_matches", index.get("merkle_root") == computed,
                f"index={index.get('merkle_root')}")
        r.stage("index_manifest_sha256", index.get("manifest_sha256") == sha256_file(bundle / "MANIFEST.json"),
                "index must bind the manifest bytes")
        r.stage("index_files_exact", set(index.get("files", [])) == listed, "index files vs manifest")
    except Exception as exc:  # noqa: BLE001
        r.stage("structure_error", False, f"{type(exc).__name__}: {exc}")
        return r.document()

    # -- required mode and identity ---------------------------------------
    required = index.get("required_mode", "scientific")
    if required not in MODES:
        r.stage("required_mode_valid", False, str(required)); return r.document()
    r.stage("no_mode_downgrade", MODES[requested_mode] >= MODES[required],
            f"requested={requested_mode} required={required}")

    experiment_id = index.get("experiment_id")
    r.stage("experiment_allowed", experiment_id in set(root.get("allowed_experiments", [])),
            repr(experiment_id))

    try:
        sigdoc = load_json(bundle / "SIGNATURES.json", "signatures")
        r.stage("signatures_schema", sigdoc.get("schema") == "cain42.signatures.v2", repr(sigdoc.get("schema")))
        sigs = sigdoc.get("signatures", [])
        r.stage("signature_fields_exact",
                isinstance(sigs, list) and all(isinstance(x, dict) and set(x) == SIG_FIELDS for x in sigs),
                "each signature must have exactly key_id, role, payload, signature_b64")
        if not r.stage("signature_present", bool(sigs), f"{len(sigs)} signature(s)"):
            return r.document()
        payload = {
            "domain": DOMAIN,
            "experiment_id": experiment_id,
            "merkle_root": computed,
            "index_sha256": sha256_file(bundle / "INDEX.json"),
            "prereg_sha256": sha256_file(bundle / "PREREGISTRATION.json"),
            "raw_sha256": index.get("raw_sha256"),
            "statistics_sha256": index.get("statistics_sha256"),
            "run_record_sha256": sha256_file(bundle / "RUN_RECORD.json"),
            "required_mode": required,
        }
        publisher_ok = False
        publisher_org = None
        for s in sigs:
            kid = s.get("key_id")
            meta = keys.get(kid)
            if not r.stage(f"key_known:{kid}", meta is not None, "key must be in the external registry"):
                continue
            ok, why = key_usable(meta, now)
            r.stage(f"key_usable:{kid}", ok, why)
            if not ok:
                continue
            if s.get("role") != meta.get("role"):
                r.stage(f"key_role:{kid}", False, f"claimed {s.get('role')} actual {meta.get('role')}")
                continue
            if experiment_id not in meta.get("scope", []):
                r.stage(f"key_scope:{kid}", False, f"{experiment_id} not in {meta.get('scope')}")
                continue
            if s.get("payload") != payload:
                r.stage(f"signature_payload:{kid}", False, "declared payload differs from recomputed")
                continue
            ok, why = verify_ed25519(meta.get("public_key_b64", ""), s.get("signature_b64", ""),
                                     canonical(payload))
            r.stage(f"signature_valid:{kid}", ok, why)
            if ok and meta.get("role") == "publisher":
                publisher_ok = True
                publisher_org = meta.get("org")
        r.stage("publisher_signature", publisher_ok, "at least one valid publisher signature")
    except Exception as exc:  # noqa: BLE001
        r.stage("authenticity_error", False, f"{type(exc).__name__}: {exc}")
        return r.document()

    if MODES[requested_mode] < 2:
        # artifact mode stops here, but still verifies the seal below
        pass

    # -- seal --------------------------------------------------------------
    try:
        seal = load_json(bundle / "OMEGA_SEAL.json", "seal")
        r.stage("seal_root_matches", seal.get("bundle_merkle_root") == computed, "seal root")
        r.stage("seal_verdict_allowed", seal.get("verdict") == "ALLOWED" and seal.get("authorizes") is True,
                f"verdict={seal.get('verdict')} authorizes={seal.get('authorizes')}")
        seal_payload = {k: seal.get(k) for k in
                        ("seal_label", "verdict", "authorizes", "bundle_merkle_root", "experiment_id")}
        sby = seal.get("signed_by")
        smeta = keys.get(sby)
        r.stage("seal_signer_known", smeta is not None, repr(sby))
        if smeta:
            ok, why = verify_ed25519(smeta.get("public_key_b64", ""), seal.get("signature_b64", ""),
                                     canonical(seal_payload))
            r.stage("seal_signature_valid", ok, why)
            r.stage("seal_signer_authorised", "seal_signer" in smeta.get("roles", []),
                    str(smeta.get("roles")))
    except Exception as exc:  # noqa: BLE001
        r.stage("seal_error", False, f"{type(exc).__name__}: {exc}")

    has_ts = (bundle / "TIMESTAMPS.json").is_file()
    if MODES[requested_mode] < 2 and not has_ts:
        return r.document()

    # -- provenance (also evaluated in artifact mode when timestamps are present: any
    #    evidence file the bundle carries must verify, or the bundle is denied) --------------------------------------------------------
    try:
        prereg = load_json(bundle / "PREREGISTRATION.json", "prereg")
        run = load_json(bundle / "RUN_RECORD.json", "run")
        r.stage("prereg_experiment_matches", prereg.get("experiment_id") == experiment_id, "prereg id")
        r.stage("run_experiment_matches", run.get("experiment_id") == experiment_id, "run id")
        r.stage("prereg_time_present", bool(prereg.get("frozen_at")), str(prereg.get("frozen_at")))
        r.stage("run_time_present", bool(run.get("started_at") and run.get("finished_at")),
                f"{run.get('started_at')}..{run.get('finished_at')}")
        if prereg.get("frozen_at") and run.get("started_at"):
            r.stage("prereg_before_run", prereg["frozen_at"] < run["started_at"],
                    f"{prereg['frozen_at']} < {run['started_at']}")
        r.stage("run_raw_hash_bound", run.get("raw_sha256") == index.get("raw_sha256"), "raw hash")
        r.stage("run_stats_hash_bound", run.get("statistics_sha256") == index.get("statistics_sha256"),
                "stats hash")
        ts = load_json(bundle / "TIMESTAMPS.json", "timestamps")
        tokens = ts.get("tokens", [])
        kinds = {t.get("kind"): t for t in tokens}
        r.stage("timestamp_prereg_present", "prereg" in kinds, str(list(kinds)))
        r.stage("timestamp_run_present", "run" in kinds, str(list(kinds)))
        rfc = root.get("rfc3161") or {}
        chain_path = trust.get("rfc3161_chain")
        for kind in ("prereg", "run"):
            t = kinds.get(kind, {})
            if t.get("format") == "rfc3161":
                tsr_name = t.get("token_file", "")
                if not safe_rel(tsr_name):
                    r.stage(f"rfc3161_path:{kind}", False, repr(tsr_name)); continue
                data_name = "PREREGISTRATION.json" if kind == "prereg" else "RUN_RECORD.json"
                ok, why, gt = verify_rfc3161(bundle / tsr_name, bundle / data_name, chain_path,
                                             list(rfc.get("allowed_tsa_names", [])))
                r.stage(f"rfc3161_valid:{kind}", ok, why)
                r.stage(f"rfc3161_tsa_allowed:{kind}", bool(rfc.get("enabled")), "trust root enables RFC 3161")
                if ok:
                    r.stage(f"rfc3161_time_declared:{kind}", t.get("time") == gt, f"{t.get('time')} vs {gt}")
                    t["payload_sha256"] = sha256_file(bundle / data_name)
                continue
            if rfc.get("require_external_tsa"):
                r.stage(f"external_tsa_required:{kind}", False, "trust root requires RFC 3161; Ed25519 TSA token refused")
                continue
            tsa = keys.get(t.get("tsa_key_id"))
            r.stage(f"tsa_known:{kind}", tsa is not None, repr(t.get("tsa_key_id")))
            if tsa:
                tp = {k: t.get(k) for k in ("kind", "time", "payload_sha256", "experiment_id")}
                ok, why = verify_ed25519(tsa.get("public_key_b64", ""), t.get("signature_b64", ""),
                                         canonical(tp))
                r.stage(f"tsa_signature:{kind}", ok, why)
                r.stage(f"tsa_role:{kind}", "tsa" in tsa.get("roles", []), str(tsa.get("roles")))
        r.stage("timestamp_prereg_binds_prereg",
                kinds.get("prereg", {}).get("payload_sha256") == sha256_file(bundle / "PREREGISTRATION.json"),
                "prereg timestamp payload")
        r.stage("timestamp_run_binds_run",
                kinds.get("run", {}).get("payload_sha256") == sha256_file(bundle / "RUN_RECORD.json"),
                "run timestamp payload")
        if kinds.get("prereg", {}).get("time") and kinds.get("run", {}).get("time"):
            r.stage("timestamp_order", kinds["prereg"]["time"] < kinds["run"]["time"],
                    f"{kinds['prereg']['time']} < {kinds['run']['time']}")
    except Exception as exc:  # noqa: BLE001
        r.stage("provenance_error", False, f"{type(exc).__name__}: {exc}")

    has_rep = (bundle / "REPLICATION.json").is_file()
    if MODES[requested_mode] < 3 and not has_rep:
        return r.document()

    # -- reproducibility ---------------------------------------------------
    try:
        prereg = load_json(bundle / "PREREGISTRATION.json", "prereg")
        spec = prereg.get("recompute")
        if not isinstance(spec, dict) and (bundle / "RECOMPUTE.json").is_file():
            spec = load_json(bundle / "RECOMPUTE.json", "recompute")
        if not r.stage("recompute_spec_present", isinstance(spec, dict), "prereg.recompute or RECOMPUTE.json"):
            return r.document()
        raw_path = bundle / spec.get("raw_file", "payload/raw_results.json")
        raw = load_json(raw_path, "raw")
        rows = raw.get(spec.get("rows_key", "rows"), [])
        a_field, b_field = spec.get("group_field", "arm"), None
        metric = spec.get("metric", "score")
        ga, gb = spec.get("group_a"), spec.get("group_b")
        av = [float(r[metric]) for r in rows if r.get(a_field) == ga]
        bv = [float(r[metric]) for r in rows if r.get(a_field) == gb]
        r.stage("recompute_groups_nonempty", bool(av) and bool(bv), f"{len(av)} vs {len(bv)}")
        if av and bv:
            observed = (sum(bv) / len(bv)) - (sum(av) / len(av))
            reported = float(spec.get("reported"))
            tol = float(spec.get("tolerance", 1e-6))
            r.stage("recompute_matches", abs(observed - reported) <= tol,
                    f"observed={observed:.9f} reported={reported:.9f}")
            r.stage("recompute_sesoi_met", observed >= float(spec.get("sesoi", 0.0)),
                    f"observed={observed:.9f} sesoi={spec.get('sesoi')}")
    except Exception as exc:  # noqa: BLE001
        r.stage("reproducibility_error", False, f"{type(exc).__name__}: {exc}")

    # -- independent replication ------------------------------------------
    try:
        if not (bundle / "REPLICATION.json").is_file():
            r.stage("independent_replication_present", False, "REPLICATION.json missing")
        else:
            rep = load_json(bundle / "REPLICATION.json", "replication")
            r.stage("replication_report_file_explicit", isinstance(rep.get("report_file"), str)
                    and safe_rel(rep.get("report_file", "")), "report_file must be explicit and relative")
            r.stage("replication_independent_flag", rep.get("independent") is True,
                    str(rep.get("independent")))
            r.stage("replication_experiment_matches", rep.get("experiment_id") == experiment_id,
                    "replication id")
            r.stage("replication_merkle_matches", rep.get("merkle_root") == computed,
                    "replication root")
            rid = rep.get("replicator_id")
            rmeta = keys.get(rid)
            r.stage("replicator_known", rmeta is not None, repr(rid))
            if rmeta:
                ok, why = key_usable(rmeta, now)
                r.stage("replicator_key_usable", ok, why)
                r.stage("replicator_independent", rmeta.get("independent") is True,
                        str(rmeta.get("independent")))
                r.stage("replicator_role", "independent_replicator" in rmeta.get("roles", []),
                        str(rmeta.get("roles")))
                r.stage("replicator_org_differs", rmeta.get("org") != publisher_org,
                        f"{rmeta.get('org')} vs {publisher_org}")
                rp = {k: rep.get(k) for k in
                      ("experiment_id", "merkle_root", "report_sha256", "signed_at", "independent")}
                ok, why = verify_ed25519(rmeta.get("public_key_b64", ""), rep.get("signature_b64", ""),
                                         canonical(rp))
                r.stage("replication_signature_valid", ok, why)
                r.stage("replication_report_present",
                        (bundle / "payload" / rep.get("report_file", "replication_report.md")).is_file(),
                        "independent report file")
                r.stage("replication_report_hash",
                        sha256_file(bundle / "payload" / rep.get("report_file", "replication_report.md"))
                        == rep.get("report_sha256") if (bundle / "payload" / rep.get("report_file", "replication_report.md")).is_file() else False,
                        "report hash")
    except Exception as exc:  # noqa: BLE001
        r.stage("replication_error", False, f"{type(exc).__name__}: {exc}")

    return r.document()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("bundle", type=Path)
    ap.add_argument("--trust-root", type=Path, required=True)
    ap.add_argument("--key-registry", type=Path, required=True)
    ap.add_argument("--root-pubkey", type=Path, required=True)
    ap.add_argument("--mode", choices=sorted(MODES), default="artifact")
    ap.add_argument("--json-out", type=Path)
    args = ap.parse_args()
    try:
        trust, why = load_trust_root(args.bundle, args.trust_root, args.key_registry, args.root_pubkey)
        if trust is None:
            doc = {"schema": "cain42.fail_closed_verifier.v2.result", "mode": args.mode,
                   "verdict": "DENY", "stages": {"trust_root": {"ok": False, "detail": why}},
                   "reasons": [f"trust_root: {why}"], "notice": "fail-closed"}
        else:
            doc = verify(args.bundle, trust, args.mode)
    except Exception as exc:  # noqa: BLE001
        doc = {"schema": "cain42.fail_closed_verifier.v2.result", "mode": args.mode,
               "verdict": "DENY", "stages": {"internal_error": {"ok": False, "detail": str(exc)}},
               "reasons": [f"internal_error: {type(exc).__name__}: {exc}"], "notice": "fail-closed"}
    text = json.dumps(doc, indent=1)
    print(text)
    if args.json_out:
        args.json_out.write_text(text + "\n")
    return 0 if doc["verdict"] == "ALLOW" else 1


if __name__ == "__main__":
    raise SystemExit(main())

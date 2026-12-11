#!/usr/bin/env python3
"""CAIN-43 evidence-weighted memory (standalone prototype).

Five categories:
  A VERIFIED_KNOWLEDGE          authoritative
  B VERIFIED_FAILURE_KNOWLEDGE  authoritative for avoidance
  C PROVISIONAL_HYPOTHESIS      advisory only
  D TRANSFERRED_CAPABILITY       authoritative only after >=2 independent families
  E RETIRED_MECHANISM            inert

Only A, B and qualified D can grant authority. C is never authoritative. E is
never resurrected without a new verification.
"""
from __future__ import annotations
import hashlib, json, time
from dataclasses import dataclass, asdict, field
from pathlib import Path

CATS = {"A": "VERIFIED_KNOWLEDGE", "B": "VERIFIED_FAILURE_KNOWLEDGE",
        "C": "PROVISIONAL_HYPOTHESIS", "D": "TRANSFERRED_CAPABILITY",
        "E": "RETIRED_MECHANISM"}


def canon(o): return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
def h(o): return hashlib.sha256(canon(o)).hexdigest()[:16]


@dataclass
class Record:
    memory_id: str
    category: str
    claim: str
    provenance: str
    version: int
    evidence: list
    validation_history: list
    confidence: float
    task_scope: str
    compute_cost: float
    failure_conditions: list
    expires_at: str | None = None
    families: list = field(default_factory=list)
    retired_reason: str | None = None

    def authoritative(self, now=None):
        if self.category == "E":
            return False
        if self.category == "C":
            return False
        if self.category == "D" and len(set(self.families)) < 2:
            return False
        if self.confidence < 0.6:
            return False
        if self.expires_at and now and now > self.expires_at:
            return False
        return True


class EvidenceMemory:
    def __init__(self, path):
        self.path = Path(path); self.items = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    d = json.loads(line); self.items[d["memory_id"]] = Record(**d)

    def _append(self, r):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as f: f.write(json.dumps(asdict(r), sort_keys=True) + "\n")

    def add(self, category, claim, provenance, evidence, confidence, task_scope, compute_cost,
            failure_conditions, families=(), expires_at=None):
        if category not in CATS: raise ValueError(category)
        mid = h({"claim": claim, "prov": provenance, "evidence": evidence})
        if mid in self.items:
            return self.items[mid]
        r = Record(mid, category, claim, provenance, 1, list(evidence), [], float(confidence),
                   task_scope, float(compute_cost), list(failure_conditions), expires_at,
                   list(families))
        self.items[mid] = r; self._append(r); return r

    def verify(self, mid, evidence, confidence, validation_note):
        r = self.items[mid]
        if h(evidence) != h(r.evidence):
            return False, "evidence mismatch"
        r.validation_history.append({"at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                                     "note": validation_note, "evidence": evidence})
        r.confidence = max(r.confidence, float(confidence))
        self._append(r); return True, "verified"

    def retire(self, mid, reason):
        r = self.items[mid]; r.category = "E"; r.retired_reason = reason; self._append(r); return True

    def query(self, scope, now=None):
        out = []
        for r in self.items.values():
            if r.task_scope not in (scope, "global") and scope not in r.families:
                continue
            out.append({"memory_id": r.memory_id, "category": r.category, "claim": r.claim,
                        "authoritative": r.authoritative(now), "confidence": r.confidence,
                        "advisory_only": not r.authoritative(now)})
        return out

    def authority(self, scope, now=None):
        return [x["claim"] for x in self.query(scope, now) if x["authoritative"]]


def self_test():
    import tempfile
    p = Path(tempfile.mkdtemp(prefix="c43mem-", dir="/tmp/opencode")) / "m.jsonl"
    m = EvidenceMemory(p); out = []
    def add(cid, name, ok, detail=""): out.append({"id": cid, "name": name, "pass": bool(ok), "detail": detail})
    a = m.add("A", "use prefix sums", "exp-1", {"rows": 1}, 0.9, "seq", 12.0, ["empty"])
    add("M1", "verified knowledge authoritative", a.authoritative(), a.category)
    c = m.add("C", "maybe use suffix sums", "pilot", {"rows": 2}, 0.5, "seq", 3.0, ["small n"])
    add("M2", "provisional is not authoritative", not c.authoritative(), c.category)
    b = m.add("B", "window 3 fails on drift", "exp-2", {"rows": 3}, 0.8, "seq", 5.0, ["drift"])
    add("M3", "verified failure authoritative for avoidance", b.authoritative(), b.category)
    d = m.add("D", "prefix sums transfer", "exp-3", {"rows": 4}, 0.8, "seq", 7.0, ["empty"], families=["seq"])
    add("M4", "one-family transfer not authoritative", not d.authoritative(), d.families)
    d.families.append("graph"); d.version += 1; m._append(d)
    add("M5", "two-family transfer authoritative", d.authoritative(), d.families)
    ok, why = m.verify(a.memory_id, {"wrong": 1}, 0.9, "bad")
    add("M6", "evidence mismatch rejected", not ok, why)
    m.retire(a.memory_id, "negative transfer")
    add("M7", "retired inert", not m.items[a.memory_id].authoritative(), m.items[a.memory_id].category)
    e = m.add("A", "old heuristic", "exp-4", {"rows": 5}, 0.9, "seq", 1.0, [], expires_at="2020-01-01T00:00:00Z")
    add("M8", "expired not authoritative", not e.authoritative("2026-01-01T00:00:00Z"), e.expires_at)
    res = {"schema": "cain42.cain43.memory.tests.v1", "tests": len(out),
           "passed": sum(1 for x in out if x["pass"]), "failed": sum(1 for x in out if not x["pass"]),
           "results": out}
    Path(__file__).with_name("MEMORY_TESTS.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"tests": res["tests"], "passed": res["passed"], "failed": res["failed"]}, indent=1))


if __name__ == "__main__":
    self_test()

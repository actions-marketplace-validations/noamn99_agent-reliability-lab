"""Compact, packaged evidence derived from a results/latest.json matrix run."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path
from typing import Any

from .compare import strict_equal
from .coverage import PROBE_IDS
from .rules import RULES

EVIDENCE_VERSION = "1"


def version_key(v: str) -> tuple:
    parts = []
    for p in v.replace("-", ".").split("."):
        parts.append((0, int(p), "") if p.isdigit() else (1, 0, p))
    return tuple(parts)


def build(results: dict[str, Any]) -> dict[str, Any]:
    """Keep only what check-server needs: per case, per client version, status and wire values."""
    needed = {c for r in RULES for c in r.cases + r.fix_evidence}
    needed.update(PROBE_IDS)
    cases: dict[str, dict[str, Any]] = {}
    for r in results["results"]:
        cid = f"{r['scenario']}/{r['case']}"
        if cid not in needed:
            continue
        entry = cases.setdefault(cid, {"title": r.get("title", r["case"]), "basis": r.get("basis", ""), "expected": r["expected"],
                                       "outcomes": {}})
        outcome = {
            "status": r["status"],
            "received": r["wire"]["arguments"] if r["wire"]["tools_call_count"] else None,
            "sent_call": bool(r["wire"]["tools_call_count"]),
            "reason": ((r.get("documented") or {}).get("reason") or r["reason"]) if r["status"] == "DOCUMENTED_LIMITATION" else r["reason"],
            "known_issues": r.get("known_issues", []),
            "documented_source": (r.get("documented") or {}).get("source"),
        }
        # A permitted alternative still passes. Preserve the observed choice for advisories.
        if (r.get("informational") and r["status"] == "PASS" and outcome["sent_call"]
                and r["expected"] is not None and not strict_equal(r["expected"], outcome["received"])):
            outcome["accepted_alternative"] = True
        entry["outcomes"].setdefault(r["client"], {})[r["client_version"]] = outcome
    for cid, case in cases.items():
        for client in results["clients"]:
            row = case["outcomes"].get(client["name"], {}).get(client["version"])
            if not row or row["status"] == "ERROR":
                raise ValueError(f"missing measurement for {cid} on {client['name']}@{client['version']}")
    missing = sorted(needed - set(cases))
    probes = {}
    for cid in PROBE_IDS & cases.keys():
        case = cases.pop(cid)
        probes[cid] = {"expected": case["expected"], "outcomes": {
            name: {v: {k: row[k] for k in ("status", "sent_call", "received")} for v, row in versions.items()}
            for name, versions in case["outcomes"].items()}}
    clients: dict[str, list[str]] = {}
    for c in results["clients"]:
        clients.setdefault(c["name"], []).append(c["version"])
    for name in clients:
        clients[name] = sorted(set(clients[name]), key=version_key)
    return {
        "evidence_version": EVIDENCE_VERSION,
        "source": {"run_started_at": results["started_at"], "git_commit": results["environment"].get("git_commit"),
                   "results_file": "results/latest.json"},
        "clients": clients,
        "missing_cases": missing,
        "probes": probes,
        "cases": cases,
    }


def load(path: Path | None = None) -> dict[str, Any]:
    if path is not None:
        data = json.loads(path.read_text(encoding="utf-8"))
        return build(data) if "results" in data else data
    text = resources.files("arl").joinpath("data/evidence.json").read_text(encoding="utf-8")
    return json.loads(text)

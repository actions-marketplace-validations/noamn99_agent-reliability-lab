#!/usr/bin/env python3
"""Independently re-derive every status in a results file from the raw wire capture.

This does not import the runner's comparison or classification code. It canonicalizes JSON values
with explicit type tags, re-reads the expectations from scenarios/*.json, and recomputes each
verdict. Any disagreement with the recorded status is printed and the script exits 1.

Usage: python scripts/verify_results.py [results/latest.json]
"""
from __future__ import annotations

import collections
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tag(v):
    if v is None:
        return ["null"]
    if isinstance(v, bool):
        return ["bool", v]
    if isinstance(v, (int, float)):
        return ["num", repr(v) if isinstance(v, int) and abs(v) >= 2 ** 53 else float(v)]
    if isinstance(v, str):
        return ["str", v]
    if isinstance(v, list):
        return ["arr", [tag(x) for x in v]]
    return ["obj", sorted((k, tag(x)) for k, x in v.items())]


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "latest.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = {}
    for f in glob.glob(str(ROOT / "scenarios" / "*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        for c in d["cases"]:
            exp = c.get("expect", c.get("payload"))
            acc = ([exp] if exp is not None else []) + c.get("accept", [])
            cases[(d["id"], c["id"])] = (acc, c.get("documented", {}), c.get("known_issues", {}))
    disagreements = []
    counts = collections.Counter()
    for r in data["results"]:
        acc, doc, issues = cases[(r["scenario"], r["case"])]
        wire, pinned = r["wire"], doc.get(r["client"])
        if r.get("command") is None:
            verdict = "UNSUPPORTED"  # the client has no way to express this invocation style
        elif wire["tools_call_count"] == 0:
            if pinned and pinned.get("observed") == "rejected":
                verdict = "DOCUMENTED_LIMITATION"
            elif wire["methods"] or (issues.get(r["client"]) and r["exit_code"] not in (0, None)):
                verdict = "FAIL"
            else:
                verdict = "ERROR"
        else:
            got = tag(wire["arguments"] or {})
            if any(tag(x) == got for x in acc):
                verdict = "PASS"
            elif pinned and "observed_arguments" in pinned and tag(pinned["observed_arguments"]) == got:
                verdict = "DOCUMENTED_LIMITATION"
            else:
                verdict = "FAIL"
        counts[verdict] += 1
        if verdict != r["status"]:
            disagreements.append((r["client"], r["client_version"], r["scenario"], r["case"], r["status"], verdict))
    totals = data["summary"]["totals"]
    summary_ok = all(totals[s] == counts.get(s, 0) for s in ("PASS", "FAIL", "DOCUMENTED_LIMITATION", "UNSUPPORTED", "ERROR"))
    print(f"{len(data['results'])} results re-derived from wire captures: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"disagreements with recorded status: {len(disagreements)}; summary totals consistent: {summary_ok}")
    for d in disagreements:
        print("  ", d)
    return 0 if not disagreements and summary_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

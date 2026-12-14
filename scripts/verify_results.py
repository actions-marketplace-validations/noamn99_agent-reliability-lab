#!/usr/bin/env python3
"""Independently re-derive every status in a results file from the raw wire capture.

This does not import the runner's comparison or classification code. It canonicalizes JSON values
with explicit type tags, re-reads the expectations from scenarios/*.json, and recomputes each
verdict. Any disagreement with the recorded status is printed and the script exits 1.

Usage: python scripts/verify_results.py [--matrix | --defaults] [--baseline FILE] [results/latest.json]
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import tomllib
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


def check_baseline(rows, path: Path) -> bool:
    """Compare only the measured keys, keeping failures already observed in the baseline."""
    def key(row):
        return row["client"], row["client_version"], row["scenario"], row["case"]

    previous = json.loads(path.read_text(encoding="utf-8"))["results"]
    by_key = {key(r): r["status"] for r in previous}
    if len(by_key) != len(previous):
        print("Duplicate observations in the baseline")
        return False
    problems = []
    for row in rows:
        k, current = key(row), row["status"]
        old = by_key.get(k)
        if old is None:
            problems.append((*k, "missing from baseline"))
        elif (old == "PASS" and current != "PASS") or (
            old == "DOCUMENTED_LIMITATION" and current not in {"PASS", "DOCUMENTED_LIMITATION"}
        ) or (old == "FAIL" and current == "UNSUPPORTED"):
            problems.append((*k, f"{old} -> {current}"))
    print(f"Checked {len(rows)} observations against {path.name}. Problems found: {len(problems)}")
    for item in problems:
        print("  ", *item)
    return not problems


def main() -> int:
    parser = argparse.ArgumentParser(description="Recompute recorded verdicts and validate coverage.")
    parser.add_argument("path", nargs="?", type=Path, default=ROOT / "results" / "latest.json")
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument("--matrix", action="store_true", help="require every pinned client and scenario")
    coverage.add_argument("--defaults", action="store_true", help="require every default client and scenario")
    parser.add_argument("--baseline", type=Path, help="reject regressions or missing reference cases")
    args = parser.parse_args()
    path = args.path
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = {}
    for f in glob.glob(str(ROOT / "scenarios" / "*.json")):
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        for c in d["cases"]:
            exp = c.get("expect", c.get("payload"))
            acc = ([exp] if exp is not None else []) + c.get("accept", [])
            cases[(d["id"], c["id"])] = (acc, c.get("documented", {}), c.get("known_issues", {}))
    declared = [(c["name"], c["version"]) for c in data["clients"]]
    selected = [(s["id"], case_id) for s in data["scenarios"] for case_id in s["cases"]]
    if args.matrix or args.defaults:
        config = tomllib.loads((ROOT / "clients.toml").read_text())
        pins = {(name, v) for name, spec in config.items()
                for v in (spec["matrix"] if args.matrix else [spec["default"]])}
        packages = {"fastmcp": "fastmcp", "mcporter": "mcporter", "inspector": "@modelcontextprotocol/inspector",
                    "fastmcp-ts": "@prefecthq/fastmcp-ts"}
        for client in data["clients"]:
            package = packages.get(client["name"])
            if package and client.get(f"package:{package}") != client["version"]:
                print("Installed version does not match the requested version", client["name"], client["version"])
                return 1
        if set(declared) != pins or set(selected) != set(cases):
            print("Matrix does not cover the configured client versions and scenarios")
            return 1
    expected = {(name, ver, sid, cid) for name, ver in declared for sid, cid in selected}
    actual = {(r["client"], r["client_version"], r["scenario"], r["case"]) for r in data["results"]}
    if (not expected or expected != actual or len(actual) != len(data["results"])
            or len(expected) != len(declared) * len(selected)):
        print("Missing, unexpected or duplicate observations")
        return 1
    disagreements = []
    counts = collections.Counter()
    for r in data["results"]:
        acc, doc, issues = cases[(r["scenario"], r["case"])]
        wire, pinned = r["wire"], doc.get(r["client"])
        call = wire["tools_call"]
        if (wire["tools_call_count"] != int(call is not None)
                or wire["methods"].count("tools/call") != wire["tools_call_count"]
                or (call is not None and call.get("method") != "tools/call")
                or tag((call or {}).get("params", {}).get("arguments")) != tag(wire["arguments"])):
            print("Inconsistent captured call", r["client"], r["client_version"], r["case"])
            return 1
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
    summary_ok = summary_ok and totals["total"] == len(expected)
    by_client = collections.defaultdict(collections.Counter)
    for row in data["results"]:
        by_client[f"{row['client']}@{row['client_version']}"][row["status"]] += 1
    expected_counts = {k: {s: counter.get(s, 0) for s in totals if s != "total"} | {"total": sum(counter.values())}
                       for k, counter in by_client.items()}
    summary_ok = summary_ok and data["summary"]["by_client"] == expected_counts
    print(f"{len(data['results'])} results re-derived from wire captures: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    print(f"disagreements with recorded status: {len(disagreements)}; summary totals consistent: {summary_ok}")
    for d in disagreements:
        print("  ", d)
    if disagreements or not summary_ok or counts["ERROR"]:
        return 1
    if args.baseline and not check_baseline(data["results"], args.baseline):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

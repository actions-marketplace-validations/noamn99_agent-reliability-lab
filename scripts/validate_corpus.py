#!/usr/bin/env python3
"""Run arl check-server over the validation corpus and the controls; write validation/RESULTS.md.

The corpus is a set of tools/list dumps from openly licensed MCP servers (see validation/corpus.json).
Controls are hand-written schemas with a known expected outcome. Exits 1 if a control does not match.

Usage: python scripts/validate_corpus.py [--check]   (--check: do not rewrite RESULTS.md / results.json)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from arl import check, evidence  # noqa: E402
from arl.compare import strict_equal  # noqa: E402
from arl.schema_util import normalize_tools  # noqa: E402

VAL = ROOT / "validation"
EXPECTED_CONTROLS = {
    # control file -> {target selection -> sorted [(rule, parameter, severity)]}
    "controls/clean.json": {"latest": [], "all": []},
    "controls/string-or-list.json": {
        "latest": [("ARL009", "area", "info")],
        "all": [("ARL009", "area", "info")],
    },
    "controls/json-string-union.json": {
        "latest": [("ARL008", "code", "warning"), ("ARL008", "cursor", "warning"),
                   ("ARL008", "options", "warning")],
    },
    "controls/risky.json": {
        "latest": [("ARL001", "tree", "warning"), ("ARL002", "anything", "error"), ("ARL003", "nb", "info"),
                   ("ARL005", "user_id", "warning"), ("ARL006", "nb2", "info"), ("ARL007", "ao", "warning"),
                   ("ARL007", "ia", "warning")],
        "all": [("ARL001", "tree", "warning"), ("ARL002", "anything", "error"), ("ARL003", "nb", "info"),
                ("ARL004", "maybe", "error"), ("ARL005", "user_id", "warning"), ("ARL006", "nb2", "info"),
                ("ARL007", "ao", "warning"), ("ARL007", "ia", "warning")],
    },
}


# These controls exercise upstream fixes. Keep the mapping independent of the
# detector so a missing finding cannot validate itself. Only retire a finding
# when every selected release sent the expected value for every relevant input.
CONTROL_PROBES = {
    ("ARL009", "area"): ("string-or-list/nullable-ref-string-first",),
    ("ARL001", "tree"): ("schema-refs/ref-object",),
    ("ARL002", "anything"): ("boolean-subschemas/true-schema-text",),
    ("ARL004", "maybe"): ("unions-and-nullables/nullable-int-value", "unions-and-nullables/nullable-int-null"),
    ("ARL007", "ao"): ("unions-and-nullables/type-array-array-object-array",
                       "unions-and-nullables/type-array-array-object-object"),
    ("ARL007", "ia"): ("unions-and-nullables/type-array-integer-array-array",
                       "unions-and-nullables/type-array-integer-array-integer"),
    ("ARL008", "code"): ("json-string-unions/integer-first", "json-string-unions/integer-text-first"),
    ("ARL008", "cursor"): ("json-string-unions/null-first",),
    ("ARL008", "options"): ("json-string-unions/object-last",),
}


def probe_passed(ev: dict, cid: str, name: str, version: str) -> bool:
    case = ev["cases"][cid]
    row = case["outcomes"].get(name, {}).get(version, {})
    if row.get("status") not in {"PASS", "FAIL", "DOCUMENTED_LIMITATION"}:
        raise ValueError(f"Inconclusive control probe {cid} on {name}@{version}")
    if row["status"] != "PASS":
        return False
    if (row.get("accepted_alternative") and row["sent_call"]
            and not strict_equal(row["received"], case["expected"])):
        return False
    if not row["sent_call"] or not strict_equal(row["received"], case["expected"]):
        raise ValueError(f"Inconsistent passing probe {cid} on {name}@{version}")
    return True


def expected_triples(ev: dict, selection: str, baseline: list) -> list:
    expected = []
    targets = check.parse_targets([selection], ev)
    for rule, parameter, severity in baseline:
        probes = CONTROL_PROBES.get((rule, parameter), ())
        if not probes:
            expected.append([rule, parameter, severity])
            continue
        # Inspect every probe even after a failure. A documented limitation or
        # accepted alternative still needs an advisory after the last failure clears.
        remaining = {ev["cases"][cid]["outcomes"][name][version]["status"]
                     for cid in probes for name, versions in targets.items() for version in versions
                     if not probe_passed(ev, cid, name, version)}
        if remaining:
            expected.append([rule, parameter, severity if "FAIL" in remaining else "info"])
    return sorted(expected)


def run(path: Path, ev: dict, selection: str) -> dict:
    tools = normalize_tools(json.loads(path.read_text(encoding="utf-8")))
    targets = check.parse_targets(None if selection == "latest" else ["all"], ev)
    return check.evaluate(tools, ev, targets, source={"schema": str(path.relative_to(ROOT))})


def triples(report: dict) -> list:
    return sorted([f["rule"], f["parameter"], f["severity"]] for f in report["findings"])


def main() -> int:
    write = "--check" not in sys.argv
    ev = evidence.load()
    ok = True
    rows, out = [], {"evidence_measured_at": ev["source"].get("run_started_at"), "controls": {}, "corpus": []}
    for rel, expected in EXPECTED_CONTROLS.items():
        for selection, baseline in expected.items():
            want = expected_triples(ev, selection, baseline)
            report = run(VAL / rel, ev, selection)
            got = triples(report)
            match = got == want
            ok &= match
            out["controls"][f"{rel}@{selection}"] = {"expected": want, "got": got, "match": match}
            details = f"MISMATCH expected {want}, got {got}, inconclusive {report['inconclusive']}"
            print(f"control {rel} [{selection}]: {'OK' if match else details}")
    for entry in json.loads((VAL / "corpus.json").read_text(encoding="utf-8")):
        latest = run(VAL / entry["file"], ev, "latest")
        allv = run(VAL / entry["file"], ev, "all")
        rec = {"package": entry["package"], "version": entry["version"], "tools": latest["tools_checked"],
               "parameters": latest["parameters_checked"], "latest": latest["summary"], "all": allv["summary"],
               "latest_findings": [f"{f['rule']} ({f['severity']}) {f['tool']}.{f['parameter']}" for f in latest["findings"]],
               "all_rules": sorted({f["rule"] for f in allv["findings"]})}
        out["corpus"].append(rec)
        s, a = latest["summary"], allv["summary"]
        rows.append(f"| {entry['package']} | {entry['version']} | {entry['license']} | {rec['tools']} | {rec['parameters']} | "
                    f"{s['error']}/{s['warning']}/{s['info']} | {a['error']}/{a['warning']}/{a['info']} "
                    f"({', '.join(rec['all_rules']) or '-'}) |")
        print(f"{entry['package']}@{entry['version']}: latest {s} all {a}")
    tot_tools = sum(r["tools"] for r in out["corpus"])
    tot_params = sum(r["parameters"] for r in out["corpus"])
    flagged = [f"{r['package']}: {x}" for r in out["corpus"] for x in r["latest_findings"]]
    if write:
        md = [
            "# check-server validation",
            "",
            "Generated by `python scripts/validate_corpus.py` from the packaged evidence "
            f"(measured {out['evidence_measured_at']}). Count columns are error/warning/info.",
            "",
            "## Controls",
            "",
            "| Control | Targets | Expected = observed |",
            "| --- | --- | --- |",
        ]
        md += [f"| {k.split('@')[0]} | {k.split('@')[1]} | {'yes' if v['match'] else 'NO'} |" for k, v in out["controls"].items()]
        md += [
            "",
            f"## Real servers ({len(out['corpus'])} packages, {tot_tools} tools, {tot_params} top-level parameters)",
            "",
            "| Package | Version | License | Tools | Params | Latest clients (E/W/I) | All measured versions (E/W/I, rules) |",
            "| --- | --- | --- | --- | --- | --- | --- |",
            *rows,
            "",
            "Findings against the latest measured client releases:",
            "",
            *([f"- {x}" for x in flagged] or ["- none"]),
            "",
            "Tool schemas in `validation/schemas/` are unmodified `tools/list` output from the listed packages, "
            "redistributed under their licenses for interoperability testing. Copyright remains with their authors.",
            "",
        ]
        (VAL / "RESULTS.md").write_text("\n".join(md), encoding="utf-8")
        (VAL / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

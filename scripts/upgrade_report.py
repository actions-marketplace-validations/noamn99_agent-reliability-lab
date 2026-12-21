#!/usr/bin/env python3
"""Build a self-contained client comparison from the saved server corpus and packaged evidence."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from itertools import pairwise, permutations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arl import check, evidence, upgrade
from arl.compare import strict_equal
from arl.schema_util import normalize_tools


def build(ev: dict) -> dict:
    entries = json.loads((ROOT / "validation/corpus.json").read_text(encoding="utf-8"))
    packages, schemas = [], []
    for item in entries:
        path = ROOT / "validation" / item["file"]
        tools = normalize_tools(json.loads(path.read_text(encoding="utf-8")))
        schemas.append(tools)
        packages.append({"name": item["package"], "version": item["version"], "file": "validation/" + item["file"],
                         "tools": len(tools), "parameters": sum(len(t["inputSchema"].get("properties", {})) for t in tools)})
    pairs, cases, matches, examples = [], {}, {}, {}
    example_fields = []
    for client, versions in ev["clients"].items():
        for old, new in permutations(versions, 2):
            pair = upgrade.Pair(client, old, new)
            rows, counts, changes = [], Counter(), {}
            for index, schema in enumerate(schemas):
                report = check.evaluate(schema, ev, pair.targets, pair=pair, include_coverage=True)
                extra = report["coverage"]
                counts.update(extra["summary"])
                if not pairs:
                    example_fields.extend({"package": index, "tool": f["tool"], "parameter": f["parameter"],
                                           "cases": f["cases"]} for f in extra["fields"] if f["source"] == "example")
                for item in extra["examples"]:
                    cid = item["case"]
                    sample = examples.setdefault(cid, {"shape": item["shape"], "expected": item["expected"],
                                                       "accepted": item.get("accepted"), "fields": 0, "observations": {}})
                    sample["observations"].update(item["observations"])
                    if not pairs:
                        sample["fields"] += item["fields"]
                    changes[cid] = item["change"]
                for row in report["upgrade"]["comparisons"]:
                    key = (index, row["tool"], row["parameter"], row["rule"], row["case"])
                    if key not in matches:
                        matches[key] = {"id": len(matches), "package": index, "tool": row["tool"],
                                        "parameter": row["parameter"], "rule": row["rule"], "case": row["case"]}
                    sample = cases.setdefault(row["case"], {"expected": row["expected"], "observations": {}})
                    sample["observations"][client + "@" + old] = row["before"]
                    sample["observations"][client + "@" + new] = row["after"]
                    rows.append({**row, "match": matches[key]["id"]})
            summary = upgrade.summarize(pair, rows)["summary"]
            decisions = {level: bool(check.exit_code({"upgrade": {"comparisons": rows}}, level))
                         for level in (*upgrade.SEVERITY_ORDER, "none")}
            pairs.append({"client": client, "baseline": old, "candidate": new, "summary": summary,
                          "coverage": dict(counts), "example_changes": changes,
                          "decisions": decisions, "rows": [[row["match"], row["change"]] for row in rows]})
    if not pairs:
        raise ValueError("two measured releases of one client are required")
    matched_fields = len({key[:3] for key in matches})
    return {"evidence": ev["source"], "clients": {n: v for n, v in ev["clients"].items() if len(v) > 1},
            "packages": packages, "matched_fields": matched_fields, "cases": cases,
            "examples": examples, "example_fields": example_fields,
            "matches": list(matches.values()), "pairs": pairs, "levels": upgrade.SEVERITY_ORDER}


def add_replays(data: dict, source: Path) -> None:
    """Include a local run only when every expected field appears exactly once per client."""
    expected = {(data["packages"][f["package"]]["name"], f["tool"], f["parameter"]): f["cases"]
                for f in data["example_fields"]}
    grouped, seen = {}, set()
    required = {name + "@" + versions[-1] for name, versions in data["clients"].items()}
    for line in source.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        name, pkg, tool = row["client"], row["package"], row["tool"]
        if name not in required or (name, pkg, tool) in seen or not row["fields"]:
            raise ValueError(f"Unexpected or duplicate local replay for {name} {pkg} {tool}")
        seen.add((name, pkg, tool))
        group = grouped.setdefault(name, {"tools": [], "fields": 0, "matched": 0, "different": 0,
                                          "unobserved": 0, "exact_calls": 0})
        observed = row["received"]
        for field, info in row["fields"].items():
            if info["case"] not in expected.get((pkg, tool, field), ()) or field not in row["sent"]:
                raise ValueError(f"Unexpected field {pkg} {tool} {field}")
            example = data["examples"][info["case"]]
            choices = example.get("accepted") or [example["expected"]]
            # Lab parameter names can differ from those in the saved tool schema.
            if not any(isinstance(choice, dict) and len(choice) == 1
                       and strict_equal(next(iter(choice.values())), row["sent"][field])
                       for choice in choices):
                raise ValueError(f"Unexpected example value for {pkg} {tool} {field} ({info['case']})")
            state = "unobserved"
            if row["calls"] == 1 and isinstance(observed, dict) and row["status"] in ("PASS", "FAIL"):
                state = "matched" if field in observed and strict_equal(row["sent"][field], observed[field]) else "different"
            if info["outcome"] != ("match" if state == "matched" else state):
                raise ValueError(f"Inconsistent field result for {pkg} {tool} {field}")
            group[state] += 1
            group["fields"] += 1
        exact = row["calls"] == 1 and row["status"] == "PASS" and strict_equal(observed, row["sent"])
        group["exact_calls"] += int(exact)
        group["tools"].append({"package": pkg, "tool": tool, "fields": len(row["fields"]), "exact": exact,
                               "sent": row["sent"], "received": observed})
    if set(grouped) != required or any(g["fields"] != len(expected) for g in grouped.values()):
        raise ValueError("Incomplete local field replay")
    data["replays"] = grouped


def markdown(data: dict) -> str:
    packages = data["packages"]
    tools = sum(p["tools"] for p in packages)
    parameters = sum(p["parameters"] for p in packages)
    lines = ["## Impact of client upgrades on the saved MCP schemas", "",
             (f"{len(packages)} packages · {tools} tools · {parameters} parameters. "
             f"{data['matched_fields']} parameters matched {len(data['cases'])} distinct rule cases."), "",
             (f"Another {len(data['example_fields'])} fields have advisory examples across "
              f"{len(data['examples'])} inputs. The failure policy uses only the rule cases."), "",
             "| Client | Baseline | Candidate | Regressions | Resolved | Improved | Same severity | Inconclusive |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for row in data["pairs"]:
        name = row["client"]
        if (row["baseline"], row["candidate"]) in pairwise(data["clients"][name]):
            counts = row["summary"]
            lines.append(f"| {name} | {row['baseline']} | {row['candidate']} | {counts['regressions']} | "
                         f"{counts['resolved']} | {counts['improved']} | {counts['unchanged']} | "
                         f"{counts['inconclusive']} |")
    lines += ["", "Each row counts parameter and case matches. A single measured behavior can affect many fields.",
              "The table uses adjacent releases in the recorded matrix. Unmatched fields remain unassessed.",
              f"Recorded {data['evidence'].get('run_started_at')}. No server was contacted to generate this report.", ""]
    if data.get("replays"):
        lines += ["### Separate local input replays", "",
                  "| Client | Exact calls | Fields matched | Different | Unobserved |",
                  "| --- | ---: | ---: | ---: | ---: |"]
        for label, group in data["replays"].items():
            lines.append(f"| {label} | {group['exact_calls']}/{len(group['tools'])} | "
                         f"{group['matched']}/{group['fields']} | {group['different']} | {group['unobserved']} |")
        lines += ["", "One synthetic value per selected field. The local recorder served the saved input schemas.", ""]
    return "\n".join(lines)


def render(data: dict) -> str:
    template = (ROOT / "scripts/upgrade_template.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    return template.replace("__ARL_PAYLOAD__", payload)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="write the interactive, offline HTML report")
    parser.add_argument("--summary", type=Path, help="write the Markdown comparison of adjacent measured releases")
    parser.add_argument("--evidence", type=Path, help="use a historical matrix or evidence JSON")
    parser.add_argument("--replays", type=Path, help="include the validated JSONL from validation.replay_field_coverage")
    args = parser.parse_args()
    data = build(evidence.load(args.evidence))
    if args.replays:
        add_replays(data, args.replays)
    if args.html:
        args.html.write_text(render(data), encoding="utf-8")
    if args.summary:
        args.summary.write_text(markdown(data), encoding="utf-8")
    else:
        print(markdown(data), end="")


if __name__ == "__main__":
    main()

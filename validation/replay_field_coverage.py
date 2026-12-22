"""Replay synthetic input against saved tool schemas on the local recorder. No upstream tools run."""
from __future__ import annotations

import argparse
import json
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jsonschema import Draft202012Validator

from arl import check, evidence
from arl.clients import ClientInstall, detect_version
from arl.compare import strict_equal
from arl.runner import run_case
from arl.scenarios import Case, Scenario
from arl.schema_util import normalize_tools

ROOT = Path(__file__).resolve().parents[1]
VAL = ROOT / "validation"


def extra(name, prop):
    """Fill other required fields so each selected example is part of a schema-valid input."""
    if prop.get("enum"):
        return prop["enum"][0]
    if prop.get("format") == "uuid":
        return "123e4567-e89b-42d3-a456-426614174000"
    if prop.get("format") == "uri":
        return "https://example.com/"
    if name == "nextThoughtNeeded":
        return False
    if prop.get("type") == "array":
        return []
    if prop.get("type") == "object" or name == "permissions":
        return {}
    return "example"


def requests(ev):
    """Select a single recorded example per eligible field. Omit unsupported optional fields."""
    for entry in json.loads((VAL / "corpus.json").read_text(encoding="utf-8")):
        tools = normalize_tools(json.loads((VAL / entry["file"]).read_text(encoding="utf-8")))
        for tool in tools:
            schema = tool["inputSchema"]
            result = check.evaluate([tool], ev, check.parse_targets(None, ev), include_coverage=True)
            selected = {}
            values = {}
            for field in result["coverage"]["fields"]:
                if field["source"] != "example" or not field["measured"]:
                    continue
                cid = field["measured"][0]
                if field["shape"] == "string":
                    cid = "typed-primitives/string-leading-zero"
                selected[field["parameter"]] = cid
                values[field["parameter"]] = next(iter(ev["probes"][cid]["expected"].values()))
            if not selected:
                continue
            for key in schema.get("required", []):
                if key not in values:
                    values[key] = extra(key, schema["properties"][key])
            Draft202012Validator(schema).validate(values)
            args = tuple(k + "=" + (v if isinstance(v, str) else json.dumps(v, separators=(",", ":")))
                         for k, v in values.items())
            case = Case("fields", "Representative arguments", tool["name"], "kv", args=args, expect=values)
            fixture = {"name": tool["name"], "inputSchema": schema}
            scenario = Scenario("field-coverage", "Saved input schema", "Local echo only", [fixture], (case,))
            yield entry["package"], scenario, case, selected


def replay(task):
    client, (package, scenario, case, selected) = task
    result = run_case(client, scenario, case, timeout=90)
    wire = result["wire"]
    args = wire["arguments"]
    received = wire["tools_call_count"] == 1 and wire["tools_call"]["params"]["name"] == case.tool
    checked = isinstance(args, dict) and received and result["status"] in ("PASS", "FAIL")
    details = {}
    for k, cid in selected.items():
        state = "unobserved"
        if checked:
            state = "match" if k in args and strict_equal(case.expect[k], args[k]) else "different"
        details[k] = {"case": cid, "outcome": state}
    return {"package": package, "tool": case.tool, "client": client.label, "status": result["status"],
            "calls": wire["tools_call_count"], "exit": result["exit_code"], "fields": details,
            "sent": case.expect, "received": args}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    clients = [ClientInstall(n, info["default"]) for n, info in tomllib.loads((ROOT / "clients.toml").read_text()).items()]
    jobs = list(requests(evidence.load()))
    print(f"{len(jobs)} local input schemas with {sum(len(j[3]) for j in jobs)} fields per client.", flush=True)
    for client in clients:
        if not client.installed() or detect_version(client)["reported_version"] != client.version:
            raise SystemExit(f"Install the pinned client {client.label}")
    tasks = [(client, job) for job in jobs for client in clients]
    with args.output.open("w", encoding="utf-8") as out, ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for i, row in enumerate(pool.map(replay, tasks), 1):
            print(json.dumps(row, sort_keys=True), file=out, flush=True)
            if i % 50 == 0 or i == len(tasks):
                print(f"{i}/{len(tasks)}", flush=True)


if __name__ == "__main__":
    main()

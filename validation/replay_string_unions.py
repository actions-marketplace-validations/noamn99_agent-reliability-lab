"""Replay the three boolean fields from the saved Sequential Thinking input schema.

Run from the checkout with 'python -m validation.replay_string_unions' after
installing default clients. The recording server never runs the original tool.
"""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from jsonschema import Draft202012Validator

from arl.cli import load_clients
from arl.runner import run_case
from arl.scenarios import Case, Scenario

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "validation/schemas/modelcontextprotocol__server-sequential-thinking.json"
FLAGS = ("isRevision", "needsMoreThoughts", "nextThoughtNeeded")
INPUT = {"thought": "Example", "thoughtNumber": 1, "totalThoughts": 1, **dict.fromkeys(FLAGS, False)}


def scenario(use_anyof: bool) -> Scenario:
    raw = json.loads(SCHEMA.read_text(encoding="utf-8"))
    tools = raw if isinstance(raw, list) else raw["tools"]
    tool = next(t for t in tools if t["name"] == "sequentialthinking")
    schema = deepcopy(tool["inputSchema"])
    if use_anyof:
        for field in FLAGS:
            prop = schema["properties"][field]
            prop["anyOf"] = [{"type": kind} for kind in prop.pop("type")]
    Draft202012Validator(schema).validate(INPUT)
    shape = "anyof" if use_anyof else "original"
    case = Case("three-flags", shape, tool["name"], "json", payload=INPUT, expect=INPUT,
                basis="Each flag is an explicit JSON boolean admitted by the schema.")
    # Serve inputSchema alone. The fixture echoes arguments and does not
    # implement the original tool's output contract.
    return Scenario(shape, shape, "Boolean inputs", [{"name": tool["name"], "inputSchema": schema}], (case,))


def main() -> None:
    clients = load_clients(ROOT / "clients.toml", False, None)
    if any(not c.installed() for c in clients):
        raise SystemExit("Install the default clients first with python -m arl install")
    for use_anyof in (False, True):
        sc = scenario(use_anyof)
        for client in clients:
            row = run_case(client, sc, sc.cases[0], timeout=90)
            if row["wire"]["tools_call_count"] != 1 or row["exit_code"] != 0:
                raise SystemExit(f"{client.label} did not complete a single call for {sc.id}")
            args = row["wire"]["arguments"]
            valid = Draft202012Validator(sc.tools[0]["inputSchema"]).is_valid(args)
            print(json.dumps({"schema": sc.id, "client": client.label, "status": row["status"],
                              "valid": valid, "arguments": args}, sort_keys=True))


if __name__ == "__main__":
    main()

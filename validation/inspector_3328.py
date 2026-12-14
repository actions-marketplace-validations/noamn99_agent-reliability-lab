"""Reproduce the JSON argument comparisons for MCP Inspector issue #3328.

Run from the root of Agent Reliability Lab after installing default clients.
    PYTHONPATH=. python validation/inspector_3328.py > observed.json
This experiment does not contribute to the main compatibility totals.
"""
import json
import platform
import subprocess
from concurrent.futures import ThreadPoolExecutor

from arl import __version__
from arl.clients import ClientInstall, detect_version
from arl.runner import execute
from arl.scenarios import Case, Scenario

CLIENTS = [
    ClientInstall("inspector", "2.19.0"),
    ClientInstall("mcporter", "0.18.0"),
    ClientInstall("fastmcp", "4.2.9"),
]
BIG = 9007199254740993
INT = {"type": "integer"}
STRING = {"type": "string"}
BRANCHES = [INT, {"type": "null"}]
# Keep the property name and the CLI invocation identical across schema variants.
CASES = [
    ("number-control", INT, 7),
    ("string-control", STRING, "01"),
    ("unsafe-integer", INT, BIG),
    ("quoted-as-integer", INT, str(BIG)),
    ("quoted-as-string", STRING, str(BIG)),
    ("quoted-as-union", {"type": ["integer", "string"]}, str(BIG)),
    ("leading-zero", INT, "01"),
    ("boolean", {"type": "boolean"}, "yes"),
    ("invalid-integer", INT, "abc"),
    ("nullable-anyOf", {"anyOf": BRANCHES}, "abc"),
    ("nullable-type-list", {"type": ["integer", "null"]}, "abc"),
    ("nullable-oneOf", {"oneOf": BRANCHES}, "abc"),
    ("null-control", {"anyOf": BRANCHES}, None),
]


def observe(pair):
    client, (name, schema, value) = pair
    payload = {"v": value}
    case = Case(name, name, "echo_raw", "json", payload=payload, expect=payload)
    tool = {
        "name": case.tool,
        "description": "Log the incoming value before any validation.",
        "inputSchema": {"type": "object", "properties": {"v": schema}},
    }
    scenario = Scenario("inspector-3328", "Raw JSON", "", [tool], (case,))
    run = execute(client, scenario, case, timeout=60)
    calls = [msg for msg in run.messages if msg.get("method") == "tools/call"]
    if run.timed_out or run.command is None or run.exit_code is None:
        raise RuntimeError(f"{client.label} {name} did not run")
    if len(calls) == 1 and run.exit_code == 0:
        received = calls[0]["params"]["arguments"]
        same = json.dumps(received, sort_keys=True) == json.dumps(payload, sort_keys=True)
        outcome = "preserved" if same else "changed"
    elif not calls and run.exit_code != 0 and value == BIG and (
        "UNSUPPORTED_NUMERIC_PRECISION" in run.stderr
        or ("integer" in run.stderr.lower() and "quote" in run.stderr.lower())
    ):
        outcome = "refused"
    else:
        raise RuntimeError(f"{client.label} {name}, unexpected invocation: {run.stderr}")
    return {
        "client": client.label, "case": name, "schema": schema, "input": payload,
        "outcome": outcome, "exit": run.exit_code, "call": calls[0] if calls else None,
        "command": run.command, "stderr_first_line": run.stderr.strip().partition("\n")[0],
    }


def main():
    for client in CLIENTS:
        if not client.installed():
            raise SystemExit(f"Install {client.label} in this checkout first")
        versions = detect_version(client)
        package = "@modelcontextprotocol/inspector" if client.name == "inspector" else client.name
        if versions.get("package:" + package) != client.version:
            raise SystemExit(f"Expected {client.label}, found {versions}")
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(observe, ((c, case) for c in CLIENTS for case in CASES)))
    print(json.dumps({
        "arl": __version__, "platform": platform.system(), "python": platform.python_version(),
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "results": rows,
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

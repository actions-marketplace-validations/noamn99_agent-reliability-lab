"""Replay the eight agent-browser header recordings against the local ARL fixture.

Run python -m validation.replay_agent_browser_headers path/to/mcp-tools.json
after installing the clients listed in the recording. No browser is started.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

from arl.clients import ClientInstall, detect_version
from arl.runner import run_case
from arl.scenarios import Case, Scenario

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "report" / "agent-browser-headers.html"
NAME = "agent_browser_connect"
DIGEST = "818f082dbc1891a103759837ff16b05712ddf597cccf562320a1a8a9aef555fe"
CLIENTS = (("fastmcp-ts", "1.19.0"), ("fastmcp", "4.2.9"), ("mcporter", "0.18.0"), ("inspector", "2.19.0"))
OBJECT = {"Accept-Language": "en"}
INPUTS = {"object": OBJECT, "string": json.dumps(OBJECT, separators=(",", ":"))}
TARGET = "https://example.invalid"


def load_tool(catalog: dict) -> dict:
    item, = (t for t in catalog["tools"] if t.get("name") == NAME)
    schema = item["inputSchema"]
    data = json.dumps(schema, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    if hashlib.sha256(data).hexdigest() != DIGEST:
        raise ValueError("Use the pinned agent-browser 0.45.1 input schema")
    return {"name": NAME, "inputSchema": schema}


def recorded() -> list[dict]:
    html = PAGE.read_text(encoding="utf-8")
    match = re.search(r'<script type="application/json" id="captures">(.*?)</script>', html, re.S)
    if not match:
        raise ValueError("Missing header captures")
    return json.loads(match[1])


def replay(tool: dict) -> list[dict]:
    result = []
    for name, version in CLIENTS:
        client = ClientInstall(name, version)
        if not client.installed() or detect_version(client).get("reported_version") != version:
            raise SystemExit(f"Install the recorded client {client.label} first")
        for form, headers in INPUTS.items():
            body = {"target": TARGET, "headers": headers}
            case = Case(form, form, NAME, "json", payload=body, expect=body,
                        basis="The catalog permits both object and string values.")
            sc = Scenario("agent-browser-headers", "Headers", "Recorded inputs", [tool], (case,))
            row = run_case(client, sc, case, timeout=90)
            wire = row["wire"]
            if (row["exit_code"] != 0 or wire["tools_call_count"] != 1
                    or wire["tools_call"]["params"]["name"] != NAME):
                raise SystemExit(f"Expected one successful local call for {client.label} / {form}")
            result.append({"client": client.label, "form": form, "input": body,
                           "received": wire["arguments"], "exit": row["exit_code"]})
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--print-only", action="store_true", help="Print fresh captures without comparing")
    args = parser.parse_args()
    tool = load_tool(json.loads(args.catalog.read_text(encoding="utf-8")))
    actual = replay(tool)
    print(json.dumps(actual, indent=2))
    if not args.print_only and actual != recorded():
        raise SystemExit("Local measurements differ from the saved recordings")


if __name__ == "__main__":
    main()

"""Replay a FastMCP upgrade against a saved AWS Pricing input schema, entirely locally."""
from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from arl.clients import ClientInstall, detect_version
from arl.compare import strict_equal
from arl.runner import run_case
from arl.scenarios import Case, Scenario

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "validation/schemas/awslabs.aws-pricing-mcp-server.json"
VERSIONS = ("4.2.9", "4.2.10")
SERVICE = {"service_code": "AmazonEC2"}
OPTIONS = {"pricing_terms": ["OnDemand"]}


def scenario() -> Scenario:
    raw = json.loads(SCHEMA.read_text(encoding="utf-8"))
    schema = next(t for t in raw["tools"] if t["name"] == "get_pricing")["inputSchema"]
    # Advertise only the tool's input contract. Our local recorder echoes the arguments.
    tool = {"name": "get_pricing", "inputSchema": schema}
    base = ("service_code=AmazonEC2",)
    case = Case("object", "Filter pricing terms", tool["name"], "kv",
                args=base + ('output_options={"pricing_terms":["OnDemand"]}',),
                expect={**SERVICE, "output_options": OPTIONS})
    control = Case("control", "Omit the optional filter", tool["name"], "kv", args=base, expect=SERVICE)
    return Scenario("pricing", "Pricing", "FastMCP upgrade", [tool], (case, control))


def main() -> None:
    demo = scenario()
    validator = Draft202012Validator(demo.tools[0]["inputSchema"])
    for version in VERSIONS:
        client = ClientInstall("fastmcp", version)
        if not client.installed() or detect_version(client).get("package:fastmcp") != version:
            raise SystemExit(f"Install the pinned client {client.label} first")
        for case in demo.cases:
            validator.validate(case.expect)
            row = run_case(client, demo, case, timeout=90)
            wire = row["wire"]
            if row["exit_code"] != 0 or wire["tools_call_count"] != 1 or (
                    wire["tools_call"]["params"]["name"] != case.tool):
                raise SystemExit(f"{client.label} {case.id} did not complete exactly one call")
            actual = wire["arguments"]
            valid = validator.is_valid(actual)
            print(json.dumps({"client": client.label, "case": case.id, "arguments": actual,
                              "exit": row["exit_code"], "schema_valid": valid}, sort_keys=True))
            expected = case.expect
            if version == "4.2.9" and case.id == "object":
                expected = {**SERVICE, "output_options": case.args[1].split("=", 1)[1]}
            if not strict_equal(actual, expected) or valid != (row["status"] == "PASS"):
                raise SystemExit(f"Unexpected result for {client.label} {case.id}")


if __name__ == "__main__":
    main()

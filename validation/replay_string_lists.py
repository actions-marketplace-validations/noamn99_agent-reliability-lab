"""Replay list-valued arguments against input schemas on the local recorder."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator

from arl.clients import ClientInstall, detect_version
from arl.compare import strict_equal
from arl.runner import run_case
from arl.scenarios import Case, Scenario
from arl.schema_util import normalize_tools
from validation.replay_pricing_upgrade import SCHEMA, VERSIONS

LITRADAR_BLOB = "e25b3e5bb844ab413c03ab87b2738484adabbaf2"


def inputs(litradar: Path | None = None):
    if litradar is None:
        listing = SCHEMA.read_bytes()
        name = "get_pricing"
        base = {"service_code": "AmazonEC2"}
        samples = {"region": ["us-east-1", "us-west-2"]}
    else:
        listing = litradar.read_bytes()
        digest = hashlib.sha1(f"blob {len(listing)}\0".encode() + listing).hexdigest()
        if digest != LITRADAR_BLOB:
            raise ValueError("Expected the pinned LitRadar tools.json. See validation/string-or-list.md.")
        name = "search_articles"
        base = {"db": "example", "limit": 5}
        samples = {"area": ["finance", "marketing"], "journal_id": ["12", "34"]}
    schema = next(t["inputSchema"] for t in normalize_tools(json.loads(listing)) if t["name"] == name)
    # Only the name and input contract are advertised. The recorder echoes each request.
    for key, values in samples.items():
        payload = {**base, key: values}
        literal = json.dumps(values, separators=(",", ":"))
        text = {**base, key: literal}
        args = tuple(f"{k}={v}" for k, v in text.items())
        kv = Case("literal", key, name, "kv", args=args, expect=payload, accept=(text,), informational=True)
        control = Case("json", key, name, "json", payload=payload, expect=payload)
        scenario = Scenario("lists", key, "Compare two input forms",
                            [{"name": name, "inputSchema": schema}], (kv, control))
        yield scenario, text, payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--litradar", type=Path, help="Pinned LitRadar tools.json saved locally")
    examples = list(inputs(parser.parse_args().litradar))
    for version in VERSIONS:
        client = ClientInstall("fastmcp", version)
        if not client.installed() or detect_version(client).get("package:fastmcp") != version:
            raise SystemExit(f"Install {client.label} before replaying the examples")
        for scenario, text, payload in examples:
            validator = Draft202012Validator(scenario.tools[0]["inputSchema"])
            for case, recorded in zip(scenario.cases, (text, payload), strict=True):
                validator.validate(recorded)
                result = run_case(client, scenario, case, timeout=90)
                wire = result["wire"]
                if (result["exit_code"] != 0 or wire["tools_call_count"] != 1
                        or wire["tools_call"]["params"]["name"] != case.tool):
                    raise SystemExit(f"{client.label} did not complete exactly one call to {case.tool}")
                actual = wire["arguments"]
                validator.validate(actual)
                print(json.dumps({"client": client.label, "style": case.style,
                                  "tool": case.tool, "received": actual}, sort_keys=True))
                if not strict_equal(actual, recorded):
                    raise SystemExit(f"Recording changed for {client.label} {scenario.title} {case.style}")


if __name__ == "__main__":
    main()

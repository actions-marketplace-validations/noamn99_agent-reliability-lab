"""Verify one improvement and one regression on the same local integer-or-null fixture."""
from __future__ import annotations

import json
from pathlib import Path

from arl import evidence
from arl.clients import ClientInstall, detect_version
from arl.compare import strict_equal
from arl.runner import run_case
from arl.scenarios import load_scenarios

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    ev = evidence.load(ROOT / "results/history/2026-12-18T125757Z.json")
    scenario, = load_scenarios(ROOT / "scenarios", ["unions-and-nullables"])
    cases = {case.id: case for case in scenario.cases}
    for version in ("4.0.11", "4.1.8"):
        client = ClientInstall("fastmcp", version)
        if not client.installed() or detect_version(client).get("package:fastmcp") != version:
            raise SystemExit(f"Install the pinned client {client.label} first")
        for key in ("nullable-int-value", "nullable-int-null"):
            result = run_case(client, scenario, cases[key], timeout=90)
            record = ev["cases"][scenario.id + "/" + key]["outcomes"][client.name][version]
            wire = result["wire"]
            observed = {"client": client.label, "case": key, "status": result["status"],
                        "calls": wire["tools_call_count"], "arguments": wire["arguments"], "exit": result["exit_code"]}
            print(json.dumps(observed, sort_keys=True))
            if (observed["status"] != record["status"] or observed["calls"] != int(record["sent_call"])
                    or not strict_equal(observed["arguments"], record["received"])):
                raise SystemExit(f"Unexpected result for {client.label} {key}")


if __name__ == "__main__":
    main()

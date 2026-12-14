"""Simulate the hosted default-client run using the checked-in full matrix."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LATEST = ROOT / "results/latest.json"


def sample():
    data = json.loads(LATEST.read_bytes())
    clients = tomllib.loads((ROOT / "clients.toml").read_text())
    versions = {name: spec["default"] for name, spec in clients.items()}
    data["clients"] = [c for c in data["clients"] if c["version"] == versions[c["name"]]]
    data["results"] = [r for r in data["results"] if r["client_version"] == versions[r["client"]]]
    recount(data)
    return data


def recount(data):
    summary = data["summary"]
    rows = data["results"]
    labels = {f"{c['name']}@{c['version']}" for c in data["clients"]}
    summary["by_client"] = {k: v for k, v in summary["by_client"].items() if k in labels}
    for label, totals in [(None, summary["totals"]), *summary["by_client"].items()]:
        selected = [r for r in rows if label is None or label == f"{r['client']}@{r['client_version']}"]
        for key in totals:
            totals[key] = len(selected) if key == "total" else sum(r["status"] == key for r in selected)


@pytest.mark.parametrize("mutation,expected", [
    ("unchanged", "Problems found: 0"),
    ("version", "Installed version"),
    ("dropped", "does not cover"),
    ("regression", "PASS -> FAIL"),
    ("unsupported", "PASS -> UNSUPPORTED"),
])
def test_default_run(tmp_path, mutation, expected):
    data = sample()
    if mutation == "version":
        next(c for c in data["clients"] if c["name"] == "fastmcp")["package:fastmcp"] = "0.0.0"
    if mutation == "dropped":
        removed = data["clients"].pop()
        data["results"] = [r for r in data["results"] if r["client"] != removed["name"]]
    if mutation in {"regression", "unsupported"}:
        row = next(r for r in data["results"] if r["status"] == "PASS" and r["wire"]["tools_call"])
        if mutation == "regression":
            row["status"] = "FAIL"
            row["wire"]["arguments"] = {"unrecognized": "changed"}
            row["wire"]["tools_call"]["params"]["arguments"] = row["wire"]["arguments"]
        else:
            row.update(status="UNSUPPORTED", command=None)
            row["wire"].update(arguments=None, tools_call=None, tools_call_count=0, methods=[])
    recount(data)
    path = tmp_path / "run.json"
    path.write_text(json.dumps(data))
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/verify_results.py"), "--defaults",
                           "--baseline", str(LATEST), str(path)], capture_output=True, text=True)
    assert proc.returncode == int(mutation != "unchanged"), proc.stderr + proc.stdout
    assert expected in proc.stdout

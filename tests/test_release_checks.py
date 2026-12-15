"""Regression and coverage checks for the publication path."""
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from arl import __version__, cli, evidence, history, mcp_stdio

ROOT = Path(__file__).resolve().parents[1]
LATEST = ROOT / "results/latest.json"


def test_installed_package_and_cli_versions_match():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__


def record(version, status):
    return {"scenario": "demo", "case": "array", "client": "example", "client_version": version,
            "status": status, "wire": {"arguments": {"a": [1] if status == "PASS" else "[1]"}}}


@pytest.mark.parametrize("keep_previous", [True, False])
@pytest.mark.parametrize("status,expected", [("PASS", 0), ("FAIL", 1)])
def test_release_regression_affects_exit_even_when_baseline_rotates(tmp_path, capsys, keep_previous, status, expected):
    old = tmp_path / "old.json"
    new = tmp_path / "new.json"
    first = record("1.2.0", "PASS")
    old.write_text(json.dumps({"results": [first]}))
    rows = ([first] if keep_previous else []) + [record("1.10.0", status)]
    new.write_text(json.dumps({"results": rows}))
    assert cli.main(["diff", str(old), str(new), "--fail-on-regression", "--format", "json"]) == expected
    diff = json.loads(capsys.readouterr().out)
    assert diff["summary"]["regressions"] == 0
    assert diff["release_summary"]["regressions"] == expected


@pytest.mark.parametrize("problem", ["duplicate", "missing", "capture", "subtotal"])
def test_verify_rejects_incomplete_or_inconsistent_matrix(tmp_path, problem):
    data = json.loads(LATEST.read_text())
    rows = data["results"]
    if problem == "missing":
        rows.pop()
    elif problem == "duplicate":
        rows[-1] = rows[0]
    elif problem == "capture":
        rows[0]["wire"]["tools_call"]["params"]["arguments"] = {"tags": ["different"]}
    else:
        next(iter(data["summary"]["by_client"].values()))["total"] += 1
    path = tmp_path / "changed.json"
    path.write_text(json.dumps(data))
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/verify_results.py"), "--matrix", str(path)],
                          capture_output=True, text=True)
    assert proc.returncode == 1 and not proc.stderr


@pytest.mark.parametrize("status", ["missing", "ERROR"])
def test_inconclusive_measurements_cannot_replace_the_evidence(status):
    data = json.loads(LATEST.read_text())
    key = next(iter(evidence.load()["cases"]))
    row = next(r for r in data["results"] if f"{r['scenario']}/{r['case']}" == key)
    if status == "missing":
        data["results"].remove(row)
    else:
        row["status"] = "ERROR"
    with pytest.raises(ValueError, match="missing measurement"):
        evidence.build(data)


def test_live_cmd_is_private_and_invalid_schema_fails(monkeypatch, capsys):
    tool = {"name": "item", "inputSchema": {"type": "object"}}
    monkeypatch.setattr(mcp_stdio, "list_tools", lambda *a, **k: ([tool], {}))
    args = ["check-server", "--cmd", "demo --local-config personal", "--format", "json"]
    assert cli.main(args) == 0
    assert json.loads(capsys.readouterr().out)["source"] == {"type": "stdio"}
    tool["inputSchema"] = "invalid"
    assert cli.main(args) == 2


def test_unknown_clients_do_not_trigger_empty_run():
    assert cli.main(["run", "--client", "nonexistent"]) == 2


def test_matrix_execution_has_no_push_access():
    jobs = yaml.safe_load((ROOT / ".github/workflows/compatibility-matrix.yml").read_text())["jobs"]
    assert jobs["matrix"]["permissions"]["contents"] == "read"
    assert jobs["publish"]["permissions"]["contents"] == "write"
    assert "ARL_AUTO_REFRESH" in jobs["releases"]["if"]
    assert "ARL_PUBLISH_PAGES" in jobs["deploy"]["if"]
    assert "repository.private" in jobs["deploy"]["if"]


def test_history_uses_utc_for_snapshot_names():
    assert history.snapshot_name({"started_at": "2026-12-13T10:01:02+01:00"}) == "2026-12-13T090102Z.json"

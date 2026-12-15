"""Tests for diff, history snapshots, release detection, the GitHub Action and workflows."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

from arl import diff, history, releases
from tests.test_ci import verify_control

ROOT = Path(__file__).resolve().parent.parent


def result(client, version, case, status, args):
    return {"client": client, "client_version": version, "scenario": "s", "case": case, "status": status,
            "wire": {"arguments": args, "methods": ["initialize", "tools/call"], "tools_call_count": 1},
            "stdout": "x", "stderr": "", "command": ["c"]}


def run(results, started="2026-01-01T00:00:00+00:00"):
    return {"started_at": started, "environment": {"git_commit": "abc"}, "results": results,
            "scenarios": [{"id": "s", "cases": ["a", "b", "c", "d"]}], "summary": {}}


OLD = run([result("fastmcp", "1.0", "a", "PASS", {"x": 1}), result("fastmcp", "1.0", "b", "FAIL", {"x": "1"}),
           result("fastmcp", "1.0", "c", "PASS", {"x": 1}), result("fastmcp", "1.0", "d", "PASS", {"x": 1})])


def test_diff_classifies_changes():
    new = copy.deepcopy(OLD)
    new["results"][0]["status"] = "FAIL"                     # regression
    new["results"][1]["status"] = "PASS"                     # fix
    new["results"][2]["wire"]["arguments"] = {"x": "1 "}      # same status, different wire value
    del new["results"][3]                                     # removed
    new["results"].append(result("fastmcp", "2.0", "a", "FAIL", {"x": "1"}))  # added on a new version
    new["results"].append(result("fastmcp", "2.0", "b", "PASS", {"x": 1}))
    d = diff.diff_results(OLD, new)
    assert d["summary"] == {"regressions": 1, "fixes": 1, "status_changes": 0, "wire_changes": 1, "added": 2, "removed": 1}
    assert d["new_client_versions"] == ["fastmcp@2.0"]
    rc = d["release_changes"][0]
    assert (rc["client"], rc["from"], rc["to"]) == ("fastmcp", "1.0", "2.0")
    md = diff.render_markdown(d)
    assert "1 regressions, 1 fixes" in md


def test_diff_identical_runs_has_no_changes():
    assert not diff.diff_results(OLD, copy.deepcopy(OLD))["has_changes"]


def test_cli_diff_fail_on_regression(tmp_path):
    new = copy.deepcopy(OLD)
    new["results"][0]["status"] = "FAIL"
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(OLD))
    b.write_text(json.dumps(new))
    proc = subprocess.run([sys.executable, "-m", "arl", "diff", str(a), str(b), "--fail-on-regression"],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 1 and "regression" in proc.stdout.lower()
    proc = subprocess.run([sys.executable, "-m", "arl", "diff", str(a), str(a), "--fail-on-regression"],
                          capture_output=True, text=True, cwd=ROOT)
    assert proc.returncode == 0


def test_history_snapshot_roundtrip(tmp_path):
    path = history.write_snapshot(OLD, tmp_path)
    assert path.name == "2026-01-01T000000Z.json"
    snap = json.loads(path.read_text())
    assert snap["compact"] and "stdout" not in snap["results"][0]
    assert diff.diff_results(OLD, snap)["has_changes"] is False
    assert history.list_snapshots(tmp_path) == [path]


def test_committed_history_matches_latest_results():
    snaps = history.list_snapshots(ROOT / "results" / "history")
    assert snaps
    latest = json.loads((ROOT / "results" / "latest.json").read_text())
    newest = json.loads(snaps[-1].read_text())
    # A fresh run (scripts/reproduce.sh) must reproduce the newest committed snapshot exactly.
    d = diff.diff_results(newest, latest)
    assert not d["has_changes"], d["summary"]


CONFIG = {"fastmcp": {"default": "4.2.9", "matrix": ["3.4.15", "4.0.11", "4.1.8", "4.2.9"]},
          "mcporter": {"default": "0.18.0", "matrix": ["0.14.3", "0.16.1", "0.17.2", "0.18.0"]}}


@pytest.mark.parametrize("latest,new", [
    ({"fastmcp": "4.2.9", "mcporter": "0.18.0"}, {}),
    ({"fastmcp": "4.3.0", "mcporter": "0.18.0"}, {"fastmcp": "4.3.0"}),
    ({"fastmcp": "4.3.0rc1", "mcporter": "0.19.0-beta.1"}, {}),   # pre-releases are ignored
    ({"fastmcp": "4.2.8", "mcporter": "0.18.0"}, {}),             # never go backwards
])
def test_release_plan(latest, new):
    p = releases.plan(CONFIG, latest)
    assert p["new"] == new and p["changed"] is bool(new)


def test_release_apply_keeps_rolling_window_and_toml_roundtrip(tmp_path):
    out = releases.apply(CONFIG, {"fastmcp": "4.3.0"})
    assert out["fastmcp"]["matrix"] == ["4.0.11", "4.1.8", "4.2.9", "4.3.0"]
    assert out["fastmcp"]["default"] == "4.3.0"
    assert CONFIG["fastmcp"]["default"] == "4.2.9"  # input not mutated
    path = tmp_path / "clients.toml"
    releases.write_config(path, out)
    assert tomllib.loads(path.read_text()) == out


def test_committed_clients_toml():
    cfg = tomllib.loads((ROOT / "clients.toml").read_text())
    assert set(cfg) == set(releases.SOURCES) == {"fastmcp", "mcporter", "inspector", "fastmcp-ts"}
    for spec in cfg.values():
        assert spec["default"] == spec["matrix"][-1]


# --- GitHub Action and workflows --------------------------------------------------------------

def load_yaml(path):
    return yaml.safe_load(path.read_text())


def check_step():
    return next(s for s in load_yaml(ROOT / "action.yml")["runs"]["steps"] if s.get("id") == "check")


def test_action_yml_structure():
    action = load_yaml(ROOT / "action.yml")
    assert action["runs"]["using"] == "composite"
    assert {"schema", "cmd", "clients", "fail-on", "json-report", "upload-artifact"} <= set(action["inputs"])
    assert action["inputs"]["fail-on"]["default"] == "error"
    assert action["inputs"]["publish-findings"]["default"] == "true"
    steps = action["runs"]["steps"]
    step = check_step()
    assert "python -P -m arl" in step["run"] and "--github-summary" in step["run"]
    assert step["env"]["PYTHONPATH"] == "${{ github.action_path }}"
    assert step["env"]["ARL_PUBLISH_FINDINGS"] == "${{ inputs.publish-findings }}"
    upload = next(s for s in steps if s.get("uses", "").startswith("actions/upload-artifact@"))
    assert "steps.check.outputs.report != ''" in upload["if"]
    assert upload["with"]["path"] == action["outputs"]["report"]["value"] == "${{ steps.check.outputs.report }}"
    # inputs reach the script only through environment variables, never by direct interpolation
    assert "${{" not in step["run"]


def test_action_run_script_is_valid_bash(tmp_path):
    script = tmp_path / "step.sh"
    script.write_text(check_step()["run"])
    assert subprocess.run(["bash", "-n", str(script)]).returncode == 0


def test_action_run_script_end_to_end(tmp_path):
    """Execute the composite step's script the way the runner would (minus setup-python)."""
    script = _action_script(tmp_path)
    env = _action_env(tmp_path, ARL_SCHEMA=str(ROOT / "validation/controls/risky.json"),
                      ARL_CLIENTS="latest fastmcp@all", ARL_FAIL_ON="none")
    proc = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    report = json.loads((tmp_path / "r.json").read_text())
    cfg = tomllib.loads((ROOT / "clients.toml").read_text())
    assert report["targets"] == {client: spec["matrix"] if client == "fastmcp" else [spec["default"]]
                                  for client, spec in cfg.items()}
    assert (tmp_path / "summary.md").read_text().startswith("###")
    env["ARL_SCHEMA"] = str(ROOT / "validation/controls/clean.json")
    assert subprocess.run(["bash", str(script)], env=env, capture_output=True).returncode == 0
    env["ARL_SCHEMA"] = ""
    assert subprocess.run(["bash", str(script)], env=env, capture_output=True).returncode == 2


@pytest.mark.parametrize("module", ["arl", "json"])
def test_action_uses_its_own_imports_in_consumer_project(tmp_path, module):
    """Neither the checker nor its output step should import a same-named local module."""
    (tmp_path / f"{module}.py").write_text("raise RuntimeError('consumer module loaded')\n")
    (tmp_path / "tools.json").write_bytes((ROOT / "validation/controls/clean.json").read_bytes())
    env = _action_env(tmp_path, ARL_SCHEMA="tools.json", ARL_JSON="result.json")
    proc = subprocess.run(["bash", str(_action_script(tmp_path))], cwd=tmp_path, env=env,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert json.loads((tmp_path / "result.json").read_text())["summary"]["error"] == 0
    assert "report=result.json" in (tmp_path / "out").read_text().splitlines()


def _action_env(tmp_path, **kw):
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(ROOT), "ARL_SCHEMA": "", "ARL_CMD": "", "ARL_CLIENTS": "latest",
           "ARL_FAIL_ON": "error", "ARL_JSON": str(tmp_path / "r.json"), "GITHUB_OUTPUT": str(tmp_path / "out"),
           "GITHUB_STEP_SUMMARY": str(tmp_path / "summary.md"), "HOME": str(tmp_path)}
    env.update(kw)
    return env


def _action_script(tmp_path):
    script = tmp_path / "step.sh"
    script.write_text(check_step()["run"].replace("python -", f'"{sys.executable}" -'))
    return script


@pytest.mark.parametrize("publish", ["true", "false"])
@pytest.mark.parametrize("fail_on,schema,selection", [
    ("none", "risky", "all"), ("warning", "risky", "latest"), ("error", "risky", "latest"),
    ("warning", "clean", "latest"), ("error", "clean", "all"),
])
def test_action_fail_on_policy(tmp_path, fail_on, schema, selection, publish):
    env = _action_env(tmp_path, ARL_SCHEMA=str(ROOT / f"validation/controls/{schema}.json"),
                      ARL_CLIENTS=selection, ARL_FAIL_ON=fail_on, ARL_JSON=str(tmp_path / "test report.json"),
                      ARL_PUBLISH_FINDINGS=publish)
    proc = subprocess.run(["bash", str(_action_script(tmp_path))], env=env, capture_output=True, text=True)
    outputs = dict(line.split("=", 1) for line in (tmp_path / "out").read_text().splitlines())
    assert outputs["report"] == env["ARL_JSON"]
    verify_control(schema, selection, outputs["report"], outputs["errors"], outputs["warnings"])
    report = json.loads(Path(outputs["report"]).read_text())
    counts = report["summary"]
    should_fail = fail_on != "none" and (counts["error"] > 0 or (fail_on == "warning" and counts["warning"] > 0))
    assert proc.returncode == int(should_fail), proc.stderr
    annotations = [line for line in proc.stdout.splitlines() if line.startswith("::")]
    assert len(annotations) == (len(report["findings"]) if publish == "true" else 0)
    assert Path(env["GITHUB_STEP_SUMMARY"]).exists() == (publish == "true")


def test_action_live_cmd(tmp_path):
    tools = json.loads((ROOT / "validation/controls/risky.json").read_text())["tools"]
    (tmp_path / "tools.json").write_text(json.dumps(tools))
    cmd = f'"{sys.executable}" "{ROOT / "arl/fixture_server.py"}" "{tmp_path / "tools.json"}" "{tmp_path / "cap.jsonl"}"'
    script = _action_script(tmp_path)
    env = _action_env(tmp_path, ARL_CMD=cmd, ARL_CLIENTS="all", ARL_FAIL_ON="none")
    proc = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    verify_control("risky", "all", env["ARL_JSON"])
    assert (tmp_path / "cap.jsonl").exists()  # the server really was started and listed


@pytest.mark.parametrize("invalid", ["schema", "target"])
def test_action_does_not_expose_stale_report(tmp_path, invalid):
    script = _action_script(tmp_path)
    env = _action_env(tmp_path, ARL_SCHEMA=str(ROOT / "validation/controls/clean.json"))
    subprocess.run(["bash", str(script)], env=env, check=True, capture_output=True)
    report = Path(env["ARL_JSON"])
    original = report.read_bytes()
    output = Path(env["GITHUB_OUTPUT"])
    output.write_text("")
    if invalid == "schema":
        bad_schema = tmp_path / "bad.json"
        bad_schema.write_text("invalid json")
        env["ARL_SCHEMA"] = str(bad_schema)
    else:
        env["ARL_CLIENTS"] = "nosuch@1"
    proc = subprocess.run(["bash", str(script)], env=env, capture_output=True, text=True)
    assert proc.returncode == 2
    if invalid == "target":
        assert "unknown client" in proc.stderr + proc.stdout
    assert output.read_text() == ""
    assert report.read_bytes() == original
    assert not list(tmp_path.glob("r.json.*"))


@pytest.mark.parametrize("name", ["ci.yml", "compatibility-matrix.yml"])
def test_workflows_parse(name):
    wf = load_yaml(ROOT / ".github" / "workflows" / name)
    assert wf["jobs"]

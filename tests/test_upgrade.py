"""Contract tests for per-case client upgrade checks, including the composite action shell."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from arl import check, evidence, upgrade
from arl.cli import main
from arl.schema_util import normalize_tools

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "results/history/2026-12-18T125757Z.json"
EV = evidence.load(SNAPSHOT)
PRICING = ROOT / "validation/schemas/awslabs.aws-pricing-mcp-server.json"
CONTROL = ROOT / "validation/controls/risky.json"
OLD, NEW = "fastmcp@4.2.9", "fastmcp@4.2.10"


def tools(path):
    return normalize_tools(json.loads(path.read_text(encoding="utf-8")))


def compare(schema=PRICING, old=OLD, new=NEW, ev=EV):
    pair = check.parse_upgrade(old, [new], ev)
    return check.evaluate(tools(schema), ev, pair.targets, pair=pair)


def test_upgrade_preserves_entire_candidate_report():
    report = compare()
    delta = report.pop("upgrade")
    assert report == check.evaluate(tools(PRICING), EV, {"fastmcp": ["4.2.10"]})
    assert delta["summary"] == {"matched": 16, "regressions": 0, "resolved": 1, "improved": 0,
                                "unchanged": 15, "inconclusive": 0}
    row = delta["comparisons"][0]
    assert (row["tool"], row["parameter"], row["case"]) == (
        "get_pricing", "output_options", "schema-refs/ref-nullable-object")
    assert isinstance(row["before"]["received"]["maybe_tree"], str)
    assert row["after"]["received"] == row["expected"] == {"maybe_tree": {"name": "x"}}
    assert row["after"]["outcome"] == "pass"


def test_unchanged_errors_do_not_block_or_annotate():
    report = compare(CONTROL)
    assert report["summary"]["error"] > 0
    assert check.exit_code(report, "info") == 0
    assert check.render_annotations(report) == ""
    assert "t.tree" in check.render_text(report)
    assert "t.tree" in check.render_markdown(report)
    del report["upgrade"]
    assert check.exit_code(report, "error") == 1
    assert "::error " in check.render_annotations(report)


def test_same_parameter_can_improve_and_regress_at_once():
    report = compare(CONTROL, "fastmcp@4.0.11", "fastmcp@4.1.8")
    rows = [r for r in report["upgrade"]["comparisons"] if r["parameter"] == "maybe"]
    assert [(r["change"], r["case"].split("/")[-1]) for r in rows] == [
        ("regression", "nullable-int-null"), ("resolved", "nullable-int-value")]
    assert rows[0]["before"]["outcome"] == "wrong-value"
    assert rows[0]["after"]["outcome"] == "crash"
    assert rows[0]["after"]["sent_call"] is False
    assert check.exit_code(report, "error") == 1
    assert check.exit_code(report, "none") == 0
    assert len(check.render_annotations(report).splitlines()) == 1


@pytest.mark.parametrize("threshold,code", [("none", 0), ("info", 1), ("warning", 1), ("error", 0)])
def test_rollback_policy(threshold, code):
    report = compare(PRICING, NEW, OLD)
    assert check.exit_code(report, threshold) == code
    assert report["upgrade"]["summary"]["regressions"] == 1
    assert "::warning " in check.render_annotations(report)


@pytest.mark.parametrize("version,status", [("4.2.9", "MISSING"), ("4.2.10", "ERROR"), ("4.2.9", "UNSUPPORTED")])
def test_gaps_cannot_be_a_fix_or_regression(version, status):
    ev = deepcopy(EV)
    outcomes = ev["cases"]["schema-refs/ref-nullable-object"]["outcomes"]["fastmcp"]
    if status == "MISSING":
        del outcomes[version]
    else:
        outcomes[version] = {"status": status}
    report = compare(ev=ev)
    counts = report["upgrade"]["summary"]
    assert counts["inconclusive"] == 1 and counts["regressions"] == counts["resolved"] == 0
    assert "Inconclusive" in check.render_text(report)
    assert check.exit_code(report, "info") == 0


def test_no_rule_matches_does_not_claim_coverage():
    report = compare(ROOT / "validation/controls/clean.json")
    assert report["upgrade"]["summary"]["matched"] == 0
    assert "no comparison evidence" in check.render_markdown(report)


@pytest.mark.parametrize("baseline,specs", [
    ("fastmcp", None), ("fastmcp@latest", None), ("fastmcp@all", None), ("fastmcp@99.0", None),
    ("", None), (NEW, None), (OLD, ["inspector"]), (OLD, ["fastmcp@all"]),
    (OLD + "," + NEW, [NEW]), (OLD, [NEW, "mcporter"]), (OLD, ["fastmcp@4.1.8," + NEW]),
])
def test_invalid_pairs_are_rejected(baseline, specs):
    with pytest.raises(check.TargetError):
        check.parse_upgrade(baseline, specs, EV)


@pytest.mark.parametrize("specs", [None, ["latest"], ["fastmcp"], ["fastmcp@latest"], [NEW]])
def test_latest_is_scoped_to_the_pinned_client(specs):
    assert check.parse_upgrade(OLD, specs, EV) == upgrade.Pair("fastmcp", "4.2.9", "4.2.10")


def test_changes_use_the_case_severity_not_the_worst_existing_finding():
    assert upgrade.classify("crash", "wrong-value") == "improved"
    assert upgrade.classify("wrong-value", "documented") == "improved"
    assert upgrade.classify("ambiguous", "documented") == "unchanged"
    assert upgrade.classify("pass", "ambiguous") == "regression"
    assert upgrade.classify("unknown", "crash") == "inconclusive"


def test_same_severity_total_cannot_mask_a_different_case():
    ev = deepcopy(EV)
    null_case = ev["cases"]["unions-and-nullables/nullable-int-null"]["outcomes"]["fastmcp"]
    number_case = ev["cases"]["unions-and-nullables/nullable-int-value"]["outcomes"]["fastmcp"]
    null_case["4.2.9"] = null_case["4.0.11"]
    number_case["4.2.10"] = number_case["4.0.11"]
    t = [{"name": "run", "inputSchema": {"type": "object", "properties": {"n": {"type": ["integer", "null"]}}}}]
    pair = check.parse_upgrade(OLD, [NEW], ev)
    earlier = check.evaluate(t, ev, {"fastmcp": [pair.baseline]})
    report = check.evaluate(t, ev, pair.targets, pair=pair)
    assert earlier["summary"] == report["summary"]
    assert check.exit_code(report, "warning") == 1
    assert report["upgrade"]["summary"]["resolved"] == 1


def test_cli_writes_both_formats_on_gate_failure(tmp_path, monkeypatch, capsys):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    dest = tmp_path / "check.json"
    code = main(["check-server", "--schema", str(PRICING), "--baseline", NEW, "--clients", OLD,
                 "--fail-on", "warning", "--github-annotations", "--github-summary",
                 "--json-output", str(dest), "--evidence", str(SNAPSHOT)])
    assert code == 1
    assert "get_pricing.output_options" in summary.read_text(encoding="utf-8")
    assert json.loads(dest.read_text(encoding="utf-8"))["upgrade"]["summary"]["regressions"] == 1
    assert "::warning " in capsys.readouterr().out


def test_cli_rejects_bad_target_before_reading_input(capsys):
    assert main(["check-server", "--baseline", "fastmcp", "--schema", "no-input-file"]) == 2
    assert "--baseline requires" in capsys.readouterr().err


def test_escape_names_in_markdown_and_annotations():
    report = compare(PRICING, NEW, OLD)
    report["upgrade"]["comparisons"][0]["tool"] = "name|<x>\nline-two"
    assert "name&#124;&lt;x&gt; line-two" in check.render_markdown(report)
    assert "name|<x>%0Aline-two" in check.render_annotations(report, "file,one.json")
    assert "file=file%2Cone.json," in check.render_annotations(report, "file,one.json")


@pytest.mark.skipif(shutil.which("bash") is None or os.name == "nt", reason="the composite step runs under bash on Linux")
@pytest.mark.parametrize("baseline,clients,threshold,expected", [
    (NEW, OLD, "warning", 1), (OLD, "latest", "info", 0), ("", NEW, "info", 1),
])
def test_local_action_step(tmp_path, baseline, clients, threshold, expected):
    import yaml
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    step = next(s for s in action["runs"]["steps"] if s.get("id") == "check")
    assert step["env"]["ARL_COVERAGE"] == "$" + "{{ inputs.coverage }}"
    assert step["env"]["ARL_BASELINE"] == "$" + "{{ inputs.baseline }}"
    # Use a fixed historical snapshot even when the rolling client matrix changes.
    app = tmp_path / "action"
    shutil.copytree(ROOT / "arl", app / "arl", ignore=shutil.ignore_patterns("__pycache__"))
    (app / "arl/data/evidence.json").write_text(json.dumps(EV), encoding="utf-8")
    env = dict(os.environ, PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
               PYTHONPATH=str(app), ARL_SCHEMA=str(PRICING), ARL_COVERAGE="true", ARL_BASELINE=baseline, ARL_CLIENTS=clients,
               ARL_FAIL_ON=threshold, ARL_JSON="output report.json", ARL_CMD="", ARL_PUBLISH_FINDINGS="true",
               GITHUB_OUTPUT=str(tmp_path / "outputs"), GITHUB_STEP_SUMMARY=str(tmp_path / "summary"))
    run = subprocess.run(["bash", "-c", step["run"]], env=env, cwd=tmp_path, text=True, capture_output=True, check=False)
    assert run.returncode == expected, run.stderr
    outputs = dict(line.split("=", 1) for line in (tmp_path / "outputs").read_text().splitlines())
    data = json.loads((tmp_path / outputs["report"]).read_text())
    assert outputs["warnings"] == str(data["summary"]["warning"])
    assert outputs["example_fields"] == "18" and outputs["measured_fields"] == "27"
    if baseline:
        for key in ("matched", "inconclusive", "regressions", "resolved"):
            assert outputs[key] == str(data["upgrade"]["summary"][key])
        assert outputs["regressions"] == str(expected)
        assert ("::warning " in run.stdout) == bool(expected)
    else:
        assert "upgrade" not in data and "regressions" not in outputs

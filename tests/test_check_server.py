"""Tests for arl check-server: schema utilities, rules, evidence, reports and the CLI."""
from __future__ import annotations

import io
import json
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from arl import check, evidence, rules
from arl.cli import main
from arl.mcp_stdio import ServerError, list_tools
from arl.schema_util import deref, normalize_tools

ROOT = Path(__file__).resolve().parent.parent
RISKY = ROOT / "validation" / "controls" / "risky.json"
CLEAN = ROOT / "validation" / "controls" / "clean.json"
EV = evidence.load()


def detect(rule_id, name, schema, root=None):
    root = root if root is not None else {"properties": {name: schema}}
    out = rules.RULES_BY_ID[rule_id].detect(name, schema, root)
    return out[0] if isinstance(out, tuple) else out


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


# --- schema utilities -------------------------------------------------------------------------

def test_normalize_tools_accepts_all_documented_shapes():
    tools = [{"name": "a", "inputSchema": {"type": "object"}}]
    assert normalize_tools(tools) == tools
    assert normalize_tools({"tools": tools}) == tools
    assert normalize_tools({"jsonrpc": "2.0", "id": 1, "result": {"tools": tools}}) == tools
    with pytest.raises(ValueError):
        normalize_tools({"something": "else"})


def test_deref_follows_chains_and_keeps_siblings():
    root = {"$defs": {"A": {"$ref": "#/$defs/B"}, "B": {"type": "integer"}}}
    resolved, refs = deref({"$ref": "#/$defs/A", "description": "x"}, root)
    assert resolved["type"] == "integer" and resolved["description"] == "x"
    assert refs == ["#/$defs/A", "#/$defs/B"]


# --- rules: positives, negatives and unmeasured shapes ----------------------------------------

DEFS = {"$defs": {"Node": {"type": "object"}, "Count": {"type": "integer"}, "Name": {"type": "string"},
                  "Either": {"type": ["integer", "string"]}}}


@pytest.mark.parametrize("schema,expected", [
    ({"$ref": "#/$defs/Node"}, True),
    ({"$ref": "#/$defs/Count"}, True),
    ({"anyOf": [{"$ref": "#/$defs/Node"}, {"type": "null"}]}, True),
    ({"$ref": "#/$defs/Node", "type": "object"}, False),   # sibling type: measured to work
    ({"$ref": "#/$defs/Name"}, False),                    # string target: no coercion needed
    ({"$ref": "#/$defs/Either"}, False),                  # may be a string
    ({"type": "object"}, False),
])
def test_arl001_ref_parameters(schema, expected):
    root = {**DEFS, "properties": {"p": schema}}
    assert (detect("ARL001", "p", schema, root) is not None) is expected


def test_arl002_only_boolean_true():
    assert detect("ARL002", "x", True)
    assert detect("ARL002", "x", {}) is None
    assert detect("ARL002", "x", False) is None


@pytest.mark.parametrize("schema,rule,expected", [
    ({"anyOf": [{"type": "number"}, {"type": "boolean"}]}, "ARL003", True),
    ({"oneOf": [{"type": "integer"}, {"type": "boolean"}]}, "ARL003", True),
    ({"anyOf": [{"type": "integer"}, {"type": "number"}]}, "ARL003", False),  # combination not measured
    ({"anyOf": [{"type": "number"}, {"type": "string"}]}, "ARL003", False),
    ({"type": ["number", "boolean"]}, "ARL006", True),
    ({"type": ["integer", "boolean", "null"]}, "ARL006", True),
    ({"type": ["integer", "string"]}, "ARL006", False),
    ({"type": ["integer", "number"]}, "ARL006", False),                         # combination not measured
    ({"type": ["array", "object"]}, "ARL006", False),                           # containers: ARL007
    ({"type": ["array", "object"]}, "ARL007", True),
    ({"type": ["integer", "array"]}, "ARL007", True),
    ({"type": ["object", "number", "null"]}, "ARL007", True),
    ({"type": ["array", "null"]}, "ARL007", False),                             # single non-null type: decoded
    ({"type": ["string", "array"]}, "ARL007", False),                           # string-capable: raw text is valid
    ({"anyOf": [{"type": "array"}, {"type": "object"}]}, "ARL007", False),      # the recommended form
])
def test_scalar_union_rules(schema, rule, expected):
    assert (detect(rule, "p", schema) is not None) is expected


@pytest.mark.parametrize("schema,expected", [
    ({"type": ["integer", "null"]}, True),
    ({"anyOf": [{"type": "object"}, {"type": "null"}]}, True),
    ({"anyOf": [{"type": "array", "items": {"type": "string"}}, {"type": "null"}]}, True),
    ({"anyOf": [{"type": "boolean"}, {"type": "null"}]}, True),
    ({"anyOf": [{"type": "string"}, {"type": "null"}]}, False),
    ({"type": "integer"}, False),
])
def test_arl004_nullable(schema, expected):
    assert (detect("ARL004", "p", schema) is not None) is expected


def test_arl004_defers_to_arl001_for_refs():
    root = {**DEFS, "properties": {}}
    assert rules.RULES_BY_ID["ARL004"].detect("p", {"anyOf": [{"$ref": "#/$defs/Node"}, {"type": "null"}]}, root) is None


@pytest.mark.parametrize("name,schema,expected", [
    ("user_id", {"type": "integer"}, True),
    ("snowflake", {"type": "integer"}, True),
    ("count", {"type": "integer", "format": "int64"}, True),
    ("n", {"type": "integer", "maximum": 2 ** 60}, True),
    ("user_id", {"type": "integer", "maximum": 1000}, False),
    ("user_id", {"type": "string"}, False),
    ("limit", {"type": "integer"}, False),
])
def test_arl005_large_integers(name, schema, expected):
    assert (detect("ARL005", name, schema) is not None) is expected


# --- evidence: every rule is backed by measured, packaged cases -------------------------------

def test_packaged_evidence_matches_committed_results():
    rebuilt = evidence.build(json.loads((ROOT / "results" / "latest.json").read_text(encoding="utf-8")))
    # "source" records which run produced the evidence; the measured content must match exactly.
    assert rebuilt["cases"] == EV["cases"] and rebuilt["clients"] == EV["clients"]


def test_every_rule_has_measured_failing_evidence():
    for rule in rules.RULES:
        statuses = set()
        for cid in rule.cases:
            assert cid in EV["cases"], f"{rule.id}: evidence case {cid} missing"
            for versions in EV["cases"][cid]["outcomes"].values():
                statuses |= {o["status"] for o in versions.values()}
        assert statuses - {"PASS"}, f"{rule.id} has no non-passing measurement"
        for cid in rule.fix_evidence:
            assert cid in EV["cases"]


def test_detector_case_selection_points_at_existing_cases():
    root = {**DEFS, "properties": {}}
    probes = [("ARL001", "p", {"$ref": "#/$defs/Node"}), ("ARL003", "p", {"anyOf": [{"type": "integer"}, {"type": "boolean"}]}),
              ("ARL004", "p", {"type": ["number", "null"]}), ("ARL006", "p", {"type": ["integer", "boolean"]}),
              ("ARL007", "p", {"type": ["array", "object"]}), ("ARL007", "p", {"type": ["integer", "array"]})]
    for rid, name, schema in probes:
        detail, cases = rules.RULES_BY_ID[rid].detect(name, schema, root)
        assert cases and all(c in EV["cases"] and c in rules.RULES_BY_ID[rid].cases for c in cases)


# --- evaluate / targets / exit codes ----------------------------------------------------------

def evaluate(path, specs=None):
    return check.evaluate(normalize_tools(json.loads(path.read_text())), EV, check.parse_targets(specs, EV))


def test_clean_control_has_no_findings_for_any_version():
    assert evaluate(CLEAN, ["all"])["findings"] == []


def test_risky_control_findings_cite_measured_cases():
    report = evaluate(RISKY)
    assert report["summary"] == {"error": 1, "warning": 3, "info": 3}
    for f in report["findings"]:
        assert f["affected"] and f["evidence_cases"]
        for a in f["affected"]:
            assert a["version"] in EV["clients"][a["client"]]
            assert all(c["case"] in f["evidence_cases"] for c in a["cases"])


def test_type_array_findings_follow_measured_fastmcp_behavior():
    findings = {(f["rule"], f["parameter"]): f for f in evaluate(RISKY)["findings"]}
    # Scalar type arrays match FastMCP's tested union design: informational only.
    assert findings[("ARL006", "nb2")]["severity"] == "info"
    # Containers in a type array are decoded for anyOf but sent as a string for the type-array form.
    ao = findings[("ARL007", "ao")]
    assert ao["severity"] == "warning"
    assert {a["client"] for a in ao["affected"]} == {"fastmcp"}
    assert "anyof-array-object-array" in str(ao)
    # The note counts client versions, not (case, version) pairs.
    assert "verified on 3/3 targeted client versions" in str(ao)
    every = {(f["rule"], f["parameter"]): f for f in evaluate(RISKY, ["all"])["findings"]}
    # anyOf decoding arrived in fastmcp 4.2; the three older fastmcp releases do not pass the recommended form.
    assert "verified on 7/10 targeted client versions" in str(every[("ARL007", "ao")])


def test_older_only_problems_are_reported_only_when_targeted():
    assert not [f for f in evaluate(RISKY)["findings"] if f["rule"] == "ARL004"]
    arl004 = [f for f in evaluate(RISKY, ["fastmcp@all"])["findings"] if f["rule"] == "ARL004"]
    assert arl004 and {a["version"] for a in arl004[0]["affected"]} == {"3.4.15", "4.0.11", "4.1.8"}


def test_parse_targets():
    latest = check.parse_targets(None, EV)
    assert all(len(v) == 1 for v in latest.values())
    assert check.parse_targets(["fastmcp@all"], EV) == {"fastmcp": EV["clients"]["fastmcp"]}
    with pytest.raises(check.TargetError):
        check.parse_targets(["fastmcp@0.0.1"], EV)
    with pytest.raises(check.TargetError):
        check.parse_targets(["nonexistent"], EV)


def test_exit_codes():
    report = evaluate(RISKY)
    assert check.exit_code(report, "error") == 1
    assert check.exit_code(report, "none") == 0
    clean = evaluate(CLEAN)
    assert check.exit_code(clean, "warning") == 0


def test_annotations_are_escaped():
    report = evaluate(RISKY)
    text = check.render_annotations(report, "dir,with:odd.json")
    lines = text.strip().splitlines()
    assert len(lines) == len(report["findings"])
    assert all(line.startswith(("::error ", "::warning ", "::notice ")) for line in lines)
    assert "file=dir%2Cwith%3Aodd.json," in lines[0]


def test_markdown_report_has_table_and_evidence_links():
    md = check.render_markdown(evaluate(RISKY))
    assert "| Severity | Rule |" in md and "ARL001" in md and "github.com/PrefectHQ/fastmcp/issues/6929" in md


# --- CLI --------------------------------------------------------------------------------------

def test_cli_json_output_and_fail_on():
    code, out, _ = run_cli("check-server", "--schema", str(RISKY), "--format", "json")
    assert code == 1
    report = json.loads(out)
    assert report["schema_version"] == "1.0" and report["summary"]["error"] == 1
    code, _, _ = run_cli("check-server", "--schema", str(RISKY), "--fail-on", "none")
    assert code == 0
    code, out, _ = run_cli("check-server", "--schema", str(CLEAN), "--fail-on", "warning")
    assert code == 0 and "No known compatibility problems" in out


def test_cli_github_summary_and_json_file(tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    report_path = tmp_path / "r.json"
    code, out, _ = run_cli("check-server", "--schema", str(RISKY), "--github-summary", "--github-annotations",
                           "--json-output", str(report_path), "--fail-on", "warning")
    assert code == 1
    assert "MCP client compatibility" in summary.read_text()
    assert json.loads(report_path.read_text())["findings"]
    assert "::error " in out


def test_cli_usage_errors():
    assert run_cli("check-server")[0] == 2
    assert run_cli("check-server", "--schema", str(RISKY), "--clients", "fastmcp@9.9.9")[0] == 2


def test_live_stdio_server_matches_schema_input(tmp_path):
    tools = json.loads(RISKY.read_text())["tools"]
    tools_file = tmp_path / "tools.json"
    tools_file.write_text(json.dumps(tools))
    cmd = f'"{sys.executable}" "{ROOT / "arl" / "fixture_server.py"}" "{tools_file}"'
    listed, info = list_tools(cmd, timeout=30)
    assert [t["name"] for t in listed] == [t["name"] for t in tools]
    dump = tmp_path / "dump.json"
    code, out, _ = run_cli("check-server", "--cmd", cmd, "--format", "json", "--dump-tools", str(dump), "--fail-on", "none")
    assert code == 0
    assert json.loads(out)["summary"] == evaluate(RISKY)["summary"]
    assert json.loads(dump.read_text())["tools"] == listed


def test_live_stdio_server_failure_is_reported():
    with pytest.raises(ServerError):
        list_tools(f'"{sys.executable}" -c "import sys; sys.exit(3)"', timeout=10)


def test_validation_corpus_controls_and_counts():
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_corpus.py"), "--check"],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "MISMATCH" not in proc.stdout

"""Tests for arl check-server: schema utilities, rules, evidence, reports and the CLI."""
from __future__ import annotations

import io
import json
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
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
# Keep exact historical expectations independent of the latest client releases.
SNAPSHOT = ROOT / "results" / "history" / "2026-12-13T135528Z.json"
FROZEN = evidence.load(SNAPSHOT)
UNIONS = evidence.load(ROOT / "results" / "history" / "2026-12-14T222346Z.json")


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


@pytest.mark.parametrize("bad_tool", [
    {"name": "echo"}, {"name": "echo", "inputSchema": "invalid"},
    {"name": "echo", "inputSchema": {"type": "string"}},
    {"name": "echo", "inputSchema": {"type": "object", "properties": []}},
    {"name": "echo", "inputSchema": {"type": "object", "properties": {"x": None}}},
    {"name": "echo", "inputSchema": {"type": "object", "properties": {"x": {"type": [{}]}}}},
    {"name": "echo", "inputSchema": {"type": "object", "properties": {"x": {"oneOf": [42]}}}},
])
def test_invalid_tool_is_an_input_error_in_files_and_live_results(monkeypatch, bad_tool):
    with pytest.raises(ValueError, match="inputSchema"):
        check.evaluate([bad_tool], EV, check.parse_targets(None, EV))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps([bad_tool])))
    monkeypatch.setattr("arl.mcp_stdio.list_tools", lambda cmd, timeout: ([bad_tool], {}))
    for source in [("--schema", "-"), ("--cmd", "unused")]:
        code, out, err = run_cli("check-server", *source, "--fail-on", "none")
        assert code == 2 and not out and "inputSchema" in err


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
    ({"type": ["array", "integer"]}, "ARL007", True),
    ({"type": ["object", "number", "null"]}, "ARL007", False),
    ({"type": ["boolean", "object"]}, "ARL007", False),
    ({"type": ["integer", "array", "null"]}, "ARL007", False),
    ({"type": ["integer", "array", "object"]}, "ARL007", False),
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
    ("taskId", {"type": "integer"}, True),
    ("grid", {"type": "integer"}, False),
    ("valid", {"type": "integer"}, False),
    ("snowflake", {"type": "integer"}, True),
    ("count", {"type": "integer", "format": "int64"}, True),
    ("n", {"type": "integer", "maximum": 2 ** 60}, True),
    ("n", {"type": "integer", "minimum": -(2 ** 60), "maximum": 0}, True),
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
    assert not EV["missing_cases"]
    for case in EV["cases"].values():
        assert {k: set(v) for k, v in case["outcomes"].items()} == {k: set(v) for k, v in EV["clients"].items()}


LISTS = evidence.load(ROOT / "results/history/2026-12-16T160327Z.json")


def test_every_rule_has_a_measured_deviation():
    for rule in rules.RULES:
        statuses = set()
        for cid in rule.cases:
            assert cid in EV["cases"], f"{rule.id}: evidence case {cid} missing"
            case = (LISTS if rule.id == "ARL009" else UNIONS)["cases"][cid]
            if rule.id == "ARL009":
                assert any(o["status"] == "PASS" and o.get("accepted_alternative") and
                           o["received"] != case["expected"]
                           for versions in case["outcomes"].values() for o in versions.values())
            for versions in case["outcomes"].values():
                statuses |= {o["status"] for o in versions.values()}
        if rule.id != "ARL009":
            assert statuses & {"FAIL", "DOCUMENTED_LIMITATION"}, f"{rule.id} has no measured deviation"
        for original, fix in rule.fix_pairs:
            assert original in rule.cases and fix in EV["cases"]


def test_detector_case_selection_points_at_existing_cases():
    root = {**DEFS, "properties": {}}
    probes = [("ARL001", "p", {"$ref": "#/$defs/Node"}), ("ARL003", "p", {"anyOf": [{"type": "integer"}, {"type": "boolean"}]}),
              ("ARL004", "p", {"type": ["number", "null"]}), ("ARL006", "p", {"type": ["integer", "boolean"]}),
              ("ARL007", "p", {"type": ["array", "object"]}), ("ARL007", "p", {"type": ["integer", "array"]})]
    for rid, name, schema in probes:
        detail, cases = rules.RULES_BY_ID[rid].detect(name, schema, root)
        assert cases and all(c in EV["cases"] and c in rules.RULES_BY_ID[rid].cases for c in cases)


# --- evaluate / targets / exit codes ----------------------------------------------------------

def evaluate(path, specs=None, ev=FROZEN):
    return check.evaluate(normalize_tools(json.loads(path.read_text())), ev, check.parse_targets(specs, ev))


def test_clean_control_has_no_findings_for_any_version():
    assert evaluate(CLEAN, ["all"])["findings"] == []


def test_risky_control_findings_cite_measured_cases():
    report = evaluate(RISKY)
    assert report["summary"] == {"error": 1, "warning": 3, "info": 3}
    for f in report["findings"]:
        assert f["affected"] and f["evidence_cases"]
        for a in f["affected"]:
            assert a["version"] in FROZEN["clients"][a["client"]]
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
    assert "anyof-integer-array" not in ao["fix_verification"]
    ia = findings[("ARL007", "ia")]
    assert "anyof-integer-array-array" in ia["fix_verification"]
    assert "anyof-array-object" not in ia["fix_verification"]
    # The note counts client versions, not (case, version) pairs.
    assert "verified on 3/3 targeted client versions" in str(ao)
    every = {(f["rule"], f["parameter"]): f for f in evaluate(RISKY, ["all"])["findings"]}
    # anyOf decoding arrived in fastmcp 4.2; the three older fastmcp releases do not pass the recommended form.
    assert "verified on 7/10 targeted client versions" in str(every[("ARL007", "ao")])


def test_fix_requires_all_matching_measurements():
    ev = deepcopy(FROZEN)
    del ev["cases"]["unions-and-nullables/anyof-array-object-object"]
    findings = {f["parameter"]: f for f in evaluate(RISKY, ev=ev)["findings"]}
    assert findings["ao"]["fix_verification"] is None
    assert "verified on 3/3" in findings["ia"]["fix_verification"]


def test_ref_fix_is_verified_only_for_the_measured_object_shape():
    ref = {"$ref": "#/$defs/Node"}
    props = {"plain": ref, "nullable": {"anyOf": [ref, {"type": "null"}]},
             "count": {"$ref": "#/$defs/Count"}}
    tools = [{"name": "echo", "inputSchema": {"type": "object", **DEFS, "properties": props}}]
    report = check.evaluate(tools, FROZEN, {"fastmcp": ["4.2.9"]})
    notes = {f["parameter"]: f["fix_verification"] for f in report["findings"]}
    assert "ref-with-type-sibling" in notes["plain"]
    assert notes["nullable"] is None and notes["count"] is None


def test_large_id_warning_covers_json_precision_loss():
    f = next(f for f in evaluate(RISKY, ["mcporter@0.17.2"])["findings"] if f["rule"] == "ARL005")
    assert "full JSON" in f["scope"] and "lose precision" in f["recommendation"]
    case = next(c for c in f["affected"][0]["cases"] if c["case"].endswith("-json"))
    assert case["received"] == {"big": 9007199254740992}


@pytest.mark.parametrize("status", ["ERROR", "UNSUPPORTED", "MISSING"])
def test_incomplete_measurement_is_neither_a_warning_nor_a_pass(status):
    ev = deepcopy(FROZEN)
    versions = ev["cases"]["boolean-subschemas/true-schema-text"]["outcomes"]["fastmcp"]
    if status == "MISSING":
        del versions["4.2.9"]
    else:
        versions["4.2.9"]["status"] = status
    tools = [{"name": "echo", "inputSchema": {"type": "object", "properties": {"v": True}}}]
    report = check.evaluate(tools, ev, {"fastmcp": ["4.2.9"]})
    assert not report["findings"] and status in report["inconclusive"][0]
    assert check.exit_code(report, "info") == 0
    for render in (check.render_text, check.render_markdown):
        assert "Inconclusive" in render(report) and check.NO_FINDINGS not in render(report)


def test_unsupported_json_does_not_hide_measured_kv_failure():
    report = evaluate(RISKY, ["inspector@1.0.9"])
    f = next(f for f in report["findings"] if f["rule"] == "ARL005")
    assert f["severity"] == "warning"
    assert [c["status"] for c in f["affected"][0]["cases"]] == ["FAIL"]
    assert "unsafe-integer-json (UNSUPPORTED)" in report["inconclusive"][0]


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
    with pytest.raises(check.TargetError):
        check.parse_targets([", "], EV)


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
    expected = evaluate(RISKY, ev=EV)
    assert code == check.exit_code(expected, "error")
    report = json.loads(out)
    assert report["schema_version"] == "1.0" and report["summary"] == expected["summary"]
    assert report["targets"] == check.parse_targets(None, EV)
    code, _, _ = run_cli("check-server", "--schema", str(RISKY), "--fail-on", "none")
    assert code == 0
    code, out, _ = run_cli("check-server", "--schema", str(CLEAN), "--fail-on", "warning")
    assert code == 0 and check.NO_FINDINGS in out


def test_cli_github_summary_and_json_file(tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    report_path = tmp_path / "r.json"
    code, out, _ = run_cli("check-server", "--schema", str(RISKY), "--github-summary", "--github-annotations",
                           "--evidence", str(SNAPSHOT), "--json-output", str(report_path), "--fail-on", "warning")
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
    assert json.loads(out)["summary"] == evaluate(RISKY, ev=EV)["summary"]
    assert json.loads(dump.read_text())["tools"] == listed


def test_live_stdio_server_failure_is_reported():
    with pytest.raises(ServerError):
        list_tools(f'"{sys.executable}" -c "import sys; sys.exit(3)"', timeout=10)


def test_validation_corpus_controls_and_counts():
    proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate_corpus.py"), "--check"],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "MISMATCH" not in proc.stdout


@pytest.mark.parametrize("kind", ["object", "array", "boolean", "null", "number", "integer"])
@pytest.mark.parametrize("order", ["first", "last"])
def test_json_string_union_cites_only_the_measured_type_and_order(kind, order):
    types = ["string", kind] if order == "first" else [kind, "string"]
    schema = {"type": "object", "properties": {"v": {"type": types, "description": "test input"}}}
    report = check.evaluate([{"name": "echo", "inputSchema": schema}], UNIONS, {"fastmcp-ts": ["1.18.2"]})
    finding, = report["findings"]
    assert finding["rule"] == "ARL008" and finding["severity"] == "warning"
    expected = [f"json-string-unions/{kind}-{order}"]
    if order == "first" and kind in {"integer", "number"}:
        expected.append(f"json-string-unions/{kind}-text-first")
    assert finding["evidence_cases"] == expected
    assert "verified on 1/1" in finding["fix_verification"]
    assert all(c["expected"] != c["received"] for c in finding["affected"][0]["cases"])


@pytest.mark.parametrize("schema", [
    {"type": "string"}, {"type": ["string", "string"]}, {"type": ["string", "null", "object"]},
    {"type": ["string", "integer"], "enum": ["007"]}, {"type": ["integer", "number"]},
    {"type": ["string", {}]}, {"anyOf": [{"type": "string"}, {"type": "object"}]},
])
def test_json_string_union_skips_unmeasured_shapes(schema):
    assert detect("ARL008", "v", schema) is None


def test_json_string_union_controls_distinguish_ts_from_python():
    path = ROOT / "validation/controls/json-string-union.json"
    assert evaluate(path, ["fastmcp@4.2.9"], UNIONS)["findings"] == []
    report = evaluate(path, ["fastmcp-ts@1.18.2"], UNIONS)
    fields = {f["parameter"] for f in report["findings"]}
    assert fields == {"options", "cursor", "code"}
    assert check.exit_code(report, "warning") == 1


def test_saved_sequential_thinking_schema_and_control():
    from validation.replay_string_unions import FLAGS, INPUT, scenario

    original = scenario(False)
    control = scenario(True)
    assert original.cases[0].payload == control.cases[0].payload == INPUT
    assert all(INPUT[key] is False for key in FLAGS)
    assert all(original.tools[0]["inputSchema"]["properties"][key]["type"] == ["boolean", "string"]
               for key in FLAGS)
    targets = {"fastmcp-ts": ["1.18.2"]}
    report = check.evaluate(original.tools, UNIONS, targets)
    assert {(f["rule"], f["parameter"]) for f in report["findings"]} == {("ARL008", k) for k in FLAGS}
    assert check.evaluate(control.tools, UNIONS, targets)["findings"] == []


def test_string_or_list_matches_each_recorded_shape_and_its_own_json_control():
    tools = json.loads((ROOT / "scenarios/string-or-list.json").read_text())["tools"]
    assert len(tools) == 9
    for tool in tools:
        cid = "string-or-list/" + tool["name"].replace("_", "-")
        report = check.evaluate([tool], LISTS, {"fastmcp": ["4.2.9", "4.2.10"]})
        finding, = report["findings"]
        assert (finding["rule"], finding["severity"]) == ("ARL009", "info")
        assert finding["evidence_cases"] == [cid]
        assert "2/2" in finding["fix_verification"] and cid + "-json" in finding["fix_verification"]
        assert check.exit_code(report, "warning") == 0
        assert check.exit_code(report, "info") == 1
        for row in finding["affected"]:
            item, = row["cases"]
            assert row["outcome"] == "ambiguous" and item["status"] == "PASS"
            assert json.loads(item["received"]["area"]) == item["expected"]["area"]
            assert "schema needs" not in item["behavior"]
        assert not check.evaluate([tool], LISTS, {"mcporter": ["0.18.0"]})["findings"]


def test_string_or_list_missing_measurement_or_control_does_not_invent_a_result():
    tools = json.loads((ROOT / "validation/controls/string-or-list.json").read_text())["tools"]
    cid = "string-or-list/nullable-ref-string-first"
    ev = deepcopy(LISTS)
    target = {"fastmcp": ["4.2.10"]}
    del ev["cases"][cid + "-json"]
    report = check.evaluate(tools, ev, target)
    assert report["findings"][0]["fix_verification"] is None
    del ev["cases"][cid]
    report = check.evaluate(tools, ev, target)
    assert not report["findings"] and report["inconclusive"]

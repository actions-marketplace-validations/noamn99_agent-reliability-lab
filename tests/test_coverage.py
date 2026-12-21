"""Protect the boundary between advisory field examples and failure policy."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from arl import check, coverage, evidence
from arl.cli import main
from scripts.upgrade_report import add_replays
from validation.replay_field_coverage import requests

ROOT = Path(__file__).resolve().parents[1]
EV = evidence.load(ROOT / "results/history/2026-12-18T125757Z.json")


def evaluate(properties, ev=EV, old="fastmcp@4.2.9", new="fastmcp@4.2.10", include=True):
    pair = check.parse_upgrade(old, [new], ev)
    tool = {"name": "echo", "inputSchema": {"type": "object", "properties": properties}}
    return check.evaluate([tool], ev, pair.targets, pair=pair, include_coverage=include)


def test_packaged_probes_come_from_saved_calls():
    packaged = evidence.load()
    rebuilt = evidence.load(ROOT / "results/latest.json")
    assert packaged["probes"] == rebuilt["probes"]
    assert set(packaged["probes"]) == coverage.PROBE_IDS
    assert not coverage.PROBE_IDS.intersection(packaged["cases"])
    for case in packaged["probes"].values():
        assert {k: set(v) for k, v in case["outcomes"].items()} == {
            k: set(v) for k, v in packaged["clients"].items()}


@pytest.mark.parametrize("prop", [
    {"type": "integer", "minimum": 43}, {"type": "integer", "exclusiveMinimum": 42},
    {"type": "number", "maximum": 3.2}, {"type": "number", "minimum": True},
    {"type": "integer", "maximum": 100, "multipleOf": 3},
    {"type": "string", "enum": ["abc"]}, {"type": "string", "format": "uuid"},
    {"type": "string", "pattern": "[0-9]"}, {"type": "string", "maxLength": 5},
    {"type": "array", "items": {"type": "string", "minLength": 3}},
    {"type": "array", "items": {"type": "string"}, "maxItems": 1, "minItems": 1},
    {"type": "array", "items": {"type": "string"}, "minItems": True},
    {"anyOf": [{"type": "null"}, {"type": "string"}]},
    {"anyOf": [{"type": "string", "enum": ["x"]}, {"type": "null"}]},
    False, {"type": "object"}, {"$ref": "#/definitions/NotMeasured"},
])
def test_unmeasured_shapes_and_incompatible_bounds_stay_unmatched(prop):
    row = evaluate({"value": prop})["coverage"]
    assert row["summary"]["unmatched_fields"] == 1
    assert row["examples"] == []


@pytest.mark.parametrize("prop,expected", [
    ({"type": "integer", "minimum": 0}, ["typed-primitives/integer"]),
    ({"type": "integer", "maximum": -7}, ["typed-primitives/integer-negative"]),
    ({"type": "number", "exclusiveMaximum": 10}, ["typed-primitives/number-decimal"]),
    ({"type": "boolean", "default": True}, ["typed-primitives/boolean-true", "typed-primitives/boolean-false"]),
    ({"type": "array", "items": {"type": "string"}, "maxItems": 0}, ["arrays/empty-array"]),
    ({"type": "array", "minItems": 2, "items": {"type": "string"}},
     ["arrays/string-array", "arrays/json-looking-members"]),
])
def test_only_examples_that_fit_are_selected(prop, expected):
    info = evaluate({"value": prop})["coverage"]
    assert info["fields"][0]["measured"] == expected
    assert info["summary"]["measured_fields"] == 1


def test_repeated_string_shape_counts_fields_and_groups_examples():
    props = {"text": {"type": "string", "description": "local text"}, "message": {"type": "string"}}
    coverage_data = evaluate(props)["coverage"]
    assert len(coverage_data["examples"]) == 10
    assert {row["fields"] for row in coverage_data["examples"]} == {2}
    assert coverage_data["summary"]["measured_fields"] == 2


def test_probes_never_change_policy_or_candidate_findings():
    fields = {"message": {"type": "string"}}
    report = evaluate(fields, old="mcporter@0.18.0", new="mcporter@0.16.1")
    assert sum(e["change"] == "regression" for e in report["coverage"]["examples"]) == 5
    assert check.exit_code(report, "info") == 0
    assert check.render_annotations(report) == ""
    assert "Evidence coverage" in check.render_text(report)
    assert "typed-primitives/string-boolean-text" in check.render_markdown(report)
    del report["coverage"]
    assert report == evaluate(fields, old="mcporter@0.18.0", new="mcporter@0.16.1", include=False)


def test_missing_observations_do_not_imply_coverage():
    ev = deepcopy(EV)
    for cid in coverage.PROBES["boolean"]:
        del ev["probes"][cid]["outcomes"]["fastmcp"]["4.2.9"]
    report = evaluate({"flag": {"type": "boolean"}}, ev)
    assert report["coverage"]["summary"]["inconclusive_fields"] == 1
    assert report["coverage"]["summary"]["measured_fields"] == 0
    assert {e["change"] for e in report["coverage"]["examples"]} == {"inconclusive"}


def test_nullable_string_ambiguity_keeps_both_valid_values():
    report = evaluate({"note": {"anyOf": [{"type": "string"}, {"type": "null"}]}})
    record = next(e for e in report["coverage"]["examples"] if e["case"].endswith("nullable-null"))
    assert record["accepted"] == [{"note": None}, {"note": "null"}]
    assert record["change"] == "unchanged"


def test_type_array_uses_its_existing_rule_instead_of_the_nullable_anyof_example():
    info = evaluate({"value": {"type": ["string", "null"]}})["coverage"]
    assert info["fields"][0]["measured"] == ["json-string-unions/null-first"]
    assert info["summary"]["rule_fields"] == 1 and not info["examples"]


def test_rule_precedes_examples():
    info = evaluate({"user_id": {"type": "integer"}})["coverage"]
    assert info["summary"]["rule_fields"] == 1 and not info["examples"]


def test_cli_keeps_field_counts_separate(capsys):
    path = ROOT / "validation/schemas/awslabs.aws-pricing-mcp-server.json"
    assert main(["check-server", "--schema", str(path), "--coverage", "--format", "json",
                 "--baseline", "fastmcp@4.2.9", "--clients", "fastmcp@4.2.10",
                 "--evidence", str(ROOT / "results/history/2026-12-18T125757Z.json")]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["coverage"]["summary"] == {"rule_fields": 9, "example_fields": 18, "unmatched_fields": 1,
                                             "inconclusive_fields": 0, "measured_fields": 27, "parameters": 28}
    assert report["upgrade"]["summary"]["matched"] == 16


def test_generated_input_requests_validate_in_full():
    jobs = list(requests(EV))
    assert len(jobs) == 176
    assert sum(len(fields) for _, _, _, fields in jobs) == 519
    assert len({name for name, *_ in jobs}) == 16
    for _, scenario, case, fields in jobs:
        assert fields.keys() <= case.expect.keys()
        assert set(scenario.tools[0]) == {"name", "inputSchema"}


def test_replay_report_rejects_duplicate_partial_and_inconsistent_rows(tmp_path):
    data = {"packages": [{"name": "demo"}], "clients": {"demo": ["1.0", "1.1"]},
            "examples": {"typed": {"expected": {"flag": True}}},
            "example_fields": [{"package": 0, "tool": "read", "parameter": "key", "cases": ["typed"]}]}
    row = {"client": "demo@1.1", "package": "demo", "tool": "read", "calls": 1, "status": "PASS",
           "sent": {"key": True}, "received": {"key": True}, "fields": {"key": {"case": "typed", "outcome": "match"}}}
    source = tmp_path / "replay.jsonl"
    source.write_text(json.dumps(row))
    add_replays(data, source)
    assert data["replays"]["demo@1.1"]["exact_calls"] == 1
    for text in ("", json.dumps(row) + "\n" + json.dumps(row), json.dumps({**row, "received": {"key": 1}})):
        source.write_text(text)
        with pytest.raises(ValueError):
            add_replays(data, source)


@pytest.mark.parametrize("value", [1, "true", False])
def test_replay_must_send_the_value_of_the_selected_example(tmp_path, value):
    # A perfect round trip of the wrong input cannot verify the selected example.
    cid = "typed-primitives/boolean-true"
    data = {"packages": [{"name": "sample"}], "clients": {"demo": ["1.0", "1.1"]},
            "examples": {cid: {"expected": {"flag": True}}},
            "example_fields": [{"package": 0, "tool": "read", "parameter": "enabled", "cases": [cid]}]}
    row = {"client": "demo@1.1", "package": "sample", "tool": "read", "calls": 1, "status": "PASS",
           "sent": {"enabled": value}, "received": {"enabled": value},
           "fields": {"enabled": {"case": cid, "outcome": "match"}}}
    source = tmp_path / "replay.jsonl"
    source.write_text(json.dumps(row), encoding="utf-8")
    with pytest.raises(ValueError, match="example value"):
        add_replays(data, source)

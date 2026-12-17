"""Check example arguments and the independent AWS Pricing control offline."""
import json
from copy import deepcopy

import pytest
from jsonschema import Draft202012Validator

from arl import check, evidence
from scripts.validate_corpus import probe_passed
from tests.conftest import ROOT
from validation.replay_string_lists import inputs


SNAPSHOT = ROOT / "results/history/2026-12-16T160327Z.json"
PINNED = evidence.load(SNAPSHOT)
CID = "string-or-list/nullable-ref-string-first"


def test_pricing_regions_accept_both_forms_and_match_the_nullable_probe():
    (example, text, payload), = inputs()
    validator = Draft202012Validator(example.tools[0]["inputSchema"])
    assert validator.is_valid(text) and validator.is_valid(payload)
    assert json.loads(text["region"]) == payload["region"] == ["us-east-1", "us-west-2"]
    kv, control = example.cases
    assert kv.informational and kv.acceptable() == [payload, text]
    assert not control.informational and control.acceptable() == [payload]
    report = check.evaluate(example.tools, PINNED, {"fastmcp": ["4.2.10"]})
    finding, = report["findings"]
    assert (finding["rule"], finding["parameter"], finding["severity"]) == ("ARL009", "region", "info")
    assert finding["evidence_cases"] == ["string-or-list/nullable-string-first"]


def test_litradar_replay_rejects_an_unrecognized_catalogue(tmp_path):
    other = tmp_path / "tools.json"
    other.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="pinned LitRadar"):
        list(inputs(other))


def test_replay_distinguishes_the_region_advisory_from_the_object_fix():
    schema = ROOT / "validation/schemas/awslabs.aws-pricing-mcp-server.json"
    tools = json.loads(schema.read_text(encoding="utf-8"))["tools"]
    for version in ("4.2.9", "4.2.10"):
        report = check.evaluate(tools, PINNED, {"fastmcp": [version]})
        expected = {("ARL009", "region", "info")}
        if version == "4.2.9":
            expected.add(("ARL001", "output_options", "warning"))
        assert {(f["rule"], f["parameter"], f["severity"]) for f in report["findings"]} == expected
        assert check.exit_code(report, "warning") == int(version == "4.2.9")


def test_refresh_retires_an_advisory_only_after_the_client_preserves_the_list():
    ev = deepcopy(PINNED)
    assert not probe_passed(ev, CID, "fastmcp", "4.2.10")
    case = ev["cases"][CID]
    result = case["outcomes"]["fastmcp"]["4.2.10"]
    assert result.pop("accepted_alternative") is True
    with pytest.raises(ValueError, match="Inconsistent"):
        probe_passed(ev, CID, "fastmcp", "4.2.10")
    result["received"] = case["expected"]
    assert probe_passed(ev, CID, "fastmcp", "4.2.10")
    tools = json.loads((ROOT / "validation/controls/string-or-list.json").read_text())["tools"]
    assert not check.evaluate(tools, ev, {"fastmcp": ["4.2.10"]})["findings"]

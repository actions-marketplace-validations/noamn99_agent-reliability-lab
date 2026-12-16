"""Check example arguments and the independent AWS Pricing control offline."""
import json

import pytest
from jsonschema import Draft202012Validator

from arl import check, evidence
from tests.conftest import ROOT
from validation.replay_string_lists import inputs


def test_pricing_regions_accept_both_forms_and_match_the_nullable_probe():
    (example, text, payload), = inputs()
    validator = Draft202012Validator(example.tools[0]["inputSchema"])
    assert validator.is_valid(text) and validator.is_valid(payload)
    assert json.loads(text["region"]) == payload["region"] == ["us-east-1", "us-west-2"]
    kv, control = example.cases
    assert kv.informational and kv.acceptable() == [payload, text]
    assert not control.informational and control.acceptable() == [payload]
    ev = evidence.load(ROOT / "results/history/2026-12-16T160327Z.json")
    report = check.evaluate(example.tools, ev, {"fastmcp": ["4.2.10"]})
    finding, = report["findings"]
    assert (finding["rule"], finding["parameter"], finding["severity"]) == ("ARL009", "region", "info")
    assert finding["evidence_cases"] == ["string-or-list/nullable-string-first"]


def test_litradar_replay_rejects_an_unrecognized_catalogue(tmp_path):
    other = tmp_path / "tools.json"
    other.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="pinned LitRadar"):
        list(inputs(other))

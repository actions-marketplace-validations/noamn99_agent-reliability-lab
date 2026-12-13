import json

import pytest

from arl.scenarios import ScenarioError, load_scenario, load_scenarios
from tests.conftest import ROOT


def test_all_scenarios_load():
    scenarios = load_scenarios(ROOT / "scenarios")
    assert len(scenarios) >= 6
    assert sum(len(s.cases) for s in scenarios) >= 40
    ids = [s.id for s in scenarios]
    assert len(ids) == len(set(ids))


def test_every_case_states_its_basis():
    for s in load_scenarios(ROOT / "scenarios"):
        for c in s.cases:
            assert c.basis, f"{s.id}/{c.id} has no expectation basis"


def test_informational_cases_accept_multiple_readings():
    for s in load_scenarios(ROOT / "scenarios"):
        for c in s.cases:
            if c.informational:
                assert len(c.acceptable()) >= 2


def _write(tmp_path, case):
    data = {"id": "t", "tools": [{"name": "x", "inputSchema": {"type": "object"}}], "cases": [case]}
    path = tmp_path / "t.json"
    path.write_text(json.dumps(data))
    return path


def test_json_payload_is_default_expectation(tmp_path):
    s = load_scenario(_write(tmp_path, {"id": "c", "style": "json", "payload": {"a": 1}}))
    assert s.cases[0].expect == {"a": 1}


def test_documented_limitation_must_pin_outcome(tmp_path):
    case = {"id": "c", "args": ["a=1"], "expect": {"a": 1},
            "documented": {"fastmcp": {"reason": "r", "source": "https://example.invalid"}}}
    with pytest.raises(ScenarioError):
        load_scenario(_write(tmp_path, case))


@pytest.mark.parametrize("case", [
    {"id": "c", "style": "kv", "expect": {}},
    {"id": "c", "style": "bogus", "args": ["a=1"], "expect": {}},
    {"id": "c", "args": ["a=1"]},
    {"id": "c", "tool": "missing", "args": ["a=1"], "expect": {}},
])
def test_invalid_cases_are_rejected(tmp_path, case):
    with pytest.raises(ScenarioError):
        load_scenario(_write(tmp_path, case))

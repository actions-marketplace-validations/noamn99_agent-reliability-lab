"""Runs one real case per installed client. Skipped when clients are not installed."""
import pytest

from arl.clients import ClientInstall
from arl.runner import run_case
from arl.scenarios import load_scenarios
from tests.conftest import ROOT
import tomllib

CONFIG = tomllib.loads((ROOT / "clients.toml").read_text())
CLIENTS = [ClientInstall(name, spec["default"]) for name, spec in CONFIG.items()]


@pytest.mark.parametrize("client", CLIENTS, ids=lambda c: c.label)
def test_real_client_round_trip(client):
    if not client.installed():
        pytest.skip(f"{client.label} not installed (python -m arl install)")
    scenario = next(s for s in load_scenarios(ROOT / "scenarios") if s.id == "typed-primitives")
    case = next(c for c in scenario.cases if c.id == "mixed")
    result = run_case(client, scenario, case, timeout=90)
    assert result["status"] == "PASS", result
    assert result["wire"]["arguments"] == {"flag": True, "count": 3, "ratio": 0.5, "label": "hello"}


def test_fastmcp_ts_paths_with_spaces(tmp_path, monkeypatch):
    from arl import runner
    client = ClientInstall("fastmcp-ts", CONFIG["fastmcp-ts"]["default"])
    if not client.installed():
        pytest.skip(f"{client.label} not installed")
    fixture = tmp_path / "fixture server.py"
    fixture.write_bytes(runner.FIXTURE.read_bytes())
    monkeypatch.setattr(runner, "FIXTURE", fixture)
    scenario, = load_scenarios(ROOT / "scenarios", ["json-string-unions"])
    case = next(c for c in scenario.cases if c.id == "object-anyof")
    result = run_case(client, scenario, case, timeout=90)
    assert result["status"] == "PASS", result
    assert result["wire"]["arguments"] == {"v": {"k": 1}}

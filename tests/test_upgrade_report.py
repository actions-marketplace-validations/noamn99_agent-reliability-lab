"""Cross-check the exported corpus tables against the CLI comparison engine."""

import json
from pathlib import Path

import pytest

from arl import check, evidence
from scripts.upgrade_report import build, markdown, render

ROOT = Path(__file__).resolve().parents[1]
EV = evidence.load(ROOT / "results/history/2026-12-18T125757Z.json")


@pytest.fixture(scope="module")
def data():
    return build(EV)


def test_all_ordered_pairs_map_to_unique_matches(data):
    assert len(data["pairs"]) == sum(len(v) * (len(v) - 1) for v in EV["clients"].values())
    assert len(data["packages"]) == 16 and data["matched_fields"] == 33
    assert sum(p["tools"] for p in data["packages"]) == 205
    assert sum(p["parameters"] for p in data["packages"]) == 655
    assert len(data["cases"]) == 10
    for p in data["pairs"]:
        assert p["baseline"] != p["candidate"]
        assert p["summary"]["matched"] == len(data["matches"]) == 59
        assert sorted(row[0] for row in p["rows"]) == list(range(59))
        assert not p["decisions"]["none"]
        assert p["decisions"]["info"] == bool(p["summary"]["regressions"])
        for i, change in p["rows"]:
            obs = data["cases"][data["matches"][i]["case"]]["observations"]
            before, after = [obs[p["client"] + "@" + p[key]] for key in ("baseline", "candidate")]
            if change == "resolved":
                assert before["severity"] and after["outcome"] == "pass"


def test_html_roundtrips_and_escapes_payload(data):
    document = render({**data, "test": "</script>"})
    payload = document.split('<script type="application/json" id="payload">')[1].split('</script>')[0]
    assert "</script>" not in payload
    assert json.loads(payload)["test"] == "</script>"
    assert json.loads(payload)["pairs"] == data["pairs"]


def test_markdown_only_includes_forward_adjacent_releases(data):
    text = markdown(data)
    assert "| fastmcp | 4.2.9 | 4.2.10 | 0 | 1 |" in text
    assert "| fastmcp | 4.2.10 | 4.2.9 |" not in text
    assert "| fastmcp | 4.0.11 | 4.2.10 |" not in text
    assert "| inspector | 1.0.9 | 2.19.0 | 0 | 0 | 0 | 56 | 3 |" in text


def test_report_decision_matches_cli_for_all_thresholds(data):
    from arl.schema_util import normalize_tools
    schemas = [normalize_tools(json.loads((ROOT / p["file"]).read_text(encoding="utf-8"))) for p in data["packages"]]
    for row in data["pairs"]:
        # Compare the exported decision with a separate run over the union of all saved tools.
        pair = check.parse_upgrade(row["client"] + "@" + row["baseline"],
                                   [row["client"] + "@" + row["candidate"]], EV)
        report = check.evaluate([tool for group in schemas for tool in group], EV, pair.targets, pair=pair)
        assert row["summary"] == report["upgrade"]["summary"]
        assert row["decisions"] == {level: bool(check.exit_code(report, level))
                                    for level in ("error", "warning", "info", "none")}

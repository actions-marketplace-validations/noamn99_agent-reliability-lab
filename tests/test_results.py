import json

import pytest

from tests.conftest import ROOT

jsonschema = pytest.importorskip("jsonschema")
RESULTS = ROOT / "results" / "latest.json"


@pytest.fixture(scope="module")
def results():
    if not RESULTS.exists():
        pytest.skip("results/latest.json not generated yet")
    return json.loads(RESULTS.read_text())


def test_results_match_schema(results):
    schema = json.loads((ROOT / "schema" / "results.schema.json").read_text())
    jsonschema.validate(results, schema)


def test_summary_is_consistent_with_results(results):
    totals = results["summary"]["totals"]
    assert totals["total"] == len(results["results"])
    for status in ("PASS", "FAIL", "DOCUMENTED_LIMITATION", "UNSUPPORTED", "ERROR"):
        assert totals[status] == sum(1 for r in results["results"] if r["status"] == status)


def test_every_result_has_evidence(results):
    for r in results["results"]:
        if r["wire"]["tools_call_count"]:
            assert r["wire"]["initialize"] is not None, f"{r['client']} {r['case']} called a tool without initializing"
        if r["status"] == "PASS":
            assert r["wire"]["tools_call_count"] == 1
        if r["status"] == "FAIL":
            # A concrete argument diff, a client failure after it talked to the fixture, or a rejection in the
            # client's argument parser that the scenario links to a known upstream issue.
            assert r["diff"] or (r["wire"]["tools_call_count"] == 0 and r["wire"]["methods"]) or \
                (r["wire"]["tools_call_count"] == 0 and r["known_issues"] and r["exit_code"] not in (0, None))


def test_reported_versions_match_pins(results):
    for c in results["clients"]:
        assert c["reported_version"].endswith(c["version"]), c

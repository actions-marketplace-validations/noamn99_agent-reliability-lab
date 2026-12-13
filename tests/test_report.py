import json

from arl.report import render_html
from arl.runner import summarize
from tests.conftest import ROOT

SCRIPT = "<scr" + "ipt>x</scr" + "ipt>"


def _result(status, case="c1", client="fastmcp", version="1.0"):
    return {"client": client, "client_version": version, "scenario": "s", "case": case, "title": SCRIPT,
            "style": "kv", "informational": False, "status": status, "reason": "r", "diff": ["$.a: d"],
            "expected": {"a": 1}, "accepted_alternatives": [], "basis": "b", "documented": None, "known_issues": [],
            "command": ["fastmcp", "call", "a=1"], "exit_code": 0, "duration_s": 0.1, "stdout": "", "stderr": "",
            "wire": {"methods": [], "initialize": {}, "tools_call_count": 1, "arguments": {"a": "1"}}}


def _data(results):
    return {"tool": {"name": "agent-reliability-lab", "version": "0.1.0"}, "started_at": "t", "duration_s": 1,
            "environment": {"git_commit": "abc"}, "clients": [{"name": "fastmcp", "version": "1.0"}],
            "scenarios": [{"id": "s", "title": "S", "cases": ["c1", "c2"]}],
            "summary": summarize(results), "results": results}


def test_report_escapes_and_lists_findings():
    page = render_html(_data([_result("FAIL"), _result("PASS", case="c2")]))
    assert SCRIPT not in page
    assert "&lt;script&gt;" in page
    assert "Findings (1)" in page
    assert page.count('class="b fail"') >= 2  # matrix badge + details badge


def test_report_counts_unsupported_cases_without_claiming_all_passed():
    page = render_html(_data([_result("PASS"), _result("UNSUPPORTED", case="c2")]))
    assert '<div class="n">2</div><div class="l">Total results</div>' in page
    assert '<div class="n">1</div><div class="l">Passed</div>' in page
    assert '<div class="n">1</div><div class="l">Unsupported</div>' in page
    assert "Every case passed" not in page


def test_report_renders_latest_results():
    path = ROOT / "results" / "latest.json"
    if not path.exists():
        return
    data = json.loads(path.read_text())
    page = render_html(data)
    n = len(data["results"])
    assert page.count('<td class="c"><a class="b') == n
    for label in data["summary"]["by_client"]:
        assert label in page

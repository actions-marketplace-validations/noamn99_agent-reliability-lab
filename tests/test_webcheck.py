"""Reproducibility and offline guarantees of the static browser checker."""
import base64
import hashlib
import json
import re
from copy import deepcopy

import pytest

from arl import cli, evidence, webcheck
from arl.report import render_html
from tests.conftest import ROOT


def test_published_checker_and_report_reproduce_from_saved_results():
    results = json.loads((ROOT / "results/latest.json").read_text(encoding="utf-8"))
    data = evidence.build(results)
    page = (ROOT / "report/check.html").read_text(encoding="utf-8")
    index = (ROOT / "report/index.html").read_text(encoding="utf-8")
    assert webcheck.render_checker(data) == page
    assert webcheck.render_checker(json.loads(json.dumps(data, sort_keys=True))) == page
    assert render_html(results, link_checker=True) == index
    assert 'href="check.html"' in index and index.count("</nav>") == 1
    assert 'href="check.html"' not in render_html(results)
    # Every evidence link, for every target, must work in the accompanying report.
    anchors = set(re.findall(r'id="(r-[^"]+)"', index))
    for cid, row in data["cases"].items():
        for client, versions in row["outcomes"].items():
            for version in versions:
                key = "-".join(("r", client, version, *cid.split("/"))).replace(".", "_")
                assert key in anchors


def test_count_recording_links_to_the_same_client_version_only_with_a_checker():
    data = json.loads((ROOT / "results/latest.json").read_text(encoding="utf-8"))
    raw = render_html(data)
    linked = render_html(data, link_checker=True)
    assert "check.html#example=count" not in raw
    versions = [r["client_version"] for r in data["results"]
                if r["client"] == "fastmcp" and r["scenario"] == "schema-refs"
                and r["case"] == "ref-integer" and r["status"] == "FAIL"]
    assert linked.count("check.html#example=count") == len(versions)
    for version in versions:
        assert f'check.html#example=count&amp;client=fastmcp%40{version}"' in linked


def test_checker_csp_allows_only_the_bundled_script_and_no_connections():
    page = webcheck.render_checker(evidence.load())
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(scripts) == 1 and page.count("<script") == 2
    digest = base64.b64encode(hashlib.sha256(scripts[0].encode()).digest()).decode()
    assert f"script-src 'sha256-{digest}';" in page
    assert "connect-src 'none'" in page and "form-action 'none'" in page
    assert "default-src 'none'" in page
    assert not re.search(r"<(?:script|img|iframe)[^>]*\ssrc=", page, re.I)
    assert all(term not in scripts[0] for term in (".innerHTML", ".outerHTML", "localStorage", "sessionStorage"))


def test_checker_serializes_text_as_data_and_preserves_input():
    ev = evidence.load()
    marker = "</script><script>unexpected()</script>"
    case = next(iter(ev["cases"]))
    ev["cases"][case]["title"] = marker
    before = deepcopy(ev)
    page = webcheck.render_checker(ev)
    assert marker not in page
    payload = page.split('type="application/json">', 1)[1].split("</script>", 1)[0]
    assert json.loads(payload)["evidence"]["cases"][case]["title"] == marker
    assert ev == before


def test_checker_rejects_partial_measurements():
    ev = evidence.load()
    ev["missing_cases"] = ["missing/case"]
    with pytest.raises(ValueError, match="complete evidence"):
        webcheck.render_checker(ev)


def test_partial_local_report_does_not_link_stale_checker(tmp_path, monkeypatch):
    from tests.test_report import _data, _result
    monkeypatch.setattr(cli, "ROOT", tmp_path)
    (tmp_path / "results").mkdir()
    (tmp_path / "report").mkdir()
    (tmp_path / "results/latest.json").write_text(json.dumps(_data([_result("FAIL")])))
    checker = tmp_path / "report/check.html"
    checker.write_text("existing full report")
    assert cli.main(["report"]) == 0
    assert 'href="check.html"' not in (tmp_path / "report/index.html").read_text()
    assert checker.read_text() == "existing full report"


def test_upgrade_feedback_uses_one_static_link_and_only_multiple_choice_fields():
    import yaml

    form_name = "upgrade-check.yml"
    form = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE" / form_name).read_text(encoding="utf-8"))
    fields = [item for item in form["body"] if item["type"] != "markdown"]
    assert [item["id"] for item in fields] == ["experience", "client", "decision"]
    for field in fields:
        assert field["type"] == "dropdown"
        assert field["validations"]["required"] is True
        choices = field["attributes"]["options"]
        # GitHub can select the first required option even without a default.
        assert choices[0] == "No answer selected"
        assert len(choices) == len(set(choices)) > 1
        assert all(isinstance(choice, str) for choice in choices)
        assert "default" not in field["attributes"]
    link = f"https://github.com/noamn99/agent-reliability-lab/issues/new?template={form_name}"
    html = webcheck.render_checker(evidence.load())
    template = html.split('<template id="feedback">')[1].split('</template>')[0]
    assert re.findall('href="([^"]+)"', template) == [link]
    assert 'rel="noopener noreferrer"' in template
    assert "public" in template
    for name in ("README.md", "validation/upgrade-check.md"):
        assert f"]({link})" in (ROOT / name).read_text(encoding="utf-8")

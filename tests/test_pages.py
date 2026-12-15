"""Both ways of publishing Pages must ship the same self-contained site."""

import pytest
import yaml

from tests.conftest import ROOT


def workflow(name):
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name,job", [("pages.yml", "verify"), ("compatibility-matrix.yml", "publish")])
def test_pages_artifact_uses_shared_staging(name, job):
    steps = workflow(name)["jobs"][job]["steps"]
    upload, = [s for s in steps if s.get("uses", "").startswith("actions/upload-pages-artifact@")]
    assert upload["with"]["path"] == "site"
    assert any(s.get("run") == "python3 scripts/stage_pages.py" for s in steps[:steps.index(upload)])


def test_published_assets_match_the_snapshot(tmp_path):
    from scripts.stage_pages import stage

    site = tmp_path / "site"
    stage(ROOT, site)
    report = ROOT / "report"
    assert {p.name for p in site.iterdir()} == {p.name for p in report.glob("*.html")} | {"results.json"}
    html = (site / "index.html").read_text(encoding="utf-8")
    nav = html.split("</nav>")[0]
    assert nav.count('href="check.html"') == 1
    assert nav.count('href="results.json" download') == 1
    assert nav.count('href="https://github.com/noamn99/agent-reliability-lab"') == 1
    assert 'href="results.json" download' not in (report / "index.html").read_text(encoding="utf-8")
    assert (site / "results.json").read_bytes() == (ROOT / "results/latest.json").read_bytes()
    assert (site / "check.html").read_bytes() == (report / "check.html").read_bytes()


@pytest.mark.parametrize("html", ["<nav></nav>", '<nav><a href="check.html">Check</a></nav>' * 2])
def test_incomplete_report_is_not_staged(tmp_path, html):
    from scripts.stage_pages import stage

    report = tmp_path / "report"
    report.mkdir()
    (report / "index.html").write_text(html, encoding="utf-8")
    (report / "check.html").touch()
    with pytest.raises(ValueError, match="navigation"):
        stage(tmp_path, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_missing_checker_blocks_publication(tmp_path):
    from scripts.stage_pages import stage

    report = tmp_path / "report"
    report.mkdir()
    (report / "index.html").write_text('<nav><a href="check.html">Check</a></nav>', encoding="utf-8")
    with pytest.raises(FileNotFoundError, match="check.html"):
        stage(tmp_path, tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_hosted_export_pins_the_published_revision(tmp_path):
    from scripts.stage_pages import stage

    sha = "ac" * 20
    site = tmp_path / "site"
    stage(ROOT, site, revision=sha)
    hosted = (site / "check.html").read_text(encoding="utf-8")
    offline = (ROOT / "report/check.html").read_text(encoding="utf-8")
    assert hosted.count(sha) == 1
    assert hosted.replace(sha, "") == offline
    with pytest.raises(ValueError, match="pin"):
        stage(ROOT, tmp_path / "invalid", revision="main")


def test_refresh_pins_new_commit_before_pushing():
    steps = workflow("compatibility-matrix.yml")["jobs"]["publish"]["steps"]
    runs = [step.get("run", "") for step in steps]
    commit, = [i for i, cmd in enumerate(runs) if "git commit" in cmd]
    assert commit < runs.index("python3 scripts/stage_pages.py") < runs.index("git push")

"""Stage the same GitHub Pages site for pushes and automatic matrix refreshes."""
import os
import re
import shutil
import subprocess
from pathlib import Path


def stage(root: Path, site: Path, *, revision: str | None = None) -> None:
    report = root / "report"
    html = (report / "index.html").read_text(encoding="utf-8")
    if html.count("</nav>") != 1 or 'href="check.html"' not in html.partition("</nav>")[0]:
        raise ValueError("Expected one report navigation bar with a schema checker link")
    if not (report / "check.html").is_file():
        raise FileNotFoundError("Missing report/check.html")

    # Only the canonical Pages build knows which commit holds this evidence.
    checker = (report / "check.html").read_text(encoding="utf-8")
    if revision is not None:
        marker = '<meta name="arl-revision" content="">'
        if not re.fullmatch(r"[a-f0-9]{40}", revision) or checker.count(marker) != 1:
            raise ValueError("Cannot pin the GitHub Action to this revision")
        checker = checker.replace(marker, f'<meta name="arl-revision" content="{revision}">')

    links = ('<a href="results.json" download>Download JSON</a>'
             '<a href="https://github.com/noamn99/agent-reliability-lab">GitHub ↗</a>')
    # Use a fresh directory so hosted links and downloads never enter the offline report.
    site.mkdir()
    for page in report.glob("*.html"):
        if page.name not in {"index.html", "check.html"}:
            shutil.copyfile(page, site / page.name)
    (site / "check.html").write_text(checker, encoding="utf-8")
    shutil.copyfile(root / "results/latest.json", site / "results.json")
    (site / "index.html").write_text(html.replace("</nav>", links + "</nav>"), encoding="utf-8")


if __name__ == "__main__":
    revision = None
    if os.environ.get("GITHUB_REPOSITORY") == "noamn99/agent-reliability-lab":
        # A matrix refresh creates a new local commit after the workflow starts.
        revision = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    stage(Path.cwd(), Path("site"), revision=revision)

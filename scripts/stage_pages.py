"""Stage the same GitHub Pages site for pushes and automatic matrix refreshes."""
import shutil
from pathlib import Path


def stage(root: Path, site: Path) -> None:
    report = root / "report"
    html = (report / "index.html").read_text(encoding="utf-8")
    if html.count("</nav>") != 1 or 'href="check.html"' not in html.partition("</nav>")[0]:
        raise ValueError("Expected one report navigation bar with a schema checker link")
    if not (report / "check.html").is_file():
        raise FileNotFoundError("Missing report/check.html")

    links = ('<a href="results.json" download>Download JSON</a>'
             '<a href="https://github.com/noamn99/agent-reliability-lab">GitHub ↗</a>')
    # Use a fresh directory so hosted links and downloads never enter the offline report.
    site.mkdir()
    for page in report.glob("*.html"):
        if page.name != "index.html":
            shutil.copyfile(page, site / page.name)
    shutil.copyfile(root / "results/latest.json", site / "results.json")
    (site / "index.html").write_text(html.replace("</nav>", links + "</nav>"), encoding="utf-8")


if __name__ == "__main__":
    stage(Path.cwd(), Path("site"))

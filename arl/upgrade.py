"""Compare the same measured case on two releases for each matching tool parameter."""
from __future__ import annotations

import html
from dataclasses import dataclass
from typing import Any

SEVERITY_ORDER = {"error": 3, "warning": 2, "info": 1}
SEVERITY_FOR = {"crash": "error", "wrong-value": "warning", "documented": "info", "ambiguous": "info"}
CATEGORIES = ("regression", "resolved", "improved", "inconclusive", "unchanged")


@dataclass(frozen=True)
class Pair:
    client: str
    baseline: str
    candidate: str

    @property
    def targets(self) -> dict[str, list[str]]:
        return {self.client: [self.candidate]}


def classify(before: str, after: str) -> str:
    """Compare severity. A missing or unsupported run cannot establish a fix or regression."""
    if "unknown" in (before, after):
        return "inconclusive"
    old = SEVERITY_ORDER.get(SEVERITY_FOR.get(before, ""), 0)
    new = SEVERITY_ORDER.get(SEVERITY_FOR.get(after, ""), 0)
    if new > old:
        return "regression"
    if new < old:
        return "resolved" if after == "pass" else "improved"
    return "unchanged"


def summarize(pair: Pair, rows: list[dict[str, Any]]) -> dict[str, Any]:
    counts = dict.fromkeys(CATEGORIES, 0)
    for row in rows:
        counts[row["change"]] += 1
    rows.sort(key=lambda r: (CATEGORIES.index(r["change"]), -SEVERITY_ORDER.get(r["after"]["severity"], 0),
                             r["tool"], r["parameter"], r["rule"], r["case"]))
    return {"baseline": f"{pair.client}@{pair.baseline}", "candidate": f"{pair.client}@{pair.candidate}",
            "summary": {"matched": len(rows), "regressions": counts.pop("regression"), **counts},
            "comparisons": rows}


def regressions(report: dict[str, Any]):
    return (row for row in report["upgrade"]["comparisons"] if row["change"] == "regression")


def _cell(value: str) -> str:
    text = " ".join(value.splitlines())
    return "<code>" + html.escape(text).replace("|", "&#124;").replace("`", "&#96;") + "</code>"


def render(report: dict[str, Any], markdown: bool = False) -> str:
    """Highlight changes while keeping the candidate's absolute counts separate."""
    delta = report["upgrade"]
    counts = delta["summary"]
    heading = f"MCP client comparison · {delta['baseline']} → {delta['candidate']}"
    noun = "regression" if counts["regressions"] == 1 else "regressions"
    lines = [("### " if markdown else "") + heading, "",
             (f"{counts['regressions']} {noun} · {counts['resolved']} resolved · "
             f"{counts['improved']} improved · {counts['unchanged']} same severity · "
             f"{counts['inconclusive']} inconclusive"), ""]
    if not counts["matched"]:
        lines += ["No compatibility rules matched this schema. There is no comparison evidence for the gate.", ""]
    elif counts["inconclusive"]:
        lines += ["Inconclusive cases lack a comparable pair of measurements and do not trigger the gate.", ""]
    changed = [r for r in delta["comparisons"] if r["change"] != "unchanged"]
    if changed and markdown:
        lines += ["| Change | Tool.parameter | Rule | Measured case | Before | After |",
                  "| --- | --- | --- | --- | --- | --- |"]
    for row in changed:
        name = f"{row['tool']}.{row['parameter']}"
        old, new = (row[side]["outcome"] for side in ("before", "after"))
        if markdown:
            lines.append(f"| {row['change']} | {_cell(name)} | {row['rule']} | {_cell(row['case'])} | {old} | {new} |")
        else:
            lines.append(f"{row['change'].upper()} {row['rule']} {' '.join(name.splitlines())} "
                         f"({row['case']}) {old} → {new}")
    if changed:
        lines.append("")
    s = report["summary"]
    lines += [(f"Candidate totals include pre-existing findings. {s['error']} error(s), "
              f"{s['warning']} warning(s), {s['info']} info."), "",
              (f"Checked {report['tools_checked']} tools and {report['parameters_checked']} parameters. "
              f"Only matched cases from the recording dated {report['evidence'].get('run_started_at')} are compared.")]
    return "\n".join(lines) + "\n"

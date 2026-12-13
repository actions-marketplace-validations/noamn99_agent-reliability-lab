"""Verify installed CLI and composite Action output without importing the source checkout."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def verify_control(name: str, selection: str, path: str, errors: str | None = None,
                   warnings: str | None = None) -> None:
    validation = json.loads((ROOT / "validation/results.json").read_text(encoding="utf-8"))
    key = f"controls/{name}.json@{selection}"
    control = validation["controls"][key]
    expected = control["expected"]
    assert control["match"] and control["got"] == expected, f"Inconsistent committed control: {key}"

    report = json.loads(Path(path).read_text(encoding="utf-8"))
    assert report["evidence"]["run_started_at"] == validation["evidence_measured_at"], f"Stale evidence: {key}"
    actual = sorted([f["rule"], f["parameter"], f["severity"]] for f in report["findings"])
    assert actual == expected, f"{key}: expected {expected}, got {actual}"
    summary = {level: sum(item[2] == level for item in expected) for level in ("error", "warning", "info")}
    assert report["summary"] == summary, f"{key}: expected {summary}, got {report['summary']}"
    if errors is not None or warnings is not None:
        assert errors == str(summary["error"]), f"{key}: incorrect Action errors output {errors!r}"
        assert warnings == str(summary["warning"]), f"{key}: incorrect Action warnings output {warnings!r}"


if __name__ == "__main__":
    verify_control(*sys.argv[1:])

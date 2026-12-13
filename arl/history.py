"""Compact historical snapshots of matrix runs (results/history/)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DROP = ("stdout", "stderr", "command", "basis", "accepted_alternatives", "title")


def compact(data: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in data.items() if k not in ("results", "scenarios")}
    out["scenarios"] = [{"id": s["id"], "cases": s["cases"]} for s in data["scenarios"]]
    out["results"] = []
    for r in data["results"]:
        c = {k: v for k, v in r.items() if k not in DROP}
        wire = r.get("wire", {})
        c["wire"] = {"methods": wire.get("methods", []), "initialize": wire.get("initialize"),
                     "tools_call_count": wire.get("tools_call_count", 0), "arguments": wire.get("arguments")}
        out["results"].append(c)
    out["compact"] = True
    return out


def snapshot_name(data: dict[str, Any]) -> str:
    when = datetime.fromisoformat(data["started_at"])
    if when.tzinfo is None:
        raise ValueError("Snapshot date requires a time zone")
    stamp = when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    return f"{stamp}.json"


def write_snapshot(data: dict[str, Any], directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / snapshot_name(data)
    path.write_text(json.dumps(compact(data), indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return path


def list_snapshots(directory: Path) -> list[Path]:
    return sorted(p for p in directory.glob("*.json") if p.is_file())

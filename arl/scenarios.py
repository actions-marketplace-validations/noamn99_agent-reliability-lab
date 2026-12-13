"""Loading and validating scenario definitions from scenarios/*.json."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

STYLES = ("kv", "json")


@dataclass(frozen=True)
class Case:
    id: str
    title: str
    tool: str
    style: str
    args: tuple[str, ...] = ()
    payload: dict[str, Any] | None = None
    expect: dict[str, Any] | None = None
    accept: tuple[dict[str, Any], ...] = ()
    informational: bool = False
    basis: str = ""
    documented: dict[str, dict[str, str]] = field(default_factory=dict)
    known_issues: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def acceptable(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if self.expect is not None:
            out.append(self.expect)
        out.extend(self.accept)
        return out


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    description: str
    tools: list[dict[str, Any]]
    cases: tuple[Case, ...]
    related: tuple[str, ...] = ()


class ScenarioError(ValueError):
    pass


def _case(scenario_id: str, raw: dict[str, Any], tool_names: set[str]) -> Case:
    cid = raw.get("id")
    where = f"{scenario_id}/{cid}"
    if not cid or not isinstance(cid, str):
        raise ScenarioError(f"{scenario_id}: case without id")
    style = raw.get("style", "kv")
    if style not in STYLES:
        raise ScenarioError(f"{where}: unknown style {style!r}")
    tool = raw.get("tool") or (sorted(tool_names)[0] if len(tool_names) == 1 else None)
    if tool not in tool_names:
        raise ScenarioError(f"{where}: unknown tool {tool!r}")
    if style == "kv" and not raw.get("args"):
        raise ScenarioError(f"{where}: kv cases need args")
    if style == "json" and not isinstance(raw.get("payload"), dict):
        raise ScenarioError(f"{where}: json cases need an object payload")
    expect = raw.get("expect")
    if style == "json" and expect is None:
        expect = raw["payload"]
    accept = tuple(raw.get("accept", ()))
    if expect is None and not accept:
        raise ScenarioError(f"{where}: needs expect or accept")
    for client, doc in raw.get("documented", {}).items():
        if not doc.get("source") or not doc.get("reason"):
            raise ScenarioError(f"{where}: documented[{client}] needs reason and source")
        if doc.get("observed") != "rejected" and "observed_arguments" not in doc:
            raise ScenarioError(
                f"{where}: documented[{client}] must pin the documented outcome with "
                "observed='rejected' or observed_arguments")
    return Case(
        id=cid,
        title=raw.get("title", cid),
        tool=tool,
        style=style,
        args=tuple(raw.get("args", ())),
        payload=raw.get("payload"),
        expect=expect,
        accept=accept,
        informational=bool(raw.get("informational", False)),
        basis=raw.get("basis", ""),
        documented=dict(raw.get("documented", {})),
        known_issues={k: tuple(v) for k, v in raw.get("known_issues", {}).items()},
    )


def load_scenario(path: Path) -> Scenario:
    data = json.loads(path.read_text(encoding="utf-8"))
    sid = data["id"]
    tools = data["tools"]
    names = {t["name"] for t in tools}
    cases = tuple(_case(sid, c, names) for c in data["cases"])
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ScenarioError(f"{sid}: duplicate case ids")
    return Scenario(
        id=sid,
        title=data.get("title", sid),
        description=data.get("description", ""),
        tools=tools,
        cases=cases,
        related=tuple(data.get("related", ())),
    )


def load_scenarios(directory: Path, only: list[str] | None = None) -> list[Scenario]:
    scenarios = [load_scenario(p) for p in sorted(directory.glob("*.json"))]
    if only:
        scenarios = [s for s in scenarios if s.id in only]
    return scenarios

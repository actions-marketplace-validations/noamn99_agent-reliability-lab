"""Compare two matrix snapshots and summarize regressions, fixes and other changes."""
from __future__ import annotations

import json
from typing import Any

from .evidence import version_key

GOOD = {"PASS", "DOCUMENTED_LIMITATION"}
BAD = {"FAIL", "ERROR"}


def _index(data: dict[str, Any]) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    return {(r["client"], r["client_version"], r["scenario"], r["case"]): r for r in data["results"]}


def _args(r: dict[str, Any]) -> str:
    return json.dumps(r["wire"]["arguments"], sort_keys=True, ensure_ascii=False)


def _entry(key: tuple[str, str, str, str], old: dict[str, Any] | None, new: dict[str, Any] | None) -> dict[str, Any]:
    client, version, scenario, case = key
    out: dict[str, Any] = {"client": client, "version": version, "case": f"{scenario}/{case}"}
    if old is not None:
        out["old_status"] = old["status"]
        out["old_arguments"] = old["wire"]["arguments"]
    if new is not None:
        out["new_status"] = new["status"]
        out["new_arguments"] = new["wire"]["arguments"]
        out["reason"] = new.get("reason")
    return out


def compare_versions(data: dict[str, Any], client: str, older: str, newer: str) -> dict[str, list[dict[str, Any]]]:
    """Within one snapshot: how did a client release change relative to an earlier release?"""
    idx = _index(data)
    out: dict[str, list[dict[str, Any]]] = {"regressions": [], "fixes": [], "changed": []}
    cases = sorted({(s, c) for (cl, _, s, c) in idx if cl == client})
    for s, c in cases:
        a, b = idx.get((client, older, s, c)), idx.get((client, newer, s, c))
        if a is None or b is None:
            continue
        item = {"case": f"{s}/{c}", "old_status": a["status"], "new_status": b["status"],
                "old_arguments": a["wire"]["arguments"], "new_arguments": b["wire"]["arguments"]}
        if a["status"] in GOOD and b["status"] in BAD:
            out["regressions"].append(item)
        elif a["status"] in BAD and b["status"] in GOOD:
            out["fixes"].append(item)
        elif a["status"] != b["status"] or _args(a) != _args(b):
            out["changed"].append(item)
    return out


def diff_results(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    a, b = _index(old), _index(new)
    out: dict[str, Any] = {"old": {"started_at": old.get("started_at"), "git_commit": old.get("environment", {}).get("git_commit")},
                           "new": {"started_at": new.get("started_at"), "git_commit": new.get("environment", {}).get("git_commit")},
                           "regressions": [], "fixes": [], "status_changes": [], "wire_changes": [],
                           "added": [], "removed": []}
    for key in sorted(set(a) | set(b)):
        ra, rb = a.get(key), b.get(key)
        if ra is None:
            out["added"].append(_entry(key, None, rb))
        elif rb is None:
            out["removed"].append(_entry(key, ra, None))
        elif ra["status"] in GOOD and rb["status"] in BAD:
            out["regressions"].append(_entry(key, ra, rb))
        elif ra["status"] in BAD and rb["status"] in GOOD:
            out["fixes"].append(_entry(key, ra, rb))
        elif ra["status"] != rb["status"]:
            out["status_changes"].append(_entry(key, ra, rb))
        elif _args(ra) != _args(rb):
            out["wire_changes"].append(_entry(key, ra, rb))
    old_versions = {(r["client"], r["client_version"]) for r in old["results"]}
    new_versions = {(r["client"], r["client_version"]) for r in new["results"]}
    out["new_client_versions"] = sorted(f"{c}@{v}" for c, v in new_versions - old_versions)
    out["dropped_client_versions"] = sorted(f"{c}@{v}" for c, v in old_versions - new_versions)
    # For every newly measured release, compare it with the previous release of the same client.
    out["release_changes"] = []
    for c, v in sorted(new_versions - old_versions):
        # Prefer remeasured rows for a shared release. If a window rolls
        # past the previous release, its recorded observations are still useful.
        earlier = {ver for cl, ver in old_versions | new_versions
                   if cl == c and version_key(ver) < version_key(v)}
        if not earlier:
            continue
        prev = max(earlier, key=version_key)
        baseline = new if (c, prev) in new_versions else {"results": old["results"] + new["results"]}
        change = compare_versions(baseline, c, prev, v)
        out["release_changes"].append({"client": c, "from": prev, "to": v, **change})
    out["summary"] = {k: len(out[k]) for k in ("regressions", "fixes", "status_changes", "wire_changes", "added", "removed")}
    out["release_summary"] = {key: sum(len(rc[key]) for rc in out["release_changes"])
                              for key in ("regressions", "fixes", "changed")}
    out["has_changes"] = any(out["summary"].values()) or bool(out["new_client_versions"])
    return out


def _line(e: dict[str, Any]) -> str:
    return (f"- `{e['client']}@{e['version']}` `{e['case']}`: {e.get('old_status', '—')} → {e.get('new_status', '—')}")


def render_markdown(d: dict[str, Any]) -> str:
    s = d["summary"]
    out = ["## Compatibility changes", "",
           f"Compared run {d['old']['started_at']} with run {d['new']['started_at']}.", "",
           f"Same-version results · **{s['regressions']} regressions, {s['fixes']} fixes**, {s['status_changes']} other status changes, "
           f"{s['wire_changes']} wire-value changes, {s['added']} added and {s['removed']} removed results.", ""]
    if d["new_client_versions"]:
        r = d["release_summary"]
        out.append(f"New releases · **{r['regressions']} regressions, {r['fixes']} fixes**")
        out.append("")
        out.append("New client versions measured: " + ", ".join(f"`{v}`" for v in d["new_client_versions"]))
        out.append("")
    for rc in d["release_changes"]:
        out.append(f"### {rc['client']} {rc['from']} → {rc['to']}")
        if not (rc["regressions"] or rc["fixes"] or rc["changed"]):
            out.append("No behavior change in any case.")
        for label, key in (("Regressions", "regressions"), ("Fixes", "fixes"), ("Other changes", "changed")):
            if rc[key]:
                out.append(f"**{label}:**")
                out.extend(f"- `{i['case']}`: {i['old_status']} → {i['new_status']}" for i in rc[key])
        out.append("")
    for label, key in (("Regressions", "regressions"), ("Fixes", "fixes"), ("Other status changes", "status_changes"),
                       ("Wire-value changes (same status)", "wire_changes")):
        if d[key]:
            out.append(f"### {label}")
            out.extend(_line(e) for e in d[key])
            out.append("")
    if not d["has_changes"]:
        out.append("No changes.")
    return "\n".join(out).rstrip() + "\n"

"""arl check-server: evaluate MCP tool schemas against measured client compatibility evidence."""
from __future__ import annotations

import json
from typing import Any

from . import __version__
from .compare import json_type
from .evidence import version_key
from .rules import RULES, Rule

REPORT_SCHEMA_VERSION = "1.0"
SEVERITY_ORDER = {"error": 3, "warning": 2, "info": 1}
REPO_URL = "https://github.com/noamn99/agent-reliability-lab"
SEVERITY_FOR = {"crash": "error", "wrong-value": "warning", "documented": "info"}


class TargetError(ValueError):
    pass


def parse_targets(specs: list[str] | None, evidence: dict[str, Any]) -> dict[str, list[str]]:
    """'latest' (default), 'all', 'fastmcp', 'fastmcp@latest', 'fastmcp@all', 'fastmcp@4.1.8'."""
    known: dict[str, list[str]] = evidence["clients"]
    specs = specs or ["latest"]
    out: dict[str, list[str]] = {}
    for raw in specs:
        for spec in (s.strip() for s in raw.split(",") if s.strip()):
            if spec in ("latest", "all"):
                for name, versions in known.items():
                    out.setdefault(name, [])
                    for v in (versions[-1:] if spec == "latest" else versions):
                        if v not in out[name]:
                            out[name].append(v)
                continue
            name, _, version = spec.partition("@")
            if name not in known:
                raise TargetError(f"unknown client '{name}' (known: {', '.join(sorted(known))})")
            version = version or "latest"
            if version == "latest":
                chosen = known[name][-1:]
            elif version == "all":
                chosen = known[name]
            elif version in known[name]:
                chosen = [version]
            else:
                raise TargetError(f"{name}@{version} has no measured evidence (measured: {', '.join(known[name])})")
            out.setdefault(name, [])
            out[name].extend(v for v in chosen if v not in out[name])
    for name in out:
        out[name].sort(key=version_key)
    return out


def _describe(expected: Any, received: Any, sent_call: bool, reason: str) -> str:
    if not sent_call:
        return reason.split("; documented:")[0]
    if isinstance(expected, dict) and isinstance(received, dict):
        parts = []
        for key in expected:
            e, a = expected.get(key), received.get(key, None)
            if json_type(e) != json_type(a):
                parts.append(f"sent a {json_type(a)} ({json.dumps(a, ensure_ascii=False)[:60]}) "
                             f"where the schema needs {_article(json_type(e))} {json_type(e)}")
            elif e != a:
                parts.append(f"sent {json.dumps(a)[:60]} instead of {json.dumps(e)[:60]}")
        if parts:
            return "; ".join(parts)
    return "arguments differ from the schema-implied values"


def _article(word: str) -> str:
    return "an" if word[:1] in "aeiou" else "a"


def _outcome_kind(o: dict[str, Any]) -> str:
    if o["status"] == "PASS":
        return "pass"
    if o["status"] == "DOCUMENTED_LIMITATION":
        return "documented"
    if o["status"] == "FAIL" and not o["sent_call"]:
        return "crash"
    if o["status"] == "FAIL":
        return "wrong-value"
    return "unknown"


def _impact(rule: Rule, evidence: dict[str, Any], client: str, version: str,
            case_ids: tuple[str, ...] | None = None) -> dict[str, Any] | None:
    cases = []
    kinds = []
    for cid in case_ids or rule.cases:
        case = evidence["cases"].get(cid)
        if not case:
            continue
        o = case["outcomes"].get(client, {}).get(version)
        if not o:
            continue
        kind = _outcome_kind(o)
        kinds.append(kind)
        if kind != "pass":
            cases.append({"case": cid, "status": o["status"], "behavior": _describe(case["expected"], o["received"],
                          o["sent_call"], o["reason"]), "expected": case["expected"], "received": o["received"],
                          "known_issues": o["known_issues"], "documented_source": o["documented_source"]})
    if not kinds:
        return None
    worst = "pass"
    for k in ("crash", "wrong-value", "unknown", "documented"):
        if k in kinds:
            worst = k
            break
    if worst == "unknown":
        worst = "wrong-value"
    return {"client": client, "version": version, "outcome": worst, "cases": cases}


def _fix_note(rule: Rule, evidence: dict[str, Any], targets: dict[str, list[str]]) -> str | None:
    """Count targeted client versions on which every measured fix-evidence case passed."""
    if not rule.fix_evidence:
        return None
    ok, total = 0, 0
    for client, versions in targets.items():
        for v in versions:
            outcomes = [evidence["cases"][cid]["outcomes"].get(client, {}).get(v)
                        for cid in rule.fix_evidence if cid in evidence["cases"]]
            outcomes = [o for o in outcomes if o]
            if outcomes:
                total += 1
                ok += all(o["status"] == "PASS" for o in outcomes)
    if not total:
        return None
    return f"recommended form verified on {ok}/{total} targeted client versions ({', '.join(rule.fix_evidence)})"


def evaluate(tools: list[dict[str, Any]], evidence: dict[str, Any], targets: dict[str, list[str]],
             rules: tuple[Rule, ...] = RULES, source: dict[str, Any] | None = None) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    param_count = 0
    all_versions = evidence["clients"]
    for tool in tools:
        schema = tool.get("inputSchema") if isinstance(tool.get("inputSchema"), dict) else {}
        props = schema.get("properties") if isinstance(schema.get("properties"), dict) else {}
        param_count += len(props)
        for pname, pschema in props.items():
            for rule in rules:
                detail = rule.detect(pname, pschema, schema)
                if detail is None:
                    continue
                case_ids = rule.cases
                if isinstance(detail, tuple):
                    detail, case_ids = detail
                impacts = [i for c, vs in targets.items() for v in vs if (i := _impact(rule, evidence, c, v, case_ids))]
                affected = [i for i in impacts if i["outcome"] != "pass"]
                if not affected:
                    continue
                other = [f"{c}@{v}" for c, vs in all_versions.items() for v in vs
                         if v not in targets.get(c, []) and (i := _impact(rule, evidence, c, v, case_ids)) and i["outcome"] != "pass"]
                worst = max((SEVERITY_FOR[i["outcome"]] for i in affected), key=lambda s: SEVERITY_ORDER[s])
                findings.append({
                    "rule": rule.id,
                    "severity": worst,
                    "title": rule.title,
                    "tool": tool["name"],
                    "parameter": pname,
                    "detail": detail,
                    "summary": rule.summary,
                    "scope": rule.scope,
                    "recommendation": rule.recommendation,
                    "fix_verification": _fix_note(rule, evidence, targets),
                    "affected": affected,
                    "unaffected": [f"{i['client']}@{i['version']}" for i in impacts if i["outcome"] == "pass"],
                    "other_affected_versions": other,
                    "evidence_cases": list(case_ids),
                })
    findings.sort(key=lambda f: (-SEVERITY_ORDER[f["severity"]], f["tool"], f["parameter"], f["rule"]))
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warning", "info")}
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "tool": {"name": "arl check-server", "version": __version__},
        "source": source or {},
        "targets": targets,
        "evidence": evidence["source"],
        "tools_checked": len(tools),
        "parameters_checked": param_count,
        "summary": counts,
        "findings": findings,
    }


def exit_code(report: dict[str, Any], fail_on: str) -> int:
    if fail_on == "none":
        return 0
    threshold = SEVERITY_ORDER[fail_on]
    return 1 if any(SEVERITY_ORDER[f["severity"]] >= threshold for f in report["findings"]) else 0


def _targets_line(report: dict[str, Any]) -> str:
    return ", ".join(f"{c}@{v}" for c, vs in report["targets"].items() for v in vs)


def _affected_line(f: dict[str, Any]) -> str:
    return ", ".join(f"{a['client']}@{a['version']} ({a['outcome']})" for a in f["affected"])


def render_text(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [f"arl check-server: {report['tools_checked']} tools, {report['parameters_checked']} parameters, "
             f"targets {_targets_line(report)}",
             f"{s['error']} error(s), {s['warning']} warning(s), {s['info']} info", ""]
    if not report["findings"]:
        lines.append("No known compatibility problems for the targeted client versions.")
        lines.append("")
    for f in report["findings"]:
        lines.append(f"{f['severity'].upper():7} {f['rule']} {f['tool']}.{f['parameter']}: {f['title']} ({f['detail']})")
        for a in f["affected"]:
            for c in a["cases"][:1]:
                lines.append(f"        {a['client']}@{a['version']}: {c['behavior']} (measured: {c['case']})")
        lines.append(f"        fix: {f['recommendation']}")
        if f["fix_verification"]:
            lines.append(f"        ({f['fix_verification']})")
        lines.append("")
    lines.append(f"Evidence: {REPO_URL} (measured {report['evidence'].get('run_started_at')})")
    return "\n".join(lines).rstrip() + "\n"


def render_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    icon = "❌" if s["error"] else "⚠️" if s["warning"] else "✅"
    out = [f"### {icon} MCP client compatibility: {s['error']} error, {s['warning']} warning, {s['info']} info", "",
           f"Checked **{report['tools_checked']} tools** / {report['parameters_checked']} parameters against "
           f"measured behavior of `{_targets_line(report)}`.", ""]
    if not report["findings"]:
        out.append("No known compatibility problems for the targeted client versions.")
        out.append("")
    else:
        out += ["| Severity | Rule | Tool.parameter | Problem | Affected clients |", "| --- | --- | --- | --- | --- |"]
        for f in report["findings"]:
            out.append(f"| {f['severity']} | {f['rule']} | `{f['tool']}.{f['parameter']}` | {f['title']} ({f['detail']}) "
                       f"| {_affected_line(f)} |")
        out.append("")
        seen = set()
        for f in report["findings"]:
            if f["rule"] in seen:
                continue
            seen.add(f["rule"])
            out.append(f"<details><summary><b>{f['rule']}</b>: {f['title']}</summary>")
            out.append("")
            out.append(f["summary"])
            out.append("")
            for a in f["affected"]:
                for c in a["cases"]:
                    issues = " ".join(f"[{u.split('github.com/')[-1]}]({u})" for u in c["known_issues"])
                    out.append(f"- `{a['client']}@{a['version']}`: {c['behavior']} (case `{c['case']}`) {issues}".rstrip())
            out.append("")
            out.append(f"**Fix:** {f['recommendation']}" + (f" _{f['fix_verification']}_" if f["fix_verification"] else ""))
            out.append("")
            out.append(f"Scope: {f['scope']}")
            out.append("</details>")
            out.append("")
    out.append(f"<sub>[Agent Reliability Lab]({REPO_URL}) · evidence measured {report['evidence'].get('run_started_at')}</sub>")
    return "\n".join(out) + "\n"


def _esc(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _esc_prop(text: str) -> str:
    return _esc(text).replace(":", "%3A").replace(",", "%2C")


def render_annotations(report: dict[str, Any], file: str | None = None) -> str:
    level = {"error": "error", "warning": "warning", "info": "notice"}
    lines = []
    for f in report["findings"]:
        loc = f"file={_esc_prop(file)}," if file else ""
        msg = f"{f['tool']}.{f['parameter']}: {f['detail']}. Affected: {_affected_line(f)}. Fix: {f['recommendation']}"
        lines.append(f"::{level[f['severity']]} {loc}title={_esc_prop(f['rule'] + ' ' + f['title'])}::{_esc(msg)}")
    return "\n".join(lines) + ("\n" if lines else "")

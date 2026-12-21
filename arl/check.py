"""arl check-server: evaluate MCP tool schemas against measured client compatibility evidence."""
from __future__ import annotations

import json
from typing import Any

from . import __version__, coverage, upgrade
from .compare import json_type
from .evidence import version_key
from .rules import RULES, Rule
from .schema_util import normalize_tools
from .upgrade import SEVERITY_FOR, SEVERITY_ORDER

REPORT_SCHEMA_VERSION = "1.0"
REPO_URL = "https://github.com/noamn99/agent-reliability-lab"
NO_FINDINGS = "No matching compatibility findings for the targeted client versions."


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
    if not out or not all(out.values()):
        raise TargetError("select at least one measured client version")
    for name in out:
        out[name].sort(key=version_key)
    return out


def parse_upgrade(baseline: str, specs: list[str] | None, evidence: dict[str, Any]) -> upgrade.Pair:
    """Resolve both versions before any stdio server is started."""
    client, _, version = baseline.strip().partition("@")
    if not client or not version or version in ("all", "latest") or "," in baseline:
        raise TargetError("--baseline requires one explicitly measured client@version")
    parse_targets([baseline], evidence)
    if not specs or specs == ["latest"]:
        specs = [client]
    targets = parse_targets(specs, evidence)
    if list(targets) != [client] or len(targets[client]) != 1:
        raise TargetError(f"--baseline requires one candidate version of {client}")
    candidate = targets[client][0]
    if candidate == version:
        raise TargetError("baseline and candidate must be different measured versions")
    return upgrade.Pair(client, version, candidate)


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


def _behavior(case: dict[str, Any], outcome: dict[str, Any]) -> str:
    if outcome.get("accepted_alternative"):
        return "sent one string containing the list. Both readings are allowed"
    return _describe(case["expected"], outcome["received"], outcome["sent_call"], outcome["reason"])


def _outcome_kind(o: dict[str, Any]) -> str:
    if o["status"] == "PASS":
        return "ambiguous" if o.get("accepted_alternative") else "pass"
    if o["status"] == "DOCUMENTED_LIMITATION":
        return "documented"
    if o["status"] == "FAIL" and not o["sent_call"]:
        return "crash"
    if o["status"] == "FAIL":
        return "wrong-value"
    return "unknown"


def _observation(case: dict[str, Any], client: str, version: str) -> dict[str, Any]:
    outcome = case.get("outcomes", {}).get(client, {}).get(version) or {}
    kind = _outcome_kind(outcome) if outcome else "unknown"
    return {"outcome": kind, "severity": SEVERITY_FOR.get(kind), "status": outcome.get("status", "MISSING"),
            "sent_call": outcome.get("sent_call"), "received": outcome.get("received")}


def _impact(rule: Rule, evidence: dict[str, Any], client: str, version: str,
            case_ids: tuple[str, ...] | None = None) -> dict[str, Any]:
    cases = []
    kinds = set()
    inconclusive = []
    for cid in case_ids or rule.cases:
        case = evidence["cases"].get(cid)
        o = case["outcomes"].get(client, {}).get(version) if case else None
        kind = _outcome_kind(o) if o else "unknown"
        kinds.add(kind)
        if kind == "unknown":
            status = o["status"] if o else "MISSING"
            inconclusive.append(f"{client}@{version} {cid} ({status})")
            continue
        if kind != "pass":
            cases.append({"case": cid, "status": o["status"], "behavior": _behavior(case, o),
                          "expected": case["expected"], "received": o["received"],
                          "known_issues": o["known_issues"], "documented_source": o["documented_source"]})
    worst = next((k for k in ("crash", "wrong-value", "documented", "ambiguous", "unknown") if k in kinds), "pass")
    return {"client": client, "version": version, "outcome": worst, "cases": cases,
            "inconclusive": inconclusive}


def _fix_note(rule: Rule, case_ids: tuple[str, ...], evidence: dict[str, Any],
              targets: dict[str, list[str]]) -> str | None:
    """Count only complete runs of the paired cases for this schema shape."""
    fixes = [fix for original, fix in rule.fix_pairs if original in case_ids]
    if not fixes:
        return None
    ok, total, unknown = 0, 0, 0
    for client, versions in targets.items():
        for v in versions:
            total += 1
            outcomes = [evidence["cases"].get(cid, {}).get("outcomes", {}).get(client, {}).get(v)
                        for cid in fixes]
            if any(not o or _outcome_kind(o) == "unknown" for o in outcomes):
                unknown += 1
            elif all(_outcome_kind(o) == "pass" for o in outcomes):
                ok += 1
    if total == unknown:
        return None
    extra = f", {unknown} inconclusive" if unknown else ""
    return f"recommended form verified on {ok}/{total} targeted client versions{extra} ({', '.join(fixes)})"


def evaluate(tools: list[dict[str, Any]], evidence: dict[str, Any], targets: dict[str, list[str]],
             rules: tuple[Rule, ...] = RULES, source: dict[str, Any] | None = None,
             *, pair: upgrade.Pair | None = None, include_coverage: bool = False) -> dict[str, Any]:
    if pair and targets != pair.targets:
        raise TargetError("comparison candidate does not match the report targets")
    comparisons: list[dict[str, Any]] = []
    fields: list[dict[str, Any]] = []
    probes = evidence.get("probes", {})
    findings: list[dict[str, Any]] = []
    inconclusive: set[str] = set()
    param_count = 0
    all_versions = evidence["clients"]
    for tool in normalize_tools(tools):
        schema = tool["inputSchema"]
        props = schema.get("properties", {})
        param_count += len(props)
        for pname, pschema in props.items():
            field_cases: list[str] = []
            for rule in rules:
                detail = rule.detect(pname, pschema, schema)
                if detail is None:
                    continue
                case_ids = rule.cases
                if isinstance(detail, tuple):
                    detail, case_ids = detail
                if include_coverage:
                    field_cases.extend(case_ids)
                # Keep passes here. A single parameter can gain a failure and resolve another at once.
                if pair:
                    for cid in case_ids:
                        case = evidence["cases"].get(cid, {})
                        before = _observation(case, pair.client, pair.baseline)
                        after = _observation(case, pair.client, pair.candidate)
                        comparisons.append({
                            "tool": tool["name"], "parameter": pname, "rule": rule.id, "case": cid,
                            "change": upgrade.classify(before["outcome"], after["outcome"]),
                            "before": before, "after": after, "expected": case.get("expected"),
                        })
                impacts = [_impact(rule, evidence, c, v, case_ids) for c, vs in targets.items() for v in vs]
                inconclusive.update(msg for i in impacts for msg in i["inconclusive"])
                affected = [i for i in impacts if i["outcome"] in SEVERITY_FOR]
                if not affected:
                    continue
                other = [f"{c}@{v}" for c, vs in all_versions.items() for v in vs
                         if v not in targets.get(c, []) and _impact(rule, evidence, c, v, case_ids)["outcome"] in SEVERITY_FOR]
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
                    "fix_verification": _fix_note(rule, case_ids, evidence, targets),
                    "affected": affected,
                    "unaffected": [f"{i['client']}@{i['version']}" for i in impacts if i["outcome"] == "pass"],
                    "other_affected_versions": other,
                    "evidence_cases": list(case_ids),
                })
            if include_coverage:
                # Count a rule match once even if multiple individual cases apply.
                source_kind, shape = "rule", None
                if not field_cases:
                    shape, field_cases = coverage.match(pschema, probes)
                    source_kind = "example" if field_cases else "none"
                fields.append({"tool": tool["name"], "parameter": pname, "source": source_kind,
                               "shape": shape, "cases": field_cases})
    findings.sort(key=lambda f: (-SEVERITY_ORDER[f["severity"]], f["tool"], f["parameter"], f["rule"]))
    counts = {s: sum(1 for f in findings if f["severity"] == s) for s in ("error", "warning", "info")}
    report = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "tool": {"name": "arl check-server", "version": __version__},
        "source": source or {},
        "targets": targets,
        "evidence": evidence["source"],
        "tools_checked": len(tools),
        "parameters_checked": param_count,
        "summary": counts,
        "inconclusive": sorted(inconclusive),
        "findings": findings,
    }
    if pair:
        report["upgrade"] = upgrade.summarize(pair, comparisons)
    if include_coverage:
        report["coverage"] = coverage.summarize(fields, {**evidence["cases"], **probes}, targets, pair, _observation)
    return report


def exit_code(report: dict[str, Any], fail_on: str) -> int:
    if fail_on == "none":
        return 0
    threshold = SEVERITY_ORDER[fail_on]
    if "upgrade" in report:
        return int(any(SEVERITY_ORDER[r["after"]["severity"]] >= threshold for r in upgrade.regressions(report)))
    return 1 if any(SEVERITY_ORDER[f["severity"]] >= threshold for f in report["findings"]) else 0


def _targets_line(report: dict[str, Any]) -> str:
    return ", ".join(f"{c}@{v}" for c, vs in report["targets"].items() for v in vs)


def _affected_line(f: dict[str, Any]) -> str:
    return ", ".join(f"{a['client']}@{a['version']} ({a['outcome']})" for a in f["affected"])


def render_text(report: dict[str, Any]) -> str:
    if "upgrade" in report:
        return upgrade.render(report) + coverage.render(report)
    s = report["summary"]
    lines = [f"arl check-server: {report['tools_checked']} tools, {report['parameters_checked']} parameters, "
             f"targets {_targets_line(report)}",
             f"{s['error']} error(s), {s['warning']} warning(s), {s['info']} info", ""]
    if report.get("inconclusive"):
        lines.extend(["Inconclusive measurements:", *[f"  {item}" for item in report["inconclusive"]], ""])
    elif not report["findings"]:
        lines.extend([NO_FINDINGS, ""])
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
    return "\n".join(lines).rstrip() + "\n" + coverage.render(report)


def render_markdown(report: dict[str, Any]) -> str:
    if "upgrade" in report:
        return upgrade.render(report, markdown=True) + coverage.render(report, markdown=True)
    s = report["summary"]
    icon = "❌" if s["error"] else "⚠️" if s["warning"] else "❔" if report.get("inconclusive") else "✅"
    out = [f"### {icon} MCP client compatibility: {s['error']} error, {s['warning']} warning, {s['info']} info", "",
           f"Checked **{report['tools_checked']} tools** / {report['parameters_checked']} parameters against "
           f"measured behavior of `{_targets_line(report)}`.", ""]
    if report.get("inconclusive"):
        out.extend(["**Inconclusive measurements**", "", *[f"- {item}" for item in report["inconclusive"]], ""])
    elif not report["findings"]:
        out.extend([NO_FINDINGS, ""])
    if report["findings"]:
        out += ["| Severity | Rule | Tool.parameter | Problem | Affected clients |", "| --- | --- | --- | --- | --- |"]
        for f in report["findings"]:
            out.append(f"| {f['severity']} | {f['rule']} | `{f['tool']}.{f['parameter']}` | {f['title']} ({f['detail']}) "
                       f"| {_affected_line(f)} |")
        out.append("")
        seen = set()
        for f in report["findings"]:
            key = (f["rule"], tuple(f["evidence_cases"]))
            if key in seen:
                continue
            seen.add(key)
            out.append(f"<details><summary><b>{f['rule']}</b>: {f['title']} ({f['detail']})</summary>")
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
    return "\n".join(out) + "\n" + coverage.render(report, markdown=True)


def _esc(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _esc_prop(text: str) -> str:
    return _esc(text).replace(":", "%3A").replace(",", "%2C")


def render_annotations(report: dict[str, Any], file: str | None = None) -> str:
    level = {"error": "error", "warning": "warning", "info": "notice"}
    lines = []
    loc = f"file={_esc_prop(file)}," if file else ""
    if "upgrade" in report:
        for r in upgrade.regressions(report):
            severity = level[r["after"]["severity"]]
            msg = (f"{r['tool']}.{r['parameter']} ({r['case']}) "
                   f"{r['before']['outcome']} → {r['after']['outcome']} on {report['upgrade']['candidate']}")
            lines.append(f"::{severity} {loc}title={_esc_prop(r['rule'])} regression::{_esc(msg)}")
        return "\n".join(lines) + ("\n" if lines else "")
    for f in report["findings"]:
        msg = f"{f['tool']}.{f['parameter']}: {f['detail']}. Affected: {_affected_line(f)}. Fix: {f['recommendation']}"
        lines.append(f"::{level[f['severity']]} {loc}title={_esc_prop(f['rule'] + ' ' + f['title'])}::{_esc(msg)}")
    return "\n".join(lines) + ("\n" if lines else "")

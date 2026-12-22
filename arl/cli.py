"""Command line entry point.

Product commands (work from a plain 'pip install'):
  arl check-server   check MCP tool schemas against measured client behavior
  arl diff           compare two matrix snapshots

Lab commands (run from a checkout of the repository):
  arl install | run | report | list | snapshot | history | check-releases | build-evidence
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__

ROOT = Path(__file__).resolve().parent.parent


def _load_config(path: Path) -> dict:
    import tomllib
    return tomllib.loads(path.read_text(encoding="utf-8"))


def load_clients(config: Path, matrix: bool, only: list[str] | None):
    from .clients import ClientInstall
    data = _load_config(config)
    out = []
    for name, spec in data.items():
        if only and name not in only:
            continue
        versions = spec["matrix"] if matrix else [spec["default"]]
        out.extend(ClientInstall(name, v) for v in versions)
    return out


def _check_server(args: argparse.Namespace) -> int:
    from .check import (
        evaluate,
        exit_code,
        parse_targets,
        parse_upgrade,
        render_annotations,
        render_markdown,
        render_text,
    )
    from .evidence import load as load_evidence
    from .schema_util import normalize_tools

    if bool(args.schema) == bool(args.cmd):
        print("arl check-server: pass exactly one of --schema FILE or --cmd COMMAND", file=sys.stderr)
        return 2
    try:
        evidence = load_evidence(args.evidence)
        pair = parse_upgrade(args.baseline, args.clients, evidence) if args.baseline is not None else None
        targets = pair.targets if pair else parse_targets(args.clients, evidence)
    except (OSError, ValueError, KeyError) as exc:
        print(f"arl check-server: {exc}", file=sys.stderr)
        return 2
    try:
        if args.schema:
            raw = sys.stdin.read() if args.schema == "-" else Path(args.schema).read_text(encoding="utf-8")
            tools = normalize_tools(json.loads(raw))
            source = {"type": "schema", "path": args.schema}
        else:
            from .mcp_stdio import ServerError, list_tools
            try:
                tools, info = list_tools(args.cmd, timeout=args.timeout)
            except ServerError as exc:
                print(f"arl check-server: {exc}", file=sys.stderr)
                return 2
            tools = normalize_tools(tools)
            # Do not publish command arguments in reports or CI artifacts.
            source = {"type": "stdio", **info}
    except (OSError, ValueError) as exc:
        print(f"arl check-server: {exc}", file=sys.stderr)
        return 2
    if args.dump_tools:
        Path(args.dump_tools).write_text(json.dumps({"tools": tools}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report = evaluate(tools, evidence, targets, source=source, pair=pair, include_coverage=args.coverage)
    rendered = {"text": render_text, "markdown": render_markdown,
                "json": lambda r: json.dumps(r, indent=2, ensure_ascii=False) + "\n"}[args.format](report)
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    if args.json_output:
        Path(args.json_output).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    if args.github_annotations:
        sys.stdout.write(render_annotations(report, args.schema if args.schema and args.schema != "-" else None))
    if args.github_summary:
        target = os.environ.get("GITHUB_STEP_SUMMARY")
        if target:
            with open(target, "a", encoding="utf-8") as fh:
                fh.write(render_markdown(report))
        else:
            print("arl check-server: --github-summary ignored (GITHUB_STEP_SUMMARY is not set)", file=sys.stderr)
    return exit_code(report, args.fail_on)


def _diff(args: argparse.Namespace) -> int:
    from .diff import diff_results, render_markdown
    old = json.loads(Path(args.old).read_text(encoding="utf-8"))
    new = json.loads(Path(args.new).read_text(encoding="utf-8"))
    d = diff_results(old, new)
    text = json.dumps(d, indent=2, ensure_ascii=False) + "\n" if args.format == "json" else render_markdown(d)
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    if args.fail_on_regression and (d["summary"]["regressions"] or d["release_summary"]["regressions"]):
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arl", description="Agent Reliability Lab: MCP client compatibility testing")
    parser.add_argument("--version", action="version", version=f"arl {__version__}")
    parser.add_argument("--config", type=Path, default=ROOT / "clients.toml")
    parser.add_argument("--scenarios-dir", type=Path, default=ROOT / "scenarios")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check-server", help="check MCP tool schemas against measured client behavior")
    src = p_check.add_argument_group("input (one of)")
    src.add_argument("--schema", metavar="FILE", help="JSON file with tools: a list, {\"tools\": [...]}, or a tools/list response ('-' for stdin)")
    src.add_argument("--cmd", metavar="COMMAND", help="start a stdio MCP server and read its tools/list")
    p_check.add_argument("--clients", action="append", metavar="SPEC",
                         help="client versions to check against: latest (default), all, fastmcp, fastmcp@all, fastmcp@4.1.8 (repeatable or comma-separated)")
    p_check.add_argument("--baseline", metavar="CLIENT@VERSION",
                         help="gate only regressions relative to this measured version. Select one candidate of "
                              "the same client with --clients (default: its latest measured version)")
    p_check.add_argument("--coverage", action="store_true",
                         help="show measured rule and advisory example coverage without changing the failure policy")
    p_check.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    p_check.add_argument("--output", metavar="FILE", help="write the formatted report to FILE instead of stdout")
    p_check.add_argument("--json-output", metavar="FILE", help="also write the JSON report to FILE")
    p_check.add_argument("--fail-on", choices=("error", "warning", "info", "none"), default="error")
    p_check.add_argument("--github-summary", action="store_true", help="append a Markdown summary to $GITHUB_STEP_SUMMARY")
    p_check.add_argument("--github-annotations", action="store_true", help="print ::error/::warning/::notice workflow commands")
    p_check.add_argument("--timeout", type=float, default=30.0, help="seconds to wait for a --cmd server")
    p_check.add_argument("--dump-tools", metavar="FILE", help="save the tools that were checked as JSON")
    p_check.add_argument("--evidence", type=Path, help="use a results/latest.json or evidence file instead of the bundled evidence")

    p_diff = sub.add_parser("diff", help="compare two matrix snapshots (regressions, fixes, changes)")
    p_diff.add_argument("old")
    p_diff.add_argument("new")
    p_diff.add_argument("--format", choices=("markdown", "json"), default="markdown")
    p_diff.add_argument("--output", metavar="FILE")
    p_diff.add_argument("--fail-on-regression", action="store_true")

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--matrix", action="store_true", help="use every version in the matrix, not just the default")
        p.add_argument("--client", action="append", help="limit to a client name (repeatable)")
        p.add_argument("--target", action="append", metavar="NAME@VERSION",
                       help="run an explicit client install, e.g. fastmcp@4.2.9 or a locally built fastmcp@pr6932")

    p_install = sub.add_parser("install", help="install pinned client versions into .clients/")
    common(p_install)
    p_run = sub.add_parser("run", help="run scenarios and write JSON results")
    common(p_run)
    p_run.add_argument("--scenario", action="append", help="limit to a scenario id (repeatable)")
    p_run.add_argument("--jobs", type=int, default=4)
    p_run.add_argument("--timeout", type=float, default=90.0)
    p_run.add_argument("--output", type=Path, default=ROOT / "results" / "latest.json")
    p_report = sub.add_parser("report", help="render the HTML report from JSON results")
    p_report.add_argument("--input", type=Path, default=ROOT / "results" / "latest.json")
    p_report.add_argument("--output", type=Path, default=ROOT / "report" / "index.html")
    sub.add_parser("list", help="list scenarios and cases")
    p_snap = sub.add_parser("snapshot", help="save a compact copy of results into results/history/")
    p_snap.add_argument("--input", type=Path, default=ROOT / "results" / "latest.json")
    p_snap.add_argument("--dir", type=Path, default=ROOT / "results" / "history")
    p_hist = sub.add_parser("history", help="list historical snapshots with their totals")
    p_hist.add_argument("--dir", type=Path, default=ROOT / "results" / "history")
    p_rel = sub.add_parser("check-releases", help="check the configured clients for new releases on PyPI and npm")
    p_rel.add_argument("--update", action="store_true", help="add new releases to clients.toml (rolling window)")
    p_rel.add_argument("--github-output", action="store_true", help="write changed=true|false to $GITHUB_OUTPUT")
    p_ev = sub.add_parser("build-evidence", help="regenerate arl/data/evidence.json from results")
    p_ev.add_argument("--input", type=Path, default=ROOT / "results" / "latest.json")
    p_ev.add_argument("--output", type=Path, default=ROOT / "arl" / "data" / "evidence.json")

    args = parser.parse_args(argv)

    if args.command == "check-server":
        return _check_server(args)
    if args.command == "diff":
        return _diff(args)

    if args.command == "list":
        from .scenarios import load_scenarios
        for s in load_scenarios(args.scenarios_dir):
            print(f"{s.id}: {s.title}")
            for c in s.cases:
                print(f"  - {c.id} [{c.style}] {c.title}")
        return 0

    if args.command == "report":
        from .report import render_html
        results = json.loads(args.input.read_text(encoding="utf-8"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        link_checker = False
        if (args.output.resolve() == ROOT / "report" / "index.html"
                and args.input.resolve() == ROOT / "results" / "latest.json"):
            from . import evidence
            from .webcheck import render_checker
            # A local run can cover a single scenario. Keep its report usable
            # without linking to a checker built from different measurements.
            try:
                data = evidence.build(results)
            except ValueError as exc:
                print(f"Skipping schema checker ({exc})", file=sys.stderr)
            else:
                if not data["missing_cases"]:
                    page = args.output.with_name("check.html")
                    page.write_text(render_checker(data), encoding="utf-8")
                    print(f"wrote {page}")
                    link_checker = True
        args.output.write_text(render_html(results, link_checker=link_checker), encoding="utf-8")
        print(f"wrote {args.output}")
        return 0

    if args.command == "snapshot":
        from .history import write_snapshot
        path = write_snapshot(json.loads(args.input.read_text(encoding="utf-8")), args.dir)
        print(path)
        return 0

    if args.command == "history":
        from .history import list_snapshots
        for p in list_snapshots(args.dir):
            t = json.loads(p.read_text(encoding="utf-8"))["summary"]["totals"]
            print(f"{p.name}: total={t['total']} PASS={t['PASS']} FAIL={t['FAIL']} DOC={t['DOCUMENTED_LIMITATION']} ERROR={t['ERROR']}")
        return 0

    if args.command == "check-releases":
        from .releases import SOURCES, apply, fetch_latest, plan, write_config
        config = _load_config(args.config)
        latest = {name: fetch_latest(name) for name in SOURCES if name in config}
        result = plan(config, latest)
        print(json.dumps(result))
        if args.update and result["changed"]:
            write_config(args.config, apply(config, result["new"]))
        if args.github_output and os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
                fh.write(f"changed={'true' if result['changed'] else 'false'}\n")
                fh.write(f"new={','.join(f'{k}@{v}' for k, v in result['new'].items())}\n")
        return 0

    if args.command == "build-evidence":
        from .evidence import build
        data = json.loads(args.input.read_text(encoding="utf-8"))
        try:
            ev = build(data)
        except ValueError as exc:
            print(f"Cannot build evidence: {exc}", file=sys.stderr)
            return 1
        if ev["missing_cases"]:
            print(f"missing evidence for: {', '.join(ev['missing_cases'])}", file=sys.stderr)
            return 1
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(ev, indent=1, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {args.output}")
        return 0

    from .clients import ClientInstall, install
    if getattr(args, "target", None):
        clients = [ClientInstall(*t.split("@", 1)) for t in args.target]
    else:
        clients = load_clients(args.config, args.matrix, args.client)
    if not clients or set(getattr(args, "client", None) or []) - {c.name for c in clients}:
        print("Unknown or empty client selection. Check --client or --target.", file=sys.stderr)
        return 2
    if args.command == "install":
        for c in clients:
            if c.installed():
                print(f"{c.label}: already installed")
                continue
            print(f"{c.label}: installing")
            install(c)
        return 0

    from .runner import run_suite
    from .scenarios import load_scenarios
    missing = [c.label for c in clients if not c.installed()]
    if missing:
        print(f"not installed: {', '.join(missing)} (run: python -m arl install)", file=sys.stderr)
        return 2
    scenarios = load_scenarios(args.scenarios_dir, args.scenario)
    if not scenarios or any(not s.cases for s in scenarios) or set(args.scenario or []) - {s.id for s in scenarios}:
        print("No test cases for the selected scenarios.", file=sys.stderr)
        return 2
    results = run_suite(clients, scenarios, jobs=args.jobs, timeout=args.timeout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for label, counts in results["summary"]["by_client"].items():
        print(f"{label}: " + ", ".join(f"{k}={v}" for k, v in counts.items() if v))
    print(f"wrote {args.output}")
    if results["summary"]["totals"]["ERROR"]:
        print("Measurement errors detected. Inspect the results before using this run.", file=sys.stderr)
        return 2
    return 0

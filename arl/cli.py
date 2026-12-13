"""Command line entry point: python -m arl {install,run,report,list}."""
from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path

from .clients import ClientInstall, install
from .report import render_html
from .runner import run_suite
from .scenarios import load_scenarios

ROOT = Path(__file__).resolve().parent.parent


def load_clients(config: Path, matrix: bool, only: list[str] | None) -> list[ClientInstall]:
    data = tomllib.loads(config.read_text(encoding="utf-8"))
    out: list[ClientInstall] = []
    for name, spec in data.items():
        if only and name not in only:
            continue
        versions = spec["matrix"] if matrix else [spec["default"]]
        out.extend(ClientInstall(name, v) for v in versions)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="arl", description="Agent Reliability Lab: MCP client interoperability tests")
    parser.add_argument("--config", type=Path, default=ROOT / "clients.toml")
    parser.add_argument("--scenarios-dir", type=Path, default=ROOT / "scenarios")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--matrix", action="store_true", help="use every version in the matrix, not just the default")
        p.add_argument("--client", action="append", help="limit to a client name (repeatable)")
        p.add_argument("--target", action="append", metavar="NAME@VERSION",
                       help="run an explicit client install, e.g. fastmcp@4.2.9 or a locally built fastmcp@pr6932 (repeatable)")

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

    args = parser.parse_args(argv)

    if args.command == "list":
        for s in load_scenarios(args.scenarios_dir):
            print(f"{s.id}: {s.title}")
            for c in s.cases:
                print(f"  - {c.id} [{c.style}] {c.title}")
        return 0

    if args.command == "report":
        results = json.loads(args.input.read_text(encoding="utf-8"))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(render_html(results), encoding="utf-8")
        print(f"wrote {args.output}")
        return 0

    if getattr(args, "target", None):
        clients = [ClientInstall(*t.split("@", 1)) for t in args.target]
    else:
        clients = load_clients(args.config, args.matrix, args.client)
    if args.command == "install":
        for c in clients:
            if c.installed():
                print(f"{c.label}: already installed")
                continue
            print(f"{c.label}: installing")
            install(c)
        return 0

    missing = [c.label for c in clients if not c.installed()]
    if missing:
        print(f"not installed: {', '.join(missing)} (run: python -m arl install)", file=sys.stderr)
        return 2
    scenarios = load_scenarios(args.scenarios_dir, args.scenario)
    results = run_suite(clients, scenarios, jobs=args.jobs, timeout=args.timeout)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for label, counts in results["summary"]["by_client"].items():
        print(f"{label}: " + ", ".join(f"{k}={v}" for k, v in counts.items() if v))
    print(f"wrote {args.output}")
    return 0

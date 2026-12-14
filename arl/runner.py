"""Execute scenarios against real MCP clients and classify the outcomes."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import __version__, environment
from .clients import ClientInstall, build_command, detect_version, server_config
from .compare import diff, strict_equal
from .scenarios import Case, Scenario

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = Path(__file__).resolve().parent / "fixture_server.py"
RESULTS_SCHEMA_VERSION = "1.0"
OUTPUT_LIMIT = 4000

PASS = "PASS"
FAIL = "FAIL"
DOCUMENTED = "DOCUMENTED_LIMITATION"
UNSUPPORTED = "UNSUPPORTED"
ERROR = "ERROR"
STATUSES = (PASS, FAIL, DOCUMENTED, UNSUPPORTED, ERROR)


@dataclass
class Execution:
    command: list[str] | None
    exit_code: int | None
    duration_s: float
    stdout: str
    stderr: str
    timed_out: bool
    messages: list[dict[str, Any]]


def _truncate(text: str) -> str:
    return text if len(text) <= OUTPUT_LIMIT else text[:OUTPUT_LIMIT] + f"\n... [{len(text) - OUTPUT_LIMIT} more characters]"


def _read_capture(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            record = json.loads(line)
            if "message" in record:
                out.append(record["message"])
    return out


def execute(client: ClientInstall, scenario: Scenario, case: Case, timeout: float = 90.0) -> Execution:
    work = Path(tempfile.mkdtemp(prefix="arl-"))
    try:
        tools_path = work / "tools.json"
        capture_path = work / "capture.jsonl"
        home = work / "home"
        home.mkdir()
        tools_path.write_text(json.dumps(scenario.tools), encoding="utf-8")
        server_cmd = [sys.executable, str(FIXTURE), str(tools_path), str(capture_path)]
        config_path = work / "mcp.json"
        config_path.write_text(json.dumps(server_config(server_cmd)), encoding="utf-8")
        if client.name == "fastmcp-ts" and any(ch.isspace() for arg in server_cmd for ch in arg):
            # The CLI does not understand quoting in --command. Keep the four
            # paths relative to this invocation's private working directory.
            (work / "python").symlink_to(sys.executable)
            (work / "fixture.py").symlink_to(FIXTURE)
            server_cmd = ["./python", "fixture.py", tools_path.name, capture_path.name]
        command = build_command(client, server_cmd, case, config_path)
        if command is None:
            return Execution(None, None, 0.0, "", "", False, [])
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(home),
            "LANG": "C.UTF-8",
            "NO_COLOR": "1",
            "TERM": "dumb",
            "COLUMNS": "200",
        }
        start = time.monotonic()
        timed_out = False
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout, env=env, cwd=work,
                                  stdin=subprocess.DEVNULL)
            code: int | None = proc.returncode
            stdout, stderr = proc.stdout, proc.stderr
        except OSError as exc:
            code = None
            stdout, stderr = "", f"harness: could not start client: {exc}"
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            code = None
            stdout = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
            stderr = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        duration = time.monotonic() - start
        messages = _read_capture(capture_path)
        display = [part.replace(str(work), "<tmp>").replace(sys.executable, "python").replace(str(ROOT), "<repo>")
                   for part in command]
        stdout = stdout.replace(str(ROOT), "<repo>")
        stderr = stderr.replace(str(ROOT), "<repo>")
        display[0] = Path(command[0]).name
        return Execution(display, code, round(duration, 3), _truncate(stdout.replace(str(work), "<tmp>")),
                         _truncate(stderr.replace(str(work), "<tmp>")), timed_out, messages)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _wire(messages: list[dict[str, Any]]) -> dict[str, Any]:
    init = next((m for m in messages if m.get("method") == "initialize"), None)
    calls = [m for m in messages if m.get("method") == "tools/call"]
    last = calls[-1] if calls else None
    return {
        "methods": [m.get("method") for m in messages if m.get("method")],
        "initialize": None if init is None else {
            "protocolVersion": (init.get("params") or {}).get("protocolVersion"),
            "clientInfo": (init.get("params") or {}).get("clientInfo"),
        },
        "tools_call_count": len(calls),
        "tools_call": last,
        "arguments": None if last is None else (last.get("params") or {}).get("arguments"),
    }


def classify(client: ClientInstall, case: Case, run: Execution, wire: dict[str, Any]) -> tuple[str, str, list[str]]:
    """Return (status, reason, diff)."""
    if run.command is None:
        return UNSUPPORTED, f"{client.name} has no invocation style '{case.style}'", []
    if run.timed_out:
        return ERROR, "client timed out", []
    if run.exit_code is None:
        return ERROR, run.stderr or "client did not run", []
    if not wire["methods"] and run.exit_code == 0:
        return ERROR, "client exited 0 without talking to the fixture server", []
    documented = case.documented.get(client.name)
    acceptable = case.acceptable()
    if wire["tools_call_count"] == 0:
        reason = f"client exited with code {run.exit_code} without sending tools/call"
        if documented and documented.get("observed") == "rejected":
            return DOCUMENTED, f"{reason}; documented: {documented['reason']}", []
        if not wire["methods"]:
            if case.known_issues.get(client.name) and run.exit_code not in (0, None):
                # The client rejected the arguments before connecting, and the scenario links the upstream issue.
                return FAIL, f"{reason}: the client rejected the arguments before connecting (see known issues)", []
            # Never reached the fixture: most likely an invocation problem, so do not blame the client.
            return ERROR, f"{reason} and never contacted the fixture server; check the invocation", []
        return FAIL, reason, []
    actual = wire["arguments"]
    if actual is None:
        actual = {}
    if any(strict_equal(expected, actual) for expected in acceptable):
        return PASS, "received arguments match the expected wire values", []
    delta = diff(acceptable[0], actual)
    # A documented limitation only applies when the client did exactly what is documented.
    if documented and "observed_arguments" in documented and strict_equal(documented["observed_arguments"], actual):
        return DOCUMENTED, f"documented: {documented['reason']}", delta
    return FAIL, "received arguments differ from the expected wire values", delta


def run_case(client: ClientInstall, scenario: Scenario, case: Case, timeout: float) -> dict[str, Any]:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    run = execute(client, scenario, case, timeout)
    wire = _wire(run.messages)
    status, reason, delta = classify(client, case, run, wire)
    return {
        "client": client.name,
        "client_version": client.version,
        "scenario": scenario.id,
        "case": case.id,
        "title": case.title,
        "style": case.style,
        "informational": case.informational,
        "started_at": started,
        "status": status,
        "reason": reason,
        "diff": delta,
        "expected": case.expect,
        "accepted_alternatives": list(case.accept),
        "basis": case.basis,
        "documented": case.documented.get(client.name),
        "known_issues": list(case.known_issues.get(client.name, ())),
        "command": run.command,
        "exit_code": run.exit_code,
        "duration_s": run.duration_s,
        "stdout": run.stdout,
        "stderr": run.stderr,
        "wire": wire,
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    by_client: dict[str, dict[str, int]] = {}
    for r in results:
        label = f"{r['client']}@{r['client_version']}"
        counts = by_client.setdefault(label, {s: 0 for s in STATUSES} | {"total": 0})
        counts[r["status"]] += 1
        counts["total"] += 1
    totals = {s: sum(1 for r in results if r["status"] == s) for s in STATUSES}
    totals["total"] = len(results)
    return {"totals": totals, "by_client": by_client}


def run_suite(clients: list[ClientInstall], scenarios: list[Scenario], jobs: int = 4,
              timeout: float = 90.0) -> dict[str, Any]:
    started = datetime.now(timezone.utc)
    tasks = [(c, s, k) for c in clients for s in scenarios for k in s.cases]
    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        results = list(pool.map(lambda t: run_case(t[0], t[1], t[2], timeout), tasks))
    finished = datetime.now(timezone.utc)
    return {
        "schema_version": RESULTS_SCHEMA_VERSION,
        "tool": {"name": "agent-reliability-lab", "version": __version__},
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "duration_s": round((finished - started).total_seconds(), 1),
        "environment": environment.collect(ROOT),
        "clients": [
            {"name": c.name, "version": c.version, **detect_version(c)} for c in clients
        ],
        "scenarios": [
            {"id": s.id, "title": s.title, "description": s.description, "related": list(s.related),
             "tools": s.tools, "cases": [k.id for k in s.cases]}
            for s in scenarios
        ],
        "summary": summarize(results),
        "results": results,
    }

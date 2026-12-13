"""Minimal MCP stdio client used by check-server --cmd to fetch tools/list. Standard library only."""
from __future__ import annotations

import json
import os
import queue
import shlex
import subprocess
import threading
import time
from typing import Any

from . import __version__

PROTOCOL_VERSION = "2025-06-18"


class ServerError(RuntimeError):
    pass


def list_tools(command: str | list[str], timeout: float = 30.0, cwd: str | None = None,
               env: dict[str, str] | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Start a stdio MCP server, run initialize + tools/list (following pagination), and stop it.

    Returns (tools, server_info). Raises ServerError on failure.
    """
    argv = shlex.split(command) if isinstance(command, str) else list(command)
    if not argv:
        raise ServerError("expected a non-empty server command")
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", cwd=cwd, env={**os.environ, **(env or {})}, bufsize=1)
    except OSError as exc:
        raise ServerError(f"could not start server: {exc}") from exc
    lines: "queue.Queue[str | None]" = queue.Queue()
    stderr_tail: list[str] = []

    def pump_out() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    def pump_err() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            stderr_tail.append(line)
            del stderr_tail[:-20]

    threading.Thread(target=pump_out, daemon=True).start()
    threading.Thread(target=pump_err, daemon=True).start()
    deadline = time.monotonic() + timeout

    def send(message: dict[str, Any]) -> None:
        assert proc.stdin is not None
        try:
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise ServerError(f"server closed stdin: {''.join(stderr_tail)[-500:]}") from exc

    def request(msg_id: int, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "id": msg_id, "method": method}
        if params is not None:
            msg["params"] = params
        send(msg)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ServerError(f"timed out waiting for {method}")
            try:
                line = lines.get(timeout=remaining)
            except queue.Empty:
                raise ServerError(f"timed out waiting for {method}") from None
            if line is None:
                raise ServerError(f"server exited during {method}: {''.join(stderr_tail)[-500:]}")
            line = line.strip()
            if not line:
                continue
            try:
                incoming = json.loads(line)
            except json.JSONDecodeError:
                continue  # some servers log to stdout; ignore non-JSON lines
            if not isinstance(incoming, dict):
                continue
            if incoming.get("id") == msg_id and ("result" in incoming or "error" in incoming):
                if "error" in incoming:
                    raise ServerError(f"{method} failed: {incoming['error']}")
                if not isinstance(incoming["result"], dict):
                    raise ServerError(f"expected an object in {method} response")
                return incoming["result"]
            if "method" in incoming and "id" in incoming:  # server-to-client request
                send({"jsonrpc": "2.0", "id": incoming["id"], "error": {"code": -32601, "message": "not supported"}})

    try:
        init = request(1, "initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                         "clientInfo": {"name": "arl-check-server", "version": __version__}})
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        tools: list[dict[str, Any]] = []
        cursor = None
        msg_id = 2
        for _ in range(100):
            result = request(msg_id, "tools/list", {"cursor": cursor} if cursor else {})
            if not isinstance(result.get("tools"), list):
                raise ServerError("expected a tools array in tools/list response")
            tools.extend(result["tools"])
            cursor = result.get("nextCursor")
            msg_id += 1
            if not cursor:
                break
        else:
            raise ServerError("incomplete tools/list response after 100 pages")
        info = {"serverInfo": init.get("serverInfo"), "protocolVersion": init.get("protocolVersion")}
        return tools, info
    finally:
        try:
            if proc.stdin:
                proc.stdin.close()
            proc.wait(timeout=3)
        except Exception:
            proc.kill()

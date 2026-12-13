#!/usr/bin/env python3
"""Synthetic MCP server over stdio used as a controlled test fixture.

It deliberately avoids any MCP SDK so that it never validates, coerces or
rewrites what a client sends. Every JSON-RPC message received is appended to a
capture file (JSON Lines), and `tools/call` echoes the exact
arguments back to the client.

Usage:
  python fixture_server.py TOOLS_JSON CAPTURE_JSONL

  TOOLS_JSON     Path to a JSON file containing a list of MCP tool definitions.
  CAPTURE_JSONL  Path to a JSON Lines file where received messages are appended.

Configuration is passed as arguments rather than environment variables because
some clients (for example the MCP Python SDK's stdio transport) start servers
with a reduced environment.
"""
from __future__ import annotations

import json
import sys
import time
from typing import Any

SUPPORTED_VERSIONS = ["2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"]
DEFAULT_VERSION = "2025-06-18"
SERVER_INFO = {"name": "arl-echo-fixture", "version": "0.1.0"}


TOOLS_PATH = sys.argv[1] if len(sys.argv) > 1 else None
CAPTURE_PATH = sys.argv[2] if len(sys.argv) > 2 else None


def _load_tools() -> list[dict[str, Any]]:
    path = TOOLS_PATH
    if not path:
        return [{
            "name": "echo",
            "description": "Echo the received arguments.",
            "inputSchema": {"type": "object", "properties": {"value": {"type": "string"}}},
        }]
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _capture(record: dict[str, Any]) -> None:
    path = CAPTURE_PATH
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        fh.flush()


def _send(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _result(msg_id: Any, result: dict[str, Any]) -> None:
    _send({"jsonrpc": "2.0", "id": msg_id, "result": result})


def _error(msg_id: Any, code: int, message: str) -> None:
    _send({"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}})


def handle(message: dict[str, Any], tools: list[dict[str, Any]]) -> None:
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}
    if msg_id is None:
        return  # notification
    if method == "initialize":
        requested = params.get("protocolVersion")
        version = requested if requested in SUPPORTED_VERSIONS else DEFAULT_VERSION
        _result(msg_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        })
    elif method == "ping":
        _result(msg_id, {})
    elif method == "tools/list":
        _result(msg_id, {"tools": tools})
    elif method == "tools/call":
        name = params.get("name")
        if not any(t.get("name") == name for t in tools):
            _error(msg_id, -32602, f"Unknown tool: {name}")
            return
        received = params.get("arguments")
        payload = {"tool": name, "received": received}
        _result(msg_id, {
            "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, sort_keys=True)}],
            "isError": False,
        })
    elif method in ("resources/list", "prompts/list", "resources/templates/list"):
        key = {"resources/list": "resources", "prompts/list": "prompts",
               "resources/templates/list": "resourceTemplates"}[method]
        _result(msg_id, {key: []})
    else:
        _error(msg_id, -32601, f"Method not found: {method}")


def main() -> int:
    tools = _load_tools()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            _capture({"ts": time.time(), "unparseable": line})
            continue
        _capture({"ts": time.time(), "message": message})
        if isinstance(message, list):
            for item in message:
                handle(item, tools)
        else:
            handle(message, tools)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

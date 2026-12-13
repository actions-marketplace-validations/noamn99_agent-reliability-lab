import json
import subprocess
import sys

from arl.runner import FIXTURE

TOOLS = [{"name": "echo", "inputSchema": {"type": "object", "properties": {"v": {"type": "string"}}}}]


def _session(tmp_path, messages):
    tools = tmp_path / "tools.json"
    capture = tmp_path / "capture.jsonl"
    tools.write_text(json.dumps(TOOLS))
    proc = subprocess.run(
        [sys.executable, str(FIXTURE), str(tools), str(capture)],
        input="\n".join(json.dumps(m) for m in messages) + "\n",
        capture_output=True, text=True, timeout=30,
    )
    replies = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    captured = [json.loads(line) for line in capture.read_text().splitlines()]
    return replies, captured


def test_handshake_list_and_echo(tmp_path):
    args = {"v": "x", "nested": {"n": [1, True, None]}, "__proto__": {"k": 1}}
    replies, captured = _session(tmp_path, [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "echo", "arguments": args}},
    ])
    assert [r["id"] for r in replies] == [1, 2, 3]  # no reply to the notification
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"
    assert replies[1]["result"]["tools"] == TOOLS
    echoed = json.loads(replies[2]["result"]["content"][0]["text"])
    assert echoed == {"tool": "echo", "received": args}
    assert captured[3]["message"]["params"]["arguments"] == args
    assert len(captured) == 4


def test_unknown_version_falls_back(tmp_path):
    replies, _ = _session(tmp_path, [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}},
    ])
    assert replies[0]["result"]["protocolVersion"] == "2025-06-18"


def test_unknown_method_and_tool(tmp_path):
    replies, _ = _session(tmp_path, [
        {"jsonrpc": "2.0", "id": "d", "method": "server/discover", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "nope", "arguments": {}}},
    ])
    assert replies[0]["error"]["code"] == -32601
    assert replies[1]["error"]["code"] == -32602


def test_large_integers_survive_the_fixture(tmp_path):
    replies, captured = _session(tmp_path, [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "echo", "arguments": {"big": 9007199254740993}}},
    ])
    assert captured[0]["message"]["params"]["arguments"]["big"] == 9007199254740993

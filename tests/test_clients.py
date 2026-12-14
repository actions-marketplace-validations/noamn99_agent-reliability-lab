import json
from pathlib import Path

from arl.clients import ClientInstall, build_command, server_config
from arl.scenarios import Case

SERVER = ["python", "fixture.py", "tools.json", "cap.jsonl"]
CFG = Path("/tmp/mcp.json")


def test_fastmcp_kv_and_json():
    c = ClientInstall("fastmcp", "4.2.9")
    kv = build_command(c, SERVER, Case("c", "c", "echo", "kv", ("a=1", "b=x y")), CFG)
    assert kv[1:] == ["call", str(CFG), "echo", "a=1", "b=x y", "--json"]
    js = build_command(c, SERVER, Case("c", "c", "echo", "json", payload={"a": 1}), CFG)
    assert js[-3:] == ["--input-json", '{"a": 1}', "--json"]


def test_mcporter_kv_and_json():
    c = ClientInstall("mcporter", "0.18.0")
    kv = build_command(c, SERVER, Case("c", "c", "echo", "kv", ("a=1",)), CFG)
    assert kv[1:4] == ["call", "--stdio", "python"]
    assert kv.count("--stdio-arg") == 3
    assert kv[-4:] == ["echo", "a=1", "--output", "json"]
    js = build_command(c, SERVER, Case("c", "c", "echo", "json", payload={"a": [1]}), CFG)
    assert json.loads(js[js.index("--args") + 1]) == {"a": [1]}


def test_inspector_kv_and_json():
    c = ClientInstall("inspector", "2.19.0")
    kv = build_command(c, SERVER, Case("c", "c", "echo", "kv", ("a=1", "b=x")), CFG)
    assert kv[1:6] == ["--cli", *SERVER]
    assert kv[kv.index("--tool-name") + 1] == "echo"
    assert kv[-3:] == ["--tool-arg", "a=1", "b=x"]
    js = build_command(c, SERVER, Case("c", "c", "echo", "json", payload={"a": [1]}), CFG)
    assert json.loads(js[js.index("--tool-args-json") + 1]) == {"a": [1]}
    # Inspector 1.x has no raw JSON argument option: reported as UNSUPPORTED, not as a failure.
    assert build_command(ClientInstall("inspector", "1.0.9"), SERVER,
                         Case("c", "c", "echo", "json", payload={"a": 1}), CFG) is None


def test_server_config_shape():
    cfg = server_config(SERVER)
    assert cfg == {"mcpServers": {"fixture": {"command": "python", "args": SERVER[1:]}}}


def test_install_paths_are_isolated():
    a = ClientInstall("fastmcp", "4.2.9")
    b = ClientInstall("fastmcp", "4.1.8")
    assert a.prefix != b.prefix
    assert a.label == "fastmcp@4.2.9"


def test_fastmcp_ts_is_separate_and_preserves_input():
    client = ClientInstall("fastmcp-ts", "1.18.2")
    assert client.executable == client.prefix / "node_modules/.bin/fastmcp"
    assert client.executable != ClientInstall("fastmcp", "1.18.2").executable
    kv = build_command(client, SERVER, Case("c", "c", "echo", "kv", ("v=hello world",)), CFG)
    assert kv[1:] == ["--quiet", "call", "echo", "--command", " ".join(SERVER), "v=hello world"]
    payload = {"label": None, "options": {"k": 1}, "code": "007"}
    js = build_command(client, SERVER, Case("c", "c", "echo", "json", payload=payload), CFG)
    assert js[1:-2] == kv[1:-1]
    assert js[-2] == "--input-json"
    assert json.loads(js[-1]) == payload

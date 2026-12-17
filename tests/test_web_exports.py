"""Public links, local exports and advisory workflows from the browser checker."""
import json
import shutil
import subprocess
from urllib.parse import parse_qs, urlsplit

import pytest
import yaml

from arl import evidence
from arl.schema_util import normalize_tools
from tests.conftest import ROOT

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="Node.js is required for browser exports")
WEB = ROOT / "arl" / "web"
JS = "\n".join((WEB / f).read_text(encoding="utf-8") for f in ("engine.js", "export.js"))
CLIENTS = evidence.load()["clients"]
PIN = "ab" * 20


def js(expression, *args):
    code = JS + """
const [clients, ...args] = JSON.parse(require("fs").readFileSync(0, "utf8"));
const x = ARLExport;
process.stdout.write(JSON.stringify(""" + expression + "));"
    proc = subprocess.run([NODE, "-e", code], input=json.dumps([CLIENTS, *args]),
                          text=True, capture_output=True, check=True, timeout=10)
    return json.loads(proc.stdout)


def test_examples_round_trip_only_known_public_fields():
    client = next(iter(CLIENTS))
    target = client + "@" + CLIENTS[client][-1]
    links = js("Object.keys(x.examples).map(n => x.exampleLink(n, args[0], clients))", target)
    assert len(links) == 8
    assert js('x.exampleTool("areas")') == json.loads((ROOT / "validation/controls/string-or-list.json").read_text())["tools"][0]
    for url in links:
        parts = urlsplit(url)
        assert not parts.query and parts.hostname == "noamn99.github.io"
        params = parse_qs(parts.fragment)
        assert set(params) == {"example", "client"}
        assert params["client"] == [target]
        demo = js("x.decodeExample(args[0], clients)", "#" + parts.fragment)
        assert demo == {"name": params["example"][0], "target": target, "expired": False}
    for invalid in ("custom", "__proto__", "constructor", "codes&secret"):
        assert js("x.exampleLink(args[0], 'all', clients)", invalid) is None
    assert js("x.decodeExample('#example=__proto__', clients)") is None
    assert js("x.decodeExample('#example=ref&client=unknown', clients)") == {
        "name": "ref", "target": "latest", "expired": True,
    }


def test_own_link_opens_a_blank_comparison_and_ignores_pasted_data_in_the_url():
    url = "https://noamn99.github.io/agent-reliability-lab/check.html#own=1&client=fastmcp%404.2.9"
    assert f"]({url})" in (ROOT / "README.md").read_text(encoding="utf-8")
    fragment = "#" + urlsplit(url).fragment
    expected = {"name": "custom", "target": "fastmcp@4.2.9", "expired": False}
    for suffix in ("", "&example=codes&schema=private&tool=name"):
        assert js("x.decodeExample(args[0], clients)", fragment + suffix) == expected
    assert js("x.decodeExample('#example=custom', clients)") is None
    assert js("x.decodeExample('#own=1&client=constructor', clients)") == {
        "name": "custom", "target": "latest", "expired": True,
    }
    assert js("x.exampleLink('custom', 'fastmcp@4.2.9', clients)") is None
    assert js("x.exampleTool('custom')") is None


def test_own_link_previews_the_same_pair_that_the_checker_uses():
    versions = CLIENTS["fastmcp"]
    assert js("ARL.releasePair(clients, 'fastmcp', '4.2.9')") == {
        "client": "fastmcp", "from": "4.2.9", "to": versions[-1], "other": versions[-1],
    }
    assert js("ARL.releasePair(clients, 'fastmcp', args[0])", versions[-1]) == {
        "client": "fastmcp", "from": versions[-2], "to": versions[-1], "other": versions[-2],
    }
    for target in ("latest", "all", "constructor@1", "fastmcp@0.0.0"):
        assert js("ARL.releasePair(clients, ...args[0].split('@'))", target) is None


def test_count_example_keeps_the_definition_and_adds_one_type():
    original, typed, unknown = js("['count', 'typed', 'constructor'].map(x.exampleTool)")
    assert unknown is None
    assert original["name"] == "tree_ops"
    schema = original["inputSchema"]
    assert schema["$defs"] == {"Count": {"type": "integer", "minimum": 0}}
    assert schema["properties"] == {"count": {"$ref": "#/$defs/Count"}}
    schema["properties"]["count"]["type"] = "integer"
    assert original == typed


def test_download_preserves_exact_number_tokens_and_cli_shape():
    raw = '{"type":"object","properties":{"n":{"maximum":9007199254740993,"enum":[1.0,1e9]}}}'
    tool = '{"name":"example","inputSchema":' + raw + '}'
    listing = '{"tools":[' + tool + ']}'
    inputs = [raw, tool, '[' + tool + ']', listing, '{"result":' + listing + '}']
    files = js("args.map(text => x.prepare(text).file)", *inputs)
    for i, (text, exported) in enumerate(zip(inputs, files, strict=True)):
        assert text in exported
        normalized, = normalize_tools(json.loads(exported))
        assert normalized == {"name": "tool" if i == 0 else "example", "inputSchema": json.loads(raw)}


def test_pinned_workflow_uses_only_measured_targets_and_read_permissions():
    client = next(iter(CLIENTS))
    targets = ["latest", "all", client + "@" + CLIENTS[client][-1]]
    for target in targets:
        workflow = js("x.workflow(args[0], args[1], clients)", PIN, target)
        config = yaml.safe_load(workflow)
        assert config["permissions"] == {"contents": "read"}
        assert config.get("on", config.get(True)) == ["pull_request", "workflow_dispatch"]
        checkout, action = config["jobs"]["compatibility"]["steps"]
        assert checkout["with"]["persist-credentials"] is False
        assert action == {"uses": "noamn99/agent-reliability-lab@" + PIN,
                          "with": {"schema": "tools.json", "clients": target, "fail-on": "none"}}
    for sha, target in [("", "all"), ("main", "latest"), (PIN, "all\nother"), (PIN, "unknown@1")]:
        assert js("x.workflow(args[0], args[1], clients)", sha, target) is None

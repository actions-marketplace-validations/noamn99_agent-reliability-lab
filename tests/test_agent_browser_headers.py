"""Check the frozen header comparison without downloading the external catalog."""
import base64
import hashlib
import re

import pytest

from scripts.stage_pages import stage
from validation import replay_agent_browser_headers as demo


def test_replay_measures_both_forms_for_all_four_clients():
    rows = demo.recorded()
    assert len(rows) == 8
    assert {(r["client"], r["form"]) for r in rows} == {
        (f"{name}@{v}", form) for name, v in demo.CLIENTS for form in demo.INPUTS
    }
    for row in rows:
        assert row["exit"] == 0
        assert row["input"] == {"target": demo.TARGET, "headers": demo.INPUTS[row["form"]]}
        changed = row["client"] == "fastmcp-ts@1.19.0" and row["form"] == "object"
        value = "[object Object]" if changed else row["input"]["headers"]
        assert row["received"] == {"target": demo.TARGET, "headers": value}


def test_mismatched_catalog_is_rejected():
    with pytest.raises(ValueError, match="pinned"):
        demo.load_tool({"tools": [{"name": demo.NAME, "inputSchema": {"type": "object"}}]})


def test_headers_page_scripts_and_staging(tmp_path):
    html = demo.PAGE.read_text(encoding="utf-8")
    script, = re.findall(r"<script>(.*?)</script>", html, re.S)
    code = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{code}'" in html
    assert "connect-src 'none'" in html
    assert "<script src=" not in html
    assert set(re.findall(r'<option value="([^"]+)">', html)) == {r["client"] for r in demo.recorded()}
    site = tmp_path / "site"
    stage(demo.ROOT, site)
    assert (site / demo.PAGE.name).read_bytes() == demo.PAGE.read_bytes()

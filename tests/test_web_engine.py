"""Compare the standalone browser checker with check-server using current evidence."""
from __future__ import annotations

import json
import shutil
import subprocess
from itertools import permutations
from pathlib import Path

import pytest

from arl import check, evidence, rules
from arl.schema_util import JSON_TYPES, normalize_tools
from arl.webcheck import bundle

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="Node.js is required to exercise the browser checker")
EV = evidence.load(ROOT / "results" / "latest.json")
ENGINE = (ROOT / "arl" / "web" / "engine.js").read_text(encoding="utf-8")
HARNESS = """
const { bundle, jobs, legacy, compare } = JSON.parse(require("fs").readFileSync(0, "utf8"));
if (legacy) {
  const parse = JSON.parse;
  JSON.parse = (text, fn) => parse(text, function (k, v) { return fn.call(this, k, v); });
}
const results = jobs.map(([text, specs]) => {
  const data = ARL.parse(text);
  try {
    const report = ARL.check(data, bundle, specs);
    return compare ? ARL.upgrade(data, bundle, report) : report;
  }
  catch (e) { return {error: e.message}; }
});
process.stdout.write(JSON.stringify(results));
"""


def run_browser(jobs, ev=EV, *, legacy=False, compare=False):
    result = subprocess.run(
        [NODE, "-e", ENGINE + "\n" + HARNESS], encoding="utf-8", capture_output=True, check=True, timeout=15,
        input=json.dumps({"bundle": bundle(ev), "legacy": legacy, "compare": compare,
                          "jobs": [(json.dumps(data), specs) for data, specs in jobs]}),
    )
    return json.loads(result.stdout)


def assert_parity(jobs, ev=EV):
    reports = run_browser(jobs, ev)
    for (data, specs), report in zip(jobs, reports, strict=True):
        try:
            targets = check.parse_targets(specs, ev)
            expected = check.evaluate(normalize_tools(data), ev, targets)
        except ValueError as exc:
            assert report == {"error": str(exc)}
            continue
        assert "error" not in report, report.get("error")
        for finding in report["findings"]:
            for row in finding["affected"]:
                for case in row["cases"]:
                    # Compare the exact strings displayed in the browser, including
                    # values such as 9007199254740993 which JS Number cannot represent.
                    for field in ("expected", "received"):
                        text = case.pop(field + "_text")
                        exact = json.loads(text)
                        assert case[field] == json.loads(text, parse_int=float)
                        case[field] = exact
        assert report == expected
    return reports


def tool(props, **extra):
    return {"name": "echo", "inputSchema": {"type": "object", "properties": props, **extra}}


def upgrade_fixture():
    # Keep the older release boundary for upgrade tests with a complete rule set.
    ev = evidence.load(ROOT / "results/history/2026-12-16T160327Z.json")
    ev["clients"]["fastmcp"] = ["4.1.8", "4.2.9"]
    return ev


def test_upgrade_compares_the_same_schema_in_release_order():
    ev = upgrade_fixture()
    data = [tool({"n": {"type": ["integer", "null"]}})]
    older, newer, group, repeated = run_browser([
        (data, ["fastmcp@4.1.8"]), (data, ["fastmcp@4.2.9"]),
        (data, ["latest"]), (data * 2, ["fastmcp@4.1.8"]),
    ], ev, compare=True)
    assert group is None
    for pair in (older, newer):
        assert (pair["from"], pair["to"]) == ("4.1.8", "4.2.9")
        assert (pair["before"], pair["after"]) == (1, 0)
        assert not pair["added"] and pair["removed"][0]["rule"] == "ARL004"
    assert older["other"] == "4.2.9" and newer["other"] == "4.1.8"
    assert len(repeated["removed"]) == 2


def test_upgrade_never_reports_an_unmeasured_input_as_fixed():
    ev = upgrade_fixture()
    data = [tool({"user_id": {"type": "integer"}})]
    pair, = run_browser([(data, ["inspector@1.0.9"])], ev, compare=True)
    assert pair["incomplete"] and "removed" not in pair


def test_upgrade_detects_a_new_failure_and_keeps_stable_findings():
    ev = upgrade_fixture()
    data = [tool({"n": {"type": ["integer", "null"]}, "v": True})]
    ev["clients"]["fastmcp"] = ["4.2.9", "4.2.10"]
    for case in ev["cases"].values():
        versions = case["outcomes"]["fastmcp"]
        versions["4.2.10"] = versions["4.1.8"]
    pair, = run_browser([(data, ["fastmcp@4.2.9"])], ev, compare=True)
    assert (pair["before"], pair["after"]) == (1, 2)
    assert not pair["removed"] and pair["added"][0]["parameter"] == "n"


def test_browser_matches_python_for_full_validation_corpus():
    files = sorted(path for folder in ("schemas", "controls")
                   for path in (ROOT / "validation" / folder).glob("*.json"))
    reports = assert_parity([(json.loads(path.read_text(encoding="utf-8")), [target])
                             for path in files for target in ("latest", "all")])
    assert {f["rule"] for r in reports for f in r["findings"]} == {r.id for r in rules.RULES}


def test_browser_matches_refs_unions_bounds_and_version_selection():
    defs = {"a/b~": {"type": "object"}, "alias": {"$ref": "#/$defs/a~1b~0"},
            "__proto__": {"type": "integer"}, "loop": {"$ref": "#/$defs/loop"},
            "choice": {"anyOf": [{"type": "boolean"}, {"type": "number"}]}}
    props = {
        "__proto__": {"$ref": "#/$defs/__proto__"}, "constructor": {"$ref": "#/constructor"},
        "cycle": {"$ref": "#/$defs/loop"}, "remote": {"$ref": "https://example.invalid/schema"},
        "object": {"anyOf": [{"$ref": "#/$defs/alias"}, {"type": "null"}]},
        "sibling": {"$ref": "#/$defs/alias", "type": "object"},
        "arrayIndex": {"$ref": "#/$defs/choice/anyOf/1"}, "empty": False,
        "maybe": {"oneOf": [{"enum": [True, False]}, {"type": "null"}]},
        "union": {"oneOf": [{"type": "integer"}, {"type": "boolean"}]},
        "unsupported": {"type": ["array", "integer", "null"]},
        "constrained": {"type": ["string", "boolean"], "const": True},
        "grid": {"type": "integer"}, "taskId": {"type": "integer"},
        "user_id": {"type": "integer", "maximum": 2**53 - 1},
        "big": {"type": "integer", "format": "uint64"},
        "negative": {"type": "integer", "minimum": -(2**53), "maximum": 0},
        "above": {"type": "integer", "exclusiveMaximum": 2**53},
        "\U00010000": True, "\ue001": True, "<img>": True,
    }
    for kind in ("null", "integer", "number", "boolean", "object", "array"):
        props["first-" + kind] = {"type": ["string", kind]}
        props["last-" + kind] = {"type": [kind, "string"]}
        if kind != "null":
            props["nullable-" + kind] = {"type": ["null", kind]}
            props["ref-" + kind] = {"$ref": "#/$defs/" + kind}
            defs[kind] = {"type": kind}
    tools = [tool(props, **{"$defs": defs})]
    name, versions = next(iter(EV["clients"].items()))
    mixed = [f"{name}@latest, {name}@{versions[0]}", name, "latest", name + "@all"]
    assert_parity([(tools, None), ({"tools": tools}, mixed),
                   ({"jsonrpc": "2.0", "result": {"tools": tools}}, ["all"])])


def test_browser_matches_inconclusive_cases_and_fix_counts():
    ev = evidence.load(ROOT / "results" / "latest.json")
    client, versions = next(iter(ev["clients"].items()))
    for cid in rules.RULES_BY_ID["ARL002"].fix_pairs[0]:
        del ev["cases"][cid]["outcomes"][client][versions[0]]
    report, = assert_parity([([tool({"x": True})], ["all"])], ev)
    assert report["inconclusive"]


def test_browser_matches_cli_input_errors():
    bad = [None, [], {"type": []}, {"type": ["number", "number"]}, {"type": [{}]},
           {"$ref": 42}, {"enum": {}}, {"properties": None}, {"$defs": []},
           {"oneOf": []}, {"anyOf": [True, None]}, {"definitions": {"sub": 1}}]
    invalid = [{}, {"tools": {}}, [None], [{"name": " "}], [{"name": "a"}]]
    jobs = [(data, ["all"]) for data in invalid + [[tool({"x": s})] for s in bad]]
    jobs += [([], [spec]) for spec in (" ", "__proto__", "constructor", next(iter(EV["clients"])) + "@missing")]
    assert all("error" in report for report in assert_parity(jobs))


def test_browser_limits_fail_without_partial_reports():
    nested = {}
    for _ in range(66):
        nested = {"oneOf": [nested]}
    # Repeated references form a very large expansion despite a tiny input.
    defs = {"d0": {"type": "integer"}}
    for i in range(1, 10):
        defs[f"d{i}"] = {"anyOf": [{"$ref": f"#/$defs/d{i-1}"}] * 5}
    jobs = [[tool({})] * 501, [tool({str(i): {} for i in range(5001)})],
            [tool({str(i): True for i in range(501)})], [tool({"deep": nested})],
            [tool({"repeated": {"$ref": "#/$defs/d9"}}, **{"$defs": defs})]]
    for result in run_browser([(tools, ["all"]) for tools in jobs]):
        assert result.get("error", "").startswith("Browser limit:"), result.get("summary")


def test_number_spelling_survives_parsing_and_ref_sibling_merges():
    support = subprocess.run([NODE, "-p", "JSON.parse('1', (k, v, c) => c?.source === '1')"],
                             check=True, capture_output=True, text=True)
    if support.stdout.strip() != "true":
        pytest.skip("This Node version predates JSON.parse reviver context")
    defs = {"i": {"type": "integer", "maximum": 2**63 - 1}}
    props = {
        "negative": {"type": "integer", "minimum": -(2**53 + 1)},
        "maximum": {"$ref": "#/$defs/i"},
        "sibling": {"$ref": "#/$defs/i", "maximum": 2**53 + 1},
        "decimal": {"oneOf": [{"enum": [1.0]}, {"type": "boolean"}]},
        "integer": {"oneOf": [{"enum": [1]}, {"type": "boolean"}]},
    }
    assert_parity([([tool(props, **{"$defs": defs})], ["all"])])


def test_browser_without_reviver_context_still_runs():
    controls = ROOT / "validation" / "controls" / "risky.json"
    jobs = [(json.loads(controls.read_text(encoding="utf-8")), ["all"])]
    assert run_browser(jobs, legacy=True) == run_browser(jobs)


def test_browser_matches_all_orderings_of_up_to_three_types():
    shapes = []
    for size in (1, 2, 3):
        for ordered in permutations(sorted(JSON_TYPES), size):
            shapes.append({"type": list(ordered)})
            for keyword in ("anyOf", "oneOf"):
                shapes.append({keyword: [{"type": kind} for kind in ordered]})
    jobs = []
    for offset in range(0, len(shapes), 50):
        args = {f"x{i}": value for i, value in enumerate(shapes[offset:offset + 50])}
        jobs.extend([([tool(args)], ["all"]), ([tool(args)], ["latest"])])
    assert_parity(jobs)


def test_string_or_list_parity_includes_controls_and_excludes_unmeasured_shapes():
    tools = json.loads((ROOT / "scenarios/string-or-list.json").read_text())["tools"]
    text = {"type": "string"}
    array = {"type": "array", "items": text}
    union = {"anyOf": [text, array]}
    ref = {"$ref": "#/$defs/Values"}
    extra = {"$defs": {"Values": union, "Alias": ref, "Loop": {"$ref": "#/$defs/Loop"}}}
    excluded = [text, array, {"type": ["array", "string"]}, {"oneOf": [text, array]},
                {**union, "const": "x"}, {**union, "enum": ["x"]}, {**ref, "type": "array"},
                {"anyOf": [text, {**array, "maxItems": 1}]},
                {"anyOf": [{**text, "pattern": "^x"}, array]},
                {"anyOf": [text, {"type": "array", "items": {"type": "number"}}]},
                {"anyOf": [text, {"type": "array", "items": {"anyOf": None}}]},
                {"anyOf": [text, array, {"type": "boolean"}]},
                {"$ref": "#/$defs/Alias"}, {"$ref": "#/$defs/Loop"}, {"$ref": "#/$defs/Missing"},
                {"$ref": "https://example.invalid/values"}]
    negative = [tool({"v": s}, **extra) for s in excluded]
    positive = tools + [tool({"v": {**ref, "description": "Areas"}}, **extra)]
    yes, no = assert_parity([(positive, ["all"]), (negative, ["all"])])
    assert len([f for f in yes["findings"] if f["rule"] == "ARL009"]) == len(positive)
    assert not any(f["rule"] == "ARL009" for f in no["findings"])

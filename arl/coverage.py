"""Optional, advisory examples for common schema shapes. These never enter the CI failure policy."""
from __future__ import annotations

import math
from collections import Counter
from typing import Any

from . import upgrade
from .compare import strict_equal

TYPED = "typed-primitives/"
TEXT = "string-edge-cases/"
PROBES = {
    "string": (
        TYPED + "string-numeric-text", TYPED + "string-boolean-text", TYPED + "string-null-text",
        TYPED + "string-leading-zero", TYPED + "string-decimal-id", TEXT + "object-text",
        TEXT + "array-text", TEXT + "padded", TEXT + "long-numeric-id", TEXT + "empty",
    ),
    "string or null": (TEXT + "nullable-text", TEXT + "nullable-null"),
    "boolean": (TYPED + "boolean-true", TYPED + "boolean-false"),
    "integer": (TYPED + "integer", TYPED + "integer-negative"),
    "number": (TYPED + "number-decimal", TYPED + "number-integral"),
    "string array": ("arrays/string-array", "arrays/empty-array", "arrays/json-looking-members"),
}
PROBE_IDS = frozenset(cid for cases in PROBES.values() for cid in cases)
ANNOTATIONS = {"title", "description", "default", "examples", "deprecated", "readOnly", "writeOnly"}
BOUNDS = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"}


def _shape(raw: Any) -> Any:
    if isinstance(raw, dict):
        return {k: v for k, v in raw.items() if k not in ANNOTATIONS}
    return raw


def _fits(value: Any, schema: dict) -> bool:
    for key in BOUNDS & schema.keys():
        bound = schema[key]
        if type(bound) not in (int, float) or (isinstance(bound, float) and not math.isfinite(bound)):
            return False
        if key == "minimum" and value < bound or key == "exclusiveMinimum" and value <= bound:
            return False
        if key == "maximum" and value > bound or key == "exclusiveMaximum" and value >= bound:
            return False
    return True


def match(raw: Any, probes: dict[str, Any]) -> tuple[str | None, list[str]]:
    """Only match the exact tested shape, or constraints satisfied by the recorded example."""
    prop = _shape(raw)
    if not isinstance(prop, dict):
        return None, []
    kind = prop.get("type")
    constraints = prop.keys() - {"type"}
    if kind in ("string", "boolean") and not constraints:
        return kind, list(PROBES[kind])
    if (set(prop) == {"anyOf"} and isinstance(prop["anyOf"], list)
            and [_shape(branch) for branch in prop["anyOf"]] == [{"type": "string"}, {"type": "null"}]):
        return "string or null", list(PROBES["string or null"])
    if kind in ("integer", "number") and constraints <= BOUNDS:
        accepted = []
        for cid in PROBES[kind]:
            sample = probes.get(cid, {}).get("expected")
            if isinstance(sample, dict) and len(sample) == 1:
                value = next(iter(sample.values()))
                if type(value) in (float, int) and _fits(value, prop):
                    accepted.append(cid)
        return kind, accepted
    if kind == "array" and constraints <= {"items", "minItems", "maxItems"}:
        if _shape(prop.get("items")) != {"type": "string"}:
            return None, []
        lo, hi = prop.get("minItems", 0), prop.get("maxItems", math.inf)
        if type(lo) is not int or lo < 0 or ("maxItems" in prop and type(hi) is not int) or hi < lo:
            return None, []
        accepted = []
        for cid in PROBES["string array"]:
            sample = probes.get(cid, {}).get("expected", {}).get("tags")
            if isinstance(sample, list) and lo <= len(sample) <= hi:
                accepted.append(cid)
        return "string array", accepted
    return None, []


def summarize(fields: list[dict], cases: dict[str, Any], targets: dict[str, list[str]],
              pair: upgrade.Pair | None, observe) -> dict:
    """Count a field once if at least one matched case is measured on every selected version."""
    selected = [(name, v) for name, versions in targets.items() for v in versions]
    if pair:
        selected.insert(0, (pair.client, pair.baseline))
    examples, complete = {}, {}
    counts = Counter()
    for field in fields:
        source = field["source"]
        for cid in field["cases"]:
            if cid not in complete:
                sample = cases.get(cid, {})
                observed = {f"{c}@{v}": observe(sample, c, v) for c, v in selected}
                complete[cid] = all(o["outcome"] != "unknown" for o in observed.values())
                if source == "example":
                    entry = {"case": cid, "shape": field["shape"], "expected": sample.get("expected"),
                             "observations": observed, "fields": 0}
                    if cid == TEXT + "nullable-null":
                        entry["accepted"] = [{"note": None}, {"note": "null"}]
                    if pair:
                        before, after = observed.values()
                        change = upgrade.classify(before["outcome"], after["outcome"])
                        if change == "unchanged" and not strict_equal(before["received"], after["received"]):
                            change = "value changed"
                        entry["change"] = change
                    examples[cid] = entry
            if cid in examples:
                examples[cid]["fields"] += 1
        field["measured"] = [cid for cid in field["cases"] if complete[cid]]
        if field["measured"]:
            counts[source] += 1
        elif field["cases"]:
            counts["inconclusive"] += 1
        else:
            counts["unmatched"] += 1
    return {"summary": {"parameters": len(fields), "rule_fields": counts["rule"],
                        "example_fields": counts["example"], "measured_fields": counts["rule"] + counts["example"],
                        "inconclusive_fields": counts["inconclusive"], "unmatched_fields": counts["unmatched"]},
            "fields": fields, "examples": [examples[cid] for cid in sorted(examples)]}


def render(report: dict, markdown: bool = False) -> str:
    if "coverage" not in report:
        return ""
    section = report["coverage"]
    s = section["summary"]
    lines = ["", ("### " if markdown else "") + "Evidence coverage", "",
             (f"{s['measured_fields']} of {s['parameters']} parameters have at least one comparable recording. "
              f"{s['rule_fields']} match rules and {s['example_fields']} have advisory examples only."),
             f"Fields without complete measurements · {s['inconclusive_fields']}. Unmatched fields · {s['unmatched_fields']}.",
             "Examples describe lab inputs. They never affect the failure policy."]
    for row in section["examples"]:
        if row.get("change") == "unchanged":
            continue
        if "change" not in row and all(o["outcome"] == "pass" for o in row["observations"].values()):
            continue
        details = ", ".join(f"{key} {o['outcome']}" for key, o in row["observations"].items())
        lines.append(f"- {row['case']} ({row['fields']} fields) · {row.get('change', 'observed')} · {details}")
    return "\n".join(lines) + "\n"

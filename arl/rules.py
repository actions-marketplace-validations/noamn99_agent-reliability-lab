"""Compatibility rules. Each rule is a detector plus the measured cases that justify it.

A rule only exists if the behaviour it warns about was observed on the wire by the
scenario suite (see results/latest.json). Detectors look at top-level tool parameters,
because that is the level at which CLI clients turn typed text into JSON values.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .schema_util import SCALARS, deref, is_null_schema, json_types, may_be_string, resolve_pointer, union_branches

SAFE_INT = 2 ** 53 - 1
ID_NAME = re.compile(r"(?i:^id$|_id$|^ids?_|snowflake|_ts$|timestamp_ns)|(?:Id|ID)$")


@dataclass(frozen=True)
class Match:
    parameter: str
    detail: str


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    summary: str
    cases: tuple[str, ...]           # "scenario/case" ids that provide the evidence
    recommendation: str
    # Each pair links a measured input case to a test of the recommended form for that input.
    fix_pairs: tuple[tuple[str, str], ...] = ()
    scope: str = "key=value / flag-style arguments in CLI clients."
    # detect returns None, a detail string (evidence = all cases), or (detail, evidence cases for this shape)
    detect: Callable[[str, Any, dict[str, Any]], str | tuple[str, tuple[str, ...]] | None] = field(default=lambda n, s, r: None, compare=False)

    @property
    def fix_evidence(self) -> tuple[str, ...]:
        return tuple(fix for _, fix in self.fix_pairs)


def _ref_param(name: str, schema: Any, root: dict[str, Any]) -> str | None:
    if not isinstance(schema, dict):
        return None
    candidates = [schema]
    branches = union_branches(schema)
    if branches is not None:
        non_null = [b for b in branches if not is_null_schema(b)]
        if len(non_null) != 1:
            return None  # multi-branch unions are covered by other rules
        candidates = non_null
    for cand in candidates:
        if not isinstance(cand, dict) or not isinstance(cand.get("$ref"), str) or not cand["$ref"].startswith("#"):
            continue
        if "type" in cand:
            continue  # an explicit sibling type is what the CLI reads
        resolved, refs = deref(cand, root)
        if not refs:
            continue
        if may_be_string(resolved, root):
            continue
        types = json_types(resolved, root) or set()
        if len(types - {"null"}) != 1:
            return None  # no measured case for this shape
        (t,) = types - {"null"}
        nullable = len(candidates) == 1 and branches is not None
        case = {"object": "ref-nullable-object" if nullable else "ref-object", "integer": "ref-integer",
                "array": "ref-array", "number": "ref-number", "boolean": "ref-boolean"}.get(t)
        if case is None:
            return None
        return f"{cand['$ref']} resolves to {t}", ("schema-refs/" + case,)
    return None


def _boolean_property(name: str, schema: Any, root: dict[str, Any]) -> str | None:
    if schema is True:
        return "property schema is the boolean 'true'"
    return None


def _scalar_union(name: str, schema: Any, root: dict[str, Any]) -> str | None:
    branches = union_branches(schema)
    if branches is None or "type" in schema:
        return None
    non_null = [b for b in branches if not is_null_schema(b)]
    if len(non_null) < 2:
        return None
    types: set[str] = set()
    for b in non_null:
        if may_be_string(b, root):
            return None
        t = json_types(b, root)
        if not t or not t <= SCALARS:
            return None
        types |= t
    cases = {frozenset({"number", "boolean"}): ("number-or-boolean-true", "number-or-boolean-number"),
             frozenset({"integer", "boolean"}): ("integer-or-boolean-int",)}.get(frozenset(types))
    if cases is None:
        return None  # no measured case for this combination
    return "union of " + " | ".join(sorted(types)), tuple("unions-and-nullables/" + c for c in cases)


def _scalar_type_array(name: str, schema: Any, root: dict[str, Any]) -> str | None:
    if not isinstance(schema, dict):
        return None
    t = schema.get("type")
    if not isinstance(t, list):
        return None
    rest = [x for x in t if x != "null"]
    if len(rest) < 2 or "string" in rest or not set(rest) <= SCALARS:
        return None
    case = {frozenset({"number", "boolean"}): "type-array-number-boolean",
            frozenset({"integer", "boolean"}): "type-array-integer-boolean"}.get(frozenset(rest))
    if case is None:
        return None  # no measured case for this combination
    return "type [" + ", ".join(t) + "]", ("unions-and-nullables/" + case,)


_U = "unions-and-nullables/"
NULLABLE_CASES = {
    "integer": (_U + "nullable-int-value", _U + "nullable-int-null"),
    "object": (_U + "object-or-null-object", _U + "object-or-null-null"),
    "array": (_U + "array-or-null-array", _U + "array-or-null-null"),
    "number": (_U + "nullable-number-value",),
    "boolean": (_U + "nullable-boolean-value",),
}


def _container_type_array(name: str, schema: Any, root: dict[str, Any]) -> str | tuple[str, tuple[str, ...]] | None:
    if not isinstance(schema, dict):
        return None
    t = schema.get("type")
    if not isinstance(t, list) or len(t) != 2:
        return None
    if set(t) == {"array", "object"}:
        cases = (_U + "type-array-array-object-array", _U + "type-array-array-object-object")
    elif set(t) == {"integer", "array"}:
        cases = (_U + "type-array-integer-array-array", _U + "type-array-integer-array-integer")
    else:
        return None
    return "type [" + ", ".join(t) + "]", cases


def _nullable_non_string(name: str, schema: Any, root: dict[str, Any]) -> str | None:
    if not isinstance(schema, dict):
        return None
    t = schema.get("type")
    if isinstance(t, list) and "null" in t:
        rest = [x for x in t if x != "null"]
        if len(rest) == 1 and rest[0] in NULLABLE_CASES:
            return f"type [{rest[0]}, null]", NULLABLE_CASES[rest[0]]
        return None
    branches = union_branches(schema)
    if branches is None or "type" in schema:
        return None
    non_null = [b for b in branches if not is_null_schema(b)]
    if len(non_null) != 1 or len(non_null) == len(branches):
        return None
    if may_be_string(non_null[0], root):
        return None
    if isinstance(non_null[0], dict) and "$ref" in non_null[0] and "type" not in non_null[0]:
        return None  # reported by ARL001, which affects current releases too
    types = json_types(non_null[0], root)
    if not types or len(types) != 1 or next(iter(types)) not in NULLABLE_CASES:
        return None
    (t,) = types
    return f"anyOf [{t}, null]", NULLABLE_CASES[t]


def _large_integer(name: str, schema: Any, root: dict[str, Any]) -> str | None:
    resolved, _ = deref(schema, root)
    target = resolved
    branches = union_branches(resolved)
    if branches is not None:
        non_null = [b for b in branches if not is_null_schema(b)]
        if len(non_null) != 1:
            return None
        target, _ = deref(non_null[0], root)
    if not isinstance(target, dict):
        return None
    types = json_types(target, root) or set()
    if types - {"null"} != {"integer"}:
        return None
    maximum = target.get("maximum", target.get("exclusiveMaximum"))
    minimum = target.get("minimum", target.get("exclusiveMinimum"))
    if isinstance(minimum, (int, float)) and minimum < -SAFE_INT:
        return f"integer with minimum {minimum} outside the safe integer range"
    if isinstance(maximum, (int, float)) and maximum <= SAFE_INT:
        return None
    fmt = target.get("format")
    if fmt in ("int64", "uint64"):
        return f"integer with format {fmt}"
    if isinstance(maximum, (int, float)) and maximum > SAFE_INT:
        return f"integer with maximum {maximum} above 2^53"
    if ID_NAME.search(name):
        return "integer parameter named like an identifier"
    return None


_JSON_UNION = "json-string-unions/"
_STRING_PEERS = ("null", "boolean", "integer", "number", "array", "object")
_JSON_PAIRS = tuple(
    (_JSON_UNION + kind + "-" + order, _JSON_UNION + kind + "-anyof")
    for kind in _STRING_PEERS for order in ("first", "last")
) + tuple(
    (_JSON_UNION + kind + "-text-first", _JSON_UNION + kind + "-text-anyof")
    for kind in ("integer", "number")
)


def _json_string_union(name: str, schema: Any, root: dict[str, Any]) -> tuple[str, tuple[str, ...]] | None:
    if not isinstance(schema, dict):
        return None
    # Stay with the measured shapes. Sibling constraints can rule out a branch
    # or the very values we tested (e.g. enum or const).
    if schema.keys() - {"type", "title", "description", "default", "examples", "deprecated"}:
        return None
    types = schema.get("type")
    if not isinstance(types, list) or len(types) != 2 or "string" not in types:
        return None
    first = types[0] == "string"
    kind = types[1] if first else types[0]
    if kind not in _STRING_PEERS:
        return None
    cases = (_JSON_UNION + kind + ("-first" if first else "-last"),)
    if first and kind in ("integer", "number"):
        cases += (_JSON_UNION + kind + "-text-first",)
    return "type [" + ", ".join(types) + "]", cases


# Keep the raw union order and the reference boundary. The CLI can inspect both.
# Shared with the browser so that each advisory selects exactly one recording.
_LIST_CASES = {}
for _order, _branches in (("string-first", "string,array(string)"), ("array-first", "array(string),string")):
    _union = f"anyOf({_branches})"
    for _shape, _signature in (
        ("inline", _union), ("nullable", f"anyOf({_branches},null)"),
        ("ref", f"ref({_union})"), ("nullable-ref", f"anyOf(ref({_union}),null)"),
    ):
        _LIST_CASES[_signature] = f"string-or-list/{_shape}-{_order}"
_LIST_CASES["oneOf(string,number,boolean,array(string))"] = "string-or-list/oneof-mixed"
_ANNOTATIONS = {"title", "description", "default", "examples", "deprecated"}


def _list_signature(s: Any, root: dict[str, Any], depth: int = 0, allow_ref: bool = True) -> str:
    """Describe only the measured forms. Reject constraints and never follow a second reference."""
    if depth > 4 or not isinstance(s, dict):
        return ""
    keys = s.keys() - _ANNOTATIONS
    if keys == {"type"} and s["type"] in ("string", "null", "number", "boolean"):
        return s["type"]
    if keys == {"type", "items"} and s["type"] == "array":
        return f"array({_list_signature(s['items'], root, depth + 1, allow_ref)})"
    if keys == {"$ref"} and allow_ref and isinstance(s["$ref"], str) and re.fullmatch(r"#/\$defs/[^/]+", s["$ref"]):
        try:
            target = resolve_pointer(root, s["$ref"])
        except KeyError:
            return ""
        return f"ref({_list_signature(target, root, depth + 1, False)})"
    for key in ("anyOf", "oneOf"):
        if keys == {key} and isinstance(s[key], list) and 2 <= len(s[key]) <= 4:
            parts = [_list_signature(b, root, depth + 1, allow_ref) for b in s[key]]
            return f"{key}({','.join(parts)})"
    return ""


def _string_or_list(name: str, schema: Any, root: dict[str, Any]) -> tuple[str, tuple[str, ...]] | None:
    signature = _list_signature(schema, root)
    case = _LIST_CASES.get(signature)
    return (signature, (case,)) if case else None


RULES: tuple[Rule, ...] = (
    Rule(
        id="ARL001",
        title="Top-level parameter defined only by a local $ref",
        summary="CLI clients that coerce key=value input by the parameter's top-level 'type' send the JSON text as a string.",
        cases=("schema-refs/ref-object", "schema-refs/ref-nullable-object", "schema-refs/ref-integer",
               "schema-refs/ref-array", "schema-refs/ref-number", "schema-refs/ref-boolean"),
        recommendation=("Inline the referenced definition for top-level parameters, or add an explicit sibling "
                        "'type' next to the $ref (for example {\"$ref\": \"#/$defs/Node\", \"type\": \"object\"}). "
                        "Nested $ref inside the parameter are not affected."),
        fix_pairs=(("schema-refs/ref-object", "schema-refs/ref-with-type-sibling"),),
        detect=_ref_param,
    ),
    Rule(
        id="ARL002",
        title="Boolean 'true' used as a property schema",
        summary="Some CLI clients crash while building arguments for a property whose schema is the boolean 'true'.",
        cases=("boolean-subschemas/true-schema-text",),
        recommendation="Use the equivalent empty schema {} instead of true for unconstrained parameters.",
        fix_pairs=(("boolean-subschemas/true-schema-text", "empty-subschemas/empty-schema-text"),),
        detect=_boolean_property,
    ),
    Rule(
        id="ARL003",
        title="anyOf/oneOf union of non-string scalar types",
        summary=("Some CLI clients pass key=value input for anyOf/oneOf unions with several non-null scalar branches "
                 "through as a raw string and leave validation to the server."),
        cases=("unions-and-nullables/number-or-boolean-true", "unions-and-nullables/number-or-boolean-number",
               "unions-and-nullables/integer-or-boolean-int"),
        recommendation=("Prefer a single type where possible, or accept the string form on the server. CLI users can "
                        "pass typed values through a JSON payload (fastmcp --input-json, mcporter --args). Rewriting "
                        "the union as a type array does not help (see ARL006)."),
        detect=_scalar_union,
    ),
    Rule(
        id="ARL004",
        title="Nullable non-string parameter",
        summary="Older CLI client releases send the JSON text, or the text 'null', as a string for nullable non-string parameters.",
        cases=tuple(c for cs in NULLABLE_CASES.values() for c in cs),
        recommendation="Nothing to change for current client releases; tell CLI users to upgrade if they report string values.",
        detect=_nullable_non_string,
    ),
    Rule(
        id="ARL005",
        title="Integer parameter that may exceed the safe integer range",
        summary=("Some clients round, stringify or reject integers outside the range from "
                 "-(2^53 - 1) to 2^53 - 1. An identifier-like name is a hint about possible values."),
        cases=("large-numbers/unsafe-integer-kv", "large-numbers/unsafe-integer-json"),
        recommendation="Declare large identifiers as strings. Full JSON payloads can also lose precision or be rejected.",
        scope="Both key=value and full JSON payloads. The measured value was 9007199254740993.",
        detect=_large_integer,
    ),
)

RULES = RULES + (
    Rule(
        id="ARL006",
        title="Type array of several non-string scalar types",
        summary=("FastMCP's CLI sends key=value input for parameters typed as an array of several non-string scalar "
                 "types (for example [\"number\", \"boolean\"]) as the raw string. This matches FastMCP's tested "
                 "design for scalar unions (the server validates the text); other measured clients send typed values."),
        cases=("unions-and-nullables/type-array-number-boolean", "unions-and-nullables/type-array-integer-boolean"),
        recommendation=("Prefer a single type where possible, or accept the string form on the server. CLI users can "
                        "pass typed values through a JSON payload (fastmcp --input-json, mcporter --args, "
                        "inspector --tool-args-json)."),
        detect=_scalar_type_array,
    ),
    Rule(
        id="ARL007",
        title="Type array combining array with object or integer",
        summary=("For the affected versions, key=value input such as [1] or {\"a\":1} reaches the server "
                 "as a string. FastMCP 4.2.9 decoded these values with the equivalent anyOf schema."),
        cases=(_U + "type-array-array-object-array", _U + "type-array-array-object-object",
               _U + "type-array-integer-array-array", _U + "type-array-integer-array-integer"),
        recommendation=("For array or object values, use anyOf with one branch for each original type "
                        "on clients that support it. For scalar values or older clients use fastmcp --input-json."),
        fix_pairs=((_U + "type-array-array-object-array", _U + "anyof-array-object-array"),
                   (_U + "type-array-array-object-object", _U + "anyof-array-object-object"),
                   (_U + "type-array-integer-array-array", _U + "anyof-integer-array-array")),
        scope="key=value arguments. Verification of anyOf covers array and object inputs only.",
        detect=_container_type_array,
    ),
    Rule(
        id="ARL008",
        title="Explicit JSON values change when a type list includes string",
        summary=("The CLI can turn a valid JSON value into text or parse a numeric-looking "
                 "string as a number. The new value may still pass schema validation."),
        cases=tuple(original for original, _ in _JSON_PAIRS),
        recommendation=("Use anyOf with one string branch and one branch for the other type. "
                        "Verify that the receiving tool gets the exact value, including any leading zeros."),
        fix_pairs=_JSON_PAIRS,
        scope="Raw JSON input for top-level two-type lists that include string.",
        detect=_json_string_union,
    ),
    Rule(
        id="ARL009",
        title="A list can arrive as one string",
        summary=("The recorded key=value call sent one string containing the entire list. "
                 "Both forms are valid, so the receiving tool may treat two choices as one."),
        cases=tuple(_LIST_CASES.values()),
        recommendation=("To send multiple values, pass an explicit JSON object with an array. "
                        "Keep key=value for a literal string."),
        fix_pairs=tuple((cid, cid + "-json") for cid in _LIST_CASES.values()),
        scope="Top-level key=value inputs that allow both a string and a list of strings. "
              "The recording illustrates one possible intent.",
        detect=_string_or_list,
    ),
)

RULES_BY_ID = {r.id: r for r in RULES}

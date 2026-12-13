"""Compatibility rules. Each rule is a detector plus the measured cases that justify it.

A rule only exists if the behaviour it warns about was observed on the wire by the
scenario suite (see results/latest.json). Detectors look at top-level tool parameters,
because that is the level at which CLI clients turn typed text into JSON values.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .schema_util import SCALARS, deref, is_null_schema, json_types, may_be_string, union_branches

SAFE_INT = 2 ** 53 - 1
ID_NAME = re.compile(r"(^id$|_id$|Id$|^ids?_|snowflake|_ts$|timestamp_ns)", re.IGNORECASE)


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
    fix_evidence: tuple[str, ...] = ()  # cases that show the recommended form works
    scope: str = "key=value / flag-style arguments in CLI clients; full JSON payloads were forwarded unchanged."
    # detect returns None, a detail string (evidence = all cases), or (detail, evidence cases for this shape)
    detect: Callable[[str, Any, dict[str, Any]], str | tuple[str, tuple[str, ...]] | None] = field(default=lambda n, s, r: None, compare=False)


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
    if not isinstance(t, list):
        return None
    rest = [x for x in t if x != "null"]
    if len(rest) < 2 or "string" in rest or not ({"array", "object"} & set(rest)):
        return None
    cases: list[str] = []
    if "array" in rest:
        cases.append(_U + ("type-array-integer-array-array" if "object" not in rest else "type-array-array-object-array"))
    if "object" in rest:
        cases.append(_U + "type-array-array-object-object")
    if set(rest) & SCALARS:
        cases.append(_U + "type-array-integer-array-integer")
    return "type [" + ", ".join(t) + "]", tuple(cases)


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
        fix_evidence=("schema-refs/ref-with-type-sibling",),
        detect=_ref_param,
    ),
    Rule(
        id="ARL002",
        title="Boolean 'true' used as a property schema",
        summary="Some CLI clients crash while building arguments for a property whose schema is the boolean 'true'.",
        cases=("boolean-subschemas/true-schema-text",),
        recommendation="Use the equivalent empty schema {} instead of true for unconstrained parameters.",
        fix_evidence=("boolean-subschemas/empty-schema-text",),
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
        title="Integer parameter that may carry values above 2^53",
        summary=("JavaScript-based clients cannot represent integers above 2^53 exactly. Measured releases either "
                 "rounded them silently, sent them as strings, or rejected them."),
        cases=("large-numbers/unsafe-integer-kv", "large-numbers/unsafe-integer-json"),
        recommendation="Declare large identifiers as strings (for example {\"type\": \"string\", \"pattern\": \"^[0-9]+$\"}).",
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
        title="Type array that includes array or object",
        summary=("FastMCP's CLI decodes JSON arrays and objects for an anyOf union but not for the equivalent JSON "
                 "Schema type array: with {\"type\": [\"array\", \"object\"]} or [\"integer\", \"array\"], "
                 "key=value input such as [1] or {\"a\":1} reaches the server as a string."),
        cases=(_U + "type-array-array-object-array", _U + "type-array-array-object-object",
               _U + "type-array-integer-array-array", _U + "type-array-integer-array-integer"),
        recommendation=("Express the union with anyOf, for example {\"anyOf\": [{\"type\": \"array\"}, "
                        "{\"type\": \"object\"}]}: FastMCP 4.2 and later decode JSON arrays and objects for that "
                        "form. CLI users can also pass a JSON payload (fastmcp --input-json)."),
        fix_evidence=(_U + "anyof-array-object-array", _U + "anyof-array-object-object", _U + "anyof-integer-array-array"),
        detect=_container_type_array,
    ),
)

RULES_BY_ID = {r.id: r for r in RULES}

"""Strict, type-aware comparison of JSON values.

Python treats True == 1 and 1 == 1.0, which would hide exactly the kind of
type coercion problems this project measures. These helpers compare JSON values
the way a JSON Schema validator would: booleans are never numbers, strings are
never numbers, and integers equal floats only when they are numerically equal
(JSON itself does not distinguish 10 from 10.0).
"""
from __future__ import annotations

import json
from typing import Any

MISSING = object()


def json_type(value: Any) -> str:
    if value is MISSING:
        return "missing"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def strict_equal(expected: Any, actual: Any) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is type(actual) and expected == actual
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return expected == actual
    if isinstance(expected, dict):
        if not isinstance(actual, dict) or set(expected) != set(actual):
            return False
        return all(strict_equal(expected[k], actual[k]) for k in expected)
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(expected) != len(actual):
            return False
        return all(strict_equal(e, a) for e, a in zip(expected, actual))
    return type(expected) is type(actual) and expected == actual


def _fmt(value: Any) -> str:
    if value is MISSING:
        return "<missing>"
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def diff(expected: Any, actual: Any, path: str = "$") -> list[str]:
    """Return human-readable differences between two JSON values."""
    if strict_equal(expected, actual):
        return []
    if isinstance(expected, dict) and isinstance(actual, dict):
        out: list[str] = []
        for key in sorted(set(expected) | set(actual)):
            sub = f"{path}.{key}" if key.isidentifier() else f"{path}[{json.dumps(key)}]"
            out.extend(diff(expected.get(key, MISSING), actual.get(key, MISSING), sub))
        return out
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        out = []
        for i, (e, a) in enumerate(zip(expected, actual)):
            out.extend(diff(e, a, f"{path}[{i}]"))
        return out
    return [
        f"{path}: expected {json_type(expected)} {_fmt(expected)}, "
        f"received {json_type(actual)} {_fmt(actual)}"
    ]

"""Small helpers for inspecting MCP tool input schemas (JSON Schema subsets)."""
from __future__ import annotations

from typing import Any

MAX_REF_HOPS = 16
SCALARS = {"integer", "number", "boolean"}
JSON_TYPES = SCALARS | {"array", "object", "string", "null"}


def resolve_pointer(root: Any, ref: str) -> Any:
    """Resolve a same-document JSON Pointer such as '#/$defs/Node'. Raises KeyError if it cannot."""
    if ref == "#":
        return root
    if not ref.startswith("#/"):
        raise KeyError(ref)
    node = root
    for raw in ref[2:].split("/"):
        part = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and part in node:
            node = node[part]
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            raise KeyError(ref)
    return node


def deref(schema: Any, root: Any) -> tuple[Any, list[str]]:
    """Follow local $ref chains. Returns (resolved schema, refs followed). Non-local refs are left as-is."""
    seen: list[str] = []
    current = schema
    for _ in range(MAX_REF_HOPS):
        if not isinstance(current, dict):
            break
        ref = current.get("$ref")
        if not isinstance(ref, str) or not ref.startswith("#") or ref in seen:
            break
        try:
            target = resolve_pointer(root, ref)
        except KeyError:
            break
        seen.append(ref)
        siblings = {k: v for k, v in current.items() if k != "$ref"}
        current = {**target, **siblings} if isinstance(target, dict) else target
    return current, seen


def union_branches(schema: Any) -> list[Any] | None:
    if not isinstance(schema, dict):
        return None
    branches = schema.get("anyOf", schema.get("oneOf"))
    return branches if isinstance(branches, list) else None


def is_null_schema(schema: Any) -> bool:
    return isinstance(schema, dict) and schema.get("type") == "null"


def may_be_string(schema: Any, root: Any, depth: int = 0) -> bool:
    """True if a non-null instance of the schema could be a JSON string (unknown => True)."""
    if depth > MAX_REF_HOPS:
        return True
    if schema is True or schema == {}:
        return True
    if schema is False:
        return False
    resolved, _ = deref(schema, root)
    if not isinstance(resolved, dict):
        return True
    if "$ref" in resolved:
        return True  # unresolved / remote reference: unknown
    branches = union_branches(resolved)
    if branches is not None:
        return any(may_be_string(b, root, depth + 1) for b in branches if not is_null_schema(b))
    t = resolved.get("type")
    if t is None:
        if "enum" in resolved:
            return any(isinstance(v, str) for v in resolved["enum"])
        if "const" in resolved:
            return isinstance(resolved["const"], str)
        return True
    if isinstance(t, list):
        return "string" in t
    return t == "string"


def json_types(schema: Any, root: Any) -> set[str] | None:
    """The set of JSON types a (dereferenced, non-union) schema declares, or None if undeclared."""
    resolved, _ = deref(schema, root)
    if not isinstance(resolved, dict):
        return None
    t = resolved.get("type")
    if isinstance(t, str):
        return {t}
    if isinstance(t, list):
        return {x for x in t if isinstance(x, str)}
    if "enum" in resolved and resolved["enum"]:
        out = set()
        for v in resolved["enum"]:
            out.add("string" if isinstance(v, str) else "boolean" if isinstance(v, bool) else
                    "integer" if isinstance(v, int) else "number" if isinstance(v, float) else
                    "null" if v is None else "object" if isinstance(v, dict) else "array")
        return out
    return None


def _validate_schema(schema: Any, path: str) -> None:
    """Validate the schema shapes read by the rules, without resolving references."""
    if isinstance(schema, bool):
        return
    if not isinstance(schema, dict):
        raise ValueError(f"{path} must be a schema object or boolean")
    if "type" in schema:
        t = schema["type"]
        types = t if isinstance(t, list) else [t]
        if (not types or any(not isinstance(x, str) or x not in JSON_TYPES for x in types)
                or len(set(types)) != len(types)):
            raise ValueError(f"{path}.type must be a JSON type or a nonempty list of distinct JSON types")
    if "$ref" in schema and not isinstance(schema["$ref"], str):
        raise ValueError(f"{path}.$ref must be a string")
    if "enum" in schema and not isinstance(schema["enum"], list):
        raise ValueError(f"{path}.enum must be a list")
    for key in ("properties", "$defs", "definitions"):
        children = schema.get(key, {})
        if not isinstance(children, dict):
            raise ValueError(f"{path}.{key} must be an object")
        for name, child in children.items():
            _validate_schema(child, f"{path}.{key}.{name}")
    for key in ("anyOf", "oneOf"):
        if key in schema:
            branches = schema[key]
            if not isinstance(branches, list) or not branches:
                raise ValueError(f"{path}.{key} must be a nonempty list of schemas")
            for i, branch in enumerate(branches):
                _validate_schema(branch, f"{path}.{key}[{i}]")


def normalize_tools(data: Any) -> list[dict[str, Any]]:
    """Accept a list of tools, {"tools": [...]}, or a JSON-RPC tools/list response."""
    if isinstance(data, dict) and "result" in data and isinstance(data["result"], dict):
        data = data["result"]
    if isinstance(data, dict) and isinstance(data.get("tools"), list):
        data = data["tools"]
    if not isinstance(data, list):
        raise ValueError("expected a list of tools, an object with a 'tools' list, or a tools/list response")
    tools = []
    for i, tool in enumerate(data):
        if not isinstance(tool, dict) or not isinstance(tool.get("name"), str) or not tool["name"].strip():
            raise ValueError(f"tool #{i} has no name")
        schema = tool.get("inputSchema")
        path = f"tool #{i} ({tool['name']}).inputSchema"
        if not isinstance(schema, dict) or schema.get("type") != "object":
            raise ValueError(f"{path} must be an object schema with type 'object'")
        _validate_schema(schema, path)
        tools.append(tool)
    return tools

"""Release-aware scheduling: detect stable client releases on PyPI and npm."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path
from typing import Any

from .evidence import version_key

SOURCES = {
    "fastmcp": "https://pypi.org/pypi/fastmcp/json",
    "fastmcp-ts": "https://registry.npmjs.org/@prefecthq%2Ffastmcp-ts/latest",
    "mcporter": "https://registry.npmjs.org/mcporter/latest",
    "inspector": "https://registry.npmjs.org/@modelcontextprotocol%2Finspector/latest",
}
MATRIX_WINDOW = 4  # keep CI cost flat: the newest N releases per client


def fetch_latest(name: str, timeout: float = 20.0) -> str:
    with urllib.request.urlopen(SOURCES[name], timeout=timeout) as resp:  # noqa: S310 (fixed HTTPS URLs)
        data = json.loads(resp.read().decode("utf-8"))
    return data["info"]["version"] if name == "fastmcp" else data["version"]


def is_stable(version: str) -> bool:
    return re.fullmatch(r"\d+(\.\d+)*", version) is not None


def plan(config: dict[str, Any], latest: dict[str, str]) -> dict[str, Any]:
    new = {}
    for name, version in latest.items():
        spec = config.get(name)
        if spec is None or not is_stable(version):
            continue
        if version not in spec["matrix"] and version_key(version) > version_key(spec["matrix"][-1]):
            new[name] = version
    return {"latest": latest, "new": new, "changed": bool(new)}


def apply(config: dict[str, Any], new: dict[str, str], window: int = MATRIX_WINDOW) -> dict[str, Any]:
    out = json.loads(json.dumps(config))
    for name, version in new.items():
        matrix = sorted(set(out[name]["matrix"]) | {version}, key=version_key)[-window:]
        out[name]["matrix"] = matrix
        out[name]["default"] = version
    return out


def dump_toml(config: dict[str, Any]) -> str:
    lines = ["# Pinned MCP client versions under test.",
             "# \"default\" is what a plain run uses; \"matrix\" is the version-by-version sweep.",
             "# Updated automatically by \"arl check-releases --update\" (newest releases, rolling window).", ""]
    for name, spec in config.items():
        lines.append(f"[{name}]")
        lines.append(f'default = "{spec["default"]}"')
        lines.append("matrix = [" + ", ".join(f'"{v}"' for v in spec["matrix"]) + "]")
        for k, v in spec.items():
            if k not in ("default", "matrix"):
                lines.append(f'{k} = "{v}"')
        lines.append("")
    return "\n".join(lines)


def write_config(path: Path, config: dict[str, Any]) -> None:
    path.write_text(dump_toml(config), encoding="utf-8")

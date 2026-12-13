"""Collect the environment metadata recorded with every run."""
from __future__ import annotations

import platform
import subprocess
import sys
from pathlib import Path
from typing import Any


def _cmd(args: list[str], cwd: Path | None = None) -> str | None:
    try:
        out = subprocess.run(args, capture_output=True, text=True, timeout=30, cwd=cwd)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip() or None


def collect(root: Path) -> dict[str, Any]:
    dirty = _cmd(["git", "status", "--porcelain"], cwd=root)
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "python_implementation": platform.python_implementation(),
        "node": _cmd(["node", "--version"]),
        "npm": _cmd(["npm", "--version"]),
        "uv": _cmd(["uv", "--version"]),
        "git_commit": _cmd(["git", "rev-parse", "HEAD"], cwd=root),
        "git_dirty": bool(dirty),
    }

"""Adapters that turn a scenario case into a real MCP client command line."""
from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .scenarios import Case

ROOT = Path(__file__).resolve().parent.parent
CLIENTS_DIR = ROOT / ".clients"
# npm package behind each Node-based client.
NPM_PACKAGES = {
    "mcporter": "mcporter",
    "inspector": "@modelcontextprotocol/inspector",
    "fastmcp-ts": "@prefecthq/fastmcp-ts",
}


@dataclass(frozen=True)
class ClientInstall:
    name: str
    version: str

    @property
    def label(self) -> str:
        return f"{self.name}@{self.version}"

    @property
    def prefix(self) -> Path:
        return CLIENTS_DIR / f"{self.name}-{self.version}"

    @property
    def executable(self) -> Path:
        if self.name == "fastmcp":
            return self.prefix / "bin" / "fastmcp"
        if self.name == "fastmcp-ts":
            return self.prefix / "node_modules" / ".bin" / "fastmcp"
        if self.name == "mcporter":
            return self.prefix / "node_modules" / ".bin" / "mcporter"
        if self.name == "inspector":
            return self.prefix / "node_modules" / ".bin" / "mcp-inspector"
        raise ValueError(f"unknown client {self.name}")

    def installed(self) -> bool:
        return self.executable.exists()


def install(client: ClientInstall, python: str = sys.executable) -> None:
    """Install one pinned client version into an isolated prefix under .clients/."""
    client.prefix.parent.mkdir(parents=True, exist_ok=True)
    if client.name == "fastmcp":
        uv = _which("uv")
        if uv:
            subprocess.run([uv, "venv", "-q", "--python", python, str(client.prefix)], check=True)
            subprocess.run([uv, "pip", "install", "-q", "--python", str(client.prefix / "bin" / "python"),
                            f"fastmcp=={client.version}"], check=True)
        else:
            subprocess.run([python, "-m", "venv", str(client.prefix)], check=True)
            subprocess.run([str(client.prefix / "bin" / "pip"), "install", "-q",
                            f"fastmcp=={client.version}"], check=True)
    elif client.name in NPM_PACKAGES:
        client.prefix.mkdir(parents=True, exist_ok=True)
        (client.prefix / "package.json").write_text('{"private": true}\n')
        subprocess.run(["npm", "install", "--silent", "--no-fund", "--no-audit", "--prefix", str(client.prefix),
                        f"{NPM_PACKAGES[client.name]}@{client.version}"], check=True)
    else:
        raise ValueError(f"unknown client {client.name}")


def _which(name: str) -> str | None:
    from shutil import which
    return which(name)


def detect_version(client: ClientInstall) -> dict[str, str]:
    """Ask the installed client for its version instead of trusting the config."""
    info: dict[str, str] = {"reported_version": ""}
    # Inspector 1.x has no --version flag (it would start the web UI), so it is identified by its package metadata.
    if not (client.name == "inspector" and _major(client.version) < 2):
        try:
            out = subprocess.run([str(client.executable), "--version"], capture_output=True, text=True, timeout=60,
                                 stdin=subprocess.DEVNULL)
            text = (out.stdout or out.stderr).strip()
            info["reported_version"] = text.splitlines()[0] if text else ""
        except Exception as exc:  # pragma: no cover - environment dependent
            info["reported_version"] = f"error: {exc}"
    if client.name == "fastmcp":
        py = client.prefix / "bin" / "python"
        code = ("import importlib.metadata as m, json\n"
                "out={}\n"
                "for p in ('fastmcp','mcp','mcp-types','pydantic'):\n"
                "    try: out[p]=m.version(p)\n"
                "    except Exception: pass\n"
                "print(json.dumps(out))")
        try:
            res = subprocess.run([str(py), "-c", code], capture_output=True, text=True, timeout=60)
            for k, v in json.loads(res.stdout).items():
                info[f"package:{k}"] = v
        except Exception:  # pragma: no cover
            pass
    elif client.name in NPM_PACKAGES:
        package = NPM_PACKAGES[client.name]
        pkg = client.prefix / "node_modules" / package / "package.json"
        if pkg.exists():
            data = json.loads(pkg.read_text())
            info[f"package:{package}"] = data.get("version", "")
            if not info["reported_version"]:
                info["reported_version"] = data.get("version", "")
            sdk = "@modelcontextprotocol/client" if client.name == "fastmcp-ts" else "@modelcontextprotocol/sdk"
            metadata = client.prefix / "node_modules" / sdk / "package.json"
            if metadata.exists():
                info[f"package:{sdk}"] = json.loads(metadata.read_text()).get("version", "")
    return info


def server_config(server_cmd: list[str]) -> dict[str, object]:
    """Standard MCPConfig describing the fixture server (understood by fastmcp and most hosts)."""
    return {"mcpServers": {"fixture": {"command": server_cmd[0], "args": server_cmd[1:]}}}


def build_command(client: ClientInstall, server_cmd: list[str], case: Case, config_path: Path) -> list[str] | None:
    """Return the argv for running one case, or None if the style is unsupported.

    fastmcp receives the server as an MCPConfig file: the --command option is parsed differently
    across fastmcp releases (before 4.2 the first positional is always the server spec), while an
    MCPConfig path is accepted as the server spec by every tested release.
    """
    exe = str(client.executable)
    if client.name == "fastmcp":
        base = [exe, "call", str(config_path), case.tool]
        if case.style == "kv":
            return base + list(case.args) + ["--json"]
        if case.style == "json":
            return base + ["--input-json", json.dumps(case.payload, ensure_ascii=False), "--json"]
    if client.name == "fastmcp-ts":
        # The TypeScript CLI takes one --command value and splits it on whitespace.
        # The runner supplies relative aliases when fixture paths contain spaces.
        base = [exe, "--quiet", "call", case.tool, "--command", " ".join(server_cmd)]
        if case.style == "kv":
            return base + list(case.args)
        if case.style == "json":
            return base + ["--input-json", json.dumps(case.payload, ensure_ascii=False)]
    if client.name == "mcporter":
        base = [exe, "call", "--stdio", server_cmd[0]]
        for arg in server_cmd[1:]:
            base += ["--stdio-arg", arg]
        base.append(case.tool)
        if case.style == "kv":
            return base + list(case.args) + ["--output", "json"]
        if case.style == "json":
            return base + ["--args", json.dumps(case.payload, ensure_ascii=False), "--output", "json"]
    if client.name == "inspector":
        # MCP Inspector CLI mode: server command as positional target, arguments via --tool-arg key=value
        # (typed by the tool's inputSchema). Raw JSON arguments (--tool-args-json) exist from 2.x only.
        base = [exe, "--cli", *server_cmd, "--method", "tools/call", "--tool-name", case.tool]
        if case.style == "kv":
            return base + (["--tool-arg", *case.args] if case.args else [])
        if case.style == "json":
            if _major(client.version) < 2:
                return None
            return base + ["--tool-args-json", json.dumps(case.payload, ensure_ascii=False)]
    return None


def _major(version: str) -> int:
    head = version.split(".", 1)[0]
    return int(head) if head.isdigit() else 0

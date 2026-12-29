"""Shared helpers for the NAVIGATOR integration tests (spec 204). Stdlib only, no network."""
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "integrations" / "navigator-enable.sh"

_spec = importlib.util.spec_from_file_location("navigator_enable", ROOT / "scripts" / "integrations" / "navigator_enable.py")
navigator_enable = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(navigator_enable)

FAKE_SERVER = r'''#!/usr/bin/env python3
"""A stand-in navigator-mcp: answers initialize and tools/list over stdio."""
import json, os, sys
names = json.loads(os.environ.get("FAKE_TOOLS", '["inventory","device","change","project"]'))
for line in sys.stdin:
    msg = json.loads(line)
    if msg.get("method") == "initialize":
        out = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}}, "serverInfo": {"name": "navigator", "version": "0"}}
    elif msg.get("method") == "tools/list":
        out = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in names]}
    else:
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": out}), flush=True)
'''


def fixture(tmp: Path | None = None) -> dict:
    """A fake home: navigator-mcp stand-in, a settings file, an OpenClaw runtime and Hermes profiles."""
    t = Path(tmp or tempfile.mkdtemp(prefix="nc204-"))
    cmd = t / "navigator" / ".venv" / "bin" / "navigator-mcp"
    cmd.parent.mkdir(parents=True)
    cmd.write_text(f"#!{sys.executable}\n" + FAKE_SERVER.split("\n", 1)[1])
    cmd.chmod(cmd.stat().st_mode | stat.S_IXUSR)
    boot = t / ".config" / "navigator" / "navigator.yml"
    boot.parent.mkdir(parents=True)
    boot.write_text("PROJECT_ROOT: /tmp/projects\n")
    oc = t / ".openclaw"
    oc.mkdir()
    (oc / "openclaw.json").write_text(json.dumps({"mcpServers": {"pyats-mcp": {"command": "python3"}}}, indent=2))
    return {"tmp": t, "cmd": cmd, "boot": boot, "oc": oc, "hermes": t / ".hermes"}


def profile(fx: dict, name: str, servers=(), enabled=(), dirs=()) -> Path:
    p = fx["hermes"] / "profiles" / name
    (p / "plugins").mkdir(parents=True, exist_ok=True)
    for d in dirs:
        (p / "plugins" / d).mkdir(exist_ok=True)
    text = "model:\n  provider: x\n"
    if servers:
        text += "mcp_servers:\n" + "".join(f"  {s}:\n    command: /bin/true\n    enabled: true\n" for s in servers)
    text += "plugins:\n  enabled:\n" + "".join(f"    - {e}\n" for e in enabled) + "  disabled:\n    - honcho\n"
    (p / "config.yaml").write_text(text)
    return p


def run(fx: dict, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    e = {"PATH": "/usr/bin:/bin", "HOME": str(fx["tmp"]), "OPENCLAW_HOME": str(fx["oc"]),
         "HERMES_HOME": str(fx["hermes"]), "NAVIGATOR_HOME": str(fx["tmp"] / "navigator")}
    e.update(env or {})
    return subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=e, timeout=60)

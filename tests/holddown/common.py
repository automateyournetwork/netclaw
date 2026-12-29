"""Shared helpers for the Holddown integration tests (spec 234). Stdlib only, no network."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "integrations" / "holddown-enable.sh"

_spec = importlib.util.spec_from_file_location("holddown_enable", ROOT / "scripts" / "integrations" / "holddown_enable.py")
holddown_enable = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(holddown_enable)

JUNOS_TOOLS = ["get_router_list", "load_and_commit_config", "confirm_commit", "execute_junos_command"]
HOLDDOWN_TOOLS = JUNOS_TOOLS + ["holddown_wait_for_approval", "holddown_change_set"]

FAKE_SERVER = '''
"""A stand-in MCP server: answers initialize and tools/list over stdio, after other lines in the same write."""
import json, os, sys
names = json.loads(os.environ.get("FAKE_TOOLS") or %r)
for line in sys.stdin:
    msg = json.loads(line)
    if msg.get("method") == "initialize":
        out = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
               "serverInfo": {"name": "fake", "version": "0"}}
    elif msg.get("method") == "tools/list":
        out = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in names]}
    else:
        continue
    note = json.dumps({"jsonrpc": "2.0", "method": "notifications/message", "params": {}})
    sys.stdout.write("not json\\n" + note + "\\n" + json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": out}) + "\\n")
    sys.stdout.flush()
'''

POLICY = """\
# a comment
upstream:
  adapter: {adapter}   # which server
  command: {command}
  args: [-u, jmcp.py]
devices:
  lab1: lab
"""


def executable(path: Path, tools: list) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!{sys.executable}\n" + FAKE_SERVER % json.dumps(tools))
    path.chmod(0o755)
    return path


class Case(unittest.TestCase):
    """A home with a Holddown stand-in, a policy, and an OpenClaw runtime as the installer writes it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nc234-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bin = self.tmp / ".local" / "bin"
        self.holddown = executable(self.bin / "holddown", HOLDDOWN_TOOLS)
        self.policy = self.tmp / ".config" / "holddown" / "policy.yaml"
        self.write_policy()
        self.repo = self.tmp / "netclaw"
        self.devices = self.repo / "mcp-servers" / "junos-mcp-server" / "devices.json"
        self.devices.parent.mkdir(parents=True)
        self.devices.write_text("{}\n")
        self.original = {
            "command": str(executable(self.tmp / "runtime" / "python", JUNOS_TOOLS)),
            "args": ["-u", str(self.devices.with_name("jmcp.py")), "-f", str(self.devices), "-t", "stdio"],
            "env": {"JUNOS_TIMEOUT": "360", "SITE_VALUE": "do-not-print-me"}, "cwd": str(self.repo)}
        self.config = self.tmp / ".openclaw" / "openclaw.json"
        self.config.parent.mkdir()
        self.record = self.config.with_name("openclaw.json.holddown-original.json")
        self.write({"mcp": {"servers": {"gait-mcp": {"command": "python3"}, "junos-mcp": self.original}},
                    "agents": {"defaults": {}}})

    def write_policy(self, adapter="junos", command="/srv/python"):
        self.policy.parent.mkdir(parents=True, exist_ok=True)
        self.policy.write_text(POLICY.format(adapter=adapter, command=command))

    def write(self, data):
        self.config.write_text(json.dumps(data, indent=2))

    def read(self):
        return json.loads(self.config.read_text())

    def entry(self):
        return self.read()["mcp"]["servers"]["junos-mcp"]

    def backups(self):
        return sorted(self.config.parent.glob("openclaw.json.bak-holddown-*"))

    def run_script(self, *args, code=0, **env):
        full = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.tmp), **env}
        r = subprocess.run(["bash", str(SCRIPT), *args], capture_output=True, text=True, env=full, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertNotIn("do-not-print-me", r.stdout + r.stderr)
        return r.stdout + r.stderr

    def refuses(self, text, *args, **env):
        before = self.config.read_bytes(), self.backups()
        self.assertIn(text, self.run_script(*args, code=2, **env))
        self.assertEqual((self.config.read_bytes(), self.backups()), before)

    @staticmethod
    def mode(path):
        return oct(os.stat(path).st_mode & 0o777)

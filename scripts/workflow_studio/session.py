"""Keep the chat turn separate from the Studio Git evaluation receipt."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

from .bgp import Refused

SCRIPTS = Path(__file__).resolve().parents[1]


def call(tool, **params):
    command = shlex.join(["python3", "-u", str(SCRIPTS / "gait-stdio.py")])
    try:
        proc = subprocess.run([sys.executable, str(SCRIPTS / "mcp-call.py"), command,
                               tool, json.dumps(params)], check=True, timeout=30,
                              capture_output=True, env={**os.environ, "MCP_CALL_TIMEOUT": "20"})
        envelope = json.loads(proc.stdout)
        data = envelope.get("structuredContent")
        if data is None:
            data = json.loads(envelope["content"][0]["text"])
        if envelope.get("isError") or data.get("ok") is not True:
            raise ValueError()
        return data
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError,
            AttributeError, TypeError):
        raise Refused("GAIT session unavailable. Check the active workspace and GAIT MCP.") from None


def preflight():
    status = call("gait_status")
    branch = status.get("branch")
    if not isinstance(branch, str) or not branch or status.get("root") != str(Path.cwd()):
        raise Refused("Start a GAIT session in the workspace root first.")
    return branch


def record(branch, verb, operation, receipt, status):
    """Verify the new turn on the operator's active branch. Never switch branches."""
    if preflight() != branch:
        raise Refused("GAIT session changed.")
    note = f"workflow-studio {operation}"
    result = call("gait_record_turn", user_text=f"Workflow Studio {verb}",
                  assistant_text=f"{status} · operation {operation} · workflow commit {receipt}",
                  note=note, use_memory_snapshot=False)
    log = call("gait_log", limit=1)
    prefix = result.get("commit")
    commits = log.get("commits")
    if (log.get("branch") != branch or not isinstance(prefix, str)
            or not re.fullmatch("[0-9a-f]{6,64}", prefix)
            or not isinstance(commits, list) or len(commits) != 1
            or not isinstance(commits[0], dict) or commits[0].get("message") != note
            or not isinstance(commits[0].get("id"), str)
            or not commits[0]["id"].startswith(prefix)):
        raise Refused("GAIT session readback failed.")

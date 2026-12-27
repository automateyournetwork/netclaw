"""pyATS-lite MCP: the read-only subset of the pyATS MCP tools, for the memory-limited Edge member (spec 9000).

The full pyATS MCP server imports Genie (parsers, diff) and needs several hundred MB on disk and a lot of RAM; that does not fit beside an
agent turn on a switch. The Edge checks only use raw `show` output, so this server offers the same tool names, backed by one SSH session
to the switch (the Edge's own SshNetconfTransport). Nothing here can change the device: only `show ...` and a bounded `ping` are accepted,
and the output filters are limited to `include|exclude|begin|section|count`. Credentials come from NETCLAW_USERNAME / NETCLAW_PASSWORD and
C9K_HOST in the environment; they are never returned or logged.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

for p in (os.environ.get("NETCLAW_EDGE_APP_DIR"), "/opt/netclaw/catalyst-edge-mcp", str(Path(__file__).resolve().parents[1] / "catalyst-edge-mcp")):
    if p and p not in sys.path and Path(p).is_dir():
        sys.path.append(p)

from fastmcp import FastMCP  # noqa: E402

DEVICE = "cat9300"
MAX_OUT = 200_000
SHOW = re.compile(r"^show\s+[A-Za-z0-9][A-Za-z0-9 _./:\-]*(\s*\|\s*(include|exclude|begin|section|count)\b[^|;&`$<>]*)?$", re.I)
PING = re.compile(r"^ping\s+(vrf\s+[A-Za-z0-9_.-]+\s+)?[A-Za-z0-9._:\-]+(\s+(repeat|size)\s+\d{1,3})*$", re.I)
mcp = FastMCP("pyats-mcp")


def _refuse(msg: str) -> dict:
    return {"status": "error", "error": msg}


def _check(device_name: str, command: str):
    if device_name not in (DEVICE, "", None):
        return _refuse(f"unknown device '{device_name}'; the only device is '{DEVICE}'")
    c = " ".join((command or "").split())
    if not c or len(c) > 200:
        return _refuse("empty or too long a command")
    if not (SHOW.match(c) or PING.match(c)):
        return _refuse("read-only: only 'show ...' (optionally piped to include/exclude/begin/section/count) and a plain 'ping' are allowed")
    low = c.lower()
    if low.startswith("ping ") and len(re.findall(r"\brepeat\s+\d+", low)) > 1:
        return _refuse("only one repeat count is allowed")
    if "repeat" in low:
        m = re.search(r"repeat\s+(\d+)", low)
        if m and int(m.group(1)) > 10:
            return _refuse("ping repeat is limited to 10")
    return c


def _creds() -> tuple:
    """Host, user, password: from the environment, else from the member's own .env (OPENCLAW_STATE_DIR). Only these three keys are read."""
    want = {k: os.environ.get(k, "") for k in ("C9K_HOST", "NETCLAW_USERNAME", "NETCLAW_PASSWORD")}
    home = os.environ.get("OPENCLAW_STATE_DIR")
    if home and not all(want.values()) and (Path(home) / ".env").is_file():
        import json
        for line in (Path(home) / ".env").read_text().splitlines():
            k, _, v = line.partition("=")
            k, v = k.strip(), v.strip()
            if k in want and not want[k]:
                want[k] = json.loads(v) if v.startswith('"') else v
    return want["C9K_HOST"], want["NETCLAW_USERNAME"], want["NETCLAW_PASSWORD"]


def _run(command: str) -> dict:
    from device import SshNetconfTransport
    host, user, pw = _creds()
    if not (host and user and pw):
        return _refuse("the switch address or credentials are not configured for this member")
    try:
        out = SshNetconfTransport(host, user, pw, timeout=45).run(command)
    except Exception as e:  # never echo the exception text: it may carry a banner or a prompt
        return _refuse(f"could not run the command on the switch ({type(e).__name__})")
    out = out if isinstance(out, str) else str(out)
    return {"status": "completed", "device": DEVICE, "command": command, "output": out[:MAX_OUT], "truncated": len(out) > MAX_OUT}


@mcp.tool()
def pyats_list_devices() -> dict:
    """List the devices in the testbed (this member sees one: the Catalyst switch)."""
    return {"status": "completed", "devices": [{"name": DEVICE, "os": "iosxe", "type": "switch"}], "note": "read-only member"}


@mcp.tool()
def pyats_run_show_command(device_name: str, command: str) -> dict:
    """Run one read-only `show` command on the switch and return the raw output."""
    c = _check(device_name, command)
    return c if isinstance(c, dict) else _run(c)


@mcp.tool()
def pyats_show_logging(device_name: str = DEVICE, lines: int = 200) -> dict:
    """The switch's recent log (`show logging`), newest lines last."""
    checked = _check(device_name, "show logging")
    if isinstance(checked, dict):
        return checked
    r = _run(checked)
    if r.get("status") == "completed":
        r["output"] = "\n".join(r["output"].splitlines()[-max(1, min(int(lines), 2000)):])
    return r


@mcp.tool()
def pyats_show_running_config(device_name: str = DEVICE) -> dict:
    """The running configuration (`show running-config`)."""
    checked = _check(device_name, "show running-config")
    return checked if isinstance(checked, dict) else _run(checked)


@mcp.tool()
def pyats_ping_from_network_device(device_name: str, destination: str, count: int = 5) -> dict:
    """A bounded ping (at most 10) from the switch to a host."""
    c = _check(device_name, f"ping {destination} repeat {max(1, min(int(count), 10))}")
    return c if isinstance(c, dict) else _run(c)


if __name__ == "__main__":
    mcp.run()

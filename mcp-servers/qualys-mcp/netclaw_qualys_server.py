#!/usr/bin/env python3
"""NetClaw launcher for the official Qualys MCP server (qualys-cli-mcp), spec 216.

The upstream server registers 24 tools, including ``qualys_cli`` -- a generic
command pass-through that can reach every Qualys module and every write verb
the CLI knows. The package has no switch to hide a tool, so NetClaw starts it
through this launcher, which:

1. forces the package's own write guard (``QUALYS_MCP_DENY_WRITE=1``) and its
   module allowlist (``vm,pc,doctor``) before the package is imported -- the
   package reads both at import time;
2. pins the CLI binary to the one installed next to this interpreter, so a
   different ``qualys-cli`` on PATH can never be picked up;
3. removes credentials from the environment (``QUALYS_PASSWORD`` /
   ``QUALYS_TOKEN``) so the OS keyring is the only credential source;
4. refuses to start when the installed package is not the pinned version;
5. removes every tool that is not on NetClaw's allowlist
   (``config/qualys-policy.json``), including tools a future release adds;
6. adds two NetClaw tools: ``netclaw_qualys_scope`` (local, no API call) and
   ``netclaw_vm_scan_coverage`` (a fixed, read-only ``vm host detection``
   argv run through the package's own validated runner -- research.md R4);
7. refuses to start unless the final ``tools/list`` equals the allowlist.

Nothing here talks to Qualys by itself. Run with the component venv:
    mcp-servers/qualys-mcp/.venv/bin/python -u mcp-servers/qualys-mcp/netclaw_qualys_server.py
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from importlib import metadata
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
POLICY_PATH = Path(os.environ.get("NETCLAW_QUALYS_POLICY", REPO / "config" / "qualys-policy.json"))

# Credentials must come from the OS keyring only (issue #394). Environment
# credentials would silently take precedence over the keyring in qualys-cli.
_STRIPPED_ENV = ("QUALYS_PASSWORD", "QUALYS_TOKEN")

_IPS_RE = re.compile(r"^[0-9.,/\-]+$")
# QID 45038 "Host Scan Time": an information-gathered (IG) detection that a
# scanner-based VM scan records on every host it scans. Asking for exactly
# this QID with IGs enabled returns one small record per scanned host with the
# host-level LAST_VM_SCANNED_DATE, which proves "assessed" for hosts that have
# no vulnerability detections at all (research.md R4).
_SCAN_TIME_QID = "45038"


def log(msg: str) -> None:
    print(f"netclaw-qualys | {msg}", file=sys.stderr, flush=True)


def load_policy(path: Path = POLICY_PATH) -> dict:
    with open(path, encoding="utf-8") as fh:
        policy = json.load(fh)
    allowed = set(policy["allowed_tools"])
    denied = set(policy["denied_tools"])
    if "qualys_cli" in allowed or "qualys_cli" not in denied:
        raise SystemExit("qualys-policy.json must deny qualys_cli")
    if allowed & denied:
        raise SystemExit(f"qualys-policy.json lists tools as both allowed and denied: {sorted(allowed & denied)}")
    if policy["write_guard"].get("QUALYS_MCP_DENY_WRITE") != "1":
        raise SystemExit("qualys-policy.json must set QUALYS_MCP_DENY_WRITE=1")
    return policy


def harden_environment(policy: dict, cli_path: str | None = None) -> None:
    """Set the package's guards before it is imported (it reads them at import)."""
    for key, value in policy["write_guard"].items():
        os.environ[key] = value
    for key in _STRIPPED_ENV:
        if os.environ.pop(key, None) is not None:
            log(f"{key} removed from the environment: the OS keyring is the only credential source")
    os.environ["QUALYS_CLI_PATH"] = cli_path or str(Path(sys.executable).with_name("qualys-cli"))
    profile = os.environ.get("QUALYS_PROFILE", "").strip()
    if not profile or "${" in profile:  # unset, or an unresolved registration placeholder
        profile = "default"
    os.environ["QUALYS_PROFILE"] = profile


def check_versions(policy: dict) -> None:
    pkg = policy["package"]
    for name, want in ((pkg["name"], pkg["version"]), (pkg["cli_name"], pkg["cli_version"])):
        try:
            have = metadata.version(name)
        except metadata.PackageNotFoundError:
            raise SystemExit(f"{name} is not installed in this interpreter ({sys.executable}); run the installer component 'qualys'")
        if have != want:
            raise SystemExit(f"{name} {have} is installed but NetClaw pins {want}; re-run the installer or review the new release first")


def _int_env(name: str, default: int) -> int:
    try:
        value = int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default
    return value if value > 0 else default


def approved_policy_ids() -> list[str]:
    raw = os.environ.get("QUALYS_PC_POLICY_IDS", "")
    return [p for p in (x.strip() for x in raw.split(",")) if p.isdigit()]


def scope_document(policy: dict, tool_names: list[str]) -> dict:
    d = policy["defaults"]
    return {
        "package": policy["package"]["name"],
        "pinned_version": policy["package"]["version"],
        "profile": os.environ.get("QUALYS_PROFILE", "default"),
        "write_guard": "on (QUALYS_MCP_DENY_WRITE=1)",
        "allowed_modules": os.environ.get("QUALYS_MCP_ALLOWED_MODULES", ""),
        "tools": sorted(tool_names),
        "approved_pc_policy_ids": approved_policy_ids(),
        "vm_stale_days": _int_env("QUALYS_VM_STALE_DAYS", d["vm_stale_days"]),
        "pc_stale_days": _int_env("QUALYS_PC_STALE_DAYS", d["pc_stale_days"]),
        "priority_roles": d["priority_roles"],
        "limits": policy["limits"],
        "validation": "mock-tested, not live-validated",
        "note": ("Empty results are never a pass. A host absent from detections is 'no matching "
                 "findings' only when netclaw_vm_scan_coverage shows a scan inside the stale window."),
    }


def build_server(policy: dict | None = None, cli_path: str | None = None):
    """Import the package with guards set, prune it to the allowlist, return the FastMCP app."""
    policy = policy or load_policy()
    harden_environment(policy, cli_path)
    check_versions(policy)

    from qualys_mcp import server as upstream  # noqa: E402  (env must be set first)

    if not upstream._DENY_WRITE:
        raise SystemExit("qualys-cli-mcp write guard is not active; refusing to start")
    want_modules = {m for m in policy["write_guard"]["QUALYS_MCP_ALLOWED_MODULES"].split(",") if m}
    if set(upstream._ALLOWED_MODULES) != want_modules:
        raise SystemExit("qualys-cli-mcp module allowlist did not take effect; refusing to start")

    mcp = upstream.mcp
    allowed = set(policy["allowed_tools"])
    denied = set(policy["denied_tools"])
    present = [t.name for t in asyncio.run(mcp.list_tools())]
    for name in present:
        if name in allowed:
            continue
        if name not in denied:
            log(f"upstream tool {name!r} is not in config/qualys-policy.json; removed (default deny)")
        provider = getattr(mcp, "local_provider", None)
        (provider.remove_tool if provider is not None else mcp.remove_tool)(name)

    limits = policy["limits"]
    runner = upstream._run_qualys_cli

    @mcp.tool()
    async def netclaw_vm_scan_coverage(ips: str, limit: int = 50) -> dict:
        """Last VM scan time for each IP (proves 'assessed' even when a host has no findings).

        Returns HOST records with ID, IP, DNS, NETBIOS, OS, LAST_SCAN_DATETIME,
        LAST_VM_SCANNED_DATE and LAST_VM_AUTH_SCANNED_DATE. An IP missing from the
        result was not scanned by a scanner-based VM scan (or is not visible to
        this account) -- it is never 'clean'. A WARNING element or _truncated key
        means more hosts exist: report the result as incomplete.

        Args:
            ips: Comma-separated IPs, ranges or CIDRs from the approved inventory.
            limit: Max hosts to return (bounded by NetClaw policy).
        """
        if not ips or not _IPS_RE.fullmatch(ips):
            return {"ok": False, "data": None, "exit_code": 1, "error": f"Invalid IP list: {ips!r}", "command": ""}
        if len([x for x in ips.split(",") if x]) > limits["max_ips_per_call"]:
            return {"ok": False, "data": None, "exit_code": 1, "command": "",
                    "error": f"At most {limits['max_ips_per_call']} IPs per call; batch the inventory."}
        bounded = max(1, min(int(limit), limits["detection_host_limit"]))
        args = ["vm", "host", "detection", "--ips", ips, "--qids", _SCAN_TIME_QID,
                "--show-igs", "--no-show-results", "--status", "New,Active,Re-Opened,Fixed",
                "--limit", str(bounded)]
        return await runner(args, source="netclaw_vm_scan_coverage")

    @mcp.tool()
    async def netclaw_qualys_scope() -> dict:
        """NetClaw's Qualys scope: approved PC policy IDs, stale windows, tool allowlist. No API call."""
        names = [t.name for t in await mcp.list_tools()]
        return scope_document(policy, names)

    final = sorted(t.name for t in asyncio.run(mcp.list_tools()))
    if final != sorted(allowed):
        raise SystemExit(f"tool surface {final} does not equal the allowlist {sorted(allowed)}; refusing to start")
    log(f"{len(final)} allowlisted tools; write guard on; modules {sorted(want_modules)}")
    return upstream


def main() -> None:
    upstream = build_server()
    sys.argv = [sys.argv[0]]  # stdio only, no remote auth modes from here
    upstream.main()


if __name__ == "__main__":
    main()

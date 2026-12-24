"""Shared helpers for the UniFi integration tests (spec 305). Stdlib only, no network.

Wraps spec 286's fakes (cosign, curl, uname, stand-in MCP server) from tests/proxmox/common.py;
only the UniFi tarball layout, pin entry and tool names live here.
"""
import hashlib
import importlib.util
import io
import json
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Loaded under its own name: both directories have a `common` module.
_spec = importlib.util.spec_from_file_location("proxmox_common", ROOT / "tests" / "proxmox" / "common.py")
px = importlib.util.module_from_spec(_spec)
sys.modules["proxmox_common"] = px
_spec.loader.exec_module(px)

VERSION = "0.9.1"
ASSET = f"rustunifimcp_{VERSION}_amd64.tar.gz"
TOP = f"rustunifimcp_{VERSION}_amd64"
FAKE_BINARY = '#!/bin/sh\necho "rustunifimcp %s"\n' % VERSION
# Upstream ships a systemd unit template, sysusers and tmpfiles snippets and an example inventory.
PACKAGING = {
    # Trimmed copy of the v0.9.1 unit: same placeholders and a sample of its hardening lines.
    "systemd/rustunifimcp.service": (
        "[Unit]\nDescription=rustunifimcp\n\n[Service]\nType=simple\nUser=unifimcp\nGroup=unifimcp\n"
        "ExecStart=/usr/local/bin/rustunifimcp \\\n    --controllers-file /etc/unifimcp/controllers.json \\\n"
        "    --host @UNIFIMCP_BIND_HOST@ --port 30033 \\\n    --allowed-host @UNIFIMCP_ALLOWED_HOST@ \\\n"
        "    --allowed-origin @UNIFIMCP_ALLOWED_ORIGIN@\n"
        "UMask=0077\nProtectSystem=strict\nNoNewPrivileges=yes\nSystemCallErrorNumber=EPERM\n"
        "IPAddressDeny=any\nIPAddressAllow=localhost\n\n[Install]\nWantedBy=multi-user.target\n"),
    "systemd/rustunifimcp.sysusers": "u unifimcp - \"rustunifimcp service\" /var/lib/unifimcp /usr/sbin/nologin\n",
    "systemd/rustunifimcp.tmpfiles": "d /etc/unifimcp 0750 root unifimcp -\nd /var/lib/unifimcp 0700 unifimcp unifimcp -\n",
    "examples/controllers.example.json": '{"version":1,"devices":{}}\n',
}

READ_TOOLS = ["unifi_list_controllers", "unifi_list_sites", "unifi_list_resources", "unifi_get_resource",
              "unifi_search", "unifi_query_stats", "unifi_site_health_report", "unifi_topology_report",
              "unifi_traffic_flow_report", "unifi_client_troubleshoot", "unifimcp_status"]
OPS_TOOLS = ["unifi_device_action", "unifi_backup_action"]
CHANGE_SET_TOOLS = ["unifi_create_change_set", "unifi_stage_change", "unifi_diff_change_set",
                    "unifi_validate_change_set", "unifi_apply_change_set", "unifi_get_change_set",
                    "unifi_cancel_change_set"]
TOOLS_BY_MODE = {"read-only": READ_TOOLS + OPS_TOOLS, "lab": READ_TOOLS + OPS_TOOLS + CHANGE_SET_TOOLS}


def status_reply(lab_mode=False):
    """The `unifimcp_status` reply a diagnose check reads."""
    return {"server_version": VERSION, "lab_mode": lab_mode, "controllers": {"unifi": {"reachable": True,
            "controller_version": "10.5.67"}}}


def change_set_reply(change_set_id="cs-1", state="Staged", plan_digest="d" * 64, expires_at_unix=2000000000):
    """The `unifi_get_change_set` record the approve helper prints; `unifi_approve_change_set` echoes it as Approved."""
    return {"change_set_id": change_set_id, "state": state, "plan_digest": plan_digest,
            "expires_at_unix": expires_at_unix, "creator": "netclaw-agent", "preview": "example preview"}


def start_unifi_server(token="agent-secret", mode="read-only", change_sets=None):
    """Stand-in on 127.0.0.1 with the tool list for `mode`; the stand-in answers every tool by change_set_id,
    so `unifimcp_status` (no id) is served from the None key."""
    sets = {None: status_reply(mode == "lab")}
    sets.update({record["change_set_id"]: record for record in (change_sets or [])})
    server = px.start_mcp_server(token=token, server_version=VERSION, tools=TOOLS_BY_MODE[mode], change_sets=sets,
                                 change_set_tools={"unifi_get_change_set", "unifi_approve_change_set"})
    return server


def build_tarball(path, binary_text=FAKE_BINARY, extra=(), build_info=None):
    """Write the release tarball: `rustunifimcp`, `BUILD-INFO` (naming the binary's real hash unless
    `build_info` overrides it) and `packaging/` under one top directory."""
    if build_info is None:
        build_info = f"binary_sha256={hashlib.sha256(binary_text.encode()).hexdigest()}\n"
    members = [("rustunifimcp", binary_text.encode(), 0o755), ("BUILD-INFO", build_info.encode(), 0o644)]
    members += [(f"packaging/{name}", text.encode(), 0o644) for name, text in PACKAGING.items()]
    with tarfile.open(path, "w:gz") as tar:
        for name, data, mode in members:
            info = tarfile.TarInfo(f"{TOP}/{name}")
            info.size, info.mode = len(data), mode
            tar.addfile(info, io.BytesIO(data))
        for name, data in extra:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


class Case(px.Case):
    """A home, fake tools and a UniFi release; `publish` pins `servers.unifi` with the synthetic tarball's hash."""

    def publish(self, tarball_kwargs=None, pin_sha=None, published_sha=None):
        """(Re)build the fake UniFi release and pin file; the keyword arguments inject one fault."""
        tarball = self.release / ASSET
        build_tarball(tarball, **(tarball_kwargs or {}))
        real = px.sha256(tarball)
        (self.release / f"{ASSET}.sha256").write_text(f"{published_sha or real}  {ASSET}\n")
        (self.release / f"{ASSET}.cosign.bundle").write_text("{}")
        pins = json.loads(px.REAL_PINS.read_text())
        pins["servers"]["unifi"]["sha256"] = real if pin_sha is None else pin_sha
        self.pins.write_text(json.dumps(pins))
        return real

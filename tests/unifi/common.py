"""Shared helpers for the UniFi integration tests (spec 305). Stdlib only, no network.

Wraps spec 286's fakes (cosign, curl, uname, stand-in MCP server) from tests/proxmox/common.py;
only the UniFi tarball layout, pin entry and tool names live here.
"""
import hashlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Loaded under its own name: both directories have a `common` module.
_spec = importlib.util.spec_from_file_location("proxmox_common", ROOT / "tests" / "proxmox" / "common.py")
px = importlib.util.module_from_spec(_spec)
sys.modules["proxmox_common"] = px
_spec.loader.exec_module(px)

VERSION = "0.10.1"
ASSET = f"rustunifimcp_{VERSION}_amd64.tar.gz"
TOP = f"rustunifimcp_{VERSION}_amd64"
FAKE_BINARY = '#!/bin/sh\necho "rustunifimcp %s"\n' % VERSION
# Upstream ships a systemd unit template, sysusers and tmpfiles snippets and an example inventory.
UNIT_V091 = r"""[Unit]
Description=rustunifimcp — UniFi controller MCP server
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=unifimcp
Group=unifimcp
ExecStart=/usr/local/bin/rustunifimcp \
    --controllers-file /etc/unifimcp/controllers.json \
    --tokens-file /var/lib/unifimcp/tokens.json \
    --state-file /var/lib/unifimcp/changesets.json \
    --audit-hmac-key-file /var/lib/unifimcp/audit-hmac.key \
    --transport streamable-http \
    --host @UNIFIMCP_BIND_HOST@ --port 30033 \
    --allowed-host @UNIFIMCP_ALLOWED_HOST@ \
    --allowed-origin @UNIFIMCP_ALLOWED_ORIGIN@ \
    --tls-cert /etc/unifimcp/tls/fullchain.pem \
    --tls-key /etc/unifimcp/tls/privkey.pem \
    --audit-format json \
    --audit-log-file /var/lib/unifimcp/audit.jsonl \
    --audit-journald
Restart=on-failure
RestartSec=5
UMask=0077
EnvironmentFile=-/etc/unifimcp/secrets.env

# /etc/unifimcp stays read-only to the service. This is deliberate: it is what
# makes editing the inventory a root operation rather than something the server
# could be talked into. rust-junosmcp's add_device fails under the same sandbox,
# and keeping the sandbox narrow is the documented preference.
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
PrivateDevices=yes
NoNewPrivileges=yes
StateDirectory=unifimcp
StateDirectoryMode=0700
ReadWritePaths=/var/lib/unifimcp

# Seccomp filter and syscall restrictions
# 2026-09-05: LXC 623 outage — a denied syscall raised SIGSYS and killed the server
# mid-request (chown on approval write, kernel audit sig=31 syscall=92). mecmcp#351
# fixed the chown call in v0.23.1, but without SystemCallErrorNumber a denied syscall
# still kills the server. SystemCallErrorNumber=EPERM makes denials return an error
# instead of killing the process. An EPERM denial is silent at the systemd layer —
# the only place it can become visible is the application, which must not discard
# the errno (let _ = chown(...) is what hid it in mecmcp#351).
SystemCallFilter=@system-service
SystemCallFilter=~@privileged @obsolete @mount @swap @reboot @module
SystemCallErrorNumber=EPERM
SystemCallArchitectures=native

# Drop all capabilities
CapabilityBoundingSet=
AmbientCapabilities=

# Additional hardening
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectKernelLogs=yes
ProtectControlGroups=yes
ProtectClock=yes
ProtectHostname=yes
ProtectProc=invisible
ProcSubset=pid
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes
RemoveIPC=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
MemoryDenyWriteExecute=yes
LockPersonality=yes

# Network access control (allow all for UniFi API)
# NOTE: IPAddressAllow/IPAddressDeny are accepted by systemd and reported by
# `systemctl show`, but are NOT enforced in an unprivileged LXC — systemd cannot
# attach the cgroup BPF program there. Every guest in this fleet is one. The
# directives stay because they do enforce on a normal host or privileged
# container, but do not read them as active protection here. The installer
# probes real enforcement and prints ENFORCED / NOT ENFORCED / NO POLICY /
# UNKNOWN. See the operations doc, "Enforcing it where systemd cannot" (mecmcp#322).
IPAddressDeny=any
IPAddressAllow=localhost
IPAddressAllow=link-local
IPAddressAllow=192.168.0.0/16
IPAddressAllow=10.0.0.0/8
IPAddressAllow=172.16.0.0/12

TimeoutStopSec=45

[Install]
WantedBy=multi-user.target
"""
PACKAGING = {
    # The v0.9.1 unit verbatim (placeholders and all): tests compare the rendered units against it.
    "systemd/rustunifimcp.service": UNIT_V091,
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
TOOLS_BY_MODE = {"read-only": READ_TOOLS + OPS_TOOLS, "lab": READ_TOOLS + OPS_TOOLS + CHANGE_SET_TOOLS,
                 "lab-direct": READ_TOOLS + OPS_TOOLS + CHANGE_SET_TOOLS + ["unifi_client_action"]}


def status_reply(lab_mode=False):
    """The `unifimcp_status` reply a diagnose check reads, in the list shape v0.9.1 returns."""
    return {"server_version": VERSION, "lab_mode": lab_mode, "controllers": [{"name": "unifi", "reachable": True,
            "controller_version": "10.5.67"}], "controller_count": 1}


def change_set_reply(change_set_id="cs-1", state="Staged", plan_digest="d" * 64, expires_at_unix=2000000000):
    """The `unifi_get_change_set` record the approve helper prints; `unifi_approve_change_set` echoes it as Approved."""
    return {"change_set_id": change_set_id, "state": state, "plan_digest": plan_digest,
            "expires_at_unix": expires_at_unix, "creator": "netclaw-agent", "preview": "example preview"}


def start_unifi_server(token="agent-secret", mode="read-only", change_sets=None, server_version=VERSION):
    """Stand-in on 127.0.0.1 with the tool list for `mode`; the stand-in answers every tool by change_set_id,
    so `unifimcp_status` (no id) is served from the None key."""
    sets = {None: status_reply(mode.startswith("lab"))}
    sets.update({record["change_set_id"]: record for record in (change_sets or [])})
    server = px.start_mcp_server(token=token, server_version=server_version, tools=TOOLS_BY_MODE[mode], change_sets=sets,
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

    def unifi_root(self):
        return self.runtime / "unifi"


SCRIPT = ROOT / "scripts" / "integrations" / "unifi-enable.sh"
AGENT_TOKEN = "unifi_fake_agent_token_0123456789"
FAKE_SERVER = """#!/bin/sh
echo "$@" >> "$FAKE_LOG_DIR/server.log"
case "$1" in
  --version) echo "rustunifimcp ${FAKE_SERVER_VERSION:-0.10.1}";;
  token) echo "unifi_fake_agent_token_0123456789";;
esac
exit 0
"""
FAKE_SYSTEMCTL = '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\nexit 0\n'
# The key is a placeholder that looks like nothing real; the endpoint and CA are reserved example values.
BASE_ENV = {"UNIFI_ENDPOINT": "https://unifi.example.org", "UNIFI_API_KEY": "k3y-value-for-tests"}


class ScriptCase(Case):
    """A case with the pinned fake server installed, a fake `systemctl` and helpers to run unifi-enable.sh."""

    def setUp(self):
        super().setUp()
        self.publish(tarball_kwargs={"binary_text": FAKE_SERVER})
        self.assertEqual(self.call("extbin_install unifi").returncode, 0)
        px.executable(self.bin / "systemctl", FAKE_SYSTEMCTL)
        self.runtime.mkdir(exist_ok=True)

    def write_env(self, **values):
        merged = {**BASE_ENV, **values}
        (self.runtime / ".env").write_text("".join(f"{k}={v}\n" for k, v in merged.items() if v is not None))

    def run_script(self, *args, code=0, **env):
        done = subprocess.run([shutil.which("bash"), str(SCRIPT), *args], capture_output=True, text=True,
                              env=self.env(**env), timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def units(self):
        return list((self.home / ".config" / "systemd" / "user").glob("*unifi*.service"))

    def fake_tokens_file(self):
        """The fake server binary mints nothing; stand in for the file the real one writes (0600)."""
        (self.unifi_root() / "tokens.json").write_text('{"version":1,"tokens":[]}')
        (self.unifi_root() / "tokens.json").chmod(0o600)

    def server_log(self):
        log = self.logs / "server.log"
        return log.read_text() if log.exists() else ""

    def token_calls(self, verb):
        """The argv of every `token <verb>` call as a dict of flag -> value."""
        calls = [line.split() for line in self.server_log().splitlines() if line.startswith(f"token {verb} ")]
        return [{flag: argv[i + 1] for i, flag in enumerate(argv) if flag.startswith("--") and i + 1 < len(argv)}
                for argv in calls]

    def active_systemctl(self):
        """A fake manager that reports the unit active, so reload paths run."""
        px.executable(self.bin / "systemctl", '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\n'
                      '[ "$2" = is-active ] && echo active\nexit 0\n')

    def systemctl_log(self):
        return (self.logs / "systemctl.log").read_text()

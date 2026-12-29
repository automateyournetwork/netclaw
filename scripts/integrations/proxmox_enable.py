#!/usr/bin/env python3
"""Configure and run the pinned rust-proxmoxmcp as a `systemd --user` service (spec 286, read-only and lab modes).

    enable | disable | configure | start | stop | restart | status | diagnose [--live] | remove [--purge]
    migrate-system | migrate-user        two-person needs the system unit under the `proxmoxmcp` user (needs sudo)

Reads `<runtime-home>/.env`; never installs software. Exit codes: 0 ok, 2 usage/configuration error,
3 version gate refused, 4 service manager unavailable, 5 diagnose failure, 6 two-person without the system form.
Lab mode (`--lab-mode`) waives two-person approval only and lifts no guest protection; it needs
a server >= 1.1.0; PROXMOX_AGENT_GUESTS optionally narrows the guests (default all). PROXMOX_ALLOW_DIRECT_COMMIT=true (lab and
two-person only) adds --allow-direct-commit and the direct tools to the agent token. Stdlib only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

UNIT = "netclaw-proxmox-mcp.service"
AGENT = "netclaw-agent"
DEFAULT_PORT = "30031"
WSL_FIX = ("systemd --user is not available. On WSL2 add `[boot]` and `systemd=true` to /etc/wsl.conf, run "
           "`wsl --shutdown`, reopen the shell, then `loginctl enable-linger $USER` so the service survives logout.")
SYSUNIT = "rust-proxmoxmcp.service"
SERVICE_USER = "proxmoxmcp"
SYS_BIN, SYS_ETC, SYS_LIB = "/usr/local/bin/rust-proxmoxmcp", "/etc/proxmoxmcp", "/var/lib/proxmoxmcp"
SYS_UNIT = f"/etc/systemd/system/{SYSUNIT}"
SYS_DROPIN = f"{SYS_UNIT}.d/netclaw.conf"
SYSROOT = os.environ.get("PROXMOX_SYSTEM_ROOT", "")  # test seam: re-roots the reads of system paths
FORBIDDEN_FLAGS = ("--lab-mode", "--protectedtag", "--allow-direct-commit", "--allowed-host", "--allowed-origin")
# Lab agent token: the server refuses `*` mixed with names, so the 36 read tools are listed (KNOWN_TOOLS minus WRITE_TOOLS in
# 1.1.0; a server upgrade that adds a read tool needs this list bumped), plus the change-set lifecycle and the concrete tool
# each plan/apply operation authorises against (rust-proxmoxmcp 1.1.0 tool_for_op, tool_for_ha_op, tool_for_firewall_op).
# No approve_* and no direct-commit tool.
READ_TOOLS = (
    "get_cluster_firewall_options get_cluster_firewall_rules get_cluster_status get_container_config get_container_ip "
    "get_containers get_firewall_change_set get_firewall_ipset_entries get_firewall_security_group_rules "
    "get_guest_firewall_ipset_entries get_guest_firewall_options get_guest_firewall_rules get_guest_status get_ha_rule "
    "get_ha_rule_change_set get_node_firewall_options get_node_firewall_rules get_node_status get_node_updates get_nodes "
    "get_proxmox_change_set get_storage get_task_status get_vm_config get_vms list_backups list_firewall_aliases "
    "list_firewall_ipsets list_firewall_security_groups list_guest_firewall_aliases list_guest_firewall_ipsets list_ha_rules "
    "list_isos list_snapshots list_tasks list_templates").split()
LIFECYCLE_TOOLS = (
    "plan_proxmox_destroy get_proxmox_change_set apply_proxmox_change_set plan_restore_new_vmid apply_restore_new_vmid "
    "plan_firewall_change get_firewall_change_set apply_firewall_change plan_ha_rule_change get_ha_rule_change_set "
    "apply_ha_rule_change").split()
OPERATION_TOOLS = (
    "delete_vm delete_container delete_snapshot rollback_snapshot delete_backup delete_iso restore_backup migrate_vm "
    "migrate_container update_vm_config restore_backup_new_vmid create_ha_rule update_ha_rule delete_ha_rule "
    "create_firewall_rule update_firewall_rule delete_firewall_rule create_firewall_group delete_firewall_group "
    "create_firewall_group_rule update_firewall_group_rule delete_firewall_group_rule create_firewall_ipset "
    "delete_firewall_ipset create_firewall_ipset_entry update_firewall_ipset_entry delete_firewall_ipset_entry "
    "create_firewall_alias update_firewall_alias delete_firewall_alias update_firewall_options").split()
LAB_TOOLS = list(dict.fromkeys([*READ_TOOLS, *LIFECYCLE_TOOLS, *OPERATION_TOOLS]))
# Direct-commit tools (data-model.md): the first 12 are refused by the server without --allow-direct-commit (rust-proxmoxmcp 1.1.0
# gate_direct_commit); start_*, create_snapshot and download_iso are not gated by the server, NetClaw holds them behind the same switch.
DIRECT_TOOLS = (
    "stop_vm shutdown_vm reset_vm stop_container restart_container stop_task update_container_resources clone_vm create_vm "
    "create_container resize_disk create_backup start_vm start_container create_snapshot download_iso").split()
DIRECT_FLAG = "--allow-direct-commit"
SELECTOR_RE = re.compile(r"^(vmid:\d+(-\d+)?|(tag|pool|node):[A-Za-z0-9_][A-Za-z0-9_.+-]*|type:(qemu|lxc))$")
VERSION_RE = re.compile(r"\b(\d+)\.(\d+)\.(\d+)\b")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class Refused(Exception):
    """A refusal with its exit code and the fix."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def _env_tool():
    spec = importlib.util.spec_from_file_location("write_env", Path(__file__).resolve().parents[1] / "write-env.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WRITE_ENV = _env_tool()


def runtime_home() -> str:
    """The active runtime's home (OpenClaw or Hermes) from the same resolver install.sh uses (scripts/runtime-selection.py)."""
    spec = importlib.util.spec_from_file_location("runtime_selection", Path(__file__).resolve().parents[1] / "runtime-selection.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.resolve()["home"]
    except Exception:
        raise Refused("cannot resolve the NetClaw runtime home (runtime descriptor invalid); set RUNTIME_HOME explicitly") from None


class Paths:
    def __init__(self):
        self.home = Path(os.environ.get("RUNTIME_HOME") or runtime_home())
        self.root = self.home / "proxmox"
        self.env = self.home / ".env"
        self.clusters, self.tokens = self.root / "clusters.json", self.root / "tokens.json"
        self.state, self.audit = self.root / "changeset-state.json", self.root / "audit.jsonl"
        self.secrets = self.root / "secrets"
        self.unit = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / UNIT


def read_env(paths: Paths) -> dict:
    return WRITE_ENV.values(paths.env.read_text()) if paths.env.is_file() else {}


def check_clusters_file(path: str) -> list:
    """Apply the single-cluster rules to every cluster of an operator file; return the cluster names."""
    try:
        devices = json.loads(Path(path).read_text())["devices"]
        assert isinstance(devices, dict) and devices
    except (OSError, ValueError, KeyError, AssertionError):
        raise Refused(f"PROXMOX_CLUSTERS_FILE {path} is not a clusters file with a non-empty `devices` object") from None
    for name, entry in devices.items():
        entry = entry if isinstance(entry, dict) else {}
        if str(entry.get("token_id", "")).lower().startswith("root@pam"):
            raise Refused(f"cluster {name}: token_id is a root@pam token; use a least-privilege API token")
        if not str(entry.get("endpoint", "")).startswith("https://"):
            raise Refused(f"cluster {name}: endpoint must be an https:// URL (there is no skip-verify option)")
        if "token_secret" in entry or not (entry.get("token_secret_file") or entry.get("token_secret_env")):
            raise Refused(f"cluster {name}: the API secret must come from token_secret_file or token_secret_env, never inline")
        if entry.get("ca_pem_path") and not Path(entry["ca_pem_path"]).is_file():
            raise Refused(f"cluster {name}: ca_pem_path {entry['ca_pem_path']} does not exist")
    return list(devices)


def check_guests(value: str) -> str:
    """Validate PROXMOX_AGENT_GUESTS (server selector grammar) and return it normalised; empty means every guest (`*`)."""
    terms = [term.strip() for term in value.split(",") if term.strip()] or ["*"]
    for term in terms:
        if term == "*":
            continue
        low_high = re.match(r"^vmid:(\d+)-(\d+)$", term)
        if not SELECTOR_RE.match(term) or (low_high and int(low_high[1]) > int(low_high[2])):
            raise Refused(f"PROXMOX_AGENT_GUESTS term {term!r} is not a valid selector (vmid:N, vmid:A-B, tag:X, pool:X, node:X, type:qemu|lxc)")
    return ",".join(terms)


def min_write_version() -> tuple:
    """The lowest server version allowed to write, from the pin file (data-model.md `minWriteVersion`)."""
    pins = Path(os.environ.get("NETCLAW_EXTBIN_PINS") or Path(__file__).resolve().parents[2] / "config" / "external-binaries.json")
    try:
        found = VERSION_RE.search(json.loads(pins.read_text())["servers"]["proxmox"]["minWriteVersion"])
    except (OSError, ValueError, KeyError):
        found = None
    return tuple(int(n) for n in found.groups()) if found else (1, 1, 0)


def note_direct(cfg: dict) -> None:
    if cfg["direct_ignored"]:
        print("note: PROXMOX_ALLOW_DIRECT_COMMIT is ignored in read-only mode", file=sys.stderr)


def check_write_version(server: str) -> None:
    """Refuse (exit 3) unless the server binary reports at least the minimum write version; unparseable fails closed."""
    needed = ".".join(map(str, min_write_version()))
    try:
        done = subprocess.run([server, "--version"], capture_output=True, text=True)
    except OSError as err:
        raise Refused(f"cannot run {server or 'the configured server'} ({err.strerror}); "
                      "reinstall with `install.sh --add proxmox` and run `proxmox-enable.sh configure`", 3) from None
    found = VERSION_RE.search(done.stdout)
    if done.returncode or not found or tuple(int(n) for n in found.groups()) < min_write_version():
        raise Refused(f"write modes need rust-proxmoxmcp >= {needed}; {server} reports {done.stdout.strip() or 'no version'}. "
                      f"Reads still work; upgrade the pin or set PROXMOX_WRITE_MODE=read-only", 3)


def settings(paths: Paths, system: bool = False, migrating: bool = False) -> dict:
    """Validate `.env` and return the effective settings; refuses before anything is written.

    `system`: the system form is installed (two-person only); `migrating`: migrate-system reads the secret one last time."""
    env = read_env(paths)
    approvers = sorted(key for key in env if key.startswith("PROXMOX_APPROVER"))
    if approvers:
        raise Refused(f"{', '.join(approvers)} in .env: approver credentials never belong in the agent's environment; remove them")
    mode = env.get("PROXMOX_WRITE_MODE") or "read-only"
    if mode == "two-person" and not (system or migrating):
        raise Refused("two-person mode needs the system unit under the proxmoxmcp user; run `proxmox-enable.sh migrate-system` (needs sudo)", 6)
    if mode not in ("read-only", "lab", "two-person"):
        raise Refused(f"PROXMOX_WRITE_MODE={mode} is not supported in this build; use read-only, lab or two-person")
    if system and mode != "two-person":
        raise Refused(f"the system form is installed but PROXMOX_WRITE_MODE={mode}; run `proxmox-enable.sh migrate-user` (needs sudo)")
    sysform = system or migrating
    if sysform and env.get("PROXMOX_TOKEN_SECRET") and not migrating:
        raise Refused("PROXMOX_TOKEN_SECRET is set in .env: the agent could call Proxmox directly and bypass two-person approval; "
                      "blank it (the secret lives in /etc/proxmoxmcp/secrets)")
    guests = check_guests(env.get("PROXMOX_AGENT_GUESTS", "")) if mode != "read-only" else ""
    wanted_direct = (env.get("PROXMOX_ALLOW_DIRECT_COMMIT") or "false").lower()
    if wanted_direct not in ("true", "false"):
        raise Refused("PROXMOX_ALLOW_DIRECT_COMMIT must be true or false")
    direct = wanted_direct == "true" and mode != "read-only"
    port = env.get("PROXMOX_MCP_PORT") or DEFAULT_PORT
    if not (port.isdigit() and 1024 <= int(port) <= 65535):
        raise Refused(f"PROXMOX_MCP_PORT={port!r} must be 1024-65535")
    if re.search(r"\s", str(paths.root)):
        raise Refused("the runtime home path must not contain whitespace")
    found = {"env": env, "mode": mode, "guests": guests, "direct": direct, "direct_ignored": wanted_direct == "true" and not direct, "port": port, "clusters_file": env.get("PROXMOX_CLUSTERS_FILE") or ""}
    if found["clusters_file"]:
        if sysform:
            raise Refused("PROXMOX_CLUSTERS_FILE is not supported with two-person in this build; keep the clusters in /etc/proxmoxmcp/clusters.json yourself")
        if not Path(found["clusters_file"]).is_file():
            raise Refused(f"PROXMOX_CLUSTERS_FILE {found['clusters_file']} does not exist")
        found["clusters"] = check_clusters_file(found["clusters_file"])
        return found
    name = env.get("PROXMOX_CLUSTER_NAME") or "pve"
    endpoint, token_id, secret = (env.get(k, "") for k in ("PROXMOX_ENDPOINT", "PROXMOX_TOKEN_ID", "PROXMOX_TOKEN_SECRET"))
    needed = (("PROXMOX_ENDPOINT", endpoint), ("PROXMOX_TOKEN_ID", token_id), ("PROXMOX_TOKEN_SECRET", secret))
    missing = [k for k, v in needed if not v and not (system and k == "PROXMOX_TOKEN_SECRET")]
    if missing:
        raise Refused(f"set {', '.join(missing)} in {paths.env} (or PROXMOX_CLUSTERS_FILE)")
    if not NAME_RE.match(name):
        raise Refused("PROXMOX_CLUSTER_NAME may use letters, digits, '.', '_' and '-' only")
    if not endpoint.startswith("https://"):
        raise Refused("PROXMOX_ENDPOINT must be an https:// URL (there is no skip-verify option)")
    if token_id.lower().startswith("root@pam"):
        raise Refused("PROXMOX_TOKEN_ID is a root@pam token; create a least-privilege API token instead (docs/PROXMOX.md)")
    ca = env.get("PROXMOX_CA_PATH", "")
    if ca and not Path(ca).is_file():
        raise Refused(f"PROXMOX_CA_PATH {ca} does not exist")
    try:
        vmids = [int(v) for v in env.get("PROXMOX_PROTECTED_VMIDS", "").split(",") if v.strip()]
    except ValueError:
        raise Refused("PROXMOX_PROTECTED_VMIDS must be comma-separated integers") from None
    tags = ["protected"] + [t.strip() for t in env.get("PROXMOX_PROTECTED_TAGS", "").split(",") if t.strip() and t.strip() != "protected"]
    entry = {"endpoint": endpoint, "token_id": token_id, "token_secret_file": f"{SYS_ETC}/secrets/{name}.token" if sysform else str(paths.secrets / f"{name}.token"),
             "protected_vmids": vmids, "protected_tags": tags}
    if ca:
        entry["ca_pem_path"] = ca
    return {**found, "clusters": [name], "name": name, "secret": secret, "entry": entry}


def binary(paths: Paths, env: dict) -> str:
    chosen = env.get("PROXMOX_MCP_BIN") or str(paths.root / "bin" / "current")
    if not (Path(chosen).is_file() and os.access(chosen, os.X_OK)):
        raise Refused(f"the Proxmox server binary is missing at {chosen}; run the installer component `proxmox` first")
    return chosen


def systemctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    done = subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)
    if check and done.returncode:
        raise Refused(f"systemctl --user {' '.join(args)} failed: {(done.stderr or done.stdout).strip()}", 5)
    return done


def is_active() -> bool:
    return shutil.which("systemctl") is not None and systemctl("is-active", UNIT, check=False).stdout.strip() == "active"


def require_manager() -> None:
    if not shutil.which("systemctl") or subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).returncode:
        raise Refused(WSL_FIX, 4)
    linger = subprocess.run(["loginctl", "show-user", os.environ.get("USER", ""), "-p", "Linger", "--value"],
                            capture_output=True, text=True) if shutil.which("loginctl") else None
    if linger and linger.stdout.strip() == "no":
        print("note: lingering is off, so the service stops at logout; run `loginctl enable-linger $USER`", file=sys.stderr)


def render_unit(paths: Paths, cfg: dict, server: str) -> str:
    lab = cfg["mode"] == "lab"
    clusters = cfg["clusters_file"] or str(paths.clusters)
    flags = (f"--clusters-file {clusters} --tokens-file {paths.tokens} --state-file {paths.state} "
             f"--transport streamable-http --host 127.0.0.1 --port {cfg['port']} "
             f"--audit-format json --audit-log-file {paths.audit}" + (" --lab-mode" if lab else "") + (f" {DIRECT_FLAG}" if cfg["direct"] else ""))
    return f"""[Unit]
Description=NetClaw Proxmox VE MCP (rust-proxmoxmcp, {cfg["mode"]})
After=network-online.target

[Service]
ExecStart={server} {flags}
Restart=on-failure
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
MemoryDenyWriteExecute=yes
LockPersonality=yes
SystemCallFilter=@system-service
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes

[Install]
WantedBy=default.target
"""


def server_cli(server: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([server, "token", *args], capture_output=True, text=True)


def has_agent_token(tokens: Path) -> bool:
    return tokens.is_file() and any(t.get("name") == AGENT for t in json.loads(tokens.read_text()).get("tokens", []))


def mint_agent_token(paths: Paths, cfg: dict, server: str, tokens: str = "", exists: bool | None = None, cli=None) -> None:
    """Create the agent token read-only, then scope it to the mode (set-scopes); its secret goes to .env, never argv.

    The system form passes its own `tokens` path, `exists` and a `cli` that runs the server as the service user."""
    base = ["--tokens-file", tokens or str(paths.tokens), "--name", AGENT]
    exists = has_agent_token(paths.tokens) if exists is None else exists
    run = cli or (lambda *args: server_cli(server, *args))
    if not exists:
        done = run("add", *base, "--devices", "*", "--tools", "*", "--guests", "*", "--actions", "read", "--actor-type", "agent")
    elif not cfg["env"].get("PROXMOX_MCP_TOKEN"):
        done = run("rotate", *base)
    else:
        done = None
    if done is not None:
        lines = done.stdout.split()
        if done.returncode or not lines:
            raise Refused(f"minting the agent token failed: {done.stderr.strip()[:300]}", 5)
        WRITE_ENV.update(paths.env, "PROXMOX_MCP_TOKEN", lines[-1])
    writes = cfg["mode"] != "read-only"
    scoped = run("set-scopes", *base, "--tools", ",".join(LAB_TOOLS + (DIRECT_TOOLS if cfg["direct"] else [])) if writes else "*", "--guests", cfg["guests"] if writes else "*",
                        "--actions", "read,low,destructive" if writes else "read", "--yes")
    if scoped.returncode:
        raise Refused(f"scoping the agent token for {cfg['mode']} mode failed: {scoped.stderr.strip()[:300]}", 5)


def configure(paths: Paths) -> None:
    cfg = settings(paths)
    note_direct(cfg)
    server = binary(paths, cfg["env"])
    if cfg["mode"] == "lab":
        check_write_version(server)
    require_manager()
    paths.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    paths.root.chmod(0o700)
    clusters_changed = False
    if not cfg["clusters_file"]:
        paths.secrets.mkdir(mode=0o700, exist_ok=True)
        paths.secrets.chmod(0o700)
        WRITE_ENV.write_private(paths.secrets / f"{cfg['name']}.token", cfg["secret"] + "\n")
        wanted_clusters = json.dumps({"version": 1, "devices": {cfg["name"]: cfg["entry"]}}, indent=2) + "\n"
        # SIGHUP re-reads clusters.json, but rust-proxmoxmcp <= 1.1.1 keeps enforcing the startup protection pins and tags
        clusters_changed = not paths.clusters.is_file() or paths.clusters.read_text() != wanted_clusters
        WRITE_ENV.write_private(paths.clusters, wanted_clusters)
    mint_agent_token(paths, cfg, server)
    if is_active():  # the server keeps its token store in memory until it is signalled
        systemctl("kill", "-s", "HUP", UNIT)
    if not cfg["env"].get("PROXMOX_MCP_PORT"):
        WRITE_ENV.update(paths.env, "PROXMOX_MCP_PORT", cfg["port"])
    paths.unit.parent.mkdir(parents=True, exist_ok=True)
    wanted_unit = render_unit(paths, cfg, server)
    changed = not paths.unit.is_file() or paths.unit.read_text() != wanted_unit
    paths.unit.write_text(wanted_unit)
    systemctl("daemon-reload")
    if (changed or clusters_changed) and is_active():  # a flag that left the unit, or a new pin, must reach the running process
        systemctl("try-restart", UNIT)
    print(f"configured {cfg['mode']} Proxmox MCP on 127.0.0.1:{cfg['port']} ({paths.unit})")


def need_unit(paths: Paths) -> None:
    require_manager()
    if not paths.unit.is_file():
        raise Refused(f"{paths.unit} is missing; run `proxmox-enable.sh configure` first")


def unit_server(unit: str) -> str:
    """The executable the rendered unit's ExecStart runs (what systemd will really start), or empty."""
    found = re.search(r"^ExecStart=(\S+)", unit, re.M)
    return found[1] if found else ""


def gate_start(paths: Paths) -> None:
    """Before start/restart: a lab-mode unit needs a write-capable server, judged on the unit's own ExecStart path."""
    unit = paths.unit.read_text()
    if "--lab-mode" in unit:
        check_write_version(unit_server(unit))


def live_command_line(pid: str | None = None) -> list:
    """Arguments of the running service's main process (from /proc), empty when it is not running.

    `pid` is the system unit's MainPID when the caller already has it; without it the user unit is asked."""
    if pid is None:
        shown = systemctl("show", "-p", "MainPID", UNIT, check=False).stdout.strip() if shutil.which("systemctl") else ""
        pid = shown.partition("=")[2]
    try:
        return Path(f"/proc/{int(pid)}/cmdline").read_bytes().decode(errors="replace").split("\0") if int(pid) > 0 else []
    except (ValueError, OSError):
        return []


def direct_state(env: dict) -> str:
    on = (env.get("PROXMOX_ALLOW_DIRECT_COMMIT") or "").lower() == "true" and (env.get("PROXMOX_WRITE_MODE") or "read-only") != "read-only"
    return "on" if on else "off"


def running_misses(running: list, required: tuple) -> list:
    """A running process (empty means not running: nothing to compare) must carry every flag the unit and settings require."""
    return [f"restart needed: the running server lacks {flag} that the unit and .env require; run `proxmox-enable.sh restart`"
            for flag in required if running and flag not in running]


def status(paths: Paths) -> None:
    env = read_env(paths)
    active = systemctl("is-active", UNIT, check=False).stdout.strip() if shutil.which("systemctl") else "no service manager"
    version = ""
    try:
        version = subprocess.run([binary(paths, env), "--version"], capture_output=True, text=True).stdout.strip()
    except Refused as why:
        version = str(why)
    print(f"unit: {active or 'unknown'}\nversion: {version}\nmode: {env.get('PROXMOX_WRITE_MODE') or 'read-only'}\n"
          f"direct-commit: {direct_state(env)}\nlisten: 127.0.0.1:{env.get('PROXMOX_MCP_PORT') or DEFAULT_PORT}")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow a redirect: it would re-send the bearer token, and a loopback MCP endpoint has no use for one."""

    def redirect_request(self, *args, **kwargs):
        return None  # urllib then raises the 3xx as an HTTPError


def mcp(url: str, token: str, body: dict, session: str = "") -> tuple[dict, str]:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if session:
        headers["mcp-session-id"] = session
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect)
    with opener.open(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=15) as reply:
        text, sid = reply.read().decode(), reply.headers.get("mcp-session-id", "")
    # SSE replies may open with an empty priming event; the answer is the first non-empty data line.
    data = [line[5:].strip() for line in text.splitlines() if line.startswith("data:") and line[5:].strip()]
    return (json.loads(data[0] if data else text) if (data or text.strip()) else {}), sid


def live(paths: Paths, env: dict, clusters: list, problems: list, lab: bool = False, direct: bool = False) -> None:
    token, url = env.get("PROXMOX_MCP_TOKEN", ""), f"http://127.0.0.1:{env.get('PROXMOX_MCP_PORT') or DEFAULT_PORT}/mcp"
    if not token:
        return problems.append("PROXMOX_MCP_TOKEN is empty in .env")
    try:
        init, session = mcp(url, token, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "netclaw-diagnose", "version": "1"}}})
        mcp(url, token, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
        tools, _ = mcp(url, token, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
    except urllib.error.HTTPError as err:
        return problems.append("HALT: the server rejected the agent token (401); re-run configure" if err.code == 401 else f"HALT: server answered HTTP {err.code}")
    except (OSError, ValueError) as err:
        return problems.append(f"HALT: cannot reach {url}: {err}")
    names = [t.get("name", "") for t in tools.get("result", {}).get("tools", [])]
    version = init.get("result", {}).get("serverInfo", {}).get("version", "?")
    print(f"live: {version} answered, {len(names)} tools")
    found = VERSION_RE.search(str(version))
    if lab and (not found or tuple(int(n) for n in found.groups()) < min_write_version()):
        raise Refused(f"HALT: the running server reports version {version}; lab mode needs >= {'.'.join(map(str, min_write_version()))}", 3)
    if not names:
        problems.append("tools/list returned no tools")
    if any(n.startswith("approve_") for n in names):
        problems.append("the agent token can see an approve_* tool")
    missing = [n for n in LIFECYCLE_TOOLS if n not in names] if lab else []
    if missing:
        problems.append(f"lab mode: the agent token cannot see {', '.join(missing)}")
    if lab:
        missing_direct = [n for n in DIRECT_TOOLS if n not in names] if direct else []
        if missing_direct:
            problems.append(f"direct-commit is on but the agent token cannot see {', '.join(missing_direct)}")
        if not direct and any(n in names for n in DIRECT_TOOLS):
            problems.append("direct-commit is off but the agent token can see a direct-commit tool: " + ", ".join(n for n in DIRECT_TOOLS if n in names))
    for number, cluster in enumerate(clusters, start=3):
        try:
            reply, _ = mcp(url, token, {"jsonrpc": "2.0", "id": number, "method": "tools/call", "params": {
                "name": "get_cluster_status", "arguments": {"cluster": cluster}}}, session)
        except (OSError, ValueError) as err:
            problems.append(f"HALT: cluster {cluster}: get_cluster_status failed: {err}")
            continue
        result = reply.get("result", {})
        if reply.get("error") or result.get("isError"):
            detail = str(reply.get("error") or [c.get("text", "") for c in result.get("content", [])])[:200]
            problems.append(f"HALT: cluster {cluster} did not answer get_cluster_status: {detail}")
        else:
            print(f"live: cluster {cluster} answered")


def diagnose(paths: Paths, with_live: bool) -> None:
    problems: list[str] = []
    try:
        cfg = settings(paths)
    except Refused as why:
        raise Refused(str(why), 5) from None
    files = [paths.tokens]
    if not cfg["clusters_file"]:
        files += [paths.clusters, paths.secrets / f"{cfg['name']}.token"]
    for path in files:
        if not path.is_file():
            problems.append(f"{path} is missing")
        elif path.stat().st_mode & 0o077:
            problems.append(f"{path} is not private (mode {oct(path.stat().st_mode & 0o777)})")
    for path in (paths.root, paths.secrets):
        if path.is_dir() and path.stat().st_mode & 0o077:
            problems.append(f"{path} is not private (mode {oct(path.stat().st_mode & 0o777)})")
    lab = cfg["mode"] == "lab"
    unit = paths.unit.read_text() if paths.unit.is_file() else ""
    if lab:
        check_write_version(unit_server(unit) or binary(paths, cfg["env"]))
    if not unit:
        problems.append(f"{paths.unit} is missing")
    allowed = (("--lab-mode",) if lab else ()) + ((DIRECT_FLAG,) if cfg["direct"] else ())
    problems += [f"unit contains {flag}" for flag in FORBIDDEN_FLAGS if flag in unit and flag not in allowed]
    if lab and unit and "--lab-mode" not in unit:
        problems.append("lab mode is set but the unit has no --lab-mode; re-run configure")
    if cfg["direct"] and unit and DIRECT_FLAG not in unit:
        problems.append(f"PROXMOX_ALLOW_DIRECT_COMMIT=true but the unit has no {DIRECT_FLAG}; re-run configure")
    running = live_command_line()
    problems += [f"the running server has {flag} on its command line" for flag in FORBIDDEN_FLAGS if flag in running and flag not in allowed]
    problems += running_misses(running, allowed)
    if "--host 127.0.0.1" not in unit and unit:
        problems.append("unit is not bound to 127.0.0.1")
    if not (paths.root / "bin" / "installed.json").is_file() and not cfg["env"].get("PROXMOX_MCP_BIN"):
        problems.append("bin/installed.json is missing (the pinned install was not recorded)")
    try:
        done = subprocess.run([binary(paths, cfg["env"]), "--version"], capture_output=True, text=True)
        if done.returncode:
            problems.append("the server binary does not run")
    except Refused as why:
        problems.append(str(why))
    if not cfg["env"].get("PROXMOX_MCP_TOKEN"):
        problems.append("PROXMOX_MCP_TOKEN is empty in .env")
    if with_live:
        live(paths, cfg["env"], cfg["clusters"], problems, lab, cfg["direct"])
    if problems:
        raise Refused("diagnose failed:\n  " + "\n  ".join(problems), 5)
    print("diagnose ok")


def remove(paths: Paths, purge: bool) -> None:
    if shutil.which("systemctl"):
        for verb in ("stop", "disable"):
            systemctl(verb, UNIT, check=False)
    paths.unit.unlink(missing_ok=True)
    if shutil.which("systemctl"):
        systemctl("daemon-reload", check=False)
    helper = Path(__file__).resolve().parents[1] / "lib" / "external-binary.sh"
    done = subprocess.run(["bash", "-c", 'source "$1"; extbin_remove proxmox', "_", str(helper)], capture_output=True, text=True,
                          env={**os.environ, "RUNTIME_HOME": str(paths.home)})
    if done.returncode:
        raise Refused(f"removing the binary failed: {done.stderr.strip()[:300]}", 5)
    if purge:
        shutil.rmtree(paths.root, ignore_errors=True)
        print("purged; PROXMOX_* values in .env are left for you to remove")
    else:
        print(f"removed the unit and binary; config and credentials kept in {paths.root} (--purge deletes them)")


def sys_path(path: str) -> Path:
    return Path(SYSROOT + path)


def system_installed() -> bool:
    return sys_path(SYS_UNIT).is_file()


def sudo(*argv: str, user: str = "", stdin: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """One privileged command (PROXMOX_SUDO overrides `sudo`); a secret only ever travels on stdin, never argv."""
    prefix = shlex.split(os.environ.get("PROXMOX_SUDO") or "sudo")
    done = subprocess.run([*prefix, *(["-u", user] if user else []), *argv], input=stdin, capture_output=True, text=True)
    if check and done.returncode:
        raise Refused(f"sudo {' '.join(argv[:2])} failed: {(done.stderr or done.stdout).strip()[:300]}", 5)
    return done


def put(dest: str, text: str, mode: str = "0600", owner: str = SERVICE_USER) -> None:
    """Create `dest` with its final owner and mode, then fill it; the content goes through tee's stdin."""
    sudo("install", "-m", mode, "-o", owner, "-g", owner, "/dev/null", dest)
    sudo("tee", dest, stdin=text)


def service_cli(*args: str) -> subprocess.CompletedProcess:
    return sudo(SYS_BIN, "token", *args, user=SERVICE_USER, check=False)


def begin_sudo() -> None:
    first = shlex.split(os.environ.get("PROXMOX_SUDO") or "sudo")[0]
    if not shutil.which(first) or not shutil.which("systemctl"):
        raise Refused("the system form needs sudo and systemd", 4)
    print("sudo is needed once for the system form; you may be asked for your password")
    sudo("-v")


def render_dropin(cfg: dict) -> str:
    """NetClaw's flags for the system unit: loopback HTTP, no --lab-mode, no --protectedtag; --allow-direct-commit only when set."""
    flags = (f"--clusters-file {SYS_ETC}/clusters.json --tokens-file {SYS_LIB}/tokens.json --state-file {SYS_LIB}/changeset-state.json "
             f"--transport streamable-http --host 127.0.0.1 --port {cfg['port']} "
             f"--audit-format json --audit-log-file {SYS_LIB}/audit.jsonl" + (f" {DIRECT_FLAG}" if cfg["direct"] else ""))
    return f"[Service]\nExecStart=\nExecStart={SYS_BIN} {flags}\n"


def migrate_system(paths: Paths) -> None:
    """Move the service to a system unit under `proxmoxmcp` (research D4); safe to re-run until it succeeds."""
    cfg = settings(paths, migrating=True)
    if cfg["mode"] != "two-person":
        raise Refused("set PROXMOX_WRITE_MODE=two-person in .env before migrate-system")
    server = str(Path(binary(paths, cfg["env"])).resolve())
    check_write_version(server)
    packaging = Path(server).parent / "packaging" / "systemd"
    parts = {kind: packaging / f"rust-proxmoxmcp.{kind}" for kind in ("sysusers", "tmpfiles", "service")}
    absent = [str(part) for part in parts.values() if not part.is_file()]
    if absent:
        raise Refused(f"the verified tarball's packaging files are missing ({', '.join(absent)}); reinstall with `install.sh --add proxmox`", 5)
    begin_sudo()
    if shutil.which("systemctl"):  # the user unit holds the same port
        systemctl("stop", UNIT, check=False)
    sudo("systemd-sysusers", str(parts["sysusers"]))
    sudo("systemd-tmpfiles", "--create", str(parts["tmpfiles"]))
    sudo("install", "-m", "0755", "-o", "root", "-g", "root", "-D", server, SYS_BIN)
    ca = cfg["entry"].get("ca_pem_path")
    if ca:  # a public CA certificate: root-owned and world-readable, in a place ProtectHome=yes does not hide
        sudo("install", "-m", "0644", "-o", "root", "-g", "root", ca, f"{SYS_ETC}/ca.pem")
        cfg["entry"]["ca_pem_path"] = f"{SYS_ETC}/ca.pem"
    put(f"{SYS_ETC}/clusters.json", json.dumps({"version": 1, "devices": {cfg["name"]: cfg["entry"]}}, indent=2) + "\n")
    put(f"{SYS_ETC}/secrets/{cfg['name']}.token", cfg["secret"] + "\n")
    # the user-unit token store and change-set state were writable by the agent's account (a planted human token would
    # approve its plans), so the system form starts both fresh; only the audit log comes across
    had_token = sudo("test", "-f", f"{SYS_LIB}/tokens.json", check=False).returncode == 0
    if paths.audit.is_file():
        sudo("install", "-m", "0600", "-o", SERVICE_USER, "-g", SERVICE_USER, str(paths.audit), f"{SYS_LIB}/audit.jsonl")
    mint_agent_token(paths, cfg, SYS_BIN, f"{SYS_LIB}/tokens.json", had_token, service_cli)
    if not cfg["env"].get("PROXMOX_MCP_PORT"):
        WRITE_ENV.update(paths.env, "PROXMOX_MCP_PORT", cfg["port"])
    sudo("install", "-d", "-m", "0755", "-o", "root", "-g", "root", f"{SYS_UNIT}.d")
    sudo("install", "-m", "0644", "-o", "root", "-g", "root", str(parts["service"]), SYS_UNIT)
    put(SYS_DROPIN, render_dropin(cfg), "0644", "root")
    for verb in (("daemon-reload",), ("enable", SYSUNIT), ("restart", SYSUNIT)):
        sudo("systemctl", *verb)
    # only now that the system copy runs: drop everything the agent's account could read or edit
    if shutil.which("systemctl"):
        systemctl("disable", UNIT, check=False)
    paths.unit.unlink(missing_ok=True)
    for gone in (paths.tokens, paths.state, paths.audit, paths.clusters):
        gone.unlink(missing_ok=True)
    shutil.rmtree(paths.secrets, ignore_errors=True)
    WRITE_ENV.update(paths.env, "PROXMOX_TOKEN_SECRET", "")
    print(f"migrated to {SYSUNIT} running as {SERVICE_USER}; PROXMOX_TOKEN_SECRET is blank in {paths.env}")
    print("tokens and open change sets from the user unit were not carried over: restart the gateway for the new PROXMOX_MCP_TOKEN, "
          "re-plan open changes, then mint approver tokens")
    diagnose_system(paths, False)


def drop_human_tokens(store: Path) -> None:
    """An approver's token must not follow the store into the agent's runtime home: it would stay valid on the lab service."""
    if not store.is_file():
        return
    data = json.loads(store.read_text())
    humans = [entry.get("name", "?") for entry in data.get("tokens", []) if entry.get("actor_type") == "human"]
    if not humans:
        return
    data["tokens"] = [entry for entry in data["tokens"] if entry.get("actor_type") != "human"]
    store.write_text(json.dumps(data, indent=2) + "\n")
    print(f"revoked human token(s) {', '.join(humans)}: approvers do not carry over to the user unit")


def migrate_user(paths: Paths) -> None:
    """Reverse of migrate-system: back to the `systemd --user` unit for read-only or lab."""
    if not system_installed():
        raise Refused("the system form is not installed; nothing to migrate", 2)
    if (read_env(paths).get("PROXMOX_WRITE_MODE") or "read-only") not in ("read-only", "lab"):
        raise Refused("set PROXMOX_WRITE_MODE to read-only or lab, and PROXMOX_TOKEN_SECRET, in .env before migrate-user")
    cfg = settings(paths)
    server = binary(paths, cfg["env"])
    if cfg["mode"] == "lab":
        check_write_version(server)
    require_manager()
    begin_sudo()
    for verb in ("stop", "disable"):
        sudo("systemctl", verb, SYSUNIT, check=False)
    paths.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    for name in ("tokens.json", "changeset-state.json", "audit.jsonl"):
        if sudo("test", "-f", f"{SYS_LIB}/{name}", check=False).returncode == 0:
            sudo("install", "-m", "0600", "-o", str(os.getuid()), "-g", str(os.getgid()), f"{SYS_LIB}/{name}", str(paths.root / name))
    drop_human_tokens(paths.root / "tokens.json")
    configure(paths)
    sudo("rm", "-rf", SYS_UNIT, f"{SYS_UNIT}.d", SYS_BIN, SYS_ETC, SYS_LIB)
    sudo("systemctl", "daemon-reload")
    systemctl("enable", UNIT)
    systemctl("restart", UNIT)
    print(f"migrated back to the user unit ({cfg['mode']}); the {SERVICE_USER} account is left in place")


def system_show(*props: str) -> dict:
    out = subprocess.run(["systemctl", "show", SYSUNIT, *[f"-p{prop}" for prop in props]], capture_output=True, text=True).stdout
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def diagnose_system(paths: Paths, with_live: bool) -> None:
    """Two-person separation checks (research D4): system scope, service user, nothing of the service writable by this user."""
    try:
        cfg = settings(paths, system=True)
    except Refused as why:
        raise Refused(str(why), 5) from None
    problems: list[str] = []
    info = system_show("LoadState", "ActiveState", "User", "MainPID", "FragmentPath", "ExecStart")
    fragment = info.get("FragmentPath", "")
    if info.get("LoadState") != "loaded":
        problems.append(f"{SYSUNIT} is not loaded by the system manager")
    elif not fragment.startswith(("/etc/systemd/system/", "/usr/lib/systemd/system/", "/lib/systemd/system/")):
        problems.append(f"{SYSUNIT} is not a system-scope unit ({fragment})")
    if info.get("User") != SERVICE_USER:
        problems.append(f"the service runs as user {info.get('User') or 'root'}, not {SERVICE_USER}")
    if info.get("ActiveState") != "active":
        problems.append(f"{SYSUNIT} is {info.get('ActiveState') or 'not running'}")
    problems += running_misses(live_command_line(info.get("MainPID", "0")), (DIRECT_FLAG,) if cfg["direct"] else ())
    started = info.get("ExecStart", "")
    problems += [f"the running service has {flag} on its command line" for flag in FORBIDDEN_FLAGS
                 if flag in live_command_line(info.get("MainPID", "0")) and not (flag == DIRECT_FLAG and cfg["direct"])]
    problems += [f"the service command line has {flag}" for flag in FORBIDDEN_FLAGS if flag in started and not (flag == DIRECT_FLAG and cfg["direct"])]
    if cfg["direct"] and started and DIRECT_FLAG not in started:
        problems.append(f"PROXMOX_ALLOW_DIRECT_COMMIT=true but the service command line has no {DIRECT_FLAG}; run configure")
    if started and "--host 127.0.0.1" not in started:
        problems.append("the service is not bound to 127.0.0.1")
    if paths.unit.is_file():
        problems.append(f"{paths.unit} still exists; the user unit must be gone")
    secret = f"{SYS_ETC}/secrets/{cfg['name']}.token"
    for path, what, rights in ((f"{SYS_LIB}/tokens.json", "token store", (os.R_OK, os.W_OK)), (secret, "Proxmox API secret", (os.R_OK, os.W_OK)),
                               (f"{SYS_LIB}/changeset-state.json", "change-set state", (os.W_OK,)), (f"{SYS_ETC}/clusters.json", "clusters file", (os.W_OK,)),
                               (SYS_BIN, "server binary", (os.W_OK,))):
        if any(os.access(sys_path(path), right) for right in rights):  # each right on its own: readable-only is still a leak
            problems.append(f"the {what} {path} is readable or writable by this user; two-person separation is not in place")
    # -k ignores a cached timestamp, so only NOPASSWD (or root) passes: either lets the agent read the secrets above.
    # Any NOPASSWD grant fails, even a narrow one: `NOPASSWD: /usr/bin/cat` reads them too and `true` would not show it.
    if os.geteuid() == 0:
        problems.append("diagnose runs as root; run it as the agent's account, which must not be root")
    elif shutil.which(shlex.split(os.environ.get("PROXMOX_SUDO") or "sudo")[0]) and (
            sudo("-k", "-n", "true", check=False).returncode == 0
            or "NOPASSWD" in sudo("-k", "-n", "-l", check=False).stdout):
        problems.append("this user has passwordless sudo, so the agent could read the approver's token; "
                        "two-person needs an agent account with no NOPASSWD sudo grant")
    if not sys_path(SYS_BIN).is_file():
        problems.append(f"the server binary {SYS_BIN} is missing")
    else:
        check_write_version(str(sys_path(SYS_BIN)))
    if not cfg["env"].get("PROXMOX_MCP_TOKEN"):
        problems.append("PROXMOX_MCP_TOKEN is empty in .env")
    if with_live:
        live(paths, cfg["env"], cfg["clusters"], problems, True, cfg["direct"])
    if problems:
        raise Refused("diagnose failed:\n  " + "\n  ".join(problems), 5)
    print("diagnose ok (system unit, two-person)")


def system_command(paths: Paths, cmd: str, with_live: bool) -> None:
    """Every command except remove and migrate, acting on the installed system unit."""
    if cmd == "diagnose":
        return diagnose_system(paths, with_live)
    if cmd == "status":
        env = read_env(paths)
        active = system_show("ActiveState").get("ActiveState", "unknown")
        version = subprocess.run([str(sys_path(SYS_BIN)), "--version"], capture_output=True, text=True).stdout.strip()
        return print(f"unit: {active} (system, {SERVICE_USER})\nversion: {version}\nmode: {env.get('PROXMOX_WRITE_MODE') or 'read-only'}\n"
                     f"direct-commit: {direct_state(env)}\nlisten: 127.0.0.1:{env.get('PROXMOX_MCP_PORT') or DEFAULT_PORT}")
    begin_sudo()
    if cmd in ("stop", "disable"):
        sudo("systemctl", "stop", SYSUNIT)
        if cmd == "disable":
            sudo("systemctl", "disable", SYSUNIT)
        return
    cfg = settings(paths, system=True)
    check_write_version(str(sys_path(SYS_BIN)))
    if cmd in ("configure", "enable"):  # clusters and secrets are the operator's in /etc/proxmoxmcp; NetClaw only re-scopes its token
        mint_agent_token(paths, cfg, SYS_BIN, f"{SYS_LIB}/tokens.json", True, service_cli)
        print(f"re-scoped the agent token for two-person ({SYSUNIT})")
    changed = False
    if cmd in ("configure", "enable"):  # NetClaw's flags (port) live in its drop-in; keep it current
        if not cfg["env"].get("PROXMOX_MCP_PORT"):
            WRITE_ENV.update(paths.env, "PROXMOX_MCP_PORT", cfg["port"])
        wanted = render_dropin(cfg)
        dropin = sys_path(SYS_DROPIN)
        changed = not dropin.is_file() or dropin.read_text() != wanted
        if changed:
            put(SYS_DROPIN, wanted, "0644", "root")
            sudo("systemctl", "daemon-reload")
    if cmd == "configure":
        if changed:
            sudo("systemctl", "try-restart", SYSUNIT)  # applies the new drop-in without starting a stopped unit
        elif system_show("ActiveState").get("ActiveState") == "active":  # the server keeps its token store until signalled
            sudo("systemctl", "kill", "-s", "HUP", SYSUNIT)
        return
    if cmd == "enable":
        sudo("systemctl", "enable", SYSUNIT)
    sudo("systemctl", "restart" if cmd in ("enable", "restart") else "start", SYSUNIT)


def remove_system(purge: bool) -> None:
    """Remove the system unit and binary; /etc/proxmoxmcp and /var/lib/proxmoxmcp stay unless --purge."""
    if not any(sys_path(path).exists() for path in (SYS_UNIT, SYS_BIN, SYS_ETC, SYS_LIB)):
        return
    begin_sudo()
    for verb in ("stop", "disable"):
        sudo("systemctl", verb, SYSUNIT, check=False)
    sudo("rm", "-rf", SYS_UNIT, f"{SYS_UNIT}.d", SYS_BIN, *([SYS_ETC, SYS_LIB] if purge else []))
    sudo("systemctl", "daemon-reload")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proxmox-enable.sh", description=__doc__.splitlines()[0])
    parser.add_argument("cmd", choices=["enable", "disable", "configure", "start", "stop", "restart", "status", "diagnose", "remove", "migrate-system", "migrate-user"])
    parser.add_argument("--live", action="store_true", help="diagnose: also ask the running server")
    parser.add_argument("--purge", action="store_true", help="remove: delete config and credentials too")
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        paths = Paths()
        if args.cmd in ("migrate-system", "migrate-user"):
            return (migrate_system if args.cmd == "migrate-system" else migrate_user)(paths) or 0
        if args.cmd == "remove":
            remove_system(args.purge)
        elif system_installed():
            return system_command(paths, args.cmd, args.live) or 0
        elif args.cmd in ("enable", "start", "restart") and (read_env(paths).get("PROXMOX_WRITE_MODE") == "two-person"):
            settings(paths)  # exit 6 naming migrate-system
        if args.cmd in ("enable", "configure"):
            configure(paths)
        if args.cmd == "enable":
            systemctl("enable", UNIT)
        if args.cmd in ("enable", "start", "stop", "restart", "disable") and args.cmd != "configure":
            need_unit(paths)
            if args.cmd in ("enable", "start", "restart"):
                gate_start(paths)
            # a running service must be restarted so it reads the new unit, clusters and tokens
            verb = "restart" if args.cmd == "enable" and is_active() else {"enable": "start", "disable": "stop"}.get(args.cmd, args.cmd)
            systemctl(verb, UNIT)
            if args.cmd == "disable":
                systemctl("disable", UNIT)
        if args.cmd == "status":
            status(paths)
        if args.cmd == "diagnose":
            diagnose(paths, args.live)
        if args.cmd == "remove":
            remove(paths, args.purge)
    except Refused as why:
        print(f"refused: {why}", file=sys.stderr)
        return why.code
    return 0


if __name__ == "__main__":
    sys.exit(main())

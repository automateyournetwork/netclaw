#!/usr/bin/env python3
"""Configure and run the pinned rust-proxmoxmcp as a `systemd --user` service (spec 286, read-only and lab modes).

    enable | disable | configure | start | stop | restart | status | diagnose [--live] | remove [--purge]

Reads `<runtime-home>/.env`; never installs software. Exit codes: 0 ok, 2 usage/configuration error,
3 version gate refused, 4 service manager unavailable, 5 diagnose failure, 6 two-person without the system form.
Lab mode (`--lab-mode`) waives two-person approval only and lifts no guest protection; it needs
a server >= 1.1.0; PROXMOX_AGENT_GUESTS optionally narrows the guests (default all). Two-person and direct-commit are not supported in this build. Stdlib only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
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
SELECTOR_RE = re.compile(r"^(vmid:\d+(-\d+)?|(tag|pool|node):[A-Za-z0-9_][A-Za-z0-9_.+-]*|type:(qemu|lxc))$")
VERSION_RE = re.compile(r"\b(\d+)\.(\d+)\.(\d+)\b")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class Refused(Exception):
    """A refusal with its exit code and the fix."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def _env_tool():
    spec = importlib.util.spec_from_file_location("write_env", Path(__file__).with_name("write-env.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WRITE_ENV = _env_tool()


def runtime_home() -> str:
    """The active runtime's home (OpenClaw or Hermes) from the same resolver install.sh uses (scripts/runtime-selection.py)."""
    spec = importlib.util.spec_from_file_location("runtime_selection", Path(__file__).with_name("runtime-selection.py"))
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
    pins = Path(os.environ.get("NETCLAW_EXTBIN_PINS") or Path(__file__).resolve().parent.parent / "config" / "external-binaries.json")
    try:
        found = VERSION_RE.search(json.loads(pins.read_text())["servers"]["proxmox"]["minWriteVersion"])
    except (OSError, ValueError, KeyError):
        found = None
    return tuple(int(n) for n in found.groups()) if found else (1, 1, 0)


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


def settings(paths: Paths) -> dict:
    """Validate `.env` and return the effective settings; refuses before anything is written."""
    env = read_env(paths)
    approvers = sorted(key for key in env if key.startswith("PROXMOX_APPROVER"))
    if approvers:
        raise Refused(f"{', '.join(approvers)} in .env: approver credentials never belong in the agent's environment; remove them")
    mode = env.get("PROXMOX_WRITE_MODE") or "read-only"
    if mode == "two-person":
        raise Refused("two-person mode needs the system unit (migrate-system), which this build does not provide", 6)
    if mode not in ("read-only", "lab"):
        raise Refused(f"PROXMOX_WRITE_MODE={mode} is not supported in this build; use read-only or lab")
    guests = check_guests(env.get("PROXMOX_AGENT_GUESTS", "")) if mode == "lab" else ""
    port = env.get("PROXMOX_MCP_PORT") or DEFAULT_PORT
    if not (port.isdigit() and 1024 <= int(port) <= 65535):
        raise Refused(f"PROXMOX_MCP_PORT={port!r} must be 1024-65535")
    if re.search(r"\s", str(paths.root)):
        raise Refused("the runtime home path must not contain whitespace")
    found = {"env": env, "mode": mode, "guests": guests, "port": port, "clusters_file": env.get("PROXMOX_CLUSTERS_FILE") or ""}
    if found["clusters_file"]:
        if not Path(found["clusters_file"]).is_file():
            raise Refused(f"PROXMOX_CLUSTERS_FILE {found['clusters_file']} does not exist")
        found["clusters"] = check_clusters_file(found["clusters_file"])
        return found
    name = env.get("PROXMOX_CLUSTER_NAME") or "pve"
    endpoint, token_id, secret = (env.get(k, "") for k in ("PROXMOX_ENDPOINT", "PROXMOX_TOKEN_ID", "PROXMOX_TOKEN_SECRET"))
    missing = [k for k, v in (("PROXMOX_ENDPOINT", endpoint), ("PROXMOX_TOKEN_ID", token_id), ("PROXMOX_TOKEN_SECRET", secret)) if not v]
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
    entry = {"endpoint": endpoint, "token_id": token_id, "token_secret_file": str(paths.secrets / f"{name}.token"),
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
             f"--audit-format json --audit-log-file {paths.audit}" + (" --lab-mode" if lab else ""))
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

[Install]
WantedBy=default.target
"""


def server_cli(server: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([server, "token", *args], capture_output=True, text=True)


def mint_agent_token(paths: Paths, cfg: dict, server: str) -> None:
    """Create the agent token read-only, then scope it to the mode (set-scopes); its secret goes to .env, never argv."""
    base = ["--tokens-file", str(paths.tokens), "--name", AGENT]
    exists = paths.tokens.is_file() and any(t.get("name") == AGENT for t in json.loads(paths.tokens.read_text()).get("tokens", []))
    if not exists:
        done = server_cli(server, "add", *base, "--devices", "*", "--tools", "*", "--guests", "*", "--actions", "read", "--actor-type", "agent")
    elif not cfg["env"].get("PROXMOX_MCP_TOKEN"):
        done = server_cli(server, "rotate", *base)
    else:
        done = None
    if done is not None:
        lines = done.stdout.split()
        if done.returncode or not lines:
            raise Refused(f"minting the agent token failed: {done.stderr.strip()[:300]}", 5)
        WRITE_ENV.update(paths.env, "PROXMOX_MCP_TOKEN", lines[-1])
    lab = cfg["mode"] == "lab"
    scoped = server_cli(server, "set-scopes", *base, "--tools", ",".join(LAB_TOOLS) if lab else "*", "--guests", cfg["guests"] if lab else "*",
                        "--actions", "read,low,destructive" if lab else "read", "--yes")
    if scoped.returncode:
        raise Refused(f"scoping the agent token for {cfg['mode']} mode failed: {scoped.stderr.strip()[:300]}", 5)


def configure(paths: Paths) -> None:
    cfg = settings(paths)
    server = binary(paths, cfg["env"])
    if cfg["mode"] == "lab":
        check_write_version(server)
    require_manager()
    paths.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    paths.root.chmod(0o700)
    if not cfg["clusters_file"]:
        paths.secrets.mkdir(mode=0o700, exist_ok=True)
        paths.secrets.chmod(0o700)
        WRITE_ENV.write_private(paths.secrets / f"{cfg['name']}.token", cfg["secret"] + "\n")
        WRITE_ENV.write_private(paths.clusters, json.dumps({"version": 1, "devices": {cfg["name"]: cfg["entry"]}}, indent=2) + "\n")
    mint_agent_token(paths, cfg, server)
    if is_active():  # the server keeps its token store in memory until it is signalled
        systemctl("kill", "-s", "HUP", UNIT)
    if not cfg["env"].get("PROXMOX_MCP_PORT"):
        WRITE_ENV.update(paths.env, "PROXMOX_MCP_PORT", cfg["port"])
    paths.unit.parent.mkdir(parents=True, exist_ok=True)
    paths.unit.write_text(render_unit(paths, cfg, server))
    systemctl("daemon-reload")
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


def live_command_line() -> list:
    """Arguments of the running service's main process (from /proc), empty when it is not running."""
    shown = systemctl("show", "-p", "MainPID", UNIT, check=False).stdout.strip() if shutil.which("systemctl") else ""
    pid = shown.partition("=")[2]
    try:
        return Path(f"/proc/{int(pid)}/cmdline").read_bytes().decode(errors="replace").split("\0") if int(pid) > 0 else []
    except (ValueError, OSError):
        return []


def status(paths: Paths) -> None:
    env = read_env(paths)
    active = systemctl("is-active", UNIT, check=False).stdout.strip() if shutil.which("systemctl") else "no service manager"
    version = ""
    try:
        version = subprocess.run([binary(paths, env), "--version"], capture_output=True, text=True).stdout.strip()
    except Refused as why:
        version = str(why)
    print(f"unit: {active or 'unknown'}\nversion: {version}\nmode: {env.get('PROXMOX_WRITE_MODE') or 'read-only'}\n"
          f"direct-commit: off\nlisten: 127.0.0.1:{env.get('PROXMOX_MCP_PORT') or DEFAULT_PORT}")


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


def live(paths: Paths, env: dict, clusters: list, problems: list, lab: bool = False) -> None:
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
    allowed = ("--lab-mode",) if lab else ()
    problems += [f"unit contains {flag}" for flag in FORBIDDEN_FLAGS if flag in unit and flag not in allowed]
    if lab and unit and "--lab-mode" not in unit:
        problems.append("lab mode is set but the unit has no --lab-mode; re-run configure")
    problems += [f"the running server has {flag} on its command line" for flag in FORBIDDEN_FLAGS
                 if flag in live_command_line() and flag not in allowed]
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
        live(paths, cfg["env"], cfg["clusters"], problems, lab)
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
    shutil.rmtree(paths.root / "bin", ignore_errors=True)
    if purge:
        shutil.rmtree(paths.root, ignore_errors=True)
        print("purged; PROXMOX_* values in .env are left for you to remove")
    else:
        print(f"removed the unit and binary; config and credentials kept in {paths.root} (--purge deletes them)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proxmox-enable.sh", description=__doc__.splitlines()[0])
    parser.add_argument("cmd", choices=["enable", "disable", "configure", "start", "stop", "restart", "status", "diagnose", "remove"])
    parser.add_argument("--live", action="store_true", help="diagnose: also ask the running server")
    parser.add_argument("--purge", action="store_true", help="remove: delete config and credentials too")
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        paths = Paths()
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

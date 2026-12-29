#!/usr/bin/env python3
"""Configure and run the pinned rustunifimcp as a `systemd --user` service, or as a system unit for two-person (spec 305).

    enable | disable | configure | start | stop | restart | status | diagnose [--live] | migrate-system | migrate-user | remove [--purge]

Reads `<runtime-home>/.env`; never installs software. Exit codes: 0 ok, 2 usage/configuration error,
3 version gate refused, 4 service manager unavailable, 5 diagnose failure, 6 two-person requested without the system form.
UNIFI_WRITE_MODE is read-only or lab (`--lab-mode` waives the second approver only and needs a server >= minWriteVersion),
or two-person, which runs only as the system unit under the `unifimcp` user (`migrate-system`, needs sudo).
The controller API key is rendered to a 0600 file
and the agent token goes straight into `.env`; neither is ever printed, logged or put on a command line. Stdlib only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

UNIT = "netclaw-unifi-mcp.service"
AGENT = "netclaw-agent"
DEFAULT_PORT = "30033"
DEFAULT_TIMEOUT = "900"
MIN_CONTROLLER = (10, 5, 67)
SYSUNIT = "rustunifimcp.service"
SERVICE_USER = "unifimcp"
SYS_BIN, SYS_ETC, SYS_LIB = "/usr/local/bin/rustunifimcp", "/etc/unifimcp", "/var/lib/unifimcp"
SYS_UNIT = f"/etc/systemd/system/{SYSUNIT}"
SYSROOT = os.environ.get("UNIFI_SYSTEM_ROOT", "")  # test seam: re-roots the reads of system paths
LAB_FLAG = "--lab-mode"
DIRECT_FLAG = "--allow-direct-commit"
WSL_FIX = ("systemd --user is not available. On WSL2 add `[boot]` and `systemd=true` to /etc/wsl.conf, run "
           "`wsl --shutdown`, reopen the shell, then `loginctl enable-linger $USER` so the service survives logout.")
# Read-only agent token: server `*` means the 11 read tools and cannot be mixed with names, so the two operational tools
# (never gated by the token, only by the server's own flags) are named alongside the spelled-out read tools.
READ_TOOLS = ("unifi_list_controllers unifi_list_sites unifi_list_resources unifi_get_resource unifi_search unifi_query_stats "
              "unifi_site_health_report unifi_topology_report unifi_traffic_flow_report unifi_client_troubleshoot unifimcp_status").split()
OPS_TOOLS = ["unifi_device_action", "unifi_backup_action"]
AGENT_TOOLS = READ_TOOLS + OPS_TOOLS
# Lab adds the change-set lifecycle but never approve (no approve call exists in lab) or add_controller.
CHANGE_SET_TOOLS = ("unifi_create_change_set unifi_stage_change unifi_diff_change_set unifi_validate_change_set "
                    "unifi_apply_change_set unifi_get_change_set unifi_cancel_change_set").split()
# UNIFI_ALLOW_DIRECT_COMMIT: client_action has only gated actions (block, unblock, reconnect), so it joins the token only with the
# flag; device_action keeps locate ungated and backups have no gate, so both stay in every mode and the server refuses the rest.
DIRECT_TOOLS = ["unifi_client_action"]
# Nothing but loopback plain HTTP and no self-approval; --lab-mode only in lab, --allow-direct-commit only with the flag (forbidden()).
FORBIDDEN_FLAGS = ("--allow-direct-commit", "--allow-self-approval", "--allowed-host", "--allowed-origin",
                   "--allow-insecure-bind", "--allow-no-auth", "--tls-cert", "--tls-key")
VERSION_RE = re.compile(r"\b(\d+)\.(\d+)\.(\d+)\b")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
UNSAFE_PATH = re.compile(r"[\s%$\"'\\]")  # systemd would split or expand these inside ExecStart


def agent_tools(mode: str, direct: bool = False) -> list:
    """The tools the agent token may see in `mode` (`direct`: UNIFI_ALLOW_DIRECT_COMMIT, already off in read-only)."""
    return AGENT_TOOLS + (CHANGE_SET_TOOLS if mode in ("lab", "two-person") else []) + (DIRECT_TOOLS if direct else [])


def forbidden(mode: str, direct: bool = False) -> tuple:
    """Flags that are findings in the unit or on the running process for `mode`."""
    flags = FORBIDDEN_FLAGS if mode == "lab" else FORBIDDEN_FLAGS + (LAB_FLAG,)
    return tuple(flag for flag in flags if not (direct and flag == DIRECT_FLAG))


def direct_commit(env: dict) -> bool:
    """UNIFI_ALLOW_DIRECT_COMMIT as it takes effect: true and a mode that can write."""
    return (env.get("UNIFI_ALLOW_DIRECT_COMMIT") or "").lower() == "true" and (env.get("UNIFI_WRITE_MODE") or "read-only") != "read-only"


class Refused(Exception):
    """A refusal with its exit code and the fix."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).resolve().parents[1] / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WRITE_ENV = _load("write-env")


def runtime_home() -> str:
    """The active runtime's home (OpenClaw or Hermes) from the same resolver install.sh uses (scripts/runtime-selection.py)."""
    try:
        return _load("runtime-selection").resolve()["home"]
    except Exception:
        raise Refused("cannot resolve the NetClaw runtime home (runtime descriptor invalid); set RUNTIME_HOME explicitly") from None


class Paths:
    def __init__(self):
        self.home = Path(os.environ.get("RUNTIME_HOME") or runtime_home()).absolute()
        self.root = self.home / "unifi"
        self.env = self.home / ".env"
        self.controllers, self.tokens = self.root / "controllers.json", self.root / "tokens.json"
        self.state, self.audit, self.hmac = self.root / "changesets.json", self.root / "audit.jsonl", self.root / "audit-hmac.key"
        self.secrets, self.ca = self.root / "secrets", self.root / "ca.pem"
        self.unit = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user" / UNIT


def read_env(paths: Paths) -> dict:
    return WRITE_ENV.values(paths.env.read_text()) if paths.env.is_file() else {}


def check_endpoint(url: str, label: str) -> None:
    """https only, with a host and no embedded credentials; the server has no skip-verify option."""
    try:
        parts = urlsplit(url)
        ok = parts.scheme == "https" and parts.hostname and parts.port != 0 and not (parts.username or parts.password)
    except ValueError:
        ok = False
    if not ok or re.search(r"[\s\x00-\x1f]", url):
        raise Refused(f"{label} must be an https:// URL with a host and no credentials (there is no skip-verify option)")


def check_controllers_file(path: str) -> list:
    """Apply the single-controller rules to every controller of an operator file; return the controller names."""
    try:
        devices = json.loads(Path(path).read_text())["devices"]
        assert isinstance(devices, dict) and devices
    except (OSError, ValueError, KeyError, AssertionError):
        raise Refused(f"UNIFI_CONTROLLERS_FILE {path} is not a controllers file with a non-empty `devices` object") from None
    for name, entry in devices.items():
        entry = entry if isinstance(entry, dict) else {}
        if not NAME_RE.match(name):
            raise Refused(f"controller {name}: names may use letters, digits, '.', '_' and '-' only")
        check_endpoint(str(entry.get("endpoint", "")), f"controller {name}: endpoint")
        # The user unit carries no controller environment, so api_key_env could never resolve.
        if "api_key" in entry or "api_key_env" in entry or not entry.get("api_key_file"):
            raise Refused(f"controller {name}: the API key must come from api_key_file, never inline or api_key_env")
        for field in ("api_key_file", "ca_pem_path"):
            if entry.get(field) and not Path(entry[field]).is_absolute():
                raise Refused(f"controller {name}: {field} must be an absolute path")
        if entry.get("ca_pem_path") and not Path(entry["ca_pem_path"]).is_file():
            raise Refused(f"controller {name}: ca_pem_path {entry['ca_pem_path']} does not exist")
    return list(devices)


def private_api(mode: str, private: str) -> bool:
    """Lab and two-person turn the private API on unless explicitly false (most change-set kinds need it); read-only only when explicitly true."""
    return private == "true" or (mode != "read-only" and private != "false")


def min_write_version() -> tuple:
    """The lowest server version allowed to write, from the pin file (`servers.unifi.minWriteVersion`)."""
    pins = Path(os.environ.get("NETCLAW_EXTBIN_PINS") or Path(__file__).resolve().parents[2] / "config" / "external-binaries.json")
    try:
        found = VERSION_RE.search(json.loads(pins.read_text())["servers"]["unifi"]["minWriteVersion"])
    except (OSError, ValueError, KeyError):
        found = None
    return tuple(int(n) for n in found.groups()) if found else (0, 9, 1)


def check_write_version(server: str) -> None:
    """Refuse (exit 3) unless the server binary reports at least the minimum write version; unparseable fails closed."""
    needed = ".".join(map(str, min_write_version()))
    try:
        done = subprocess.run([server, "--version"], capture_output=True, text=True)
    except OSError as err:
        raise Refused(f"cannot run {server or 'the configured server'} ({err.strerror}); "
                      "reinstall with `install.sh --add unifi` and run `unifi-enable.sh configure`", 3) from None
    found = VERSION_RE.search(done.stdout)
    if done.returncode or not found or tuple(int(n) for n in found.groups()) < min_write_version():
        raise Refused(f"lab mode needs rustunifimcp >= {needed}; {server} reports {done.stdout.strip() or 'no version'}. "
                      f"Reads still work; upgrade the pin or set UNIFI_WRITE_MODE=read-only", 3)


def settings(paths: Paths, system: bool = False, migrating: bool = False) -> dict:
    """Validate `.env` and return the effective settings; refuses before anything is written.

    `system`: the system form is installed (two-person only); `migrating`: migrate-system reads the key one last time."""
    env = read_env(paths)
    approvers = sorted(key for key in env if key.startswith("UNIFI_APPROVER"))
    if approvers:
        raise Refused(f"{', '.join(approvers)} in .env: approver credentials never belong in the agent's environment; remove them")
    mode = env.get("UNIFI_WRITE_MODE") or "read-only"
    if mode == "two-person" and not (system or migrating):
        raise Refused("two-person mode needs the system unit under the unifimcp user; run `unifi-enable.sh migrate-system` (needs sudo)", 6)
    if mode not in ("read-only", "lab", "two-person"):
        raise Refused(f"UNIFI_WRITE_MODE={mode} is not supported in this build; use read-only, lab or two-person")
    if system and mode != "two-person":
        raise Refused(f"the system form is installed but UNIFI_WRITE_MODE={mode}; run `unifi-enable.sh migrate-user` (needs sudo)")
    sysform = system or migrating
    if system and not migrating and env.get("UNIFI_API_KEY"):
        raise Refused("UNIFI_API_KEY is set in .env: the agent could call the controller directly and bypass two-person approval; "
                      f"blank it (the key lives in {SYS_ETC}/secrets)")
    private = (env.get("UNIFI_ALLOW_PRIVATE_API") or "").lower()
    if private not in ("", "true", "false"):
        raise Refused("UNIFI_ALLOW_PRIVATE_API must be true, false or empty")
    # shortcut: empty UNIFI_AGENT_SITES omits --sites (no site restriction), so clearing it later keeps the stored grant; pass "*" to reset.
    sites = [site.strip() for site in (env.get("UNIFI_AGENT_SITES") or "").split(",") if site.strip()]
    if not all(site == "*" or NAME_RE.match(site) for site in sites):
        raise Refused("UNIFI_AGENT_SITES must be a comma-separated list of site names (letters, digits, '.', '_' and '-') or '*'")
    if (env.get("UNIFI_ALLOW_DIRECT_COMMIT") or "").lower() not in ("", "true", "false"):
        raise Refused("UNIFI_ALLOW_DIRECT_COMMIT must be true, false or empty")
    if mode == "read-only" and (env.get("UNIFI_ALLOW_DIRECT_COMMIT") or "").lower() == "true":
        print("note: UNIFI_ALLOW_DIRECT_COMMIT is ignored in read-only mode", file=sys.stderr)
    port = env.get("UNIFI_MCP_PORT") or DEFAULT_PORT
    if not (port.isdigit() and 1024 <= int(port) <= 65535):
        raise Refused(f"UNIFI_MCP_PORT={port!r} must be 1024-65535")
    timeout = env.get("UNIFI_APPROVAL_TIMEOUT_SECS") or DEFAULT_TIMEOUT
    if not (timeout.isdigit() and 1 <= int(timeout) <= 86400):
        raise Refused(f"UNIFI_APPROVAL_TIMEOUT_SECS={timeout!r} must be 1-86400")
    controllers_file = env.get("UNIFI_CONTROLLERS_FILE") or ""
    for path in (str(paths.root), controllers_file, env.get("UNIFI_MCP_BIN") or ""):
        if UNSAFE_PATH.search(path):
            raise Refused(f"{path!r}: paths must not contain whitespace, quotes, backslashes, '%' or '$'")
        if path and not Path(path).is_absolute():  # the unit runs from another working directory
            raise Refused(f"{path!r}: UNIFI_CONTROLLERS_FILE and UNIFI_MCP_BIN must be absolute paths")
    found = {"env": env, "mode": mode, "port": port, "timeout": timeout, "private": private_api(mode, private), "direct": direct_commit(env), "sites": ",".join(sites), "controllers_file": controllers_file}
    if controllers_file:
        if sysform:
            raise Refused("UNIFI_CONTROLLERS_FILE is not supported with two-person in this build; keep the controllers in /etc/unifimcp/controllers.json yourself")
        if not Path(controllers_file).is_file():
            raise Refused(f"UNIFI_CONTROLLERS_FILE {controllers_file} does not exist")
        return {**found, "controllers": check_controllers_file(controllers_file)}
    name = env.get("UNIFI_CONTROLLER_NAME") or "unifi"
    endpoint, key, site = env.get("UNIFI_ENDPOINT", ""), env.get("UNIFI_API_KEY", ""), env.get("UNIFI_SITE") or "default"
    missing = [k for k, v in (("UNIFI_ENDPOINT", endpoint), ("UNIFI_API_KEY", key)) if not v and not (system and k == "UNIFI_API_KEY")]
    if missing:
        raise Refused(f"set {', '.join(missing)} in {paths.env} (or UNIFI_CONTROLLERS_FILE)")
    if not NAME_RE.match(name):
        raise Refused("UNIFI_CONTROLLER_NAME may use letters, digits, '.', '_' and '-' only")
    if not NAME_RE.match(site):
        raise Refused("UNIFI_SITE may use letters, digits, '.', '_' and '-' only")
    check_endpoint(endpoint, "UNIFI_ENDPOINT")
    if re.search(r"\s", key):
        raise Refused("UNIFI_API_KEY must not contain whitespace")
    ca = env.get("UNIFI_CA_PATH", "")
    if ca and not Path(ca).is_file():
        raise Refused(f"UNIFI_CA_PATH {ca} does not exist")
    entry = {"endpoint": endpoint, "site": site, "allow_private_api": found["private"],
             "api_key_file": f"{SYS_ETC}/secrets/{name}.key" if sysform else str(paths.secrets / f"{name}.key")}
    if ca:
        entry["ca_pem_path"] = f"{SYS_ETC}/ca.pem" if sysform else str(paths.ca)
    return {**found, "controllers": [name], "name": name, "key": key, "ca": ca, "entry": entry}


def binary(paths: Paths, env: dict) -> str:
    chosen = env.get("UNIFI_MCP_BIN") or str(paths.root / "bin" / "current")
    if not (Path(chosen).is_file() and os.access(chosen, os.X_OK)):
        raise Refused(f"the UniFi server binary is missing at {chosen}; run the installer component `unifi` first")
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
    """The user unit. Its hardening directives are a subset of the release's own unit, which cannot run under a user manager."""
    inventory = cfg["controllers_file"] or str(paths.controllers)
    flags = (f"--controllers-file {inventory} --tokens-file {paths.tokens} --state-file {paths.state} "
             f"--audit-hmac-key-file {paths.hmac} --transport streamable-http --host 127.0.0.1 --port {cfg['port']} "
             f"--audit-format json --audit-log-file {paths.audit} --approval-timeout-secs {cfg['timeout']}"
             + (f" {LAB_FLAG}" if cfg["mode"] == "lab" else "") + (f" {DIRECT_FLAG}" if cfg["direct"] else ""))
    return f"""[Unit]
Description=NetClaw UniFi Network MCP (rustunifimcp, {cfg["mode"]})
After=network-online.target

[Service]
ExecStart={server} {flags}
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
MemoryDenyWriteExecute=yes
LockPersonality=yes
SystemCallFilter=@system-service
SystemCallFilter=~@privileged @obsolete @mount @swap @reboot @module
SystemCallErrorNumber=EPERM
SystemCallArchitectures=native
RestrictNamespaces=yes
RestrictRealtime=yes
RestrictSUIDSGID=yes

[Install]
WantedBy=default.target
"""


def server_cli(server: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([server, "token", *args], capture_output=True, text=True)


def has_agent_token(tokens: Path) -> bool:
    try:
        return tokens.is_file() and any(t.get("name") == AGENT for t in json.loads(tokens.read_text()).get("tokens", []))
    except ValueError:
        return False


def main_pid() -> int:
    """MainPID of the running service, 0 when it is not running."""
    shown = systemctl("show", "-p", "MainPID", UNIT, check=False).stdout.strip() if shutil.which("systemctl") else ""
    return int(shown.partition("=")[2]) if shown.partition("=")[2].isdigit() else 0


def mint_agent_token(paths: Paths, cfg: dict, server: str, tokens: str = "", exists: bool | None = None, cli=None,
                     rotate: bool = False) -> None:
    """Create the agent token (read tools only), then scope it to the configured controllers, mode and sites.

    The secret is the one line the server prints; it goes to .env, never to argv or output.
    The system form passes its own `tokens` path, `exists` and a `cli` that runs the server as the service user;
    `rotate` issues a new secret even when `.env` already holds one (a retained store does not know that bearer)."""
    base = ["--tokens-file", tokens or str(paths.tokens), "--name", AGENT]
    devices = ",".join(cfg["controllers"])
    exists = has_agent_token(paths.tokens) if exists is None else exists
    run = cli or (lambda *args: server_cli(server, *args))
    done = None
    if not exists:
        done = run("add", *base, "--devices", devices, "--tools", "*", "--actor-type", "agent")
    elif rotate or not cfg["env"].get("UNIFI_MCP_TOKEN"):
        done = run("rotate", *base)
    if done is not None:
        lines = done.stdout.split()
        if done.returncode or not lines:
            raise Refused(f"minting the agent token failed: {done.stderr.strip()[:300]}", 5)
        WRITE_ENV.update(paths.env, "UNIFI_MCP_TOKEN", lines[-1])
    scoped = run("set-scope", *base, "--devices", devices, "--tools", ",".join(agent_tools(cfg["mode"], cfg["direct"])), "--yes",
                        *(["--sites", cfg["sites"]] if cfg["sites"] else []))
    if scoped.returncode:
        raise Refused(f"scoping the agent token failed: {scoped.stderr.strip()[:300]}", 5)


def configure(paths: Paths) -> None:
    cfg = settings(paths)
    server = binary(paths, cfg["env"])
    if cfg["mode"] == "lab":
        check_write_version(server)
        if (cfg["env"].get("UNIFI_ALLOW_PRIVATE_API") or "").lower() == "false":
            print("warning: UNIFI_ALLOW_PRIVATE_API=false in lab mode; change-set kinds that need the private API will fail", file=sys.stderr)
    require_manager()
    paths.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    paths.root.chmod(0o700)
    inventory_changed = False
    if not cfg["controllers_file"]:
        paths.secrets.mkdir(mode=0o700, exist_ok=True)
        paths.secrets.chmod(0o700)
        WRITE_ENV.write_private(paths.secrets / f"{cfg['name']}.key", cfg["key"] + "\n")
        if cfg["ca"]:
            WRITE_ENV.write_private(paths.ca, Path(cfg["ca"]).read_text())
        wanted = json.dumps({"version": 1, "devices": {cfg["name"]: cfg["entry"]}}, indent=2) + "\n"
        # SIGHUP re-reads the inventory too, but a changed endpoint or site is applied cleanly by a restart
        inventory_changed = not paths.controllers.is_file() or paths.controllers.read_text() != wanted
        WRITE_ENV.write_private(paths.controllers, wanted)
    mint_agent_token(paths, cfg, server)
    if is_active():  # the server keeps its token store in memory until it is signalled
        systemctl("kill", "-s", "HUP", UNIT)
    if not cfg["env"].get("UNIFI_MCP_PORT"):
        WRITE_ENV.update(paths.env, "UNIFI_MCP_PORT", cfg["port"])
    paths.unit.parent.mkdir(parents=True, exist_ok=True)
    wanted_unit = render_unit(paths, cfg, server)
    changed = not paths.unit.is_file() or paths.unit.read_text() != wanted_unit
    paths.unit.write_text(wanted_unit)
    systemctl("daemon-reload")
    if (changed or inventory_changed) and is_active():  # a flag that left the unit, or a new inventory, must reach the process
        systemctl("try-restart", UNIT)
    print(f"configured {cfg['mode']} UniFi MCP on 127.0.0.1:{cfg['port']} ({paths.unit})")


def need_unit(paths: Paths) -> None:
    require_manager()
    if not paths.unit.is_file():
        raise Refused(f"{paths.unit} is missing; run `unifi-enable.sh configure` first")


def unit_server(unit: str) -> str:
    """The executable the rendered unit's ExecStart runs (what systemd will really start), or empty."""
    found = re.search(r"^ExecStart=(\S+)", unit, re.M)
    return found[1] if found else ""


def gate_start(paths: Paths) -> None:
    """Before start/restart: a lab-mode unit needs a write-capable server, judged on the unit's own ExecStart path."""
    unit = paths.unit.read_text()
    if LAB_FLAG in unit:
        check_write_version(unit_server(unit))


def live_command_line(pid: str | None = None) -> list:
    """Arguments of the running service's main process (from /proc; `pid` for a system unit), empty when it is not running."""
    try:
        pid = int(pid) if pid is not None else main_pid()
        return Path(f"/proc/{pid}/cmdline").read_bytes().decode(errors="replace").split("\0") if pid > 0 else []
    except OSError:
        return []


def status(paths: Paths) -> None:
    env = read_env(paths)
    active = systemctl("is-active", UNIT, check=False).stdout.strip() if shutil.which("systemctl") else "no service manager"
    try:
        version = subprocess.run([binary(paths, env), "--version"], capture_output=True, text=True).stdout.strip()
    except Refused as why:
        version = str(why)
    private = "on" if private_api(env.get("UNIFI_WRITE_MODE") or "read-only", (env.get("UNIFI_ALLOW_PRIVATE_API") or "").lower()) else "off"
    print(f"unit: {active or 'unknown'}\nversion: {version}\nmode: {env.get('UNIFI_WRITE_MODE') or 'read-only'}\n"
          f"private API: {private}\ndirect-commit: {'on' if direct_commit(env) else 'off'}\napproval window: {env.get('UNIFI_APPROVAL_TIMEOUT_SECS') or DEFAULT_TIMEOUT}s\n"
          f"listen: 127.0.0.1:{env.get('UNIFI_MCP_PORT') or DEFAULT_PORT}")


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


def tool_result(reply: dict) -> dict | None:
    """The JSON object a tools/call reply carries (structured content or the first text block); None when it errored."""
    result = reply.get("result", {})
    if reply.get("error") or result.get("isError"):
        return None
    if isinstance(result.get("structuredContent"), dict):
        return result["structuredContent"]
    try:
        return json.loads(result["content"][0]["text"])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def live(env: dict, controllers: list, problems: list, mode: str = "read-only", direct: bool = False) -> None:
    """Ask the running server as the agent: tool list, then `unifimcp_status` (mode and per-controller reachability and version)."""
    token, url = env.get("UNIFI_MCP_TOKEN", ""), f"http://127.0.0.1:{env.get('UNIFI_MCP_PORT') or DEFAULT_PORT}/mcp"
    if not token:
        return problems.append("UNIFI_MCP_TOKEN is empty in .env")
    try:
        init, session = mcp(url, token, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "netclaw-diagnose", "version": "1"}}})
        mcp(url, token, {"jsonrpc": "2.0", "method": "notifications/initialized"}, session)
        tools, _ = mcp(url, token, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, session)
        reply, _ = mcp(url, token, {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                    "params": {"name": "unifimcp_status", "arguments": {}}}, session)
    except urllib.error.HTTPError as err:
        return problems.append("HALT: the server rejected the agent token (401); re-run configure" if err.code == 401 else f"HALT: server answered HTTP {err.code}")
    except (OSError, ValueError) as err:
        return problems.append(f"HALT: cannot reach {url}: {err}")
    names = [t.get("name", "") for t in tools.get("result", {}).get("tools", [])]
    version = init.get("result", {}).get("serverInfo", {}).get("version", "?")
    print(f"live: {version} answered, {len(names)} tools")
    found = VERSION_RE.search(str(version))
    if mode != "read-only" and (not found or tuple(int(n) for n in found.groups()) < min_write_version()):
        raise Refused(f"HALT: the running server reports version {version}; writes need >= {'.'.join(map(str, min_write_version()))}", 3)
    wanted = agent_tools(mode, direct)
    if set(names) - set(wanted):
        problems.append("the agent token can see tools it should not: " + ", ".join(sorted(set(names) - set(wanted))))
    if set(wanted) - set(names):
        problems.append("the agent token cannot see: " + ", ".join(sorted(set(wanted) - set(names))))
    report = tool_result(reply)
    if report is None:
        return problems.append("HALT: unifimcp_status did not answer")
    if bool(report.get("lab_mode")) != (mode == "lab"):
        problems.append(f"unifimcp_status reports lab_mode={str(bool(report.get('lab_mode'))).lower()} but UNIFI_WRITE_MODE={mode}; re-run configure and restart")
    reported = {c.get("name"): c for c in report.get("controllers") or [] if isinstance(c, dict)}
    for name in controllers:
        info = reported.get(name) or {}
        found = VERSION_RE.search(str(info.get("controller_version", "")))
        if not info.get("reachable"):
            problems.append(f"HALT: controller {name} is not reachable from the server, or it rejected the API key")
        elif not found:
            problems.append(f"HALT: controller {name} reported no version")
        elif tuple(int(n) for n in found.groups()) < MIN_CONTROLLER:
            problems.append(f"HALT: controller {name} reports {found[0]}; NetClaw needs {'.'.join(map(str, MIN_CONTROLLER))} or later")
        else:
            print(f"live: controller {name} {found[0]} reachable")


def private_problems(paths: Paths, cfg: dict) -> list:
    """Every credential or state file and directory must be owner-only."""
    files = [paths.tokens] + ([Path(cfg["controllers_file"])] if cfg["controllers_file"] else
                              [paths.controllers, paths.secrets / f"{cfg['name']}.key"] + ([paths.ca] if cfg["ca"] else []))
    found = [f"{path} is missing" for path in files if not path.is_file()]
    found += [f"{path} is not private (mode {oct(path.stat().st_mode & 0o777)})" for path in files if path.is_file() and path.stat().st_mode & 0o077]
    found += [f"{path} is not private (mode {oct(path.stat().st_mode & 0o777)})" for path in (paths.root, paths.secrets)
              if path.is_dir() and path.stat().st_mode & 0o077]
    return found


def diagnose(paths: Paths, with_live: bool) -> None:
    try:
        cfg = settings(paths)
    except Refused as why:
        raise Refused(str(why), 5) from None
    problems = private_problems(paths, cfg)
    unit = paths.unit.read_text() if paths.unit.is_file() else ""
    if not unit:
        problems.append(f"{paths.unit} is missing")
    if re.search(r"@[A-Z_]+@", unit):
        problems.append("the unit still has a template placeholder; re-run configure")
    lab = cfg["mode"] == "lab"
    if lab:
        check_write_version(unit_server(unit) or binary(paths, cfg["env"]))
        if unit and LAB_FLAG not in unit:
            problems.append("lab mode is set but the unit has no --lab-mode; re-run configure")
    if cfg["direct"] and unit and DIRECT_FLAG not in unit:
        problems.append(f"UNIFI_ALLOW_DIRECT_COMMIT=true but the unit has no {DIRECT_FLAG}; re-run configure")
    problems += [f"unit contains {flag}" for flag in forbidden(cfg["mode"], cfg["direct"]) if flag in unit]
    running = live_command_line()
    problems += [f"the running server has {flag} on its command line" for flag in forbidden(cfg["mode"], cfg["direct"]) if flag in running]
    if unit and "--host 127.0.0.1" not in unit:
        problems.append("unit is not bound to 127.0.0.1")
    try:
        records = json.loads(paths.tokens.read_text()).get("tokens", []) if paths.tokens.is_file() else []
    except ValueError:
        records = []
        problems.append(f"{paths.tokens} is not valid JSON")
    problems += [f"token {t.get('name')} allows self-approval" for t in records if (t.get("grant") or {}).get("self_approval")]
    if not (paths.root / "bin" / "installed.json").is_file() and not cfg["env"].get("UNIFI_MCP_BIN"):
        problems.append("bin/installed.json is missing (the pinned install was not recorded)")
    try:
        if subprocess.run([binary(paths, cfg["env"]), "--version"], capture_output=True, text=True).returncode:
            problems.append("the server binary does not run")
    except Refused as why:
        problems.append(str(why))
    if not cfg["env"].get("UNIFI_MCP_TOKEN"):
        problems.append("UNIFI_MCP_TOKEN is empty in .env")
    if with_live:
        live(cfg["env"], cfg["controllers"], problems, cfg["mode"], cfg["direct"])
    if problems:
        raise Refused("diagnose failed:\n  " + "\n  ".join(problems), 5)
    print("diagnose ok")


def remove(paths: Paths, purge: bool) -> None:
    if shutil.which("systemctl"):
        stopped = systemctl("stop", UNIT, check=False).returncode == 0
        # Deleting credentials under a still-running server would report a removal that did not happen.
        if not stopped and systemctl("is-active", UNIT, check=False).stdout.strip() not in ("inactive", "failed"):
            raise Refused(f"could not stop {UNIT}; nothing was removed. Stop it, then run remove again", 5)
        systemctl("disable", UNIT, check=False)
    paths.unit.unlink(missing_ok=True)
    if shutil.which("systemctl"):
        systemctl("daemon-reload", check=False)
    helper = Path(__file__).resolve().parents[1] / "lib" / "external-binary.sh"
    done = subprocess.run(["bash", "-c", 'source "$1"; extbin_remove unifi', "_", str(helper)], capture_output=True, text=True,
                          env={**os.environ, "RUNTIME_HOME": str(paths.home)})
    if done.returncode:
        raise Refused(f"removing the binary failed: {done.stderr.strip()[:300]}", 5)
    if purge:
        shutil.rmtree(paths.root, ignore_errors=True)
        print("purged; UNIFI_* values in .env are left for you to remove")
    else:
        print(f"removed the unit and binary; config and credentials kept in {paths.root} (--purge deletes them)")


def sys_path(path: str) -> Path:
    return Path(SYSROOT + path)


def system_installed() -> bool:
    return sys_path(SYS_UNIT).is_file()


def sudo(*argv: str, user: str = "", stdin: str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    """One privileged command (UNIFI_SUDO overrides `sudo`); a secret only ever travels on stdin, never argv."""
    prefix = shlex.split(os.environ.get("UNIFI_SUDO") or "sudo")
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
    first = shlex.split(os.environ.get("UNIFI_SUDO") or "sudo")[0]
    if not shutil.which(first) or not shutil.which("systemctl"):
        raise Refused("the system form needs sudo and systemd", 4)
    print("sudo is needed once for the system form; you may be asked for your password")
    if sudo("-n", "true", check=False).returncode:  # sudo-rs `-v` asks for a password even under NOPASSWD, so try that first
        sudo("-v")


def packaging_file(paths: Paths, env: dict, kind: str) -> Path:
    """A file of the verified tarball's packaging/systemd kept beside the installed binary."""
    found = Path(binary(paths, env)).resolve().parent / "packaging" / "systemd" / f"rustunifimcp.{kind}"
    if not found.is_file():
        raise Refused(f"the verified tarball's packaging file {found} is missing; reinstall with `install.sh --add unifi`", 5)
    return found


def render_system_unit(template: str, cfg: dict) -> str:
    """The tarball's own unit, hardening verbatim, with only ExecStart replaced: loopback plain HTTP, no remote allowed-host,
    allowed-origin or TLS flags, no --lab-mode, no --allow-self-approval, --allow-direct-commit only with the flag (so no placeholder is left)."""
    flags = (f"--controllers-file {SYS_ETC}/controllers.json --tokens-file {SYS_LIB}/tokens.json --state-file {SYS_LIB}/changesets.json "
             f"--approval-timeout-secs {cfg['timeout']} --audit-hmac-key-file {SYS_LIB}/audit-hmac.key --transport streamable-http "
             f"--host 127.0.0.1 --port {cfg['port']} --audit-format json --audit-log-file {SYS_LIB}/audit.jsonl" + (f" {DIRECT_FLAG}" if cfg["direct"] else ""))
    unit, count = re.subn(r"^ExecStart=(?:.*\\\n)*.*\n", lambda _: f"ExecStart={SYS_BIN} {flags}\n", template, count=1, flags=re.M)
    if count != 1 or re.search(r"@[A-Z_]+@", unit):
        raise Refused("the tarball's unit has no ExecStart or a placeholder this build does not know; reinstall or report it", 5)
    return unit


def migrate_system(paths: Paths) -> None:
    """Move the service to a system unit under `unifimcp` (research D2, D3); safe to re-run until it succeeds."""
    cfg = settings(paths, migrating=True)
    if cfg["mode"] != "two-person":
        raise Refused("set UNIFI_WRITE_MODE=two-person in .env before migrate-system")
    server = str(Path(binary(paths, cfg["env"])).resolve())
    check_write_version(server)
    unit = render_system_unit(packaging_file(paths, cfg["env"], "service").read_text(), cfg)
    sysusers, tmpfiles = packaging_file(paths, cfg["env"], "sysusers"), packaging_file(paths, cfg["env"], "tmpfiles")
    begin_sudo()
    if shutil.which("systemctl"):  # the user unit holds the same port
        systemctl("stop", UNIT, check=False)
    sudo("systemd-sysusers", str(sysusers))
    sudo("systemd-tmpfiles", "--create", str(tmpfiles))
    sudo("install", "-m", "0755", "-o", "root", "-g", "root", "-D", server, SYS_BIN)
    ca = cfg["entry"].get("ca_pem_path")
    if ca:  # a public CA certificate: root-owned and world-readable, in a place ProtectHome=yes does not hide
        sudo("install", "-m", "0644", "-o", "root", "-g", "root", cfg["ca"], ca)
    sudo("install", "-d", "-m", "0700", "-o", SERVICE_USER, "-g", SERVICE_USER, f"{SYS_ETC}/secrets")
    put(f"{SYS_ETC}/controllers.json", json.dumps({"version": 1, "devices": {cfg["name"]: cfg["entry"]}}, indent=2) + "\n")
    put(cfg["entry"]["api_key_file"], cfg["key"] + "\n")
    # the user-unit token store and change-set state were writable by the agent's account (a planted human token would
    # approve its plans, a forged change set is an approval record), so the system form starts both fresh; only the audit log comes across
    first = sudo("test", "-f", f"{SYS_LIB}/tokens.json", check=False).returncode != 0
    if first:
        sudo("rm", "-f", f"{SYS_LIB}/changesets.json")  # the server starts an absent state file empty
    if sudo("test", "-f", f"{SYS_LIB}/audit-hmac.key", check=False).returncode != 0:
        put(f"{SYS_LIB}/audit-hmac.key", secrets.token_hex(32) + "\n")  # fresh; the user unit's key is not carried (research D3, T041)
    if paths.audit.is_file():  # history a `remove` kept is never overwritten: the incoming log is filed beside it
        kept = sudo("test", "-f", f"{SYS_LIB}/audit.jsonl", check=False).returncode == 0
        target = f"{SYS_LIB}/audit.user-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}.jsonl" if kept else f"{SYS_LIB}/audit.jsonl"
        sudo("install", "-m", "0600", "-o", SERVICE_USER, "-g", SERVICE_USER, str(paths.audit), target)
    mint_agent_token(paths, cfg, SYS_BIN, f"{SYS_LIB}/tokens.json", not first, service_cli, rotate=not first)
    if not cfg["env"].get("UNIFI_MCP_PORT"):
        WRITE_ENV.update(paths.env, "UNIFI_MCP_PORT", cfg["port"])
    put(SYS_UNIT, unit, "0644", "root")
    for verb in (("daemon-reload",), ("enable", SYSUNIT), ("restart", SYSUNIT)):
        sudo("systemctl", *verb)
    # only now that the system copy runs: drop everything the agent's account could read or edit
    if shutil.which("systemctl"):
        systemctl("disable", UNIT, check=False)
    paths.unit.unlink(missing_ok=True)
    for gone in (paths.tokens, paths.state, paths.audit, paths.hmac, paths.controllers, paths.ca):
        gone.unlink(missing_ok=True)
    shutil.rmtree(paths.secrets, ignore_errors=True)
    WRITE_ENV.update(paths.env, "UNIFI_API_KEY", "")
    print(f"migrated to {SYSUNIT} running as {SERVICE_USER}; UNIFI_API_KEY is blank in {paths.env}")
    print("tokens and open change sets from the user unit were not carried over: restart the gateway for the new UNIFI_MCP_TOKEN, "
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
    if (read_env(paths).get("UNIFI_WRITE_MODE") or "read-only") not in ("read-only", "lab"):
        raise Refused("set UNIFI_WRITE_MODE to read-only or lab, and UNIFI_API_KEY, in .env before migrate-user")
    cfg = settings(paths)
    server = binary(paths, cfg["env"])
    if cfg["mode"] == "lab":
        check_write_version(server)
    require_manager()
    begin_sudo()
    for verb in ("stop", "disable"):
        sudo("systemctl", verb, SYSUNIT, check=False)
    paths.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    # audit logs filed by a re-migration (audit.user-*.jsonl) are history too; the agent cannot list SYS_LIB itself
    found = sudo("find", SYS_LIB, "-maxdepth", "1", "-type", "f", "-name", "audit.user-*.jsonl", "-printf", "%f\n", check=False).stdout
    archives = [name for name in found.split() if re.fullmatch(r"audit\.user-\d{8}T\d{6}Z\.jsonl", name)]
    for name in ("tokens.json", "changesets.json", "audit.jsonl", "audit-hmac.key", *archives):
        if sudo("test", "-f", f"{SYS_LIB}/{name}", check=False).returncode == 0:
            sudo("install", "-m", "0600", "-o", str(os.getuid()), "-g", str(os.getgid()), f"{SYS_LIB}/{name}", str(paths.root / name))
    drop_human_tokens(paths.tokens)
    configure(paths)
    sudo("rm", "-rf", SYS_UNIT, SYS_BIN, SYS_ETC, SYS_LIB)
    sudo("systemctl", "daemon-reload")
    systemctl("enable", UNIT)
    systemctl("restart", UNIT)
    print(f"migrated back to the user unit ({cfg['mode']}); the {SERVICE_USER} account is left in place")


def system_show(*props: str) -> dict:
    out = subprocess.run(["systemctl", "show", SYSUNIT, *[f"-p{prop}" for prop in props]], capture_output=True, text=True).stdout
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def diagnose_system(paths: Paths, with_live: bool) -> None:
    """Two-person separation checks (research D2): system scope, service user, nothing of the service writable by this user."""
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
    started = info.get("ExecStart", "")
    running = live_command_line(info.get("MainPID", "0"))
    problems += [f"the running service has {flag} on its command line" for flag in forbidden("two-person", cfg["direct"]) if flag in running]
    problems += [f"the service command line has {flag}" for flag in forbidden("two-person", cfg["direct"]) if flag in started]
    if cfg["direct"] and started and DIRECT_FLAG not in started:
        problems.append(f"UNIFI_ALLOW_DIRECT_COMMIT=true but the service has no {DIRECT_FLAG}; re-run configure")
    if started and "--host 127.0.0.1" not in started:
        problems.append("the service is not bound to 127.0.0.1")
    unit_file = sys_path(SYS_UNIT)
    if unit_file.is_file() and re.search(r"@[A-Z_]+@", unit_file.read_text()):
        problems.append(f"{SYS_UNIT} still has a template placeholder; re-run migrate-system")
    if paths.unit.is_file():
        problems.append(f"the user unit {paths.unit} still exists; it must be gone")
    for path, what, rights in ((f"{SYS_LIB}/tokens.json", "token store", (os.R_OK, os.W_OK)), (f"{SYS_LIB}/audit-hmac.key", "audit HMAC key", (os.R_OK, os.W_OK)),
                               (f"{SYS_ETC}/secrets/{cfg['name']}.key", "controller API key", (os.R_OK, os.W_OK)),
                               (f"{SYS_LIB}/changesets.json", "change-set state", (os.W_OK,)), (f"{SYS_ETC}/controllers.json", "controllers file", (os.W_OK,)),
                               (SYS_BIN, "server binary", (os.W_OK,))):
        if any(os.access(sys_path(path), right) for right in rights):  # each right on its own: readable-only is still a leak
            problems.append(f"the {what} {path} is readable or writable by this user; two-person separation is not in place")
    # -k ignores a cached timestamp, so only NOPASSWD (or root) passes: either lets the agent read the secrets above.
    # Any NOPASSWD grant fails, even a narrow one: `NOPASSWD: /usr/bin/cat` reads them too and `true` would not show it.
    if os.geteuid() == 0:
        problems.append("diagnose runs as root; run it as the agent's account, which must not be root")
    elif shutil.which(shlex.split(os.environ.get("UNIFI_SUDO") or "sudo")[0]) and (
            sudo("-k", "-n", "true", check=False).returncode == 0 or "NOPASSWD" in sudo("-k", "-n", "-l", check=False).stdout):
        problems.append("this user has passwordless sudo, so the agent could read the approver's token; "
                        "two-person needs an agent account with no NOPASSWD sudo grant")
    if not sys_path(SYS_BIN).is_file():
        problems.append(f"the server binary {SYS_BIN} is missing")
    else:
        check_write_version(str(sys_path(SYS_BIN)))
    if not cfg["env"].get("UNIFI_MCP_TOKEN"):
        problems.append("UNIFI_MCP_TOKEN is empty in .env")
    if with_live:
        live(cfg["env"], cfg["controllers"], problems, "two-person", cfg["direct"])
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
        return print(f"unit: {active} (system, {SERVICE_USER})\nversion: {version}\nmode: {env.get('UNIFI_WRITE_MODE') or 'read-only'}\n"
                     f"private API: {'on' if private_api('two-person', (env.get('UNIFI_ALLOW_PRIVATE_API') or '').lower()) else 'off'}\n"
                     f"direct-commit: {'on' if direct_commit(env) else 'off'}\n"
                     f"approval window: {env.get('UNIFI_APPROVAL_TIMEOUT_SECS') or DEFAULT_TIMEOUT}s\n"
                     f"listen: 127.0.0.1:{env.get('UNIFI_MCP_PORT') or DEFAULT_PORT}")
    begin_sudo()
    if cmd in ("stop", "disable"):
        sudo("systemctl", "stop", SYSUNIT)
        if cmd == "disable":
            sudo("systemctl", "disable", SYSUNIT)
        return
    cfg = settings(paths, system=True)
    check_write_version(str(sys_path(SYS_BIN)))
    if cmd in ("configure", "enable"):  # controllers and secrets are the operator's in /etc/unifimcp; NetClaw only re-scopes its token
        mint_agent_token(paths, cfg, SYS_BIN, f"{SYS_LIB}/tokens.json", True, service_cli)
        print(f"re-scoped the agent token for two-person ({SYSUNIT})")
    changed = False
    if cmd in ("configure", "enable"):  # the unit carries NetClaw's flags (port, window); keep it current
        if not cfg["env"].get("UNIFI_MCP_PORT"):
            WRITE_ENV.update(paths.env, "UNIFI_MCP_PORT", cfg["port"])
        wanted = render_system_unit(packaging_file(paths, cfg["env"], "service").read_text(), cfg)
        changed = not sys_path(SYS_UNIT).is_file() or sys_path(SYS_UNIT).read_text() != wanted
        if changed:
            put(SYS_UNIT, wanted, "0644", "root")
            sudo("systemctl", "daemon-reload")
    if cmd == "configure":
        if changed:
            sudo("systemctl", "try-restart", SYSUNIT)  # applies the new unit without starting a stopped one
        elif system_show("ActiveState").get("ActiveState") == "active":  # the server keeps its token store until signalled
            sudo("systemctl", "kill", "-s", "HUP", SYSUNIT)
        return
    if cmd == "enable":
        sudo("systemctl", "enable", SYSUNIT)
    sudo("systemctl", "restart" if cmd in ("enable", "restart") else "start", SYSUNIT)


def remove_system(purge: bool) -> None:
    """Remove the system unit and binary; /etc/unifimcp and /var/lib/unifimcp stay unless --purge."""
    if not any(sys_path(path).exists() for path in (SYS_UNIT, SYS_BIN, SYS_ETC, SYS_LIB)):
        return
    begin_sudo()
    for verb in ("stop", "disable"):
        sudo("systemctl", verb, SYSUNIT, check=False)
    sudo("rm", "-rf", SYS_UNIT, SYS_BIN, *([SYS_ETC, SYS_LIB] if purge else []))
    sudo("systemctl", "daemon-reload")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="unifi-enable.sh", description=__doc__.splitlines()[0])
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
        elif args.cmd in ("enable", "start", "restart") and read_env(paths).get("UNIFI_WRITE_MODE") == "two-person":
            settings(paths)  # exit 6 naming migrate-system
        if args.cmd in ("enable", "configure"):
            configure(paths)
        if args.cmd == "enable":
            systemctl("enable", UNIT)
        if args.cmd in ("enable", "start", "stop", "restart", "disable"):
            need_unit(paths)
            if args.cmd in ("enable", "start", "restart"):
                gate_start(paths)
            # a running service must be restarted so it reads the new unit, inventory and tokens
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

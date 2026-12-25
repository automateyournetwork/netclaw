#!/usr/bin/env python3
"""Configure and run the pinned rustunifimcp as a `systemd --user` service (spec 305, read-only and lab modes).

    enable | disable | configure | start | stop | restart | status | diagnose [--live] | remove [--purge]

Reads `<runtime-home>/.env`; never installs software. Exit codes: 0 ok, 2 usage/configuration error,
3 version gate refused, 4 service manager unavailable, 5 diagnose failure, 6 two-person requested without the system form.
UNIFI_WRITE_MODE is read-only or lab (`--lab-mode` waives the second approver only and needs a server >= minWriteVersion);
two-person is not supported in this build. The controller API key is rendered to a 0600 file
and the agent token goes straight into `.env`; neither is ever printed, logged or put on a command line. Stdlib only.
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
from urllib.parse import urlsplit

UNIT = "netclaw-unifi-mcp.service"
AGENT = "netclaw-agent"
DEFAULT_PORT = "30033"
DEFAULT_TIMEOUT = "900"
MIN_CONTROLLER = (10, 5, 67)
LAB_FLAG = "--lab-mode"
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
# Nothing but loopback plain HTTP and no self-approval or direct commit; --lab-mode is allowed only in lab (see forbidden()).
FORBIDDEN_FLAGS = ("--allow-direct-commit", "--allow-self-approval", "--allowed-host", "--allowed-origin",
                   "--allow-insecure-bind", "--allow-no-auth", "--tls-cert", "--tls-key")
VERSION_RE = re.compile(r"\b(\d+)\.(\d+)\.(\d+)\b")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
UNSAFE_PATH = re.compile(r"[\s%$\"'\\]")  # systemd would split or expand these inside ExecStart


def agent_tools(mode: str) -> list:
    """The tools the agent token may see in `mode`."""
    return AGENT_TOOLS + (CHANGE_SET_TOOLS if mode == "lab" else [])


def forbidden(mode: str) -> tuple:
    """Flags that are findings in the unit or on the running process for `mode`."""
    return FORBIDDEN_FLAGS if mode == "lab" else FORBIDDEN_FLAGS + (LAB_FLAG,)


class Refused(Exception):
    """A refusal with its exit code and the fix."""

    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), Path(__file__).with_name(f"{name}.py"))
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
    """Lab turns the private API on unless explicitly false (most change-set kinds need it); read-only only when explicitly true."""
    return private == "true" or (mode == "lab" and private != "false")


def min_write_version() -> tuple:
    """The lowest server version allowed to write, from the pin file (`servers.unifi.minWriteVersion`)."""
    pins = Path(os.environ.get("NETCLAW_EXTBIN_PINS") or Path(__file__).resolve().parent.parent / "config" / "external-binaries.json")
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


def settings(paths: Paths) -> dict:
    """Validate `.env` and return the effective settings; refuses before anything is written."""
    env = read_env(paths)
    approvers = sorted(key for key in env if key.startswith("UNIFI_APPROVER"))
    if approvers:
        raise Refused(f"{', '.join(approvers)} in .env: approver credentials never belong in the agent's environment; remove them")
    mode = env.get("UNIFI_WRITE_MODE") or "read-only"
    if mode == "two-person":
        raise Refused("two-person mode needs the system unit under the unifimcp user, which this build does not provide yet", 6)
    if mode not in ("read-only", "lab"):
        raise Refused(f"UNIFI_WRITE_MODE={mode} is not supported in this build; use read-only or lab")
    private = (env.get("UNIFI_ALLOW_PRIVATE_API") or "").lower()
    if private not in ("", "true", "false"):
        raise Refused("UNIFI_ALLOW_PRIVATE_API must be true, false or empty")
    # shortcut: empty UNIFI_AGENT_SITES omits --sites (no site restriction), so clearing it later keeps the stored grant; pass "*" to reset.
    sites = [site.strip() for site in (env.get("UNIFI_AGENT_SITES") or "").split(",") if site.strip()]
    if not all(site == "*" or NAME_RE.match(site) for site in sites):
        raise Refused("UNIFI_AGENT_SITES must be a comma-separated list of site names (letters, digits, '.', '_' and '-') or '*'")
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
    found = {"env": env, "mode": mode, "port": port, "timeout": timeout, "private": private_api(mode, private), "sites": ",".join(sites), "controllers_file": controllers_file}
    if controllers_file:
        if not Path(controllers_file).is_file():
            raise Refused(f"UNIFI_CONTROLLERS_FILE {controllers_file} does not exist")
        return {**found, "controllers": check_controllers_file(controllers_file)}
    name = env.get("UNIFI_CONTROLLER_NAME") or "unifi"
    endpoint, key, site = env.get("UNIFI_ENDPOINT", ""), env.get("UNIFI_API_KEY", ""), env.get("UNIFI_SITE") or "default"
    missing = [k for k, v in (("UNIFI_ENDPOINT", endpoint), ("UNIFI_API_KEY", key)) if not v]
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
    entry = {"endpoint": endpoint, "site": site, "api_key_file": str(paths.secrets / f"{name}.key"), "allow_private_api": found["private"]}
    if ca:
        entry["ca_pem_path"] = str(paths.ca)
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
             + (f" {LAB_FLAG}" if cfg["mode"] == "lab" else ""))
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
SystemCallErrorNumber=EPERM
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


def mint_agent_token(paths: Paths, cfg: dict, server: str) -> None:
    """Create the agent token (read tools only), then scope it to the configured controllers, mode and sites.

    The secret is the one line the server prints; it goes to .env, never to argv or output."""
    base = ["--tokens-file", str(paths.tokens), "--name", AGENT]
    devices = ",".join(cfg["controllers"])
    done = None
    if not has_agent_token(paths.tokens):
        done = server_cli(server, "add", *base, "--devices", devices, "--tools", "*", "--actor-type", "agent")
    elif not cfg["env"].get("UNIFI_MCP_TOKEN"):
        done = server_cli(server, "rotate", *base)
    if done is not None:
        lines = done.stdout.split()
        if done.returncode or not lines:
            raise Refused(f"minting the agent token failed: {done.stderr.strip()[:300]}", 5)
        WRITE_ENV.update(paths.env, "UNIFI_MCP_TOKEN", lines[-1])
    scoped = server_cli(server, "set-scope", *base, "--devices", devices, "--tools", ",".join(agent_tools(cfg["mode"])), "--yes",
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


def live_command_line() -> list:
    """Arguments of the running service's main process (from /proc), empty when it is not running."""
    try:
        pid = main_pid()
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
          f"private API: {private}\napproval window: {env.get('UNIFI_APPROVAL_TIMEOUT_SECS') or DEFAULT_TIMEOUT}s\n"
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


def live(env: dict, controllers: list, problems: list, mode: str = "read-only") -> None:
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
    if mode == "lab" and (not found or tuple(int(n) for n in found.groups()) < min_write_version()):
        raise Refused(f"HALT: the running server reports version {version}; lab mode needs >= {'.'.join(map(str, min_write_version()))}", 3)
    wanted = agent_tools(mode)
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
    problems += [f"unit contains {flag}" for flag in forbidden(cfg["mode"]) if flag in unit]
    running = live_command_line()
    problems += [f"the running server has {flag} on its command line" for flag in forbidden(cfg["mode"]) if flag in running]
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
        live(cfg["env"], cfg["controllers"], problems, cfg["mode"])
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
    helper = Path(__file__).with_name("lib") / "external-binary.sh"
    done = subprocess.run(["bash", "-c", 'source "$1"; extbin_remove unifi', "_", str(helper)], capture_output=True, text=True,
                          env={**os.environ, "RUNTIME_HOME": str(paths.home)})
    if done.returncode:
        raise Refused(f"removing the binary failed: {done.stderr.strip()[:300]}", 5)
    if purge:
        shutil.rmtree(paths.root, ignore_errors=True)
        print("purged; UNIFI_* values in .env are left for you to remove")
    else:
        print(f"removed the unit and binary; config and credentials kept in {paths.root} (--purge deletes them)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="unifi-enable.sh", description=__doc__.splitlines()[0])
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

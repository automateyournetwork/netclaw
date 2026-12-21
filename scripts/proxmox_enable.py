#!/usr/bin/env python3
"""Configure and run the pinned rust-proxmoxmcp as a `systemd --user` service (spec 286, read-only mode).

    enable | disable | configure | start | stop | restart | status | diagnose [--live] | remove [--purge]

Reads `<runtime-home>/.env`; never installs software. Exit codes: 0 ok, 2 usage/configuration error,
3 version gate refused, 4 service manager unavailable, 5 diagnose failure, 6 two-person without the system form.
Lab, two-person and direct-commit are not supported in this build and are refused. Stdlib only.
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


class Paths:
    def __init__(self):
        self.home = Path(os.environ.get("RUNTIME_HOME") or Path.home() / ".openclaw")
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


def settings(paths: Paths) -> dict:
    """Validate `.env` and return the effective settings; refuses before anything is written."""
    env = read_env(paths)
    approvers = sorted(key for key in env if key.startswith("PROXMOX_APPROVER"))
    if approvers:
        raise Refused(f"{', '.join(approvers)} in .env: approver credentials never belong in the agent's environment; remove them")
    mode = env.get("PROXMOX_WRITE_MODE") or "read-only"
    if mode == "two-person":
        raise Refused("two-person mode needs the system unit (migrate-system), which this build does not provide", 6)
    if mode != "read-only":
        raise Refused(f"PROXMOX_WRITE_MODE={mode} is not yet supported in this build; only read-only is")
    port = env.get("PROXMOX_MCP_PORT") or DEFAULT_PORT
    if not (port.isdigit() and 1024 <= int(port) <= 65535):
        raise Refused(f"PROXMOX_MCP_PORT={port!r} must be 1024-65535")
    if re.search(r"\s", str(paths.root)):
        raise Refused("the runtime home path must not contain whitespace")
    found = {"env": env, "port": port, "clusters_file": env.get("PROXMOX_CLUSTERS_FILE") or ""}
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
    clusters = cfg["clusters_file"] or str(paths.clusters)
    flags = (f"--clusters-file {clusters} --tokens-file {paths.tokens} --state-file {paths.state} "
             f"--transport streamable-http --host 127.0.0.1 --port {cfg['port']} "
             f"--audit-format json --audit-log-file {paths.audit}")
    return f"""[Unit]
Description=NetClaw Proxmox VE MCP (rust-proxmoxmcp, read-only)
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
    """Create or re-scope the read-only agent token; its secret goes to .env from stdin-style, never argv."""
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
    scoped = server_cli(server, "set-scopes", *base, "--tools", "*", "--guests", "*", "--actions", "read", "--yes")
    if scoped.returncode:
        raise Refused(f"narrowing the agent token to read-only failed: {scoped.stderr.strip()[:300]}", 5)


def configure(paths: Paths) -> None:
    cfg = settings(paths)
    server = binary(paths, cfg["env"])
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
    print(f"configured read-only Proxmox MCP on 127.0.0.1:{cfg['port']} ({paths.unit})")


def need_unit(paths: Paths) -> None:
    require_manager()
    if not paths.unit.is_file():
        raise Refused(f"{paths.unit} is missing; run `proxmox-enable.sh configure` first")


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


def mcp(url: str, token: str, body: dict, session: str = "") -> tuple[dict, str]:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if session:
        headers["mcp-session-id"] = session
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=15) as reply:
        text, sid = reply.read().decode(), reply.headers.get("mcp-session-id", "")
    # SSE replies may open with an empty priming event; the answer is the first non-empty data line.
    data = [line[5:].strip() for line in text.splitlines() if line.startswith("data:") and line[5:].strip()]
    return (json.loads(data[0] if data else text) if (data or text.strip()) else {}), sid


def live(paths: Paths, env: dict, clusters: list, problems: list) -> None:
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
    print(f"live: {init.get('result', {}).get('serverInfo', {}).get('version', '?')} answered, {len(names)} tools")
    if not names:
        problems.append("tools/list returned no tools")
    if any(n.startswith("approve_") for n in names):
        problems.append("the agent token can see an approve_* tool")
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
    unit = paths.unit.read_text() if paths.unit.is_file() else ""
    if not unit:
        problems.append(f"{paths.unit} is missing")
    problems += [f"unit contains {flag}" for flag in FORBIDDEN_FLAGS if flag in unit]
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
        live(paths, cfg["env"], cfg["clusters"], problems)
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
    paths = Paths()
    try:
        if args.cmd in ("enable", "configure"):
            configure(paths)
        if args.cmd == "enable":
            systemctl("enable", UNIT)
        if args.cmd in ("enable", "start", "stop", "restart", "disable") and args.cmd != "configure":
            need_unit(paths)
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

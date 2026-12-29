#!/usr/bin/env python3
"""NAVIGATOR change-control MCP: registration and checks for NetClaw (spec 204).

    enable    write the `navigator` stdio registration into the runtime openclaw.json
    hermes    hand a Hermes profile to NAVIGATOR's own `navigator-setup connect hermes`
    status    what is registered, where
    diagnose  offline checks; --live also starts the server and lists its tools
    disable   remove the registration (NAVIGATOR itself, its inventory and credentials are not touched)

NAVIGATOR is installed and set up on the host by its own installer and `navigator-setup`; this script
never installs software, reads credentials or approves anything. Stdlib only.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import select
import shutil
import subprocess
import sys
import time
from pathlib import Path

SERVER = "navigator"
CHAT_PLUGINS = ("navigator-guard", "navigator-reply")
APPROVAL_PLUGIN = "push-approve"
# A tool whose name says it approves would let the agent approve its own change. NAVIGATOR has none;
# diagnose --live proves it on the installed version.
APPROVE_RE = re.compile(r"approv|pushok|push_ok|consent", re.I)
REQUIRED_TOOLS = ("change", "device", "inventory")


class Refused(Exception):
    def __init__(self, message: str, code: int = 2):
        super().__init__(message)
        self.code = code


def say(msg: str = "") -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ paths
def navigator_home() -> Path:
    return Path(os.environ.get("NAVIGATOR_HOME") or Path.home() / "navigator").expanduser()


def default_command() -> Path:
    found = shutil.which("navigator-mcp")
    return Path(found) if found else navigator_home() / ".venv" / "bin" / "navigator-mcp"


def default_bootstrap() -> Path:
    return Path(os.environ.get("NAVIGATOR_BOOTSTRAP") or "~/.config/navigator/navigator.yml").expanduser()


def runtime_home(home: str | None) -> Path:
    return Path(home or os.environ.get("OPENCLAW_HOME") or Path.home() / ".openclaw").expanduser()


def config_path(home: Path) -> Path:
    override = os.environ.get("OPENCLAW_CONFIG_PATH")
    if override:
        return Path(override)
    for cand in (home / "openclaw.json", home / "config" / "openclaw.json"):
        if cand.exists():
            return cand
    return home / "openclaw.json"


def hermes_profile_dir(profile: str) -> Path:
    return Path(os.environ.get("HERMES_HOME") or Path.home() / ".hermes").expanduser() / "profiles" / profile


# ------------------------------------------------------------------ openclaw.json
def load_config(path: Path) -> dict:
    if not path.exists():
        return {}
    if path.is_symlink() or not path.is_file():
        raise Refused(f"{path} is not a regular file; refusing to edit it")
    try:
        data = json.loads(path.read_text() or "{}")
    except json.JSONDecodeError as e:
        raise Refused(f"{path} is not valid JSON ({e.msg} at line {e.lineno}); nothing changed") from None
    if not isinstance(data, dict):
        raise Refused(f"{path}: top level is not an object; nothing changed")
    return data


def save_config(path: Path, data: dict) -> Path | None:
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = None
    if path.exists():
        backup = path.with_name(f"{path.name}.bak-navigator-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(path, backup)
        os.chmod(backup, 0o600)
    tmp = path.with_name(path.name + ".tmp-navigator")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return backup


def registration(command: Path, bootstrap: Path) -> dict:
    return {"command": str(command), "args": [], "transport": "stdio",
            "env": {"NAVIGATOR_BOOTSTRAP": str(bootstrap)}}


def _servers(data: dict) -> dict:
    return data.get("mcpServers") or {}


# ------------------------------------------------------------------ commands
def cmd_enable(a) -> int:
    command = Path(a.command).expanduser() if a.command else default_command()
    bootstrap = Path(a.bootstrap).expanduser() if a.bootstrap else default_bootstrap()
    if not command.is_absolute() or not bootstrap.is_absolute():
        raise Refused("--command and --bootstrap must be absolute paths")
    if not a.dry_run and not (command.is_file() and os.access(command, os.X_OK)):
        raise Refused(f"navigator-mcp not found at {command}. Install NAVIGATOR first (docs/NAVIGATOR.md, step 1) "
                      "or pass --command")
    if not a.dry_run and not bootstrap.is_file():
        raise Refused(f"no NAVIGATOR settings at {bootstrap}. Run `navigator-setup` on this host first "
                      "(docs/NAVIGATOR.md, step 2) or pass --bootstrap")
    path = config_path(runtime_home(a.home))
    data = load_config(path)
    want = registration(command, bootstrap)
    have = _servers(data).get(SERVER)
    if have == want:
        say(f"already enabled in {path}")
        return 0
    if a.dry_run:
        say(f"would write mcpServers.{SERVER} in {path}:")
        say(json.dumps({SERVER: want}, indent=2))
        return 0
    data.setdefault("mcpServers", {})[SERVER] = want
    backup = save_config(path, data)
    say(f"enabled: mcpServers.{SERVER} in {path}" + (f" (backup {backup.name})" if backup else ""))
    say("restart the gateway to load it, then: scripts/integrations/navigator-enable.sh diagnose --live")
    return 0


def cmd_hermes(a) -> int:
    setup = shutil.which("navigator-setup") or str(navigator_home() / ".venv" / "bin" / "navigator-setup")
    argv = [setup, "connect", "hermes", "--profile", a.profile]
    if a.approvals:
        if a.approvals == a.profile:
            raise Refused("the approval bot must be a different profile from the chat profile")
        argv += ["--approvals", a.approvals]
    if a.no_restart:
        argv.append("--no-restart")
    if a.dry_run or not Path(setup).is_file():
        say(("would run: " if a.dry_run else "navigator-setup not found; run it yourself: ") + " ".join(argv))
        return 0 if a.dry_run else 2
    return subprocess.run(argv).returncode


def _block(lines: list[str], start: int, indent: int) -> list[str]:
    """The lines under lines[start] that are indented deeper than `indent` (blank lines kept)."""
    out = []
    for ln in lines[start + 1:]:
        if ln.strip() and (len(ln) - len(ln.lstrip())) <= indent:
            break
        out.append(ln)
    return out


def yaml_keys(text: str, top: str) -> list[str]:
    """Direct child keys of a top-level mapping, e.g. the servers under mcp_servers (no YAML library)."""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if re.match(rf"^{re.escape(top)}:\s*(#.*)?$", ln):
            body = [b for b in _block(lines, i, 0) if b.strip() and not b.lstrip().startswith("#")]
            if not body:
                return []
            ind = min(len(b) - len(b.lstrip()) for b in body)
            return [m.group(1) for b in body if len(b) - len(b.lstrip()) == ind
                    for m in [re.match(r"\s*([^\s:#][^:]*):", b)] if m]
    return []


def yaml_list(text: str, top: str, key: str) -> list[str]:
    """Items of top.key when it is a block list, e.g. plugins.enabled."""
    lines = text.splitlines()
    for i, ln in enumerate(lines):
        if re.match(rf"^{re.escape(top)}:\s*(#.*)?$", ln):
            sub = _block(lines, i, 0)
            for j, s in enumerate(sub):
                m = re.match(rf"^(\s+){re.escape(key)}:\s*(.*)$", s)
                if not m:
                    continue
                inline = m.group(2).strip()
                if inline.startswith("["):
                    return [x.strip().strip("'\"") for x in inline.strip("[]").split(",") if x.strip()]
                return [re.sub(r"\s+#.*$", "", b.strip()[1:].strip()).strip("'\"")
                        for b in _block(sub, j, len(m.group(1))) if b.strip().startswith("-")]
    return []


def _hermes_state(profile: str | None, approvals: str | None) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if not profile:
        return out
    pdir = hermes_profile_dir(profile)
    cfg = pdir / "config.yaml"
    if not cfg.is_file():
        return [("FAIL", f"Hermes profile {profile}: no {cfg}")]
    text = cfg.read_text()
    has_server = SERVER in yaml_keys(text, "mcp_servers")
    out.append(("OK" if has_server else "FAIL", f"Hermes profile {profile}: mcp_servers.{SERVER} "
                                                + ("present" if has_server else "missing")))
    enabled = yaml_list(text, "plugins", "enabled")
    if APPROVAL_PLUGIN in enabled:
        out.append(("FAIL", f"Hermes profile {profile}: the {APPROVAL_PLUGIN} plugin is enabled. The chat bot must "
                            "never be able to approve: enable it only in the separate approval profile"))
    else:
        out.append(("OK", f"Hermes profile {profile}: {APPROVAL_PLUGIN} not enabled (the chat bot cannot approve)"))
        if (pdir / "plugins" / APPROVAL_PLUGIN).is_dir():
            out.append(("WARN", f"Hermes profile {profile}: plugins/{APPROVAL_PLUGIN} is present but not enabled; "
                                "remove it so it cannot be enabled by mistake"))
    for p in CHAT_PLUGINS:
        if p not in enabled:
            out.append(("WARN", f"Hermes profile {profile}: plugin {p} not enabled (navigator-setup connect hermes)"))
    if approvals:
        acfg = hermes_profile_dir(approvals) / "config.yaml"
        if approvals == profile:
            out.append(("FAIL", "approval profile is the chat profile"))
        elif not acfg.is_file() or APPROVAL_PLUGIN not in yaml_list(acfg.read_text(), "plugins", "enabled"):
            out.append(("FAIL", f"approval profile {approvals}: {APPROVAL_PLUGIN} not enabled"))
        else:
            atext = acfg.read_text()
            if SERVER in yaml_keys(atext, "mcp_servers"):
                out.append(("FAIL", f"approval profile {approvals}: has mcp_servers.{SERVER}; the approval bot "
                                    "needs no agent tools"))
            else:
                out.append(("OK", f"approval profile {approvals}: {APPROVAL_PLUGIN} enabled, separate from {profile}"))
    return out


def _openclaw_state(home: str | None) -> tuple[list[tuple[str, str]], dict | None]:
    path = config_path(runtime_home(home))
    try:
        reg = _servers(load_config(path)).get(SERVER)
    except Refused as e:
        return [("FAIL", str(e))], None
    if not reg:
        return [("INFO", f"not registered in {path}")], None
    rows = [("OK", f"registered in {path}")]
    cmd = Path(reg.get("command") or "")
    rows.append(("OK", f"command {cmd}") if cmd.is_file() and os.access(cmd, os.X_OK)
                else ("FAIL", f"command {cmd} is missing or not executable"))
    boot = Path((reg.get("env") or {}).get("NAVIGATOR_BOOTSTRAP") or "")
    rows.append(("OK", f"settings {boot}") if boot.is_file() else ("FAIL", f"settings file {boot} is missing"))
    return rows, reg


def cmd_status(a) -> int:
    rows, _ = _openclaw_state(a.home)
    rows += _hermes_state(a.hermes_profile, a.approvals)
    for s, m in rows:
        say(f"[{s}] {m}")
    return 0


def _rpc_tools(command: str, env: dict, timeout: float) -> list[dict]:
    """initialize + tools/list over stdio (newline-delimited JSON-RPC)."""
    p = subprocess.Popen([command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         env={**os.environ, **env}, text=True)
    try:
        def send(obj):
            p.stdin.write(json.dumps(obj) + "\n")
            p.stdin.flush()

        def recv(want_id):
            end = time.time() + timeout
            while time.time() < end:
                r, _, _ = select.select([p.stdout], [], [], max(0.1, end - time.time()))
                if not r:
                    continue
                line = p.stdout.readline()
                if not line:
                    raise Refused("the server closed its output before answering", 1)
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("id") == want_id:
                    if "error" in msg:
                        raise Refused(f"server error: {msg['error'].get('message')}", 1)
                    return msg["result"]
            raise Refused(f"no answer within {timeout:.0f} s", 1)

        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "netclaw-navigator-check", "version": "1"}}})
        recv(1)
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        return recv(2).get("tools") or []
    finally:
        p.kill()
        p.wait()


def check_tools(names: list[str]) -> list[tuple[str, str]]:
    rows = []
    missing = [t for t in REQUIRED_TOOLS if t not in names]
    rows.append(("FAIL", f"tools missing: {', '.join(missing)}") if missing
                else ("OK", f"{len(names)} tools, including {', '.join(REQUIRED_TOOLS)}"))
    bad = [n for n in names if APPROVE_RE.search(n)]
    rows.append(("FAIL", f"a tool can approve: {', '.join(bad)}") if bad
                else ("OK", "no tool can approve: only a person approves, out of band (/pushok)"))
    return rows


def cmd_diagnose(a) -> int:
    rows, reg = _openclaw_state(a.home)
    rows += _hermes_state(a.hermes_profile, a.approvals)
    if a.live:
        if a.tools_file:
            names = [t["name"] for t in json.loads(Path(a.tools_file).read_text()).get("tools", [])]
            rows += check_tools(names)
        else:
            command = (reg or {}).get("command") or (a.command and str(Path(a.command).expanduser())) \
                or str(default_command())
            env = (reg or {}).get("env") or {"NAVIGATOR_BOOTSTRAP": str(default_bootstrap())}
            try:
                rows += check_tools([t["name"] for t in _rpc_tools(command, env, a.timeout)])
            except (OSError, Refused) as e:
                rows.append(("FAIL", f"live tools/list from {command}: {e}"))
    else:
        rows.append(("INFO", "offline only; --live starts the server and checks its tools"))
    for s, m in rows:
        say(f"[{s}] {m}")
    return 1 if any(s == "FAIL" for s, _ in rows) else 0


def cmd_disable(a) -> int:
    path = config_path(runtime_home(a.home))
    data = load_config(path)
    if SERVER not in _servers(data):
        say(f"not registered in {path}; nothing to do")
        return 0
    del data["mcpServers"][SERVER]
    backup = save_config(path, data)
    say(f"disabled: removed mcpServers.{SERVER} from {path} (backup {backup.name if backup else '-'}). "
        "NAVIGATOR, its inventories and credentials are untouched.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="navigator-enable.sh", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enable", help="register navigator-mcp in the runtime openclaw.json")
    e.add_argument("--command", help="absolute path of navigator-mcp (default: on PATH or ~/navigator/.venv/bin)")
    e.add_argument("--bootstrap", help="NAVIGATOR settings file (default ~/.config/navigator/navigator.yml)")
    e.add_argument("--home", help="runtime home (default $OPENCLAW_HOME or ~/.openclaw)")
    e.add_argument("--dry-run", action="store_true")
    h = sub.add_parser("hermes", help="run navigator-setup connect hermes for a Hermes profile")
    h.add_argument("--profile", required=True, help="the NetClaw chat profile")
    h.add_argument("--approvals", help="the separate approval bot profile (made if missing)")
    h.add_argument("--no-restart", action="store_true")
    h.add_argument("--dry-run", action="store_true")
    for name in ("status", "diagnose"):
        s = sub.add_parser(name)
        s.add_argument("--home")
        s.add_argument("--hermes-profile", help="also check this Hermes chat profile")
        s.add_argument("--approvals", help="also check this approval profile")
        if name == "diagnose":
            s.add_argument("--live", action="store_true", help="start the server and check tools/list")
            s.add_argument("--command", help="navigator-mcp to start when it is not registered")
            s.add_argument("--tools-file", help=argparse.SUPPRESS)      # tests: a saved tools/list
            s.add_argument("--timeout", type=float, default=60.0)
    d = sub.add_parser("disable", help="remove the registration")
    d.add_argument("--home")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return {"enable": cmd_enable, "hermes": cmd_hermes, "status": cmd_status,
                "diagnose": cmd_diagnose, "disable": cmd_disable}[a.cmd](a)
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())

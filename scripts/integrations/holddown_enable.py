#!/usr/bin/env python3
"""Holddown change firewall in front of junos-mcp: registration and checks for NetClaw (spec 234).

    enable    make the registered junos-mcp entry start Holddown, here or on a bastion over SSH
    status    what the entry starts
    diagnose  offline checks; --live also starts the entry's command and lists its tools
    disable   put the original junos-mcp entry back

Holddown, its policy and its approver keys are set up by the administrator (docs/HOLDDOWN.md). This
script never installs software, reads device logins, writes a policy or approves a change. Stdlib only.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

SERVER = "junos-mcp"
ADAPTER = "junos"
RECORD_SUFFIX = ".holddown-original.json"
# Holddown's own tools. Seeing one is the proof that Holddown answers, not the Junos server.
OWN_PREFIX = "holddown_"
# Its name says "approval", and all it does is wait for a person's answer.
WAIT_TOOL = "holddown_wait_for_approval"
APPROVE_RE = re.compile(r"approv|allow_signer|consent", re.I)
# Registered servers that can have a login on a router of their own, past Holddown.
OTHER_WAYS = ("pyats-mcp", "multivendor-cli-mcp", "gnmi-mcp", "nso-mcp", "radkit-mcp")
BASTION_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9.-]*")


class Refused(Exception):
    """Nothing was changed, and why."""


def say(msg: str = "") -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ paths
def runtime_home(home: str | None) -> Path:
    return Path(home or os.environ.get("OPENCLAW_HOME") or Path.home() / ".openclaw").expanduser()


def config_path(home: Path) -> Path:
    override = os.environ.get("OPENCLAW_CONFIG_PATH")
    if override:
        return Path(override).expanduser()
    for cand in (home / "openclaw.json", home / "config" / "openclaw.json"):
        if cand.exists():
            return cand
    return home / "openclaw.json"


def record_path(config: Path) -> Path:
    return config.with_name(config.name + RECORD_SUFFIX)


def default_policy() -> Path:
    """Where Holddown itself looks."""
    base = Path(os.environ.get("XDG_CONFIG_HOME") or "~/.config").expanduser()
    return Path(os.environ.get("HOLDDOWN_POLICY") or base / "holddown" / "policy.yaml").expanduser()


# ------------------------------------------------------------------ files
def load_json(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise Refused(f"{path} is missing or not a regular file")
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise Refused(f"{path} is not valid JSON ({e.msg} at line {e.lineno})") from None
    if not isinstance(data, dict):
        raise Refused(f"{path}: top level is not an object")
    return data


def write_private(path: Path, data: dict) -> None:
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".tmp-", dir=path.parent)      # mode 0600
    try:
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(data, indent=2) + "\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def back_up(path: Path) -> Path:
    stem = f"{path.name}.bak-holddown-{time.strftime('%Y%m%d-%H%M%S')}"
    backup, n = path.with_name(stem), 1
    while backup.exists():
        backup, n = path.with_name(f"{stem}-{n}"), n + 1
    fd = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(path.read_bytes())
    return backup


def servers_of(data: dict, path: Path) -> dict:
    """The table that holds junos-mcp: `mcp.servers` (what OpenClaw uses) or the older `mcpServers`."""
    nested = data.get("mcp") if isinstance(data.get("mcp"), dict) else {}
    tables = [t for t in (nested.get("servers"), data.get("mcpServers")) if isinstance(t, dict)]
    holding = [t for t in tables if isinstance(t.get(SERVER), dict)]
    if len(holding) > 1:
        raise Refused(f"{path} has {SERVER} under both mcp.servers and mcpServers; remove one first")
    if not holding:
        raise Refused(f"no {SERVER} entry in {path}. Install the Junos component first: "
                      "./scripts/install.sh --add junos")
    return holding[0]


# ------------------------------------------------------------------ what an entry starts
def starts(entry: dict) -> str:
    """holddown, ssh or direct."""
    name, args = Path(str(entry.get("command") or "")).name, entry.get("args") or []
    if (name == "holddown" or name.startswith("holddown-")) and args[:1] == ["proxy"]:
        return "holddown"
    return "ssh" if name == "ssh" else "direct"


def local_entry(original: dict, command: Path, policy: Path | None) -> dict:
    entry = copy.deepcopy(original)
    entry.update(command=str(command), args=["proxy"])
    if policy:
        entry["env"] = {**(entry.get("env") or {}), "HOLDDOWN_POLICY": str(policy)}
    return entry


def bastion_entry(original: dict, bastion: str, identity: Path) -> dict:
    entry = {k: copy.deepcopy(v) for k, v in original.items() if k not in ("env", "cwd")}
    entry.update(command="ssh", args=["-T", "-i", str(identity), "-o", "IdentitiesOnly=yes",
                                      "-o", "BatchMode=yes", bastion])
    return entry


def init_command(command: Path, original: dict) -> str:
    """The `holddown init` line for the server that is registered now."""
    cwd = Path(original.get("cwd") or ".")
    upstream = [str(original.get("command") or "")] + [str(a) for a in original.get("args") or []]
    # A path in an older registration can be relative to the entry's cwd; Holddown starts elsewhere.
    upstream = [str(cwd / w) if "/" in w and not w.startswith(("/", "~", "-", "$")) and cwd.is_absolute()
                else w for w in upstream]
    return shlex.join([str(command), "init", "--adapter", ADAPTER, "--lab"]) \
        + " <lab-router> --upstream " + shlex.join(upstream)


def policy_upstream(path: Path) -> dict:
    """`adapter` and `command` under `upstream:` in a Holddown policy (no YAML library)."""
    out, inside = {}, False
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            inside = line.split("#")[0].strip() == "upstream:"
            continue
        m = re.match(r"\s+(adapter|command):\s*(.+?)\s*(?:\s#.*)?$", line) if inside else None
        if m:
            out.setdefault(m.group(1), m.group(2).strip("'\""))
    return out


def policy_findings(path: Path) -> list[tuple[str, str]]:
    if not path.is_file():
        return [("FAIL", f"no Holddown policy at {path}")]
    up = policy_upstream(path)
    if Path(up.get("command", "")).name.startswith("holddown"):
        return [("FAIL", f"policy {path}: its upstream command is Holddown itself; it has to start junos-mcp-server")]
    if up.get("adapter") not in (None, ADAPTER):
        return [("FAIL", f"policy {path} is for the adapter {up['adapter']}, not {ADAPTER}")]
    if "adapter" not in up:
        return [("WARN", f"policy {path}: no upstream adapter found; it should be {ADAPTER}")]
    return [("OK", f"policy {path}, adapter {ADAPTER}")]


# ------------------------------------------------------------------ commands
def cmd_enable(a) -> int:
    path = config_path(runtime_home(a.home))
    data = load_json(path)
    servers = servers_of(data, path)
    current, record = servers[SERVER], record_path(path)
    recorded = load_json(record) if record.exists() else None
    guarded = recorded is not None and current == recorded.get("guarded")
    if recorded and not guarded and not a.dry_run and current != recorded.get("original"):
        raise Refused(f"{SERVER} was changed by hand since enable; compare it with {record} first")
    original = recorded["original"] if guarded else current
    if not guarded and starts(current) != "direct":
        raise Refused(f"{SERVER} already starts {starts(current)}, set up without this script; "
                      "put the direct entry back first, or leave it and use diagnose")

    if a.bastion or a.identity:
        if a.command or a.policy:
            raise Refused("--command and --policy are for this machine; on a bastion they are set there")
        if not (a.bastion and a.identity):
            raise Refused("--bastion and --identity go together")
        if not BASTION_RE.fullmatch(a.bastion):
            raise Refused("--bastion has to be user@host")
        identity = Path(a.identity).expanduser().absolute()
        if not identity.is_file():
            raise Refused(f"no key at {identity}. Holddown's deploy/setup-agent.sh makes it (docs/HOLDDOWN.md)")
        want = bastion_entry(original, a.bastion, identity)
    else:
        command = Path(a.command or shutil.which("holddown") or "~/.local/bin/holddown").expanduser().absolute()
        if not (command.is_file() and os.access(command, os.X_OK)):
            raise Refused(f"holddown not found at {command}. Install it first (docs/HOLDDOWN.md, step 1) "
                          "or pass --command")
        policy = Path(a.policy).expanduser().absolute() if a.policy else None
        level, text = policy_findings(policy or default_policy())[0]
        if level == "FAIL":
            raise Refused(f"{text}. To write one for the server registered now, run:\n\n  "
                          + (f"HOLDDOWN_POLICY={shlex.quote(str(policy))} " if policy else "")
                          + init_command(command, original)
                          + "\n\nthen edit the policy and its topology.yaml (docs/HOLDDOWN.md, step 2)")
        want = local_entry(original, command, policy)

    if guarded:
        if current == want:
            say(f"already enabled in {path}")
            return 0
        raise Refused(f"{SERVER} is already behind Holddown with other options; run disable first")
    if a.dry_run:
        # The environment is named and not shown: an entry can hold values.
        shown = {k: (sorted(v) if k == "env" else v) for k, v in want.items()}
        say(f"would change {SERVER} in {path} to (env: names only):")
        say(json.dumps({SERVER: shown}, indent=2))
        return 0
    backup = back_up(path)
    write_private(record, {"server": SERVER, "original": original, "guarded": want})
    servers[SERVER] = want
    write_private(path, data)
    say(f"enabled: {SERVER} in {path} starts Holddown (backup {backup.name})")
    say("restart the gateway to load it, then: scripts/integrations/holddown-enable.sh diagnose --live")
    return 0


def cmd_disable(a) -> int:
    path = config_path(runtime_home(a.home))
    data = load_json(path)
    servers, record = servers_of(data, path), record_path(path)
    if not record.exists():
        if starts(servers[SERVER]) == "direct":
            say(f"{SERVER} in {path} is not behind Holddown; nothing to do")
            return 0
        raise Refused(f"{SERVER} starts {starts(servers[SERVER])}, set up without this script: "
                      "there is no record of the original entry to put back")
    recorded = load_json(record)
    if servers[SERVER] == recorded.get("original"):
        record.unlink()
        say(f"{SERVER} in {path} is already the original entry; removed the old record")
        return 0
    if servers[SERVER] != recorded.get("guarded"):
        raise Refused(f"{SERVER} was changed by hand since enable; compare it with {record} first")
    backup = back_up(path)
    servers[SERVER] = recorded["original"]
    write_private(path, data)
    record.unlink()
    say(f"disabled: {SERVER} in {path} starts the Junos server directly again (backup {backup.name}). "
        "Nothing checks its commits now. Restart the gateway to load it.")
    return 0


def findings(home: str | None) -> tuple[list[tuple[str, str]], dict | None]:
    path = config_path(runtime_home(home))
    try:
        data = load_json(path)
        servers = servers_of(data, path)
        recorded = load_json(record_path(path)) if record_path(path).exists() else {}
    except Refused as e:
        return [("FAIL", str(e))], None
    entry, kind = servers[SERVER], starts(servers[SERVER])
    rows: list[tuple[str, str]] = []
    if kind == "direct":
        return [("FAIL", f"{SERVER} in {path} starts the Junos server directly, not Holddown")], entry
    if recorded and entry != recorded.get("guarded"):
        rows.append(("WARN", f"{SERVER} was changed by hand since enable; disable will not touch it"))
    if kind == "holddown":
        command = Path(entry["command"])
        rows.append(("OK", f"{SERVER} starts {command} on this machine")
                    if command.is_file() and os.access(command, os.X_OK) else
                    ("FAIL", f"{command} is missing, not executable or not an absolute path"))
        set_here = (entry.get("env") or {}).get("HOLDDOWN_POLICY")
        rows += policy_findings(Path(set_here).expanduser() if set_here else default_policy())
        rows.append(("WARN", "one machine: the agent's shell can read the router logins and go round Holddown. "
                             "Use a bastion to enforce it (docs/HOLDDOWN.md)"))
    else:
        args = [str(x) for x in entry.get("args") or []]
        rows.append(("INFO", f"{SERVER} starts ssh to {args[-1] if args else '?'}; only --live can tell what answers"))
        key = Path(args[args.index("-i") + 1]).expanduser() if "-i" in args[:-1] else None
        if key:
            rows.append(("OK", f"agent key {key}") if key.is_file() else ("FAIL", f"agent key {key} is missing"))
        # The direct server's device list, by size only: it holds logins.
        old = [str(x) for x in (recorded.get("original") or {}).get("args") or []]
        listed = Path(old[old.index("-f") + 1]) if "-f" in old[:-1] else None
        if listed and not listed.is_absolute():
            listed = Path(recorded["original"].get("cwd") or ".") / listed
        if listed and listed.is_file() and listed.stat().st_size > len("{}\n"):
            rows.append(("WARN", f"{listed} is not empty: take the router logins off this machine"))
    others = [s for s in OTHER_WAYS if isinstance(servers.get(s), dict) and servers[s].get("enabled") is not False]
    if others:
        rows.append(("WARN", f"also registered: {', '.join(others)}. Give none of them a login on a router "
                             "Holddown guards"))
    return rows, entry


def list_tools(entry: dict, timeout: float) -> list[str]:
    """initialize and tools/list over stdio (newline-delimited JSON-RPC)."""
    env = dict(os.environ)
    for key, value in (entry.get("env") or {}).items():
        # ${NAME} is filled in by OpenClaw at start; here an unset one is left out.
        value = re.sub(r"\$\{(\w+)(?::-([^}]*))?\}", lambda m: os.environ.get(m[1]) or m[2] or "", str(value))
        if value:
            env[key] = value
    proc = subprocess.Popen([entry["command"], *map(str, entry.get("args") or [])], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env=env,
                            cwd=entry.get("cwd") or None)
    lines: queue.Queue = queue.Queue()

    def read():
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    end = time.monotonic() + timeout

    def send(message: dict) -> None:
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        proc.stdin.flush()

    def result(wanted: int) -> dict:
        while True:
            try:
                line = lines.get(timeout=max(0.0, end - time.monotonic()))
            except queue.Empty:
                raise Refused(f"no answer within {timeout:.0f} s") from None
            if line is None:
                raise Refused("it stopped before answering")
            try:
                message = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(message, dict) and message.get("id") == wanted:
                if "error" in message:
                    raise Refused("it answered with an error")
                return message.get("result") or {}

    try:
        send({"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "netclaw-holddown-check", "version": "1"}}})
        result(1)
        send({"method": "notifications/initialized"})
        send({"id": 2, "method": "tools/list", "params": {}})
        return [t["name"] for t in result(2).get("tools") or []]
    finally:
        # Closing its input is how a stdio server is stopped; Holddown then stops the Junos server.
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        reader.join(1)
        proc.stdout.close()


def check_tools(names: list[str]) -> list[tuple[str, str]]:
    own = [n for n in names if n.startswith(OWN_PREFIX)]
    able = [n for n in names if APPROVE_RE.search(n) and n != WAIT_TOOL]
    return [
        ("OK", f"Holddown answers: {len(names)} tools, its own: {', '.join(own)}") if own else
        ("FAIL", f"{len(names)} tools and none is Holddown's: something else answers"),
        ("FAIL", f"a tool may approve a change: {', '.join(able)}") if able else
        ("OK", "no tool can approve a change; a person does, outside the agent"),
    ]


def show(rows: list[tuple[str, str]]) -> None:
    for level, text in rows:
        say(f"[{level}] {text}")


def cmd_status(a) -> int:
    show(findings(a.home)[0])
    return 0


def cmd_diagnose(a) -> int:
    rows, entry = findings(a.home)
    if not a.live:
        rows.append(("INFO", "offline only; --live starts the registered command and checks its tools"))
    elif entry:
        try:
            rows += check_tools(list_tools(entry, a.timeout))
        except (OSError, KeyError, Refused) as e:
            rows.append(("FAIL", f"live check: {e}"))
    show(rows)
    return 1 if any(level == "FAIL" for level, _ in rows) else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="holddown-enable.sh", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("enable", help="make junos-mcp start Holddown")
    e.add_argument("--command", help="path of holddown (default: on PATH, or ~/.local/bin/holddown)")
    e.add_argument("--policy", help="Holddown policy file (default: the one Holddown uses itself)")
    e.add_argument("--bastion", metavar="USER@HOST", help="start Holddown on this host over SSH instead")
    e.add_argument("--identity", metavar="KEY", help="with --bastion: the agent's SSH key")
    e.add_argument("--dry-run", action="store_true", help="show the entry and change nothing")
    s = sub.add_parser("status", help="what junos-mcp starts")
    g = sub.add_parser("diagnose", help="check the setup")
    g.add_argument("--live", action="store_true", help="start the registered command and check tools/list")
    g.add_argument("--timeout", type=float, default=60.0, help="seconds to wait with --live (default 60)")
    d = sub.add_parser("disable", help="put the original junos-mcp entry back")
    for p in (e, s, g, d):
        p.add_argument("--home", help="runtime home (default $OPENCLAW_HOME or ~/.openclaw)")
    return ap


def main(argv: list[str] | None = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        return {"enable": cmd_enable, "status": cmd_status, "diagnose": cmd_diagnose,
                "disable": cmd_disable}[a.cmd](a)
    except Refused as e:
        print(f"refused, nothing changed: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

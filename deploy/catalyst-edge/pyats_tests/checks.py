"""Read-only device checks for the on-box pyATS member (spec 9000). Pure Python, standard library only.

This module does NOT import pyATS, so it is unit-testable anywhere and importable by both the AEtest script
(edge_checks.py, run inside the lean pyATS venv) and the tests. Each check names the read-only `show`/`dir` command(s) that
feed it and turns the raw text into (status, detail) with a small regex. Status is "pass", "fail" or "warn".

Why no Genie parsers: the lean install (requirements-pyats.txt) leaves Genie out on purpose (2 GB disk / 2 GB RAM IOx quota).
Every check below reads one or two numbers or keywords, which a regex does reliably. If a future check genuinely needs
parsed output, add `genie.libs.parser` to requirements-pyats.txt and say why in that check's comment.
"""
from __future__ import annotations
import re
import socket
from dataclasses import dataclass, field
from typing import Callable, Optional

FORBIDDEN = re.compile(r"(\breload\b|write\s+erase|\bformat\b|\bconfigure\b|\bconf\s+t|\bdelete\b|\bcopy\b|\bclear\b|\bdebug\b|"
                       r"\bwrite\b|\btest\b|\|\s*(redirect|tee|append))", re.I)
READ_ONLY = re.compile(r"^(show|dir)\s+\S", re.I)


def assert_read_only(command: str) -> str:
    """Refuse anything that is not a plain show/dir. Applied to every command before it reaches the device."""
    command = " ".join(command.split())
    if not READ_ONLY.match(command) or FORBIDDEN.search(command):
        raise PermissionError(f"command not allowed for read-only checks: {command[:60]}")
    return command


def _res(status: str, detail: str) -> dict:
    return {"status": status, "detail": detail}


# ---- evaluators: text -> (status, detail), or None when the text is not in the shape this evaluator reads -----------
def ev_cpu(text, ctx):
    m = re.search(r"five minutes:\s*(\d+)%", text or "")
    if not m:
        return None
    v = int(m.group(1))
    return _res("pass" if v < 70 else "fail", f"5-minute CPU {v}% (limit 70%)")


def ev_memory(text, ctx):
    m = re.search(r"Processor Pool Total:\s*(\d+)\s+Used:\s*(\d+)", text or "")
    if not m:   # `show processes memory platform` spelling: "System memory: 7855744K total, 2315816K used, ..."
        m = re.search(r"System memory\s*:\s*(\d+)K total,\s*(\d+)K used", text or "")
    if not m or int(m.group(1)) == 0:
        return None
    pct = round(100 * int(m.group(2)) / int(m.group(1)), 1)
    return _res("pass" if pct < 85 else "fail", f"memory {pct}% used (limit 85%)")


_OK_STATES = {"ok", "normal", "green"}
_BAD_STATES = {"red", "critical", "shutdown", "fault", "faulty", "failed", "fail"}


def ev_temperature(text, ctx):
    states = [s.lower() for s in re.findall(r"(?:TEMPERATURE is|Temperature State:)\s*(\w+)", text or "", re.I)]
    states += [s.lower() for s in re.findall(r"^\s*\S.*\s(Green|Yellow|Red|Normal)\s+\d+", text or "", re.M | re.I)]
    if not states:
        return None
    bad = [s for s in states if s in _BAD_STATES]
    warn = [s for s in states if s not in _OK_STATES and s not in _BAD_STATES]
    if bad:
        return _res("fail", f"{len(bad)} of {len(states)} temperature readings critical ({', '.join(sorted(set(bad)))})")
    if warn:
        return _res("warn", f"{len(warn)} of {len(states)} temperature readings elevated ({', '.join(sorted(set(warn)))})")
    return _res("pass", f"all {len(states)} temperature readings normal")


def ev_feeds(text, ctx):
    # Event-feed health is Border-side state (syslog, SNMP trap, gNMI, RESTCONF), not switch state; the app passes it in.
    feeds = (ctx or {}).get("feeds") or {}
    if not feeds:
        return _res("unknown", "feed health is Border-side state and was not supplied to this run (see the Feeds card)")
    names = {k: (v.get("status") if isinstance(v, dict) else v) for k, v in feeds.items()}
    return _res("pass" if all(s == "ok" for s in names.values()) else "fail", ", ".join(f"{k} {s}" for k, s in names.items()))


_IFROW = re.compile(r"^(\S+)\s+\S+\s+\w+\s+\w+\s+(administratively down|up|down)\s+(up|down)\s*$", re.M)


def ev_interfaces(text, ctx):
    rows = _IFROW.findall(text or "")
    if not rows:
        return None
    up = sum(1 for _, s, p in rows if s == "up" and p == "up")
    return _res("pass" if up else "fail", f"{up} of {len(rows)} interfaces up/up")


def ev_ntp(text, ctx):
    t = text or ""
    if re.search(r"Clock is synchronized", t, re.I):
        m = re.search(r"stratum\s+(\d+)", t)
        return _res("pass", "clock synchronized" + (f", stratum {m.group(1)}" if m else ""))
    if re.search(r"Clock is unsynchronized", t, re.I):
        return _res("fail", "clock is not synchronized to an NTP server right now (here the switch's NTP source is the Border's time bridge, which restarts with the "
                            "app: after a restart the switch needs several 64-second polls to trust it again)")
    if re.search(r"NTP is not enabled", t, re.I):
        return _res("warn", "NTP is not enabled")
    return None


_CRASHY = re.compile(r"(core|crash|system-report)", re.I)


def ev_crashfiles(text, ctx):
    t = text or ""
    if re.search(r"^%|Error opening|Invalid input", t, re.M):
        return None
    if re.search(r"No files in directory", t, re.I):
        return _res("pass", "no files in crashinfo:")
    names = []
    for line in t.splitlines():
        parts = line.split()
        if len(parts) >= 6 and parts[0].isdigit() and not parts[1].startswith("d"):   # a file row, not a directory row
            names.append(parts[-1])
    hits = [n for n in names if _CRASHY.search(n)]
    if hits:
        return _res("fail", f"{len(hits)} crash/core file(s): " + ", ".join(hits[:3]))
    return _res("pass", f"{len(names)} file(s) in crashinfo:, none are crash or core files")


def ev_aaa(text, ctx):
    # Only the presence of the two lines is read; the command's output is never returned or logged.
    t = text or ""
    new_model = bool(re.search(r"^aaa new-model", t, re.M))
    login = bool(re.search(r"^aaa authentication login", t, re.M))
    if new_model and login:
        return _res("pass", "AAA enabled with a login method list")
    if new_model:
        return _res("warn", "aaa new-model is on but no login authentication list is configured")
    return _res("warn", "AAA is not configured (local login only)")


def ev_errdisable(text, ctx):
    t = text or ""
    if re.search(r"^%|Invalid input", t, re.M):
        return None
    rows = [l for l in t.splitlines() if re.search(r"\berr-disabled\b", l, re.I) and re.match(r"^\S+\s", l) and not l.startswith("Port ")]
    if rows:
        return _res("fail", f"{len(rows)} err-disabled port(s): " + ", ".join(r.split()[0] for r in rows[:4]))
    return _res("pass", "no err-disabled ports")


def ev_stack(text, ctx):
    t = text or ""
    rows = re.findall(r"^\*?\s*(\d+)\s+(Active|Standby|Member)\s+\S+\s+\d+\s+\S+\s+(\S+)", t, re.M | re.I)
    if not rows:
        return None
    bad = [f"switch {n} {st}" for n, _, st in rows if st.lower() != "ready"]
    return _res("fail" if bad else "pass", ("; ".join(bad[:3])) if bad else f"{len(rows)} stack member(s), all Ready")


def ev_sshv2(text, ctx):
    t = text or ""
    if re.search(r"SSH Enabled - version 2\.0", t):
        return _res("pass", "SSH enabled, version 2.0 only")
    if re.search(r"SSH Enabled - version 1\.99", t):
        return _res("warn", "SSH accepts version 1 (1.99); set `ip ssh version 2`")
    if re.search(r"SSH Disabled", t, re.I):
        return _res("fail", "SSH is disabled")
    return None


def ev_uptime(text, ctx):
    t = text or ""
    m = re.search(r"uptime is\s+(.*)", t)
    if not m:
        return None
    u = m.group(1).strip()
    recent = not re.search(r"hour|day|week|year", u)      # only minutes: a reload moments ago
    return _res("warn" if recent else "pass", f"up {u}" + (" (reloaded very recently)" if recent else ""))


def ev_reachability(text, ctx):
    ctx = ctx or {}
    tcp, host = ctx.get("tcp") or tcp_open, ctx.get("host")
    if not host:
        return _res("warn", "no switch host known")
    ssh, rc = tcp(host, 22), tcp(host, 443)
    detail = f"SSH 22 {'open' if ssh else 'closed'}, RESTCONF/HTTPS 443 {'open' if rc else 'closed'}"
    return _res("pass" if ssh and rc else "fail", detail)


def tcp_open(host: str, port: int, timeout: float = 4.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


@dataclass
class Check:
    id: str
    title: str
    evaluate: Callable
    commands: tuple = ()            # candidates, tried in order until one parses; empty = needs no device command
    extra: bool = False             # True for checks the built-in engine does not have


CHECKS = [
    Check("cpu", "CPU under 70% (5 min)", ev_cpu, ("show processes cpu | include CPU utilization",)),
    Check("memory", "Memory under 85%", ev_memory, ("show processes memory | include Processor Pool",
                                                    "show processes memory platform | include System memory")),
    Check("temperature", "All temperature sensors normal", ev_temperature, ("show environment temperature", "show environment all")),
    Check("feeds", "All four event feeds healthy", ev_feeds),
    Check("interfaces", "Interface inventory readable", ev_interfaces, ("show ip interface brief",)),
    Check("ntp", "NTP synchronized", ev_ntp, ("show ntp status",), extra=True),
    Check("crashfiles", "No crash or core files", ev_crashfiles, ("dir crashinfo:",), extra=True),
    Check("reachability", "SSH and RESTCONF reachable", ev_reachability, extra=True),
    Check("aaa", "AAA configured", ev_aaa, ("show running-config | include ^aaa (new-model|authentication login)",), extra=True),
    Check("errdisable", "No err-disabled ports", ev_errdisable, ("show interfaces status err-disabled",), extra=True),
    Check("stack", "Stack members all Ready", ev_stack, ("show switch",), extra=True),
    Check("sshv2", "SSH version 2 only", ev_sshv2, ("show ip ssh",), extra=True),
    Check("uptime", "Not reloaded in the last hour", ev_uptime, ("show version | include uptime is",), extra=True),
]
BY_ID = {c.id: c for c in CHECKS}
CATALOG = [{"id": c.id, "title": c.title, "engine": "pyats" if c.extra else "both"} for c in CHECKS]


def run_check(check: Check, execute: Optional[Callable[[str], str]], ctx: dict) -> dict:
    """Run one check. `execute(command) -> text` talks to the device (None when there is no device session).
    Never raises: a failed read is a warn/fail with the reason, not an absent result."""
    try:
        if not check.commands:
            out = check.evaluate(None, ctx)
        elif execute is None:
            return {**_res("fail", "no device session"), "command": check.commands[0]}
        else:
            out, used = None, check.commands[0]
            for cmd in check.commands:
                used = cmd
                out = check.evaluate(execute(assert_read_only(cmd)), ctx)
                if out is not None:
                    break
            if out is None:
                return {**_res("warn", f"could not read a usable answer from `{used}`"), "command": used}
            return {**out, "command": used}
        return out or _res("warn", "no result")
    except PermissionError as exc:
        return _res("fail", str(exc))
    except Exception as exc:
        return _res("warn", f"{type(exc).__name__}: {str(exc)[:140]}")

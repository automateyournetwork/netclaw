"""Pure helpers for the /edge dashboard cards: `show ip interface brief` parsing and interface-counter rows. Read-only; no I/O."""
from __future__ import annotations
import re

_IP = re.compile(r"^(\d{1,3}(?:\.\d{1,3}){3}|unassigned)$", re.I)
_YESNO = {"YES", "NO"}
_STATUS_WORDS = ("administratively down", "up", "down", "deleted", "standby", "reset")


def _row(tokens):
    """tokens: Interface IP OK? Method Status... Protocol. Returns a dict or None."""
    if len(tokens) < 6 or not _IP.match(tokens[1]) or tokens[2].upper() not in _YESNO:
        return None
    name, ip, rest = tokens[0], tokens[1], tokens[4:]
    protocol = rest[-1]
    status = " ".join(rest[:-1])
    if not status:
        return None
    return {"interface": name, "ip": ip.lower() if ip.lower() == "unassigned" else ip, "ok": tokens[2].upper(), "method": tokens[3],
            "status": status, "protocol": protocol,
            "up": status.lower() == "up" and protocol.lower() == "up"}


def parse_ip_interface_brief(text):
    """Parse IOS-XE `show ip interface brief` into rows [{interface, ip, ok, method, status, protocol, up}].
    Tolerates the header, blank lines, 'administratively down', and a long interface name wrapped onto its own line."""
    rows, pending = [], None
    for raw in str(text or "").splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().lower().startswith("interface ") or line.strip().startswith(("show ", "#")):
            pending = None if not line.strip() else pending
            continue
        toks = line.split()
        if pending and raw[:1].isspace():
            toks = [pending] + toks
        pending = None
        r = _row(toks)
        if r:
            rows.append(r)
        elif len(toks) == 1:
            pending = toks[0]
    return rows


def l3_view(text, show_unassigned=False):
    rows = parse_ip_interface_brief(text)
    shown = [r for r in rows if show_unassigned or r["ip"] != "unassigned"]
    return {"rows": shown, "total": len(rows), "assigned": sum(1 for r in rows if r["ip"] != "unassigned")}


COUNTER_KEYS = ("in-octets", "out-octets", "in-errors", "out-errors", "in-discards", "out-discards")


def counter_rows(interfaces):
    """metrics.Sampler 'interfaces' rows (or metrics.interface_rows output) -> compact table rows. Counters stay None when unknown."""
    out = []
    for r in interfaces or []:
        if not isinstance(r, dict) or not r.get("name"):
            continue
        c = r.get("counters") or {}
        oper = str(r.get("oper") or "")
        up = bool(r.get("up")) if "up" in r else ("ready" in oper)
        out.append({"name": r["name"], "oper": oper, "admin": str(r.get("admin") or ""), "up": up,
                    "counters": {k: (c.get(k) if c.get(k) is None or isinstance(c.get(k), str) or c.get(k) < 1 << 53 else str(c.get(k))) for k in COUNTER_KEYS}})
    return out

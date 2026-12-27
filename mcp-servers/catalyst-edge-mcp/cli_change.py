"""Narrow, server-built CLI alternative for a Loopback change (create / update description / delete), used only when the switch has no NETCONF
candidate datastore. The CLI text is DERIVED HERE from the structured NETCONF the form or the NetBox pull already sent: the browser never
supplies command text, so what is approved (the netconf plus these lines, both in the approval hash) is exactly what runs.

Everything is validated as command text: the interface number is digits only and in range, the description is one line of a small printable
set (no newline, no control character, no '?', '!', quotes or backslash), and the XML must contain nothing but the one Loopback element."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

NC = "urn:ietf:params:xml:ns:netconf:base:1.0"
NATIVE = "http://cisco.com/ns/yang/Cisco-IOS-XE-native"
DESC_RE = re.compile(r"^[A-Za-z0-9 _.,:;/()@+#=\-]{1,200}$")
MAX_LOOPBACK = 2147483647
CLI_ERROR = re.compile(r"^\s*%|invalid input|incomplete command|ambiguous command|unrecognized command", re.I | re.M)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def derive(operation: str, target: str, netconf: str | None):
    """-> {"cli": [...], "name": "Loopback200", "number": 200, "description": str|None, "undo_kind": ...} or None when the change is
    outside the narrow set (the NETCONF path alone then applies)."""
    if not netconf or operation not in ("create", "update", "delete"):
        return None
    low = netconf.lower()
    if "<!doctype" in low or "<!entity" in low or len(netconf) > 4000:
        return None
    try:
        root = ET.fromstring(netconf)
    except ET.ParseError:
        return None
    if _local(root.tag) != "config":
        return None
    kids = list(root)
    if len(kids) != 1 or _local(kids[0].tag) != "native":
        return None
    ifs = list(kids[0])
    if len(ifs) != 1 or _local(ifs[0].tag) != "interface":
        return None
    lbs = list(ifs[0])
    if len(lbs) != 1 or _local(lbs[0].tag) != "Loopback":
        return None
    lb = lbs[0]
    parts = {_local(c.tag): (c.text or "") for c in lb}
    if set(parts) - {"name", "description"} or len(list(lb)) != len(parts):
        return None
    num = parts.get("name", "")
    if not re.fullmatch(r"[0-9]{1,10}", num) or int(num) > MAX_LOOPBACK:
        return None
    num = str(int(num))                                     # no leading zeros: Loopback007 would be a different spelling
    name = f"Loopback{num}"
    if target != f"interface {name}":
        return None
    nc_op = lb.attrib.get(f"{{{NC}}}operation", "")
    desc = parts.get("description")
    if desc is not None and not DESC_RE.fullmatch(desc):
        return None
    if operation == "delete":
        if nc_op != "delete" or desc is not None:
            return None
        return {"cli": [f"no interface {name}"], "name": name, "number": int(num), "description": None}
    if nc_op not in ("", "merge", "create"):
        return None
    if operation == "update" and not desc:
        return None
    lines = [f"interface {name}"] + ([f"description {desc}"] if desc else [])
    return {"cli": lines, "name": name, "number": int(num), "description": desc}


def cli_failed(output: str) -> str | None:
    """The first error line of a configuration CLI session, or None. A switch reports a refused line as '% Invalid input ...'."""
    m = CLI_ERROR.search(output or "")
    if not m:
        return None
    line = (output or "")[m.start():].splitlines()[0].strip()
    return line[:160] or "the switch refused a configuration line"

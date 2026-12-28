"""Pure parsers for the Hardware / Spanning tree / CDP cards (spec 9000). No device access, no heavy imports.

Each parser returns None when the text is unreadable (empty or a CLI error) so callers show "unknown", never "healthy".
Written against IOS XE 26.02 style output (Catalyst 9300); tolerant of stacks, missing PSUs and odd lines.
"""
from __future__ import annotations
import re

_CLI_ERR = re.compile(r"^\s*%\s*(Invalid|Incomplete|Ambiguous|Unrecognized|Authorization failed|Command authorization)", re.M | re.I)


def unreadable(text) -> bool:
    t = str(text or "").strip()
    return not t or bool(_CLI_ERR.search(t))


def _int(s, default=None):
    try:
        return int(s)
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------- hardware
_FS = re.compile(r"^\s*\*?\s*(\d+)\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+:)\s*$")


def parse_file_systems(text):
    if unreadable(text):
        return None
    out = []
    for line in str(text).splitlines():
        m = _FS.match(line)
        if not m:
            continue
        size, free, typ, flags, name = int(m[1]), int(m[2]), m[3], m[4], m[5]
        if size <= 0 or typ.lower() not in ("disk", "flash", "usbflash"):
            continue
        used = max(0, size - free)
        out.append({"name": name, "size": size, "free": free, "used": used, "type": typ,
                    "pct": round(100.0 * used / size, 1)})
    return out


_PSU = re.compile(r"^\s*(\d+[A-Za-z]?)\s+(\S+)\s+(\S+)\s+(.+?)\s*$")


def parse_power(text):
    """Rows like `1A  PWR-C1-1100WAC-P  DCC2340L0AB  OK  Good  Good  1100` or `1B  Not Present`."""
    if unreadable(text):
        return None
    out = []
    for line in str(text).splitlines():
        s = line.strip()
        m = re.match(r"^(\d+[A-Za-z])\s+Not Present\s*$", s, re.I)
        if m:
            out.append({"slot": m[1], "model": "", "status": "Not Present", "watts": None, "present": False})
            continue
        m = _PSU.match(line)
        if not m or not re.match(r"^\d+[A-Za-z]$", m[1]):
            continue
        rest = m[4].split()
        status = rest[0] if rest else "unknown"
        if len(rest) > 1 and rest[0].lower() in ("not", "no", "failed") and rest[1].lower() in ("ok", "present", "output"):
            status = " ".join(rest[:2])
        if len(rest) > 2 and [w.lower() for w in rest[:3]] == ["no", "input", "power"]:
            status = "No Input Power"
        watts = _int(rest[-1]) if rest and rest[-1].isdigit() else None
        out.append({"slot": m[1], "model": m[2], "status": status, "watts": watts, "present": True})
    return out


_FAN_ROW = re.compile(r"^\s*(\d+)\s+(\d+)\s+(\d+|N/A)\s+(OK|FAILED?|NOT PRESENT|[A-Za-z]+)\b(?:\s+(?:Front|Back|Side|N/A).*)?\s*$", re.I)
_FAN = re.compile(r"^\s*(?:Switch\s+(\d+)\s+)?FAN\s+(\S+)\s+is\s+(.+?)\s*$", re.I)


def parse_fans(text):
    if unreadable(text):
        return None
    out = []
    for line in str(text).splitlines():
        m = _FAN.match(line)
        if m:
            name = f"Sw{m[1]} fan {m[2]}" if m[1] else f"fan {m[2]}"
            out.append({"name": name, "status": m[3].strip()})
            continue
        t = _FAN_ROW.match(line)    # table form (IOS XE 17+/26): `  1   1   5440   OK   Front to Back`
        if t:
            out.append({"name": f"Sw{t[1]} fan {t[2]}", "status": t[4].strip()})
    return out


def parse_temps(text):
    """Block form: `Switch 1: SYSTEM TEMPERATURE is OK` + `Inlet Temperature Value: 29 Degree Celsius` ..."""
    if unreadable(text):
        return None
    out, cur = [], None
    for line in str(text).splitlines():
        s = line.strip()
        m = re.match(r"^Switch\s+(\d+):\s*SYSTEM TEMPERATURE is\s+(.+)$", s, re.I)
        if m:
            cur = {"sensor": f"Switch {m[1]} system", "value": None, "state": m[2].strip(), "yellow": None, "red": None}
            out.append(cur)
            continue
        if cur is None:
            continue
        m = re.match(r"^(\w[\w ]*?)\s*Temperature Value\s*:\s*(-?\d+)", s, re.I)
        if m:
            cur["value"] = int(m[2])
            if m[1].strip():
                cur["sensor"] = cur["sensor"].split(" system")[0] + " " + m[1].strip().lower()
            continue
        m = re.match(r"^Temperature State\s*:\s*(\S+)", s, re.I)
        if m:
            cur["state"] = m[1].upper()
            continue
        m = re.match(r"^(Yellow|Red) Threshold\s*:\s*(-?\d+)", s, re.I)
        if m:
            cur[m[1].lower()] = int(m[2])
    return out


def parse_switch(text):
    if unreadable(text):
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^\s*(\*?)\s*(\d+)\s+(Active|Standby|Member)\s+([0-9a-f.]{14})\s+(\d+)\s+(\S+)\s+(.+?)\s*$", line, re.I)
        if m:
            out.append({"num": int(m[2]), "role": m[3].title(), "mac": m[4], "priority": int(m[5]),
                        "version": m[6], "state": m[7], "local": bool(m[1])})
    return out


def disk_level(pct):
    return "high" if pct >= 95 else "attention" if pct >= 85 else "ok"


def hw_status_ok(s) -> bool:
    return str(s).strip().lower() in ("ok", "good", "normal", "green", "present", "on", "ready", "active", "standby", "member")


# ---------------------------------------------------------------- spanning tree
def parse_stp_summary(text):
    """-> {"running": bool, "mode": str, "root_for": [vlan..], "vlans": [{name, blocking, listening, learning, forwarding, active}]}"""
    if unreadable(text):
        return None
    t = str(text)
    if re.search(r"No spanning tree instance exists", t, re.I):
        return {"running": False, "mode": "", "root_for": [], "vlans": []}
    m = re.search(r"Switch is in\s+(\S+)\s+mode", t, re.I)
    root_for = []
    for mm in re.finditer(r"Root bridge for:\s*(.+)", t, re.I):
        root_for += [v.strip() for v in re.split(r"[,\s]+", mm[1]) if v.strip() and v.strip().lower() != "none"]
    vlans = []
    for line in t.splitlines():
        r = re.match(r"^\s*((?:VLAN|MST)\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$", line, re.I)
        if r:
            vlans.append({"name": r[1].upper(), "blocking": int(r[2]), "listening": int(r[3]), "learning": int(r[4]),
                          "forwarding": int(r[5]), "active": int(r[6])})
    if not m and not vlans:
        return None
    return {"running": True, "mode": (m[1].lower() if m else ""), "root_for": root_for, "vlans": vlans}


_ROOT = re.compile(r"^\s*((?:VLAN|MST)\d+)\s+(\d+)\s+([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*(.*?)\s*$", re.I)


def parse_stp_root(text):
    if unreadable(text):
        return None
    if re.search(r"No spanning tree instance exists", str(text), re.I):
        return []
    out = []
    for line in str(text).splitlines():
        m = _ROOT.match(line)
        if m:
            this = bool(re.search(r"This bridge is the root", m[8], re.I))
            out.append({"vlan": m[1].upper(), "priority": int(m[2]), "root_id": m[3], "cost": int(m[4]),
                        "is_root": this, "root_port": "" if this else m[8]})
    return out


def parse_age(s):
    """'00:12:34' -> seconds; '1d02h', '2w3d' -> seconds; None if odd."""
    s = str(s or "").strip()
    m = re.match(r"^(\d+):(\d+):(\d+)$", s)
    if m:
        return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
    parts = re.findall(r"(\d+)([wdhms])", s)
    if parts and "".join(a + b for a, b in parts) == s:
        mult = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
        return sum(int(a) * mult[b] for a, b in parts)
    return None


def parse_stp_detail(text):
    """-> {"instances": [{vlan, tc_count, tc_age_s, tc_age, tc_from}], "ports": [{vlan, port, role, state, broken}]}"""
    if unreadable(text):
        return None
    inst, ports, cur = [], [], None
    for line in str(text).splitlines():
        m = re.match(r"^\s*((?:VLAN|MST)\d+)\s+is executing", line, re.I)
        if m:
            cur = {"vlan": m[1].upper(), "tc_count": None, "tc_age_s": None, "tc_age": "", "tc_from": ""}
            inst.append(cur)
            continue
        if cur is not None:
            m = re.search(r"Number of topology changes\s+(\d+)\s+last change occurred\s+(\S+)\s+ago", line, re.I)
            if m:
                cur["tc_count"], cur["tc_age"], cur["tc_age_s"] = int(m[1]), m[2], parse_age(m[2])
                continue
            m = re.match(r"^\s*from\s+(\S+)\s*$", line, re.I)
            if m:
                cur["tc_from"] = m[1]
                continue
        m = re.match(r"^\s*Port\s+\d+\s+\((\S+)\)\s+of\s+((?:VLAN|MST)\d+)\s+is\s+(.+?)\s*$", line, re.I)
        if m:
            st = m[3]
            broken = re.search(r"broken\s*\(([^)]*)\)", st, re.I)
            if broken:
                ports.append({"vlan": m[2].upper(), "port": m[1], "role": "", "state": "broken", "broken": broken[1]})
            else:
                words = st.split()
                ports.append({"vlan": m[2].upper(), "port": m[1], "role": words[0].lower() if words else "",
                              "state": words[1].lower() if len(words) > 1 else "", "broken": ""})
    if not inst and not ports:
        if re.search(r"No spanning tree instance exists", str(text), re.I):
            return {"instances": [], "ports": []}
        return None
    return {"instances": inst, "ports": ports}


def parse_stp_inconsistent(text):
    """-> list of {vlan, type, port}; [] when none; None when unreadable."""
    if unreadable(text):
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^\s*((?:VLAN|MST)\d+)\s+(\S+)\s+(.+?)\s*$", line, re.I)
        if m and "inconsistent" in m[3].lower():
            out.append({"vlan": m[1].upper(), "type": m[3].strip(), "port": m[2]})
    return out


def stp_port_counts(ports):
    c = {}
    for p in ports:
        k = f"{p['role'] or '?'} {p['state'] or '?'}".strip()
        c[k] = c.get(k, 0) + 1
    return c


# ---------------------------------------------------------------- CDP
def parse_cdp_global(text):
    """-> True running, False 'not enabled', None unreadable."""
    t = str(text or "")
    if re.search(r"CDP is not (enabled|running)|CDP is disabled", t, re.I):
        return False
    if unreadable(t):
        return None
    return True if re.search(r"Global CDP information|Sending CDP packets", t, re.I) else None


def parse_cdp_detail(text):
    if re.search(r"CDP is not (enabled|running)|CDP is disabled", str(text or ""), re.I):
        return None
    if unreadable(text):
        return None
    out = []
    for blk in re.split(r"^-{5,}\s*$", str(text), flags=re.M):
        m = re.search(r"^Device ID:\s*(.+?)\s*$", blk, re.M)
        if not m:
            continue
        n = {"device": m[1], "ip": "", "platform": "", "caps": "", "local": "", "remote": "", "holdtime": None, "version": ""}
        ip = re.search(r"IP(?:v4)? address:\s*(\S+)", blk, re.I)
        n["ip"] = ip[1] if ip else ""
        pl = re.search(r"^Platform:\s*(.*?),\s*Capabilities:\s*(.*?)\s*$", blk, re.M | re.I)
        if pl:
            n["platform"], n["caps"] = pl[1].strip(), pl[2].strip()
        else:
            pl = re.search(r"^Platform:\s*(.+?)\s*$", blk, re.M | re.I)
            n["platform"] = pl[1].rstrip(",") if pl else ""
        it = re.search(r"^Interface:\s*([^,]+),\s*Port ID \(outgoing port\):\s*(.+?)\s*$", blk, re.M | re.I)
        if it:
            n["local"], n["remote"] = it[1].strip(), it[2].strip()
        h = re.search(r"^Holdtime\s*:\s*(\d+)", blk, re.M | re.I)
        n["holdtime"] = int(h[1]) if h else None
        v = re.search(r"^Version\s*:\s*\n(.+)", blk, re.M | re.I)
        n["version"] = v[1].strip()[:120] if v else ""
        out.append(n)
    return out

"""Pure parsers for the spec 9000 stability / control-plane / physical / identity / IOx / queue cards. No device access.

Each parser takes CLEANED text (cardkit.clean) and returns None only when the text cannot be a valid answer; an empty answer is a real answer
(for example no err-disabled ports). Written against captured IOS XE 26.02.01 (Catalyst C9300-48T) output; the few formats that the lab switch
cannot produce (optics DOM, PoE, AAA servers, populated storm-control) follow the documented IOS XE layout and are marked UNVERIFIED in their docstring.
"""
from __future__ import annotations
import calendar
import re


def _f(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def _i(s):
    try:
        return int(s)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ queue statistics (fed)
def parse_fed_queues(text):
    """`show platform hardware fed switch active qos queue stats interface X` -> {"port", "unit", "queues": [{queue, enqueued, dropped}]} or None.

    26.02 prints BYTES ('Hardware Enqueue Counters' with '(Bytes)' sub-header): enqueue = TH0+TH1+TH2, drop = TH0+TH1+TH2+SBufDrop+QebDrop."""
    t = str(text or "")
    if "Enqueue" not in t and "Drop" not in t:
        return None
    sect, enq, drp, port, unit = None, {}, {}, None, "bytes" if "(Bytes)" in t else "counts"
    for line in t.splitlines():
        m = re.search(r"DATA Port:(\d+)", line)
        if m:
            port = int(m[1])
        if re.search(r"Enqueue Counters", line, re.I):
            sect = enq
            continue
        if re.search(r"Drop Counters", line, re.I):
            sect = drp
            continue
        m = re.match(r"^\s*(\d)\s+(\d+)((?:\s+\d+)+)\s*$", line)
        if m and sect is not None:
            vals = [int(x) for x in m[3].split()]
            sect[int(m[1])] = sum(vals) if sect is drp else sum(vals[:3])
    if not enq and not drp:
        return None
    qs = sorted(set(enq) | set(drp))
    return {"port": port, "unit": unit, "queues": [{"queue": q, "enqueued": enq.get(q, 0), "dropped": drp.get(q, 0)} for q in qs]}


# ------------------------------------------------------------------ interface tables
def parse_if_status(text):
    """`show interfaces status` -> [{port, status, vlan, name}] (name column is free text, so only port/status/vlan are trusted)."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+(.*?)\s*\b(connected|notconnect|err-disabled|disabled|inactive|suspended|monitoring|routed)\s+(\S+)", line)
        if m:
            out.append({"port": m[1], "name": m[2].strip(), "status": m[3], "vlan": m[4]})
    return out


def parse_errdisabled(text):
    """`show interfaces status err-disabled` -> [{port, reason}] ([] when none)."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+.*?err-disabled\s+(\S+)", line)
        if m:
            out.append({"port": m[1], "reason": m[2]})
    return out


def parse_errdisable_recovery(text):
    """-> {"enabled": [reasons with a recovery timer], "interval_s": int|None}"""
    if text is None:
        return None
    en = [m[1] for m in re.finditer(r"^(\S+)\s+Enabled\s*$", str(text), re.M)]
    m = re.search(r"Timer interval:\s*(\d+)\s*seconds", str(text))
    return {"enabled": en, "interval_s": _i(m[1]) if m else None}


def parse_macflap_log(text):
    """`show logging | include MACFLAP` -> [{mac, vlan, ports}] using the %SW_MATM-4-MACFLAP_NOTIF line."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.search(r"MACFLAP_NOTIF.*?Host\s+([0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4})\s+in vlan\s+(\d+)\s+is flapping between port\s+(\S+)\s+and port\s+(\S+)", line, re.I)
        if m:
            out.append({"mac": m[1].lower(), "vlan": int(m[2]), "ports": [m[3], m[4]]})
    return out


def parse_errdisable_log(text):
    """`show logging | include ERR_DISABLE` -> [{port, reason}] from '%PM-4-ERR_DISABLE: bpduguard error detected on Gi1/0/5, putting Gi1/0/5 in err-disable state'."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.search(r"ERR_DISABLE:\s*(\S+) error detected on (\S+?),", line)
        if m:
            out.append({"port": m[2], "reason": m[1]})
    return out


def parse_macmove_state(text):
    """`show mac address-table notification mac-move` -> True enabled / False disabled / None unreadable. (Move rows, if any, are not parsed: UNVERIFIED.)"""
    m = re.search(r"MAC Move Notification:\s*(enabled|disabled)", str(text or ""), re.I)
    return None if not m else m[1].lower() == "enabled"


def parse_stp_roots(text):
    """`show spanning-tree detail` -> {vlan: {"root": 'prio addr' | 'self', "tc_count", "tc_age", "tc_from"}} for root-change tracking."""
    out, cur = {}, None
    if text is None or not re.search(r"is executing the", str(text)):
        return None if text is None else {}
    for line in str(text).splitlines():
        m = re.match(r"^\s*((?:VLAN|MST)\d+)\s+is executing", line)
        if m:
            cur = out.setdefault(m[1], {"root": "", "tc_count": None, "tc_age": "", "tc_from": ""})
            continue
        if cur is None:
            continue
        m = re.search(r"Current root has priority (\d+), address (\S+)", line)
        if m:
            cur["root"] = f"{m[1]} {m[2]}"
        if re.search(r"We are the root of the spanning tree", line):
            cur["root"] = "self"
        m = re.search(r"Number of topology changes (\d+) last change occurred (\S+) ago", line)
        if m:
            cur["tc_count"], cur["tc_age"] = int(m[1]), m[2]
        m = re.match(r"^\s*from\s+(\S+)\s*$", line)
        if m:
            cur["tc_from"] = m[1]
    return out


def age_seconds(s):
    """'20:33:19' -> seconds, '3d04h' / '1w2d' style also accepted; None if not understood."""
    m = re.match(r"^(\d+):(\d+):(\d+)$", str(s))
    if m:
        return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
    m = re.match(r"^(?:(\d+)w)?(?:(\d+)d)?(?:(\d+)h)?$", str(s))
    if m and any(m.groups()):
        return int(m[1] or 0) * 604800 + int(m[2] or 0) * 86400 + int(m[3] or 0) * 3600
    return None


def parse_storm_control(text):
    """`show storm-control` -> [{port, state, upper, lower, current, action, type}]. UNVERIFIED with rows (the lab table is empty); documented layout."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+(Forwarding|Blocking|Link Down|Inactive|Shutdown|shutdown)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s*$", line, re.I)
        if m:
            out.append({"port": m[1], "state": m[2].lower(), "upper": m[3], "lower": m[4], "current": m[5], "action": m[6], "type": m[7]})
    return out


def parse_port_security(text):
    """`show port-security` -> [{port, max, current, violations, action}] ([] when none are secured). Row layout is the documented one (UNVERIFIED with rows)."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)\s*$", line)
        if m:
            out.append({"port": m[1], "max": int(m[2]), "current": int(m[3]), "violations": int(m[4]), "action": m[5]})
    return out


# ------------------------------------------------------------------ control plane
def parse_copp(text):
    """`show policy-map control-plane` -> [{name, conformed, exceeded, rate_pps, offered_bps, drop_bps}] (bytes; 'exceeded' = bytes the policer dropped)."""
    t = str(text or "")
    if "Class-map" not in t:
        return None
    out, cur = [], None
    for line in t.splitlines():
        m = re.match(r"^\s*Class-map:\s*(\S+)", line)
        if m:
            cur = {"name": m[1], "conformed": 0, "exceeded": 0, "rate_pps": None, "offered_bps": 0, "drop_bps": 0}
            out.append(cur)
            continue
        if cur is None:
            continue
        m = re.search(r"5 minute offered rate (\d+) bps, drop rate (\d+) bps", line)
        if m:
            cur["offered_bps"], cur["drop_bps"] = int(m[1]), int(m[2])
        m = re.search(r"rate (\d+) pps", line)
        if m:
            cur["rate_pps"] = int(m[1])
        m = re.search(r"^\s*conformed (\d+) bytes", line)
        if m:
            cur["conformed"] = int(m[1])
        m = re.search(r"^\s*exceeded (\d+) bytes", line)
        if m:
            cur["exceeded"] = int(m[1])
    return out


def parse_punt_causes(text):
    """`show platform software fed switch active punt cause summary` -> [{cause, info, rcvd, dropped}]."""
    if text is None or "Cause" not in str(text):
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^\s*(\d+)\s+(.+?)\s+(\d+)\s+(\d+)\s*$", line)
        if m:
            out.append({"cause": int(m[1]), "info": m[2].strip(), "rcvd": int(m[3]), "dropped": int(m[4])})
    return out


def parse_tcam(text):
    """`show platform hardware fed switch active fwd-asic resource tcam utilization` -> [{asic, table, kind, dir, max, used, pct}]."""
    if text is None or "Utilization" not in str(text):
        return None
    out, asic, prefix = [], 0, ""
    for line in str(text).splitlines():
        m = re.search(r"CAM Utilization for ASIC\s+\[(\d+)\]", line)
        if m:
            asic, prefix = int(m[1]), ""
            continue
        m = re.match(r"^\s*(\S.*?)?\s+(EM|TCAM)\s+(IO|I|O|NA)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+\d+\s+\d+\s+\d+\s+\d+\s*$", line)
        if m and (m[1] or prefix) and not re.match(r"^\s*(EM|TCAM)\b", line):
            name = (prefix + " " + (m[1] or "")).strip() if prefix else m[1]
            out.append({"asic": asic, "table": name, "kind": m[2], "dir": m[3], "max": int(m[4]), "used": int(m[5]), "pct": float(m[6])})
            prefix = ""
            continue
        s = line.strip()
        if s and not re.search(r"\d", s.split()[-1]) and not s.startswith(("Table", "Codes", "-", "CAM")) and "TCAM" not in s and " EM " not in f" {s} ":
            prefix = s     # a wrapped table name ('CTS Cell Matrix/VPN' on one line, 'Label  EM ...' on the next)
        elif s.endswith(("VPN", "Cell Matrix/VPN")):
            prefix = s
    return out


# ------------------------------------------------------------------ physical
_SECTIONS = (("temperature", re.compile(r"Temperature", re.I)), ("voltage", re.compile(r"Voltage", re.I)), ("current", re.compile(r"Current\s*\(", re.I)),
             ("tx_power", re.compile(r"Transmit Power", re.I)), ("rx_power", re.compile(r"Receive Power", re.I)))
_UNIT = {"temperature": "C", "voltage": "V", "current": "mA", "tx_power": "dBm", "rx_power": "dBm"}


def parse_transceivers(text):
    """`show interfaces transceiver detail` -> {"present": bool, "ports": {port: {metric: {value, hi_alarm, hi_warn, lo_warn, lo_alarm, flag, unit}}}}.

    'No transceiver present' is a real answer (present False). The table layout (one section per measurement; '+'/'++'/'-'/'--' flags appended to the
    value) is the documented IOS XE one: UNVERIFIED on hardware, the lab switch has no optics."""
    t = str(text or "")
    if not t.strip():
        return None
    if re.search(r"No transceiver present", t, re.I) and not re.search(r"^\S+\d/\d+/\d+\s+[-\d.]", t, re.M):
        return {"present": False, "ports": {}}
    ports, cur = {}, None
    for line in t.splitlines():
        if re.match(r"^\s*(Port\s|-{3,}|\s*\()", line) and cur is None:
            pass
        for key, rx in _SECTIONS:
            if rx.search(line) and not re.match(r"^\S+\d/\d+", line) and not re.search(r"threshold values", line, re.I):
                cur = key if (key != "current" or "milliamp" in line.lower() or "Current" in line) else cur
                break
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+(N/A|-?[\d.]+(?:\+\+|--|\+|-)?)(?:\s+\(\S+\))?((?:\s+(?:N/A|-?[\d.]+))*)\s*$", line)
        if m and cur:
            th = m[3].split()
            vals = [(_f(x) if x != "N/A" else None) for x in th]
            vals += [None] * (4 - len(vals))
            raw = m[2]
            flag = re.search(r"(\+\+|--|\+|-)$", raw)
            num = _f(raw[:-len(flag[1])] if flag and re.match(r"^-?[\d.]+", raw) and raw[:-len(flag[1])] else raw)
            ports.setdefault(m[1], {})[cur] = {"value": num, "hi_alarm": vals[0], "hi_warn": vals[1], "lo_warn": vals[2], "lo_alarm": vals[3],
                                              "flag": flag[1] if flag and num is not None else "", "unit": _UNIT[cur]}
    if not ports:
        return None
    return {"present": True, "ports": ports}


def dom_level(m):
    """-> 'critical' | 'warning' | 'ok' | 'unknown' for one DOM reading (thresholds first, flag marks second)."""
    v = m.get("value")
    if v is None:
        return "unknown"
    if m.get("flag") in ("++", "--") or (m.get("hi_alarm") is not None and v >= m["hi_alarm"]) or (m.get("lo_alarm") is not None and v <= m["lo_alarm"]):
        return "critical"
    if m.get("flag") in ("+", "-") or (m.get("hi_warn") is not None and v >= m["hi_warn"]) or (m.get("lo_warn") is not None and v <= m["lo_warn"]):
        return "warning"
    return "ok"


_ERR_COLS = {"Align-Err": "align", "FCS-Err": "fcs", "Xmit-Err": "xmit", "Rcv-Err": "rcv", "UnderSize": "undersize", "OutDiscards": "out_discards",
             "OverSize": "oversize", "Runts": "runts", "Late-Col": "late_col", "Excess-Col": "excess_col", "Single-Col": "single_col", "Multi-Col": "multi_col",
             "Carri-Sen": "carrier_sense"}


def parse_counters_errors(text):
    """`show interfaces counters errors` (three stacked tables) -> {port: {align, fcs, xmit, rcv, undersize, out_discards, oversize, runts, ...}} or None."""
    t = str(text or "")
    if "Port" not in t:
        return None
    out, cols = {}, None
    for line in t.splitlines():
        if re.match(r"^\s*Port\s", line):
            cols = [_ERR_COLS.get(c) for c in line.split()[1:]]
            continue
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)((?:\s+\d+)+)\s*$", line)
        if m and cols:
            vals = [int(x) for x in m[2].split()]
            d = out.setdefault(m[1], {})
            for k, v in zip(cols, vals):
                if k:
                    d[k] = v
    return out


def parse_counters(text):
    """`show interfaces counters` (In table then Out table) -> {port: {in_octets, out_octets}}; None if unreadable."""
    t = str(text or "")
    if "InOctets" not in t and "OutOctets" not in t:
        return None
    out, mode = {}, None
    for line in t.splitlines():
        if re.match(r"^\s*Port\s+InOctets", line):
            mode = "in_octets"
            continue
        if re.match(r"^\s*Port\s+OutOctets", line):
            mode = "out_octets"
            continue
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+(\d+)\s", line + " ")
        if m and mode:
            out.setdefault(m[1], {})[mode] = int(m[2])
    return out


def parse_poe(text):
    """`show power inline` -> {"supported": bool, "available_w", "used_w", "remaining_w", "ports": [{port, admin, oper, watts, device, cls, max_w}]}.

    Empty output is a real answer on a data-only switch (supported False). The populated layout is the documented IOS XE one: UNVERIFIED on hardware."""
    t = str(text or "")
    if not t.strip():
        return {"supported": False, "available_w": None, "used_w": None, "remaining_w": None, "ports": []}
    out = {"supported": True, "available_w": None, "used_w": None, "remaining_w": None, "ports": []}
    m = re.search(r"Available:\s*([\d.]+)\(w\)\s+Used:\s*([\d.]+)\(w\)\s+Remaining:\s*([\d.]+)\(w\)", t)
    if m:
        out.update(available_w=_f(m[1]), used_w=_f(m[2]), remaining_w=_f(m[3]))
    else:
        tot = [0.0, 0.0, 0.0]
        found = False
        for mm in re.finditer(r"^\s*\d+\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$", t, re.M):
            found = True
            tot = [tot[0] + float(mm[1]), tot[1] + float(mm[2]), tot[2] + float(mm[3])]
        if found:
            out.update(available_w=tot[0], used_w=tot[1], remaining_w=tot[2])
    for line in t.splitlines():
        m = re.match(r"^(\S+\d/\d+(?:/\d+)*)\s+(auto|static|never|off)\s+(\S+)\s+([\d.]+)\s+(.*?)\s+(\d+|n/a)\s+([\d.]+)\s*$", line, re.I)
        if m:
            out["ports"].append({"port": m[1], "admin": m[2].lower(), "oper": m[3].lower(), "watts": _f(m[4]), "device": m[5].strip(), "cls": m[6], "max_w": _f(m[7])})
    if out["available_w"] is None and not out["ports"]:
        return None
    return out


def parse_stack_power(text):
    """`show stack-power` -> [{name, mode, topology, total_w, rsvd_w, alloc_w, avail_w, switches, supplies}]"""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^\s+(Powerstack-\S+|\S+)\s+(SP-PS|SP|PS|\S+)\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s*$", line)
        if m:
            out.append({"name": m[1], "mode": m[2], "topology": m[3], "total_w": int(m[4]), "rsvd_w": int(m[5]), "alloc_w": int(m[6]),
                        "avail_w": int(m[7]), "switches": int(m[8]), "supplies": int(m[9])})
    return out


# ------------------------------------------------------------------ identity
def parse_ntp_status(text):
    """-> {"state": 'synchronized'|'unsynchronized'|'not_configured', "stratum", "reference", "offset_ms", "never_updated"} or None."""
    t = str(text or "")
    if re.search(r"NTP is not enabled", t, re.I):
        return {"state": "not_configured", "stratum": None, "reference": "", "offset_ms": None, "never_updated": False}
    m = re.search(r"Clock is (synchronized|unsynchronized), stratum (\d+),?\s*(?:reference is (\S+)|no reference clock)?", t)
    if not m:
        return None
    off = re.search(r"clock offset is (-?[\d.]+) msec", t)
    poll = re.search(r"system poll interval is (\d+)", t)
    return {"poll_exp": int(poll[1]) if poll else None, "state": m[1], "stratum": int(m[2]), "reference": m[3] or "", "offset_ms": _f(off[1]) if off else None,
            "never_updated": bool(re.search(r"never updated", t))}


def parse_ntp_assoc(text):
    """-> [{server, ref, stratum, reach, offset_ms, selected, configured}] ([] = none configured)."""
    if text is None:
        return None
    out = []
    for line in str(text).splitlines():
        m = re.match(r"^\s*([*#+\-x~ ]{0,3}?)\s*(\d{1,3}(?:\.\d{1,3}){3}|[0-9a-f:]{3,}|[\w.\-]+\.[\w.\-]+)\s+(\S+)\s+(\d+)\s+(\S+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+(-?[\d.]+)\s+([\d.]+)\s*$", line)
        if m and not line.strip().startswith("address"):
            out.append({"server": m[2], "ref": m[3], "stratum": int(m[4]), "when": m[5], "poll": int(m[6]), "reach": int(m[7], 8) if re.fullmatch(r"[0-7]+", m[7]) else int(m[7]),
                        "offset_ms": _f(m[9]), "selected": "*" in m[1], "configured": "~" in m[1]})
    return out


def parse_aaa_servers(text):
    """`show aaa servers` -> [{kind, host, state}]; [] = none configured. UNVERIFIED with rows (the lab has none); documented RADIUS/TACACS layout."""
    if text is None:
        return None
    out, cur = [], None
    for line in str(text).splitlines():
        m = re.match(r"^\s*(RADIUS|TACACS\+?)\s*:.*?host\s+([\w.\-:]+?)(?:,|\s|$)", line, re.I)
        if m:
            cur = {"kind": m[1].upper(), "host": m[2], "state": "unknown"}
            out.append(cur)
            continue
        m = re.match(r"^\s*State:\s*current\s+(\w+)", line, re.I)
        if m and cur is not None and cur["state"] == "unknown":
            cur["state"] = m[1].upper()
    return out


_WEAK_ENC = re.compile(r"(^|,)(3des[\w-]*|[\w-]*cbc|arcfour\d*|blowfish[\w-]*|cast128[\w-]*|none)(?=,|$)", re.I)
_WEAK_MAC = re.compile(r"(^|,)(hmac-md5[\w-]*|hmac-sha1(?:-96)?|hmac-sha1-etm@openssh\.com|umac-64[\w@.-]*)(?=,|$)", re.I)
_WEAK_KEX = re.compile(r"(^|,)(diffie-hellman-group1-sha1|diffie-hellman-group14-sha1|diffie-hellman-group-exchange-sha1)(?=,|$)", re.I)


def parse_ssh(text):
    """`show ip ssh` -> {"enabled", "version", "weak": [alg...], "modulus", "hostkeys": [...] } or None."""
    t = str(text or "")
    m = re.search(r"SSH (Enabled|Disabled)(?:\s*-\s*version\s+([\d.]+))?", t)
    if not m:
        return None
    def lst(name):
        mm = re.search(name + r"\s*Algorithms:\s*(\S+)", t)
        return mm[1] if mm else ""
    enc, mac, kex, hk = lst("Encryption"), lst("MAC"), lst("KEX"), lst("Hostkey")
    weak = sorted({x[1] for rx, s in ((_WEAK_ENC, enc), (_WEAK_MAC, mac), (_WEAK_KEX, kex)) for x in rx.findall(s)})
    mod = re.search(r"Modulus Size\s*:\s*(\d+)\s*bits", t)
    return {"enabled": m[1] == "Enabled", "version": m[2] or "", "weak": weak, "modulus": int(mod[1]) if mod else None,
            "hostkeys": hk.split(",") if hk else []}


_MON = {k: i for i, k in enumerate(calendar.month_abbr) if k}


def parse_cert_date(s):
    """'13:04:29 UTC Dec 24 2036' -> epoch seconds (treated as UTC) or None."""
    m = re.search(r"(\d\d):(\d\d):(\d\d)\s+\S+\s+([A-Z][a-z]{2})\s+(\d{1,2})\s+(\d{4})", str(s))
    if not m or m[4] not in _MON:
        return None
    return calendar.timegm((int(m[6]), _MON[m[4]], int(m[5]), int(m[1]), int(m[2]), int(m[3])))


def parse_certs(text):
    """`show crypto pki certificates` -> [{kind, subject, serial_hex, trustpoints, not_after}]; [] when none."""
    if text is None:
        return None
    out, cur, in_subject = [], None, False
    for line in str(text).splitlines():
        if re.match(r"^(Router Self-Signed Certificate|Certificate|CA Certificate|Router General Purpose Certificate|Signature Certificate|Encryption Certificate)\s*$", line.strip()):
            cur = {"kind": line.strip(), "subject": "", "trustpoints": "", "not_after": None, "serial": ""}
            out.append(cur)
            in_subject = False
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith("Subject:"):
            in_subject = True
            continue
        if in_subject and s.lower().startswith("cn="):
            cur["subject"] = s[3:]
            in_subject = False
        elif in_subject and s.startswith("Name:") and not cur["subject"]:
            cur["subject"] = s[5:].strip()
        m = re.match(r"end\s+date:\s*(.+)$", s)
        if m:
            cur["not_after"] = parse_cert_date(m[1])
        m = re.match(r"Associated Trustpoints:\s*(.*)$", s)
        if m:
            cur["trustpoints"] = m[1].strip()
        m = re.match(r"Certificate Serial Number \(hex\):\s*(\S+)", s)
        if m:
            cur["serial"] = m[1]
    return out


def parse_license(text):
    """`show license summary` -> {"smart_account", "registered": bool|None, "usage": [{name, count, status}]} or None."""
    t = str(text or "")
    if "License Usage" not in t and "Registration" not in t and "Smart Account" not in t:
        return None
    acct = re.search(r"Smart Account:\s*(.+)", t)
    reg = re.search(r"Registration:\s*\n\s*Status:\s*(\S+)", t)
    usage = []
    for line in t.splitlines():
        m = re.match(r"^\s{2}([\w\-]+)\s+\((.*?)\)\s+(\d+)\s+([A-Z][A-Z \-]+?)\s*$", line)
        if m:
            usage.append({"name": m[1], "count": int(m[3]), "status": m[4].strip()})
    auth = re.search(r"License Authorization:\s*\n\s*Status:\s*(.+)", t)
    return {"smart_account": (acct[1].strip() if acct else ""), "registered": (reg[1].upper() == "REGISTERED") if reg else None,
            "authorization": auth[1].strip() if auth else "", "usage": usage}


# ------------------------------------------------------------------ IOx application
def parse_app_list(text):
    """`show app-hosting list` -> [{id, state}]"""
    if text is None or "App id" not in str(text):
        return None
    return [{"id": m[1], "state": m[2]} for m in re.finditer(r"^(\S+)\s+(RUNNING|DEPLOYED|ACTIVATED|STOPPED|UNINSTALLED|STARTING|STOPPING|\w+)\s*$", str(text), re.M)
            if m[1] != "App" and not set(m[1]) <= {"-"}]


def parse_app_detail(text):
    """`show app-hosting detail appid X` -> dict, or None."""
    t = str(text or "")
    if "App id" not in t:
        return None
    def g(rx, cast=str):
        m = re.search(rx, t, re.M)
        return cast(m[1].strip()) if m else None
    nets = {}
    for m in re.finditer(r"^(eth\d+):\s*\n((?:\s{3}.*\n?)+)", t, re.M):
        blk = m[2]
        def n(k, blk=blk):
            mm = re.search(k + r"\s*:\s*(\d+)", blk)
            return int(mm[1]) if mm else None
        ip = re.search(r"IPv4 address\s*:\s*(\S+)", blk)
        nets[m[1]] = {"ip": ip[1] if ip else "", "rx_bytes": n("Rx Bytes"), "rx_packets": n("Rx Packets"), "rx_errors": n("Rx Errors"),
                      "tx_bytes": n("Tx Bytes"), "tx_packets": n("Tx Packets"), "tx_errors": n("Tx Errors")}
    hs = re.search(r"Application health information\s*\n\s*Status\s*:\s*(\S+)", t)
    he = re.search(r"Last probe error[ \t]*:[ \t]*(.*)", t)
    return {"id": g(r"^App id\s*:\s*(\S+)"), "state": g(r"^State\s*:\s*(\S+)"), "type": g(r"^\s+Type\s*:\s*(\S+)"), "version": g(r"^\s+Version\s*:\s*(\S+)"),
            "path": g(r"^\s+Path\s*:\s*(\S+)"), "profile": g(r"^Activated profile name\s*:\s*(\S+)"),
            "mem_mb": g(r"^\s+Memory\s*:\s*(\d+) MB", int), "disk_mb": g(r"^\s+Disk\s*:\s*(\d+) MB", int), "cpu_units": g(r"^\s+CPU\s*:\s*(\d+) units", int),
            "cpu_pct": g(r"^\s+CPU-percent\s*:\s*(\d+) %", int), "vcpu": g(r"^\s+VCPU\s*:\s*(\d+)", int), "nets": nets,
            "health_status": hs[1] if hs else None, "health_error": he[1].strip() if he else ""}


def parse_app_utilization(text):
    """`show app-hosting utilization appid X` -> {cpu_used_pct, mem_used_kb, disk_used_mb} or None. UNVERIFIED: this release printed nothing on the lab switch."""
    t = str(text or "")
    if not t.strip():
        return None
    cpu = re.search(r"CPU Used:\s*([\d.]+)\s*%", t)
    mem = re.search(r"Memory Used:\s*([\d.]+)\s*(KB|MB)", t)
    dsk = re.search(r"Disk Used:\s*([\d.]+)\s*(MB|KB)", t)
    if not (cpu or mem or dsk):
        return None
    kb = (float(mem[1]) * (1024 if mem[2] == "MB" else 1)) if mem else None
    mb = (float(dsk[1]) / (1024 if dsk[2] == "KB" else 1)) if dsk else None
    return {"cpu_used_pct": _f(cpu[1]) if cpu else None, "mem_used_kb": kb, "disk_used_mb": mb}


def parse_platform_resources(text):
    """`show platform resources` -> {"cpu_pct", "dram_pct", "dram_mb", "app": {cpu_quota_pct, cpu_avail_pct, mem_quota_mb, mem_avail_mb, disk_total_mb, disk_avail_mb}}."""
    t = str(text or "")
    if "Resource" not in t:
        return None
    cpu = re.search(r"Control Processor\s+([\d.]+)%", t)
    dram = re.search(r"DRAM\s+(\d+)MB\((\d+)%\)\s+(\d+)MB", t)
    def g(rx):
        m = re.search(rx, t)
        return int(m[1]) if m else None
    return {"cpu_pct": _f(cpu[1]) if cpu else None, "dram_pct": int(dram[2]) if dram else None, "dram_mb": int(dram[1]) if dram else None,
            "app": {"cpu_quota_pct": g(r"CPU:\s*\n\s*Quota:\s*(\d+)"), "cpu_avail_pct": g(r"CPU:\s*\n\s*Quota:\s*\d+\(Percentage\)\s*\n\s*Available:\s*(\d+)"),
                    "mem_quota_mb": g(r"Memory:\s*\n\s*Quota:\s*(\d+)"), "mem_avail_mb": g(r"Memory:\s*\n\s*Quota:\s*\d+\(MB\)\s*\n\s*Available:\s*(\d+)"),
                    "disk_total_mb": g(r"Storage space:\s*\n\s*Total:\s*(\d+)"), "disk_avail_mb": g(r"Storage space:\s*\n\s*Total:\s*\d+\(MB\)\s*\n\s*Available:\s*(\d+)")}}


def parse_iox_service(text):
    """`show iox-service` -> [{name, state}]"""
    if text is None or "IOx" not in str(text):
        return None
    return [{"name": m[1].strip(), "state": m[2].strip()} for m in re.finditer(r"^(IOx service \([^)]+\)|Libvirtd \S+|Dockerd \S+)\s*:\s*(\S.*?)\s*$", str(text), re.M)]


# ------------------------------------------------------------------ history inputs
def parse_cpu_1min(text):
    m = re.search(r"one minute:\s*(\d+)%", str(text or ""))
    return float(m[1]) if m else None


def parse_inlet_temp(text):
    """Inlet temperature in C from `show environment temperature` (the sensor the Border already treats as 'the' temperature)."""
    m = re.search(r"Inlet Temperature Value:\s*(-?\d+)", str(text or ""))
    return float(m[1]) if m else None


def parse_show_clock(text):
    """`show clock` -> {"epoch": seconds (treated as UTC), "trusted": bool} or None. A leading '*' means the time is NOT authoritative (not NTP-synced), '.' means synced but unreliable."""
    m = re.search(r"([*.]?)(\d\d):(\d\d):(\d\d)(?:\.\d+)?\s+\S+\s+\w{3}\s+([A-Z][a-z]{2})\s+(\d{1,2})\s+(\d{4})", str(text or ""))
    if not m or m[5] not in _MON:
        return None
    return {"epoch": calendar.timegm((int(m[7]), _MON[m[5]], int(m[6]), int(m[2]), int(m[3]), int(m[4]))), "trusted": m[1] == ""}


# ------------------------------------------------------------------ spanning tree, one VLAN (spec 9000 STP tree card)
_ROLE_ABBR = {"root": "root", "desg": "designated", "altn": "alternate", "back": "backup", "mstr": "master", "dis": "disabled", "bdrg": "boundary"}
_STATE_ABBR = {"fwd": "forwarding", "blk": "blocking", "lrn": "learning", "lis": "listening", "dis": "disabled", "bkn*": "broken", "bkn": "broken"}
_PORT_ROW = re.compile(r"^(\S+)\s+(Root|Desg|Altn|Back|Mstr|Dis|Bdrg)\s+(FWD|BLK|LRN|LIS|DIS|BKN\*?)\s+(\d+)\s+(\d+)\.(\d+)\s*(.*?)\s*$", re.I)
_STP_NONE = re.compile(r"Spanning tree instance\(s\) for vlan \d+ does not exist|No spanning tree instance exists", re.I)


def stp_state(word):
    """'forwarding' | 'blocking' | 'learning' | 'listening' | 'discarding' | 'disabled' | 'broken' from either spelling (FWD / forwarding / discarding)."""
    w = str(word or "").strip().lower().rstrip("*")
    return _STATE_ABBR.get(w, w)


def parse_stp_vlan(text):
    """`show spanning-tree vlan N` -> {"exists": bool, "instance", "protocol", "root": {priority, address, cost, port, is_root, hello, max_age, forward_delay},
    "bridge": {priority, base_priority, sysid, address, aging}, "ports": [{port, role, state, cost, prio, nbr, type, edge, p2p, shared}]}.

    {"exists": False} when STP does not run for that VLAN, None when the text cannot be a valid answer. Verified on a C9300-48T, IOS XE 26.02.01 (rapid-pvst):
    root-port, root-bridge and 'does not exist' outputs. A shared/pvst-simulation/MST layout follows the documented format (UNVERIFIED)."""
    t = str(text or "")
    if _STP_NONE.search(t):
        return {"exists": False, "ports": []}
    if not t.strip() or re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    m = re.search(r"^\s*((?:VLAN|MST)\d+)\s*$", t, re.M | re.I)
    if not m:
        return None
    out = {"exists": True, "instance": m[1].upper(), "protocol": "", "root": {}, "bridge": {}, "ports": []}
    pr = re.search(r"Spanning tree enabled protocol\s+(\S+)", t, re.I)
    out["protocol"] = pr[1].lower() if pr else ""
    rid = re.search(r"Root ID\s+Priority\s+(\d+)\s*\n\s*Address\s+(\S+)(.*?)(?=\n\s*Bridge ID)", t, re.S | re.I)
    if rid:
        body = rid[3]
        cost = re.search(r"Cost\s+(\d+)", body)
        port = re.search(r"Port\s+(\d+)\s+\((\S+)\)", body)
        hello = re.search(r"Hello Time\s+(\d+) sec\s+Max Age\s+(\d+) sec\s+Forward Delay\s+(\d+) sec", body, re.I)
        out["root"] = {"priority": int(rid[1]), "address": rid[2], "is_root": bool(re.search(r"This bridge is the root", body, re.I)),
                       "cost": int(cost[1]) if cost else 0, "port": port[2] if port else "", "port_no": int(port[1]) if port else None,
                       "hello": int(hello[1]) if hello else None, "max_age": int(hello[2]) if hello else None, "forward_delay": int(hello[3]) if hello else None}
    bid = re.search(r"Bridge ID\s+Priority\s+(\d+)\s+\(priority\s+(\d+)\s+sys-id-ext\s+(\d+)\)\s*\n\s*Address\s+(\S+)(.*?)(?=\n\s*Interface|\Z)", t, re.S | re.I)
    if bid:
        ag = re.search(r"Aging Time\s+(\d+)", bid[5])
        out["bridge"] = {"priority": int(bid[1]), "base_priority": int(bid[2]), "sysid": int(bid[3]), "address": bid[4], "aging": int(ag[1]) if ag else None}
    for line in t.splitlines():
        r = _PORT_ROW.match(line)
        if r:
            ty = r[7]
            out["ports"].append({"port": r[1], "role": _ROLE_ABBR.get(r[2].lower(), r[2].lower()), "state": stp_state(r[3]), "cost": int(r[4]), "prio": int(r[5]), "nbr": int(r[6]),
                                 "type": ty, "edge": bool(re.search(r"\bEdge\b", ty, re.I)), "p2p": bool(re.search(r"\bP2p\b", ty, re.I)), "shared": bool(re.search(r"\bShr\b", ty, re.I))})
    if not out["root"] and not out["bridge"] and not out["ports"]:
        return None
    return out


def parse_stp_vlan_detail(text):
    """`show spanning-tree vlan N detail` -> {"exists", "instance", "protocol", "bridge", "we_are_root", "root", "root_port", "root_cost", "hello", "max_age", "forward_delay",
    "tc_count", "tc_age_s", "tc_age", "tc_from", "tc_flag", "ports": [{port, port_no, role, state, cost, prio, designated_root, designated_bridge, designated_port, designated_cost,
    link_type, edge, bpdu_guard, root_guard, loop_guard, bpdu_sent, bpdu_received}]}.

    Role, state, cost, priority, designated bridge/port and BPDU counters are VERIFIED on a C9300-48T (IOS XE 26.02.01). The portfast / BPDU guard / root guard / loop guard
    flags are read from the documented lines ('The port is in the portfast edge mode', 'Bpdu guard is enabled', 'Root guard is enabled on the port') and are UNVERIFIED: the lab
    switch has no such port. A flag absent from the text is False (the switch only prints a guard when it is on)."""
    t = str(text or "")
    if _STP_NONE.search(t):
        return {"exists": False, "ports": []}
    if not t.strip() or re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    head = re.search(r"^\s*((?:VLAN|MST)\d+)\s+is executing the\s+(\S+)", t, re.M | re.I)
    if not head:
        return None
    first_port = re.search(r"^\s*Port\s+\d+\s+\(", t, re.M)
    hdr = t[:first_port.start()] if first_port else t
    out = {"exists": True, "instance": head[1].upper(), "protocol": head[2].lower(), "ports": []}
    b = re.search(r"Bridge Identifier has priority (\d+), sysid (\d+), address (\S+)", hdr)
    out["bridge"] = {"base_priority": int(b[1]), "sysid": int(b[2]), "address": b[3], "priority": int(b[1]) + int(b[2])} if b else {}
    out["we_are_root"] = bool(re.search(r"We are the root of the spanning tree", hdr))
    r = re.search(r"Current root has priority (\d+), address (\S+)", hdr)
    out["root"] = {"priority": int(r[1]), "address": r[2]} if r else ({"priority": out["bridge"].get("priority"), "address": out["bridge"].get("address")} if out["we_are_root"] and b else {})
    rp = re.search(r"Root port is (\d+) \((\S+)\), cost of root path is (\d+)", hdr)
    out["root_port"], out["root_cost"] = (rp[2], int(rp[3])) if rp else ("", 0)
    h = re.search(r"Configured hello time (\d+), max age (\d+), forward delay (\d+)", hdr)
    out["hello"], out["max_age"], out["forward_delay"] = (int(h[1]), int(h[2]), int(h[3])) if h else (None, None, None)
    tc = re.search(r"Number of topology changes (\d+) last change occurred (\S+) ago", hdr)
    out["tc_count"], out["tc_age"] = (int(tc[1]), tc[2]) if tc else (None, "")
    out["tc_age_s"] = age_seconds(tc[2]) if tc else None
    fr = re.search(r"Number of topology changes.*\n\s*from\s+(\S+)", hdr)
    out["tc_from"] = fr[1] if fr else ""
    out["tc_flag"] = bool(re.search(r"Topology change flag is set|Topology change flag set", hdr)) and not re.search(r"flag not set", hdr)
    for blk in re.split(r"(?m)^(?=\s*Port\s+\d+\s+\()", t[first_port.start():] if first_port else ""):
        m = re.match(r"\s*Port\s+(\d+)\s+\((\S+)\)\s+of\s+((?:VLAN|MST)\d+)\s+is\s+(.+?)\s*$", blk.split("\n", 1)[0], re.I)
        if not m:
            continue
        words = m[4].split()
        broken = re.search(r"broken\s*\(([^)]*)\)", m[4], re.I)
        p = {"port": m[2], "port_no": int(m[1]), "role": "" if broken else (words[0].lower() if words else ""),
             "state": "broken" if broken else (stp_state(words[1]) if len(words) > 1 else ""), "broken": broken[1] if broken else ""}
        c = re.search(r"Port path cost (\d+), Port priority (\d+)", blk)
        p["cost"], p["prio"] = (int(c[1]), int(c[2])) if c else (None, None)
        dr = re.search(r"Designated root has priority (\d+), address (\S+)", blk)
        db = re.search(r"Designated bridge has priority (\d+), address (\S+)", blk)
        dp = re.search(r"Designated port id is (\S+), designated path cost (\d+)", blk)
        p["designated_root"] = {"priority": int(dr[1]), "address": dr[2]} if dr else {}
        p["designated_bridge"] = {"priority": int(db[1]), "address": db[2]} if db else {}
        p["designated_port"], p["designated_cost"] = (dp[1].rstrip(","), int(dp[2])) if dp else ("", None)
        lt = re.search(r"Link type is (\S+)", blk)
        p["link_type"] = lt[1].lower() if lt else ""
        p["edge"] = bool(re.search(r"portfast|edge mode|Link type is edge", blk, re.I)) and not re.search(r"portfast .*not|not .*portfast", blk, re.I)
        p["bpdu_guard"] = bool(re.search(r"Bpdu guard is enabled", blk, re.I))
        p["root_guard"] = bool(re.search(r"Root guard is enabled", blk, re.I))
        p["loop_guard"] = bool(re.search(r"Loop guard is enabled", blk, re.I))
        bs = re.search(r"BPDU: sent (\d+), received (\d+)", blk)
        p["bpdu_sent"], p["bpdu_received"] = (int(bs[1]), int(bs[2])) if bs else (None, None)
        out["ports"].append(p)
    return out


def parse_vlan_names(text):
    """`show vlan brief` -> {vlan_id: name} (continuation lines of the port list are ignored). {} when nothing is listed, None when unreadable."""
    t = str(text or "")
    if not t.strip() or re.search(r"^\s*%\s*(Invalid|Incomplete|Ambiguous)", t, re.M | re.I):
        return None
    out = {}
    for line in t.splitlines():
        m = re.match(r"^(\d{1,4})\s+(\S+)\s+(?:active|act/unsup|suspended|act/lshut|sus/lshut)\b", line)
        if m:
            out[int(m[1])] = m[2]
    return out

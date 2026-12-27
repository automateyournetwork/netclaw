"""Pure parsers for the QoS card (spec 9000 T106). MQC on a Catalyst 9300 (IOS XE 26.02 style). No device access.

Each parser returns None when the text is unreadable so callers show "unknown", never "healthy".
Fixtures in tests are hand-written, not captured output. The fed queue-stats command is best-effort.
"""
from __future__ import annotations
import re
from l2hw import unreadable, _int

_IF = re.compile(r"^\s{0,2}((?:[A-Za-z][A-Za-z\-]*)\d+(?:/\d+){0,3}(?:\.\d+)?)\s*$")
_SP = re.compile(r"^\s*Service-policy\s+(input|output)\s*:\s*(\S+)", re.I)
_CM = re.compile(r"^\s*Class-map\s*:\s*(\S+)\s*\((match-\w+)\)", re.I)
_PK = re.compile(r"^\s*(\d+)\s+packets?(?:\s*,\s*(\d+)\s+bytes?)?", re.I)
_RATE = re.compile(r"offered rate\s+(\d+)\s*(\w*bps),?\s*drop rate\s+(\d+)\s*(\w*bps)", re.I)
_QD = re.compile(r"\(queue depth/total drops/no-buffer drops\)\s*(\d+)/(\d+)/(\d+)", re.I)
_OUT = re.compile(r"\(pkts output/bytes output\)\s*(\d+)/(\d+)", re.I)
_TD = re.compile(r"^\s*\(total drops\)\s*(\d+)", re.I)
_MATCH = re.compile(r"^\s*Match\s*:?\s+(.+?)\s*$", re.I)
_SET = re.compile(r"^\s*set\s+(.+?)\s*$", re.I)
_BW = re.compile(r"^\s*bandwidth(?:\s+remaining)?\s+(?:percent\s+)?(\d+)\s*(%|percent|kbps)?", re.I)
_PRIO = re.compile(r"^\s*Priority\s*:|^\s*priority level\s+(\d+)", re.I)
_POLICE = re.compile(r"^\s*police\b.*", re.I)
_RANK = {"bps": 1, "kbps": 1e3, "mbps": 1e6, "gbps": 1e9}


def _bps(n, unit):
    return int(int(n) * _RANK.get(str(unit).lower() or "bps", 1))


def parse_policy_interface(text):
    """-> [{interface, direction, policy, classes:[{name, mode, packets, bytes, offered_bps, drop_bps, drops, queue_depth,
    out_packets, out_bytes, matches[], sets[], priority, bandwidth, police, drop_pct}]}]  (one entry per attached policy)."""
    if unreadable(text):
        return None
    out, iface, pol, cls = [], None, None, None
    for line in str(text).splitlines():
        m = _IF.match(line)
        if m and not line.startswith("   ") and not _SP.match(line):
            iface, pol, cls = m[1], None, None
            continue
        m = _SP.match(line)
        if m:
            pol = {"interface": iface or "", "direction": m[1].lower(), "policy": m[2], "classes": []}
            out.append(pol)
            cls = None
            continue
        if pol is None:
            continue
        m = _CM.match(line)
        if m:
            cls = {"name": m[1], "mode": m[2].lower(), "packets": 0, "bytes": 0, "offered_bps": 0, "drop_bps": 0, "drops": 0, "queue_depth": 0,
                   "out_packets": None, "out_bytes": None, "matches": [], "sets": [], "priority": False, "bandwidth": None, "police": ""}
            pol["classes"].append(cls)
            continue
        if cls is None:
            m = _TD.match(line)
            continue
        m = _PK.match(line)
        if m and cls["packets"] == 0 and cls["bytes"] == 0:
            cls["packets"], cls["bytes"] = int(m[1]), int(m[2] or 0)
            continue
        m = _RATE.search(line)
        if m:
            cls["offered_bps"], cls["drop_bps"] = _bps(m[1], m[2]), _bps(m[3], m[4])
            continue
        m = _QD.search(line)
        if m:
            cls["queue_depth"], cls["drops"] = int(m[1]), int(m[2]) + int(m[3])
            continue
        m = _OUT.search(line)
        if m:
            cls["out_packets"], cls["out_bytes"] = int(m[1]), int(m[2])
            continue
        m = _MATCH.match(line)
        if m:
            cls["matches"].append(m[1])
            continue
        m = _SET.match(line)
        if m:
            cls["sets"].append(m[1])
            continue
        if _PRIO.match(line):
            cls["priority"] = True
            continue
        m = _BW.match(line)
        if m:
            cls["bandwidth"] = line.strip()
            continue
        if _POLICE.match(line):
            cls["police"] = line.strip()[:80]
    for p in out:
        for c in p["classes"]:
            denom = c["packets"] or 0
            c["drop_pct"] = round(100.0 * c["drops"] / denom, 2) if denom and c["drops"] else 0.0
            if c["drop_pct"] > 100:
                c["drop_pct"] = 100.0
    return out


_CMAP = re.compile(r"^\s*Class Map\s+(match-\w+)\s+(\S+)\s*(?:\(id\s*\d+\))?", re.I)


def parse_class_maps(text):
    """`show class-map` -> [{name, mode, matches[]}]."""
    if unreadable(text):
        return None
    out, cur = [], None
    for line in str(text).splitlines():
        m = _CMAP.match(line)
        if m:
            cur = {"name": m[2], "mode": m[1].lower(), "matches": []}
            out.append(cur)
            continue
        m = re.match(r"^\s*Class Map\s+(\S+)", line, re.I)   # e.g. `Class Map class-default (id 0)`
        if m and not _CMAP.match(line):
            cur = {"name": m[1], "mode": "", "matches": []}
            out.append(cur)
            continue
        m = _MATCH.match(line)
        if m and cur is not None:
            cur["matches"].append(m[1])
    return out


def parse_policy_maps(text):
    """`show policy-map` -> [{name, classes:[{name, actions[]}]}]."""
    if unreadable(text):
        return None
    out, cur, cls = [], None, None
    for line in str(text).splitlines():
        m = re.match(r"^\s*Policy Map\s+(\S+)", line, re.I)
        if m:
            cur = {"name": m[1], "classes": []}
            out.append(cur)
            cls = None
            continue
        m = re.match(r"^\s+Class\s+(\S+)", line, re.I)
        if m and cur is not None:
            cls = {"name": m[1], "actions": []}
            cur["classes"].append(cls)
            continue
        if cls is not None and line.strip():
            cls["actions"].append(line.strip()[:80])
    return out


_STATUS = ("connected", "notconnect", "disabled", "err-disabled", "inactive", "suspended", "monitoring", "routed")


def parse_if_status(text):
    """`show interfaces status` -> [{port, status}]."""
    if unreadable(text):
        return None
    out = []
    for line in str(text).splitlines():
        toks = line.split()
        if len(toks) < 2 or not re.match(r"^[A-Za-z]+\d+(/\d+)*$", toks[0]):
            continue
        st = next((t for t in toks[1:] if t.lower() in _STATUS), None)
        if st:
            out.append({"port": toks[0], "status": st.lower()})
    return out


_UPLINK = re.compile(r"^(Te|Twe|Fo|Hu|Po|TenGig|TwentyFiveGig|FortyGig|HundredGig|Port-channel)", re.I)


def uplinks(status_rows, include_down=False):
    """Uplink-like ports: 10G+ and port-channels. AppGig (Ap) ports are the internal app-hosting link, never uplinks."""
    return [r["port"] for r in status_rows or [] if _UPLINK.match(r["port"]) and (include_down or r["status"] == "connected")]


def short_name(name):
    """Normalise long/short interface names so Te1/1/1 and TenGigabitEthernet1/1/1 compare equal."""
    n = str(name)
    for long, short in (("TenGigabitEthernet", "Te"), ("TwentyFiveGigE", "Twe"), ("FortyGigabitEthernet", "Fo"), ("HundredGigE", "Hu"),
                        ("GigabitEthernet", "Gi"), ("Port-channel", "Po"), ("AppGigabitEthernet", "Ap")):
        if n.startswith(long):
            return short + n[len(long):]
    return n


def parse_mls_qos(text):
    """`show mls qos` -> {"enabled": bool} or None (command absent on many 9300 trains: tolerate)."""
    if unreadable(text):
        return None
    m = re.search(r"QoS is\s+(enabled|disabled)", str(text), re.I)
    return {"enabled": m[1].lower() == "enabled"} if m else None


def parse_queue_stats(text):
    """Best-effort fed output ('DATA Port:N Enqueue Counters' / 'Drop Counters' tables) -> [{queue, enqueued, dropped}] or None."""
    if unreadable(text):
        return None
    sect, enq, drp = None, {}, {}
    for line in str(text).splitlines():
        if re.search(r"Enqueue Counters", line, re.I):
            sect = enq
            continue
        if re.search(r"Drop Counters", line, re.I):
            sect = drp
            continue
        nums = re.findall(r"\d+", line)
        if sect is not None and re.match(r"^\s*\d+\s+\d+", line) and len(nums) >= 3:
            q = int(nums[0])
            vals = [int(x) for x in nums[1:]]
            if sect is enq:
                sect[q] = sum(vals[1:4]) if len(vals) >= 4 else sum(vals)   # skip the Buffers column
            else:
                sect[q] = sum(vals)
    if not enq and not drp:
        return None
    return [{"queue": q, "enqueued": enq.get(q, 0), "dropped": drp.get(q, 0)} for q in sorted(set(enq) | set(drp))]


def dscp_summary(policies):
    """Per (policy, class): what it matches and what it marks."""
    seen, out = set(), []
    for p in policies or []:
        for c in p["classes"]:
            k = (p["policy"], c["name"])
            if k in seen or not (c["matches"] or c["sets"]):
                continue
            seen.add(k)
            out.append({"policy": p["policy"], "class": c["name"], "match": "; ".join(c["matches"])[:80], "set": "; ".join(c["sets"])[:80]})
    return out

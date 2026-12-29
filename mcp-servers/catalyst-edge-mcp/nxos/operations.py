"""NX-OS operational cards from optional, bounded show-command reads."""

import ipaddress
from pathlib import Path
import re

from .collector import EXTRA_READS, MAX_RESULT
from .parse import IF, IP, MAC, MAX_ROWS, field, port, required

CARDS = {
    "time": ("Switch clock and NTP", "clock ntp"),
    "hardware": ("Chassis and sensors", "modules environment"),
    "physical": ("Optics and port health", "optics"),
    "identity": ("Access and licensing", "aaa ssh license"),
    "controlplane": ("Control plane policing", "copp"),
    "qos": ("Network QoS", "qos"),
    "stability": ("Layer 2 stability", "storm"),
    "tree": ("Spanning-tree roles", "tree"),
    "ipv6": ("IPv6 forwarding", "ipv6 routes6"),
    "runtime": ("Edge application", ""),
}

WHY = {
    "time": "A clock source alone does not prove synchronization. Check the selected time peer before relating events from different switches.",
    "hardware": "NX-OS reports module and sensor states. A virtual switch may have no fan, power or temperature measurements.",
    "physical": "Transceiver presence and interface error counters describe different parts of the link. Optical power needs measured diagnostics.",
    "identity": "These are configured login methods, SSH service and license usage. Only a completed sign-in can verify an authentication path.",
    "controlplane": "Check the attached policy before diagnosing control-plane drops. A policy name cannot establish a drop rate.",
    "qos": "Class MTU applies to the network QoS policy. Compare it with the actual interface MTU and packet evidence. This is configuration, not measured queue utilization.",
    "stability": "Storm-control suppression is cumulative. Check for increases and correlate with errors or topology changes.",
    "tree": "One switch reports its local port roles and root for each VLAN. Unseen bridges require their own observation.",
    "ipv6": "Per-VRF IPv6 interface and prefix observations are independent of the BGP IPv6 neighbor count.",
    "runtime": "Edge container memory and switch memory have different budgets. A missing cgroup limit is unknown, never zero.",
}


def container_usage(root=Path("/sys/fs/cgroup")):
    def memory(*names):
        for name in names:
            try:
                value = int((root / name).read_text(encoding="ascii").strip())
                if 0 <= value < 2**60:
                    return round(value / (1024 * 1024), 1)
            except (OSError, ValueError):
                continue
        return None

    return dict(
        used_mib=memory("memory.current", "memory/memory.usage_in_bytes"),
        limit_mib=memory("memory.max", "memory/memory.limit_in_bytes"),
    )


def environment(text):
    required(re.search(r"(?im)^\s*(Fan|Power Supply|Temperature):", text))
    temp = []
    for m in re.finditer(r"(?m)^\s*(\d+)\s+([^\r\n]+?)\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)\s+(\w+)\s*$", text):
        temp.append(
            dict(
                module=m[1],
                sensor=m[2].strip()[:42],
                major=int(m[3]),
                minor=int(m[4]),
                celsius=int(m[5]),
                state=m[6],
            )
        )
    fans = [
        dict(name=m[1], state=m[2])
        for m in re.finditer(r"(?im)^\s*(Fan[ -]?\d\S*)[^\n]*\b(Ok|Fail(?:ed)?|Shutdown|Absent)\s*$", text)
    ]
    power = [
        dict(name=m[1], state=m[2])
        for m in re.finditer(
            r"(?im)^\s*(?:PS|PSU|Power Supply)\s*(\d+)[^\n]*\b(Ok|Fail(?:ed)?|Shutdown|Absent)\s*$", text
        )
    ]
    return dict(temperatures=temp[:64], fans=fans[:48], power=power[:32])


def tree(text):
    rows = []
    chunks = re.split(r"(?m)^\s*VLAN(\d+)\s*$", text)
    if len(chunks) == 1 and not re.search(r"(?i)no spanning.tree|not running", text):
        raise ValueError
    for idx in range(1, len(chunks), 2):
        block = chunks[idx + 1]
        root = field(rf"Root ID[^\n]*\n\s*Address\s+({MAC})", block)
        is_root = bool(re.search(r"(?i)this bridge is the root", block))
        bridge = field(rf"Bridge ID[^\n]*\n\s*Address\s+({MAC})", block)
        if not root:
            raise ValueError
        base = dict(
            vlan=str(int(chunks[idx])),
            root=root,
            local=True if is_root else (bridge == root if bridge else None),
        )
        ports = list(re.finditer(rf"(?m)^\s*({IF})\s+(\w+)\s+(\w+)\s+(\d+)\s+[\d.]+", block))
        if ports:
            rows.extend(dict(base, port=port(m[1]), role=m[2], state=m[3], cost=int(m[4])) for m in ports)
        else:
            rows.append(dict(base, port=None, role=None, state=None, cost=None))
    return rows


def ipv6(text, routes):
    rows = []
    sections = re.split(r'(?mi)^IPv6 (?:Routing Table|Interface Status) for VRF "([\w.-]+)"[^\n]*$', text)
    if len(sections) < 3:
        raise ValueError
    for i in range(1, len(sections), 2):
        vrf, body = sections[i : i + 2]
        if routes:
            for value in re.findall(r"(?mi)^\s*([a-f0-9:]+/\d+)\s*,", body):
                rows.append(dict(vrf=vrf, prefix=str(ipaddress.IPv6Network(value, strict=False))))
            if "/" in body and "ubest" in body.lower() and not any(r["vrf"] == vrf for r in rows):
                raise ValueError
        else:
            for m in re.finditer(rf"(?mi)^\s*({IF})\s+([a-f0-9:]+(?:/\d+)?)\s+(\S+)", body):
                if ":" in m[2]:
                    rows.append(
                        dict(
                            vrf=vrf,
                            interface=port(m[1]),
                            address=str(ipaddress.IPv6Interface(m[2])),
                            state=m[3],
                        )
                    )
            if re.search(rf"(?mi)^\s*{IF}\s+", body) and not any(r["vrf"] == vrf for r in rows):
                raise ValueError
    return rows


def decode(key, text):
    if key == "clock":
        display = required(field(r"^(\d\d?:\d\d:\d\d(?:\.\d+)?\s+[\w:+ -]{4,75})$", text))
        return dict(
            display=display,
            source=field(r"Time source is\s+(\S+)", text),
            synchronized=False
            if re.search(r"(?i)no NTP peer|not synchronized|out of sync", text)
            else None,
        )
    if key == "ntp":
        if not text.strip() or re.search("(?i)no .*peer", text):
            return []
        return required(
            [
                dict(peer=m[2], selected=m[1] == "*")
                for m in re.finditer(rf"(?m)^\s*([*+#~ox -]?)\s*({IP})\s+", text)
            ]
        )
    if key == "modules":
        return required(
            [
                dict(slot=m[1], ports=int(m[2]), model=m[3], state=m[4])
                for m in re.finditer(
                    r"(?m)^\s*(\d+)\s+(\d+)\s+[^\n]+?\s+([\w./-]+)\s+(ok|active|standby|failed|offline|powered-dn|testing|initializing)(?:\s*\*)?\s*$",
                    text,
                    re.I,
                )
            ]
        )
    if key == "environment":
        return environment(text)
    if key == "optics":
        return required(
            [
                dict(interface=port(m[1]), status=m[2].lower())
                for m in re.finditer(
                    rf"(?im)^({IF})[ \t]*\n\s*transceiver is (not applicable|not present|present)\s*$", text
                )
            ]
        )
    if key == "copp":
        policy = required(field(r"Policy-map attached to the control-plane:\s*([\w./-]+)", text))
        return dict(policy=policy if policy.lower() != "none" else None)
    if key == "aaa":
        return required(dict(re.findall(r"(?m)^(default|console): ([\w+ -]+)$", text)))
    if key == "ssh":
        return dict(
            version=required(field("ssh version ([12]) is", text)),
            state=required(field("is (enabled|disabled)", text)),
        )
    if key == "license":
        states = re.findall(r"(?mi)^Status:\s*([\w -]+)$", text)
        return dict(
            authorization=required(states)[0],
            packages=[
                dict(package=m[1], state=m[2])
                for m in re.finditer(r"(?mi)^\(([\w.-]+)\):\s*\nStatus:\s*([\w -]+)$", text)
            ],
        )
    if key == "qos":
        policy = required(field(r"policy-map type network-qos\s+([\w-]+)", text))
        return required(
            [
                dict(policy=policy, name=m[1], group=int(m[2]), mtu=int(m[3]))
                for m in re.finditer(
                    r"class type network-qos\s+([\w-]+)\s+match qos-group\s+(\d+)\s+mtu\s+(\d+)", text
                )
            ]
        )
    if key == "storm":
        required(re.search("TotalSuppDiscards", text))
        return required(
            [
                dict(interface=port(m[1]), drops=int(m[2]), action=m[3])
                for m in re.finditer(rf"(?m)^\s*({IF})[^\n]*?\s+(\d+)\s+\[([ST-]+)\]\s*$", text)
            ]
        )
    if key == "tree":
        return tree(text)
    if key in ("ipv6", "routes6"):
        return ipv6(text, key == "routes6")
    raise ValueError


def operations(bundle):
    raw = bundle.get("supplemental", {})
    raw = raw if isinstance(raw, dict) else {}
    reads, fail = raw.get("reads", {}), raw.get("errors", {})
    data, errors = {}, {}
    for key in EXTRA_READS:
        why = fail.get(key) if isinstance(fail, dict) else None
        if why or not isinstance(reads, dict) or key not in reads:
            errors[key] = (
                why
                if why in ("unavailable", "rejected", "timeout", "oversize", "cycle timeout")
                else "not collected"
            )
            continue
        try:
            text = reads[key]
            if not isinstance(text, str) or len(text) > MAX_RESULT:
                raise ValueError
            result = decode(key, text)
            if len(result) > MAX_ROWS:
                raise ValueError
            data[key] = result
        except (ValueError, TypeError, IndexError, OverflowError, re.error):
            errors[key] = "unrecognized"
    return data, errors


def visualization(snapshot, events, now):
    """Measured routing, L2 and event data only. Event bodies stay on the authenticated dashboard."""
    tables = snapshot["tables"] if snapshot["state"] in ("current", "partial") else {}
    allowed = {
        "adjacency": "local remote device protocols",
        "ospf": "interface area cost state router",
        "isis": "interface level peer state",
        "tree": "vlan root local port role state cost",
        "l2": "vni vlan ip location vrf port",
        "gateways": "vni vrf ip state interface",
        "qos": "name group mtu policy",
        "nve": "ip state paths",
    }
    result = {}
    clipped = []
    for key, fields in allowed.items():
        if key not in tables:
            continue
        items = tables[key]
        if len(items) > 128:
            clipped.append(key)
        result[key] = [{k: r.get(k) for k in fields.split()} for r in items[:128]]
    bursts = [dict(at=now - 3600 + i * 300, total=0, high=0) for i in range(12)]
    for e in events:
        age = now - e["received_at"]
        if 0 <= age < 3600:
            slot = bursts[11 - int(age // 300)]
            slot["total"] += 1
            slot["high"] += int(e["severity"] <= 3)
    return dict(
        tables=result,
        trimmed=clipped,
        events=bursts,
        limited=len(events) >= 500,
        at=now,
        runtime=snapshot.get("runtime", {}),
    )

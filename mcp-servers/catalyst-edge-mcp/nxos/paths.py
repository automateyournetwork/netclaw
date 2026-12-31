"""Explain the switch's forwarding evidence without sending packets or guessing host state."""

from __future__ import annotations

import ipaddress
import re
from .fabric import lookup

IP = re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?!\w|\.\d)")
MAC = re.compile(r"\b(?:[0-9a-f]{4}\.){2}[0-9a-f]{4}\b|\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I)
VRF = re.compile(r"\bvrf\s+([\w.-]+)", re.I)


def limits(text):
    checks = []
    for name, pattern in (
        ("HTTP service", r"\b(?:http[s]?|web|url|tcp|webserver|port 80)\b"),
        ("ICMP delivery", r"\b(?:ping|icmp|echo|replies|packets?)\b"),
        ("path MTU", r"\b(?:mtu|df|fragment|jumbo|large|payload)\b"),
        ("host ARP cache", r"\b(?:arp|neighbor cache|neighbour cache)\b"),
        (
            "core return path",
            r"\b(?:core|ios)\b.*\b(?:back|return|reverse|ecmp|balance|select|install)\b|\b(?:return|reverse)\b.*\b(?:ios|core)\b",
        ),
        (
            "host routing decision",
            r"\b(?:host route choice|route get|host select|host choose|host use|host decide)\b",
        ),
    ):
        if re.search(pattern, text, re.I):
            checks.append(name)
    next_read = {
        "HTTP service": "Check the listener and request the service from the source host.",
        "ICMP delivery": "Check a sourced ping and the route back to the source.",
        "path MTU": "Compare small and large probes with DF set. Check every candidate transit link.",
        "host ARP cache": "Compare the host neighbor entry with the gateway MAC and VLAN.",
        "core return path": "Check the destination prefix, next hops and traffic shares in the core routing table.",
        "host routing decision": "Check the source host's route and subnet mask for this destination.",
    }
    tips = " ".join(next_read[name] for name in checks)
    boundary = ", ".join(checks) or "End-to-end delivery"
    return (
        f"Next check · {tips}\n" if tips else ""
    ) + f"{boundary} unverified. These are local switch observations. No probe was sent."


def mac_key(text):
    return re.sub(r"[.:-]", "", text).lower()


def path_answer(s, text):
    t = s["tables"]
    ips = list(dict.fromkeys(IP.findall(text)))
    target = MAC.search(text)
    if not ips and not target:
        return None
    if len(ips) > 2:
        return "Give one source and one destination so I can distinguish their routes."
    try:
        for addr in ips:
            ipaddress.IPv4Address(addr)
    except ValueError:
        return "Enter a valid IPv4 address."
    if not ips:
        ips = list(
            dict.fromkeys(row["ip"] for row in t.get("l2", []) if mac_key(row["mac"]) == mac_key(target[0]))
        )
        if not ips:
            return "No matching MAC/IP binding in the current L2RIB. " + limits(text)
        if len(ips) > 1:
            return "Several addresses match this MAC. Choose one IP and VRF to trace."
    requested = VRF.search(text)
    scope = requested[1].rstrip(".").casefold() if requested else None
    endpoints = t.get("l2", [])
    gateways = t.get("gateways", [])
    routes = t.get("vroutes", [])
    present = {r["vrf"] for r in [*endpoints, *gateways, *routes] if r.get("vrf")}
    if scope:
        candidates = {x for x in present if x.casefold() == scope}
        if len(candidates) != 1:
            return f"VRF {scope} is unavailable or ambiguous on this switch. " + limits(text)
    else:
        sets = [
            {r["vrf"] for r in [*endpoints, *gateways] if r.get("ip") == ip and r.get("vrf")} for ip in ips
        ]
        if any(len(z) > 1 for z in sets):
            return (
                "Overlapping addresses. Specify a VRF from "
                + ", ".join(sorted(set.union(*sets)))
                + ". "
                + limits(text)
            )
        candidates = set.union(*sets)
        if len(candidates) > 1:
            return (
                "The addresses are in different VRFs. Specify a VRF and verify route leaking separately. "
                + limits(text)
            )
        if not candidates:
            candidates = {name for name in present if any(lookup(routes, address, name) for address in ips)}
            if len(candidates) > 1:
                return (
                    "Multiple route tables match. Specify a VRF from "
                    + ", ".join(sorted(candidates))
                    + ". "
                    + limits(text)
                )
    tenant = next(iter(candidates), None)
    lines = []
    rows = []
    for addr in ips:
        matches = [r for r in endpoints if r.get("ip") == addr and r.get("vrf") == tenant]
        if len(matches) > 1:
            return (
                f"{addr} has conflicting bindings in VRF {tenant}. Review MAC mobility and duplicate flags. "
                + limits(text)
            )
        row = matches[0] if matches else None
        rows.append(row)
        lines.append(f"**{addr}**" + (f" · VRF {tenant}" if tenant else ""))
        if row:
            remote = row.get("location") == "remote"
            via = (row.get("hop") if remote else row.get("port")) or "a port this sample does not show"
            lines.append(
                f"- {row['mac']} · {row['location']} via {via} · VLAN {row['vlan']} · L2 VNI {row['vni']} · L3 VNI {row.get('l3vni') or 'unknown'}"
            )
            if row.get("location") == "remote":
                peers = [r for r in t.get("nve", []) if r["ip"] == row["hop"]]
                lines.append(
                    "- VTEP "
                    + row["hop"]
                    + " · "
                    + (peers[0]["state"] if len(peers) == 1 else "peer state unknown")
                )
        for gw in gateways:
            if gw.get("vrf") == tenant and (addr == gw["ip"] or row and gw.get("vni") == row.get("vni")):
                mode = "anycast" if gw.get("anycast") else "SVI"
                lines.append(
                    f"- {mode} gateway {gw['ip']} · {gw['interface']} {gw['state']} · MAC {t.get('gateway') or 'unknown'}"
                )
        if tenant is None:
            lines.append("- No matching binding or route in this sample.")
            continue
        selected = lookup(routes, addr, tenant)
        if selected:
            for linked in selected[:8]:
                lines.append(
                    f"- {linked['prefix']} {'via ' + linked['hop'] if linked['hop'] else 'directly connected'} {linked.get('interface') or ''} · {linked['protocol']} · metric {linked.get('metric', 'unknown')}"
                )
        elif "vroutes" not in s.get("errors", {}):
            lines.append("- No selected IPv4 route in this sample.")
        peers = [r for r in t.get("nve", []) if r["ip"] == addr]
        for peer in peers:
            lines.append(
                f"- NVE {peer['state']} · {len(peer.get('paths') or [])} selected paths to this VTEP"
            )
            for p in (peer.get("paths") or [])[:8]:
                link = next((r for r in t.get("ospf", []) if r["interface"] == p.get("interface")), None)
                if link:
                    lines.append(
                        f"- {link['interface']} · OSPF {link['state']} · MTU {link.get('mtu') or 'unknown'}"
                    )
    if len(rows) == 2 and all(rows):
        a, b = rows
        if a["vni"] and a["vni"] == b["vni"]:
            hint = "The bindings share an L2 VNI. Check bridging and the host subnet masks."
        elif a.get("l3vni") and a.get("l3vni") == b.get("l3vni"):
            hint = "Different L2 segments in the same tenant need routing. Check the source gateway and the destination route."
        else:
            hint = "The segment relationship is incomplete. Check VRF and VNI bindings."
        if {a["location"], b["location"]} == {"local", "remote"}:
            hint += " One endpoint is remote, so inspect VXLAN and the underlay."
        elif a["location"] == b["location"] == "local":
            hint += " Both endpoints are locally learned."
        lines.insert(0, hint)
    if set(s.get("errors", {})) & {"l2", "vroutes", "nve", "mac", "gateway", "anycast", "interface"}:
        lines.append("Some lookup evidence is incomplete. Refresh missing reads.")
    lines.extend(["", "Sources include L2RIB, SVIs, NVE and the selected IPv4 routes.", limits(text)])
    return "\n".join(lines)[:4096]

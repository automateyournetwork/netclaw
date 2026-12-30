"""Opt-in fields on the existing parent HUD card. No extra reads or remote actions."""

import re
from ipaddress import IPv4Address

from .assessment import details, read_edge, system_sample

# Protocol status is derived from the local snapshot used by the incident
# ledger. Never send a row, table size, finding text or endpoint identifier.
TOPICS = (
    ("underlay", "OSPF adjacencies", "ospf", "FULL"),
    ("isis", "IS-IS adjacencies", "isis", "UP"),
    ("bgp", "IPv4 BGP sessions", "bgp", "ESTABLISHED"),
    ("evpn", "BGP EVPN sessions", "evpn", "ESTABLISHED"),
    ("tunnels", "VXLAN tunnel peers", "nve", "UP"),
    ("segments", "VXLAN segments", "vni", "UP"),
)
MESSAGES = {
    "ok": "All observed entries meet the expected state.",
    "warn": "Review the local finding on this switch.",
    "critical": "The switch detected a fault. Inspect the corresponding card.",
    "unknown": "No complete current observation for this check.",
}


def device_path(device):
    if not isinstance(device, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,59}", device):
        return None
    name = device.lower()
    if name.endswith((".", ".js", ".css", ".svg")) or ".." in name:
        return None
    return "/edge/nexus/" + name


def edge_url(origin, device):
    """Use a configured, canonical HTTPS origin only. Never infer it from a request."""
    path = device_path(device)
    if not path or not isinstance(origin, str) or len(origin) + len(path) > 300:
        return None
    match = re.fullmatch(r"https://([A-Za-z0-9.-]{1,253})(?::([1-9][0-9]{0,4}))?", origin)
    if not match:
        return None
    host, port = match.groups()
    if port and int(port) > 65535:
        return None
    labels = host.lower().split(".")
    if not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in labels):
        return None
    if re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]*)", labels[-1]):
        try:
            if str(IPv4Address(host)) != host:
                return None
        except ValueError:
            return None
    suffix = ":" + port if port and port != "443" else ""
    return "https://" + host.lower() + suffix + path


def release(value):
    return (
        value
        if isinstance(value, str)
        and re.fullmatch(r"[0-9]{1,2}\.[0-9]{1,2}\([0-9]{1,3}[a-z]?\)[A-Z]?", value)
        else None
    )


def sample(snapshot, device):
    """Only retain bounded local classifications. A missing table is never a pass."""
    if snapshot.get("state") not in ("current", "partial"):
        return None
    tables = snapshot.get("tables", {})
    if tables.get("host") != device or (tables.get("version") or {}).get("name") != device:
        return None
    states = {c["id"]: c["state"] for c in snapshot.get("cards", [])}
    result = {}
    for topic, _, table, expected in TOPICS:
        rows = tables.get(table)
        findings = {r["severity"] for r in snapshot.get("findings", []) if r["card"] == topic}
        if "critical" in findings:
            status = "critical"
        elif "warning" in findings:
            status = "warn"
        elif states.get(topic) != "observed" or not rows or not all(r.get("state") for r in rows):
            status = "unknown"
        else:
            status = "ok" if all(str(r["state"]).upper() == expected for r in rows) else "critical"
        result[topic] = status
    return dict(
        at=snapshot["finished"],
        release=release(tables["version"].get("version")),
        states=result,
        system=system_sample(tables),
    )


def fields(env, card, summary, now):
    """Rebuild the compatibility fields from constants and whitelisted scalars."""
    device = env.get("NETCLAW_NXOS_DEVICE")
    url = edge_url(env.get("NETCLAW_NXOS_HUD_ORIGIN"), device)
    if not url or not isinstance(summary, dict) or summary.get("at") != card["at"]:
        return {}
    states = summary.get("states")
    if not isinstance(states, dict):
        return {}
    checks = []
    for topic, label, _, _ in TOPICS:
        status = states.get(topic)
        if (
            not isinstance(status, str)
            or status not in MESSAGES
            or (status == "ok" and not card["current"])
        ):
            status = "unknown"
        checks.append(
            dict(
                id=topic,
                status=status,
                headline=label,
                evidence=MESSAGES[status],
                ran_ago_s=max(0, int(now - card["at"])),
            )
        )
    info = dict(hostname=device)
    version = release(summary.get("release"))
    if version:
        info["release"] = version
    name = "NexusClaw " + device if len(device) <= 50 else device
    edge = read_edge(env, version, now)
    gauges, extra = details(summary.get("system"), edge, card, now)
    return dict(edge_url=url, name=name, device=info, checks=checks + extra, gauges=gauges)

"""Typed EOS changes. No user-supplied CLI or device address. Same rules and fields as the NX-OS resources."""

import re

from nxos.resources import RESOURCES as SHARED
from nxos.resources import Observation, digest, field, number, refuse, section, value
from policy import is_forbidden, is_protected

RESOURCES = {
    **SHARED,
    "description": (*SHARED["description"][:3], "Ethernet4", SHARED["description"][4]),
    "ospf-cost": (*SHARED["ospf-cost"][:3], "Ethernet1", "40"),
    "isis-metric": (*SHARED["isis-metric"][:3], "Ethernet3", "30"),
}
KINDS = {
    "ethernet": "Ethernet",
    "eth": "Ethernet",
    "et": "Ethernet",
    "port-channel": "Port-Channel",
    "po": "Port-Channel",
    "loopback": "Loopback",
    "lo": "Loopback",
    "vlan": "Vlan",
}
RESERVED = {"default", "mgmt", "management", "all"}
PROPERTY = {
    "description": "description ",
    "ospf-cost": "ip ospf cost ",
    "isis-metric": "isis metric ",
    "vlan": "name ",
    "vrf": "description ",
    "loopback": "description ",
}


def target(kind, key):
    if not isinstance(kind, str) or kind not in RESOURCES or not isinstance(key, str):
        refuse("target", "Choose a supported resource and a valid key.")
    if kind == "loopback":
        return number(key, 1, 1000)
    if kind in ("vlan", "vni"):
        return number(key, 2, 4094)
    if kind == "vrf":
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,31}", key) or key.lower() in RESERVED:
            refuse("target", "Use a non-reserved tenant VRF name.")
        return key
    match = re.fullmatch(
        r"(?i)(ethernet|eth|et|port-channel|po|vlan|loopback|lo)([1-9]\d{0,3}(?:/[1-9]\d{0,2}){0,2}(?:\.[1-9]\d{0,3})?)", key
    )
    if not match or not key.isascii():
        refuse("target", "Use an Ethernet, Port-Channel, Vlan or Loopback interface.")
    prefix = KINDS[match[1].lower()]
    if ("/" in match[2] and prefix != "Ethernet") or ("." in match[2] and prefix in ("Loopback", "Vlan")):
        refuse("target", "Check the interface name.")
    return prefix + match[2]


def context(kind, key):
    return {
        "vlan": "vlan " + key,
        "vni": "interface Vxlan1",
        "vrf": "vrf instance " + key,
        "loopback": "interface Loopback" + key,
    }.get(kind, "interface " + key)


def lines(kind, key, v):
    """Render only validated resource fields, in the correct device submode."""
    if target(kind, key) != key:
        refuse("target", "The resource key is not canonical.")
    if v is not None:
        value(kind, v)
    where = context(kind, key)
    if kind == "vni":
        # A VLAN carries one VNI. EOS refuses to overwrite it, so an update removes the old one first (see plan).
        out = [where, f"vxlan vlan {key} vni {v}" if v is not None else f"no vxlan vlan {key} vni"]
    elif v is None and kind in ("vlan", "vrf", "loopback"):
        out = ["no " + where]
    else:
        out = [where, PROPERTY[kind] + v if v is not None else "no " + PROPERTY[kind].strip()]
    if is_forbidden("\n".join(out)) or is_protected("\n".join(out)):
        refuse("forbidden", "Protected or destructive commands cannot be submitted.")
    return out


def reader(show):
    def read(command, required=None):
        output = show(command)
        if not isinstance(output, str) or (required and not re.search(required, output, re.M)):
            refuse("baseline", "The switch did not return a complete baseline.")
        if re.search(r"(?m)^\s*(?:%|! Invalid)", output):
            refuse("baseline", "The switch did not return a complete baseline.")
        return output

    return read


def mappings(vxlan):
    return dict(re.findall(r"(?m)^\s*vxlan vlan (\d+) vni (\d+)\s*$", vxlan))


def observe(show, kind, key):
    """Only normalized values and the scoped baseline digest leave this function."""
    if target(kind, key) != key:
        refuse("target", "Unexpected key.")
    read = reader(show)
    if kind in ("vlan", "vni"):
        table = read("show vlan", r"^VLAN\s+Name\s+Status\s+Ports")
        if not re.search(r"(?m)^1\s+\S+\s+", table):
            refuse("baseline", "VLAN table is incomplete.")
        row = re.search(rf"(?m)^{key}\*?[ \t]+(\S+)[ \t]+(\S+)([^\n]*)$", table)
        if row is None:
            if kind == "vni":
                refuse("missing", "Create the VLAN before assigning a VNI.")
            return Observation(None, digest([key, None]))
        interfaces = read("show running-config section ^interface", r"^interface Management\d")
        tunnel = section(interfaces, "interface Vxlan1")
        mapped = mappings("\n".join(tunnel or []))
        if kind == "vni":
            if tunnel is None:
                refuse("missing", "This switch has no Vxlan1 interface.")
            return Observation(mapped.get(key), digest([row[1], row[2], mapped.get(key)]))
        used = (
            bool(re.sub(r"\bCpu\b|\bVx1\b|[,\s]", "", row[3]))
            or row[2] != "active"
            or key in mapped
            or section(interfaces, "interface Vlan" + key) is not None
        )
        name = row[1]
        # EOS shows VLAN0227 for a VLAN without a configured name.
        name = "" if name == f"VLAN{int(key):04d}" else name
        return Observation(
            name,
            digest([row[1], row[2], used, mapped.get(key)]),
            "The VLAN has active ports, a gateway, a VNI or dependent settings." if used else "",
        )
    if kind == "vrf":
        config = read("show running-config section vrf")
        names = re.findall(r"(?m)^vrf instance (\S+)\s*$", config)
        if key not in names:
            if key.casefold() in {n.casefold() for n in names}:
                refuse("ambiguous", "Use the exact VRF name including case.")
            return Observation(None, digest([key, None]))
        stanza = section(config, "vrf instance " + key) or []
        # EOS prints `no ip routing vrf X` for every new VRF. That is a default, not a dependency.
        others = [
            x.strip()
            for x in config.splitlines()
            if re.search(rf"\bvrf {re.escape(key)}\s*$", x) and not x.lstrip().startswith("no ")
        ]
        return Observation(
            field(stanza, "description ") or "",
            digest([stanza, others]),
            "The VRF has attached interfaces, routing or dependent settings." if others else "",
        )
    interfaces = read("show running-config section ^interface", r"^interface Management\d")
    stanza = section(interfaces, context(kind, key))
    if kind == "loopback":
        if stanza is None:
            return Observation(None, digest([key, None]))
        extra = any(not x.startswith("description ") for x in stanza)
        return Observation(
            field(stanza, "description ") or "",
            digest(stanza),
            "This loopback has addressing or other dependent configuration." if extra else "",
        )
    if stanza is None:
        refuse("missing", "That interface is absent from running configuration.")
    if kind == "ospf-cost" and not any(x.startswith("ip ospf area ") for x in stanza):
        refuse("missing", "This interface does not run OSPF.")
    if kind == "isis-metric" and not any(x.startswith("isis enable ") for x in stanza):
        refuse("missing", "This interface does not run IS-IS.")
    return Observation(field(stanza, PROPERTY[kind]), digest(stanza))


def plan(show, body):
    if set(body) != {"kind", "key", "operation", "value"}:
        refuse("input", "Submit exactly one resource change.")
    kind, operation = body["kind"], body["operation"]
    key = target(kind, body["key"])
    if operation not in ("create", "update", "delete"):
        refuse("operation", "Choose create, update or delete.")
    if operation == "delete" and body["value"] is not None:
        refuse("input", "A delete must not supply a replacement value.")
    after = None if operation == "delete" else value(kind, body["value"])
    base = observe(show, kind, key)
    before = base.current
    if (operation == "create") != (before is None):
        refuse("conflict", "Check the operation against the live resource. It already exists or is missing.")
    if operation == "delete" and base.blocked:
        refuse("dependency", base.blocked)
    if after == before:
        refuse("no_change", "The resource already matches the requested value.")
    if kind == "vni":
        interfaces = reader(show)("show running-config section ^interface", r"^interface Vxlan1\s*$")
        taken = re.findall(r"(?m)^\s*vxlan (?:vlan|vrf) \S+ vni (\d+)\s*$", interfaces)
        if after and after in taken:
            refuse("conflict", "This VNI is already assigned.")
        bgp = reader(show)("show running-config section router bgp")
        if before and re.search(rf"(?m)^\s+vlan {key}\s*$", bgp):
            refuse("dependency", "Remove the EVPN settings of this VLAN through a coordinated fabric change first.")
    if before == "":
        # The resource existed without this property, so undoing means taking the property away again.
        undo = [context(kind, key), "no " + PROPERTY[kind].strip()] if operation == "update" else [context(kind, key)]
    else:
        undo = lines(kind, key, before)
    return dict(
        kind=kind,
        key=key,
        target=kind + " " + key,
        operation=operation,
        before=before,
        after=after,
        baseline=base.fingerprint,
        cli=lines(kind, key, after),
        rollback=undo,
        protected=operation == "delete" or kind in ("vni", "ospf-cost", "isis-metric"),
    )

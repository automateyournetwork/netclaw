"""Typed NX-OS changes. No user-supplied CLI, NETCONF XML or device address."""

from dataclasses import dataclass
import hashlib
import json
import re

from policy import PolicyError, is_forbidden, is_protected

# Each property has create, read, update and remove semantics. A description
# removal does not remove an interface. No arbitrary feature/AAA changes.
RESOURCES = {
    "loopback": ("Loopback", "Unused loopback number", "Description", "227", "Lab validation"),
    "description": (
        "Interface description",
        "Interface",
        "Description",
        "Ethernet1/4",
        "Application server",
    ),
    "vlan": ("VLAN", "VLAN ID", "Name", "227", "APPLICATIONS"),
    "vni": ("VLAN to VNI mapping", "Existing VLAN ID", "VNI", "227", "10227"),
    "vrf": ("VRF", "VRF name", "Description", "LAB227", "Lab tenant"),
    "ospf-cost": ("OSPF cost", "OSPF interface", "Cost", "Ethernet1/1", "40"),
    "isis-metric": ("IS-IS metric", "IS-IS interface", "Metric", "Ethernet1/3", "30"),
}


def refuse(code, message):
    raise PolicyError(code, message)


def digest(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def number(text, low, high):
    if (
        not isinstance(text, str)
        or not re.fullmatch(r"[1-9][0-9]{0,7}", text)
        or not low <= int(text) <= high
    ):
        refuse("range", f"Enter an integer between {low} and {high}.")
    return text


def target(kind, key):
    if not isinstance(kind, str) or kind not in RESOURCES or not isinstance(key, str):
        refuse("target", "Choose a supported resource and a valid key.")
    if kind == "loopback":
        return number(key, 1, 1023)
    if kind in ("vlan", "vni"):
        return number(key, 2, 4094)
    if kind == "vrf":
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_-]{0,31}", key) or key.lower() in {
            "default",
            "management",
            "all",
            "egress-loadbalance-resolution-",
            "internal",
        }:
            refuse("target", "Use a non-reserved tenant VRF name.")
        return key
    match = re.fullmatch(
        r"(?i)(Ethernet|Eth|port-channel|Po|Vlan|loopback|Lo)([1-9]\d{0,3}(?:/[1-9]\d{0,2}){0,2}(?:\.[1-9]\d{0,3})?)",
        key,
    )
    if not match or not key.isascii():
        refuse("target", "Use an Ethernet, port-channel, SVI or loopback interface.")
    prefix = {
        "ethernet": "Ethernet",
        "eth": "Ethernet",
        "po": "port-channel",
        "port-channel": "port-channel",
        "lo": "loopback",
        "loopback": "loopback",
        "vlan": "Vlan",
    }[match[1].lower()]
    if (prefix == "Ethernet") != ("/" in match[2]) or ("." in match[2] and prefix in ("loopback", "Vlan")):
        refuse("target", "Check the interface name.")
    return prefix + match[2]


def value(kind, v):
    if kind == "vni":
        return number(v, 1, 16777214)
    if kind == "ospf-cost":
        return number(v, 1, 65535)
    if kind == "isis-metric":
        return number(v, 1, 16777215)
    if kind == "vlan":
        if not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}", v):
            refuse("name", "Use a short VLAN name without spaces.")
    elif (
        not isinstance(v, str)
        or v != v.strip()
        or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_ .,:/()@+=-]{0,78}", v)
    ):
        refuse("text", "Use a single, short description without command separators or special characters.")
    return v


def lines(kind, key, v):
    """Render only validated resource fields, in the correct device submode."""
    if target(kind, key) != key:
        refuse("target", "The resource key is not canonical.")
    if v is not None:
        value(kind, v)
    context = {
        "vlan": "vlan " + key,
        "vni": "vlan " + key,
        "vrf": "vrf context " + key,
        "loopback": "interface loopback" + key,
    }.get(kind, "interface " + key)
    prop = {
        "vlan": "name",
        "vni": "vn-segment",
        "ospf-cost": "ip ospf cost",
        "isis-metric": "isis metric",
    }.get(kind, "description")
    if v is None and kind in ("vlan", "vrf", "loopback"):
        cmd = ["no " + context]
    else:
        cmd = [context, prop + " " + v if v is not None else "no " + prop]
    if is_forbidden("\n".join(cmd)) or is_protected("\n".join(cmd)):
        refuse("forbidden", "Protected or destructive commands cannot be submitted.")
    return cmd


def section(config, header):
    """Extract one exact stanza without matching names by prefix."""
    matches = []
    inside = False
    for line in config.splitlines():
        if not line.strip() or line.startswith("!"):
            continue
        if not line[0].isspace():
            inside = line.strip() == header
            if inside:
                matches.append([])
        elif inside:
            matches[-1].append(line.strip())
    if len(matches) > 1:
        refuse("ambiguous", "The switch returned more than one matching section.")
    return matches[0] if matches else None


def field(stanza, prefix):
    values = [line[len(prefix) :] for line in stanza if line.startswith(prefix)]
    if len(values) > 1:
        refuse("ambiguous", "Multiple configured values. Use a scoped engineering change.")
    return values[0] if values else None


@dataclass(frozen=True)
class Observation:
    current: str | None
    fingerprint: str
    blocked: str = ""


def observe(show, kind, key):
    """Only normalized values and the scoped baseline digest leave this function."""
    if target(kind, key) != key:
        refuse("target", "Unexpected key.")

    def read(cmd, required):
        output = show(cmd)
        if (
            not isinstance(output, str)
            or not re.search(required, output, re.M)
            or re.search(
                r"(?im)^\s*(?:%|error:|permission denied|invalid (?:command|range)|authorization failed)",
                output,
            )
        ):
            refuse("baseline", "The switch did not return a complete baseline.")
        return output

    if kind in ("vlan", "vni"):
        vlans = read("show vlan brief", r"^VLAN\s+Name\s+Status\s+Ports")
        if not re.search(r"(?m)^1\s+\S+\s+", vlans):
            refuse("baseline", "VLAN table is incomplete.")
        row = re.search(r"(?m)^" + key + r"[ \t]+(\S+)[ \t]+(\S+)([^\n]*)$", vlans)
        if row is None:
            if kind == "vni":
                refuse("missing", "Create the VLAN before assigning a VNI.")
            return Observation(None, digest([key, None]))
        raw = read("show running-config vlan", r"^vlan\s+\d")
        stanza = section(raw, "vlan " + key) or []
        if kind == "vni":
            vni = field(stanza, "vn-segment ")
            return Observation(vni, digest([row[0].strip(), stanza]))
        name = field(stanza, "name ")
        if name and name != row[1]:
            refuse("baseline", "The VLAN name does not match running configuration.")
        depends = bool(
            row[3].strip() or row[2] != "active" or any(not x.startswith("name ") for x in stanza)
        )
        if not depends:
            interfaces = read("show running-config interface", r"^interface mgmt0\s*$")
            depends = section(interfaces, "interface Vlan" + key) is not None
        return Observation(
            name if name is not None else "",
            digest([row[0].strip(), stanza, depends]),
            "The VLAN has active ports, a gateway or dependent settings." if depends else "",
        )
    if kind == "vrf":
        vrfs = read("show vrf", r"^VRF-Name\s+VRF-ID")
        if not re.search(r"(?m)^default\s+\d+\s+", vrfs):
            refuse("baseline", "VRF table is incomplete.")
        names = re.findall(r"(?m)^(\S+)\s+\d+\s+\S+", vrfs)
        if key not in names:
            if key.casefold() in {n.casefold() for n in names}:
                refuse("ambiguous", "Use the exact VRF name including case.")
            return Observation(None, digest([key, None]))
        raw = read("show running-config vrf " + key, r"^vrf context " + re.escape(key) + r"\s*$")
        clean = [
            line.strip()
            for line in raw.splitlines()
            if line.strip() and not line.startswith(("!", "version "))
        ]
        stanza = section(raw, "vrf context " + key)
        desc = field(stanza, "description ") or ""
        used = any(line not in ("vrf context " + key, "description " + desc) for line in clean)
        return Observation(
            desc,
            digest(clean),
            "The VRF has attached interfaces, routing or dependent settings." if used else "",
        )

    interfaces = read("show running-config interface", r"^interface mgmt0\s*$")
    name = "loopback" + key if kind == "loopback" else key
    stanza = section(interfaces, "interface " + name)
    if kind == "loopback":
        if stanza is None:
            return Observation(None, digest([name, None]))
        desc = field(stanza, "description ") or ""
        unsafe = any(not line.startswith("description ") for line in stanza)
        return Observation(
            desc,
            digest(stanza),
            "This loopback has addressing or other dependent configuration." if unsafe else "",
        )
    if stanza is None:
        refuse("missing", "That interface is absent from running configuration.")
    if kind == "ospf-cost" and not any(x.startswith("ip router ospf ") for x in stanza):
        refuse("missing", "This interface does not run OSPF.")
    if kind == "isis-metric" and not any(x.startswith("ip router isis ") for x in stanza):
        refuse("missing", "This interface does not run IS-IS.")
    prefix = {"description": "description ", "ospf-cost": "ip ospf cost ", "isis-metric": "isis metric "}[
        kind
    ]
    return Observation(field(stanza, prefix), digest(stanza))


def plan(show, body):
    if set(body) != {"kind", "key", "operation", "value"}:
        refuse("input", "Submit exactly one resource change.")
    kind = body["kind"]
    key = target(kind, body["key"])
    operation = body["operation"]
    if operation not in ("create", "update", "delete"):
        refuse("operation", "Choose create, update or delete.")
    if operation == "delete" and body["value"] is not None:
        refuse("input", "A delete must not supply a replacement value.")
    after = None if operation == "delete" else value(kind, body["value"])
    base = observe(show, kind, key)
    before = base.current
    if (operation == "create") != (before is None):
        refuse(
            "conflict", "Check the operation against the live resource. It already exists or is missing."
        )
    if operation == "delete" and base.blocked:
        refuse("dependency", base.blocked)
    if after == before:
        refuse("no_change", "The resource already matches the requested value.")
    if kind == "vni":
        raw = show("show running-config vlan")
        if after and re.search(r"(?m)^\s*vn-segment\s+" + after + r"\s*$", raw):
            refuse("conflict", "This VNI is already assigned.")
        if before:
            nve = show("show running-config interface nve1")
            if not re.search(r"(?m)^interface nve1\s*$", nve) or re.search(
                r"(?m)^\s*member vni\s+" + before + r"\b", nve
            ):
                refuse("dependency", "Remove NVE dependencies through a coordinated fabric change first.")
    if before == "" and operation == "update":
        undo = [lines(kind, key, after)[0], "no " + ("name" if kind == "vlan" else "description")]
    elif before == "":
        undo = [{"loopback": "interface loopback", "vlan": "vlan ", "vrf": "vrf context "}[kind] + key]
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

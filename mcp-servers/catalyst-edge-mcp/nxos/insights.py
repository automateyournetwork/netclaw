"""Evidence from two directly connected VXLAN leaves with a common core.

All inputs are observations. Discovery, routing and ownership claims are
corroborated against the other switch. No remote text is executable.
"""

from collections import Counter
from dataclasses import dataclass
import ipaddress
import math
import re
import time

MAX_AGE = 150
MAX_SKEW = 90


class Missing(Exception):
    pass


def value(v):
    if v is None or v == "":
        raise Missing
    return v


def display(v):
    text = ", ".join(map(str, v)) if isinstance(v, (tuple, list)) else str(v)
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", " ", text)[:260] or "None"


def signature(items):
    return sorted(items, key=str)


def fields(row, names):
    return tuple(value(row[n]) for n in names.split())


def project(rows, names):
    return signature(fields(row, names) for row in rows)


def label(rows):
    return [" / ".join(map(str, r)) for r in rows]


def direct(a, b, proto):
    # Two mgmt0 ports can hear each other on a shared OOB network. Such
    # advertisements are useful inventory, but aren't direct transit links.
    def transit(port):
        return not port.casefold().startswith(("mgmt", "management"))

    return sorted(
        {
            (r["local"], r["remote"])
            for r in a["adjacency"]
            if r["device"].casefold().split(".")[0] == b.name.casefold().split(".")[0]
            and proto in r["protocols"]
            and transit(r["local"])
            and transit(r["remote"])
        }
    )


def routes(a):
    return [r for r in a["ospf"] if r["vrf"] == "default"]


def evpn(a):
    rows = [r for r in a["evpn"] if r["vrf"] == "default"]
    if len(rows) != 1:
        raise Missing
    return rows[0]


def vtep(a):
    if len(a["nved"]) != 1:
        raise Missing
    return value(a["nved"][0]["ip"])


def segments(a, kind="L2"):
    return [r for r in a["vni"] if r["type"] == kind]


def hosts(a, location):
    return [r for r in a["l2"] if r["location"] == location]


def ext(a):
    return [r for r in a["bgp"] if r["local_as"] != r["remote_as"]]


def all_rows(rows, predicate):
    return bool(rows) and all(predicate(r) for r in rows)


@dataclass
class Side:
    name: str
    tables: dict
    unavailable: set

    def __getitem__(self, key):
        if key in self.unavailable:
            raise Missing
        return self.tables[key]


@dataclass
class Rule:
    code: str
    layer: str
    name: str
    deps: str
    next_step: str
    read: object
    optional: bool = False

    def run(self, a, b):
        proof = []
        bad = []
        keys = []
        unknown = []
        for x, y in ((a, b), (b, a)):
            try:
                if x.unavailable.intersection(self.deps.split()):
                    raise Missing
                result = self.read(x, y)
                ok, evidence = result[:2]
                proof.append(display(evidence))
                if not ok:
                    bad.append(x.name)
                if len(result) == 3:
                    keys.append(result[2])
            except (Missing, ValueError, TypeError, KeyError, IndexError, OverflowError, AttributeError):
                unknown.append(x.name)
                proof.append("Missing or incomplete evidence")
        if unknown:
            state = "unknown"
            tip = (
                "Refresh the required tables on " + " and ".join(unknown) + " before diagnosing this check."
            )
        else:
            state = "fault" if bad else "drift" if len(keys) == 2 and keys[0] != keys[1] else "aligned"
            tip = self.next_step
        return dict(
            id=self.code,
            layer=self.layer,
            title=self.name,
            state=state,
            left=proof[0],
            right=proof[1],
            affected=bad if not unknown else [],
            next=tip,
            sources=self.deps.split(),
        )


RULES = []


def check(code, layer, name, deps, action, optional=False):
    def register(fn):
        RULES.append(Rule(code, layer, name, deps, action, fn, optional))
        return fn

    return register


def discovery(proto):
    @check(
        proto.lower(),
        "Links",
        proto + " port pairs",
        proto.lower(),
        "Match local and far-end ports. Check discovery on the missing side before moving a cable.",
    )
    def read(a, b):
        pairs = direct(a, b, proto)
        reverse = direct(b, a, proto)
        missing = [p for p, q in reverse if (q, p) not in pairs]
        return len(pairs) >= 2 and len({p for p, q in pairs}) == len(pairs) == len(
            {q for p, q in pairs}
        ) and not missing, [f"{p} ↔ {q}" for p, q in pairs]


discovery("CDP")
discovery("LLDP")


@check(
    "speed",
    "Links",
    "Link speed at both ends",
    "cdp links",
    "Verify negotiated speed and optics on the named pair. Check physical counters before changing routing.",
)
def speeds(a, b):
    local = {r["interface"]: r["speed"] for r in a["links"]}
    remote = {r["interface"]: r["speed"] for r in b["links"]}
    rows = [(p, local.get(p), remote.get(q)) for p, q in direct(a, b, "CDP")]
    return all_rows(rows, lambda r: bool(r[1]) and r[1] == r[2]), [
        f"{p} {l or 'missing'}" for p, l, r in rows
    ]


@check(
    "ospf",
    "Underlay",
    "Parallel OSPF adjacencies",
    "ospf",
    "Start with the absent or non-FULL adjacency. Preserve the surviving path while checking link state and timers.",
)
def ospf(a, b):
    rows = routes(a)
    return (
        len(rows) >= 2 and all(r["state"] == "FULL" for r in rows),
        label(project(rows, "interface state")),
        len(rows),
    )


@check(
    "router",
    "Underlay",
    "OSPF neighbor identity",
    "ospf evpn",
    "Confirm the intended loopback and OSPF router IDs. The two-leaf profile expects the remote EVPN router ID.",
)
def neighbor(a, b):
    rows = routes(a)
    rid = value(evpn(b)["router_id"])
    return all_rows(rows, lambda r: r["router"] == rid), label(project(rows, "interface router"))


def ospf_field(code, title, action):
    @check(code, "Underlay", title, "ospf spines" + (" portmtu" if code == "mtu" else ""), action)
    def read(a, b):
        rows = project(routes(a), "interface " + code)
        # Use advertised port pairs where possible. A port-channel is a logical interface.
        far = {r["interface"]: value(r[code]) for r in routes(b)}
        cables = dict(direct(a, b, "CDP")) if "adjacency" in a.tables else {}
        mismatch = any(p in cables and cables[p] in far and far[cables[p]] != x for p, x in rows)
        return bool(rows) and not mismatch, label(rows), signature(x for p, x in rows)


ospf_field(
    "area",
    "OSPF area agreement",
    "Compare the two ends of each transit connection before correcting an area assignment.",
)
ospf_field(
    "mtu",
    "Underlay MTU",
    "Verify L3 and member MTUs on both ends. Test a nonfragmenting packet before restoring the path.",
)
ospf_field(
    "cost",
    "Path cost symmetry",
    "Check for intentional asymmetric routing before changing costs. Compare both ECMP next-hop sets.",
)


@check(
    "ecmp",
    "Underlay",
    "VTEP reachability over ECMP",
    "nve nved vroutes ospf",
    "Check the remote VTEP /32 in the default RIB, then follow the missing next hop into OSPF.",
)
def ecmp(a, b):
    remote = vtep(b)
    paths = [p for r in a["nve"] if r["ip"] == remote for p in r["paths"]]
    paths = [p for p in paths if p["prefix"] == remote + "/32" and p["protocol"].lower().startswith("ospf")]
    links = {p["interface"] for p in paths}
    return len(links) >= 2 and links == {r["interface"] for r in routes(a) if r["state"] == "FULL"} and len(
        {p["metric"] for p in paths}
    ) == 1, label(project(paths, "interface metric"))


@check(
    "isis",
    "Core",
    "Shared IS-IS neighbor",
    "isis",
    "Compare the system ID and adjacency on each core-facing port. Check the core before attributing a two-sided failure to EVPN.",
)
def isis(a, b):
    rows = a["isis"]
    return (
        all_rows(rows, lambda r: r["state"].upper() == "UP"),
        label(project(rows, "interface peer state")),
        project(rows, "peer vrf"),
    )


@check(
    "level", "Core", "IS-IS level", "isis", "Verify circuit type and routing level on the campus handoff."
)
def level(a, b):
    rows = project(a["isis"], "peer level")
    return all_rows(rows, lambda r: "2" in str(r[1])), label(rows), rows


@check(
    "external",
    "Core",
    "Tenant eBGP sessions",
    "bgp",
    "Inspect the affected VRF, core peer address and BGP state on both ends of that handoff.",
)
def external(a, b):
    rows = ext(a)
    return (
        all_rows(rows, lambda r: r["state"] == "Established"),
        label(project(rows, "vrf peer state")),
        project(rows, "vrf local_as remote_as"),
    )


@check(
    "import",
    "Core",
    "Tenant prefix receipt",
    "bgp",
    "Inspect inbound route maps and the upstream advertisement. An established session alone cannot confirm receipt.",
)
def imported(a, b):
    rows = project(ext(a), "vrf prefixes")
    return all_rows(rows, lambda r: r[1] > 0), label(rows), rows


@check(
    "core-rib",
    "Core",
    "Common prefixes via the core",
    "bgp vroutes",
    "Check the local next hop and route selection for the missing tenant prefix. Confirm forwarding independently.",
)
def core_rib(a, b):
    peers = {(r["vrf"], r["peer"]) for r in ext(a)}
    rows = [r for r in a["vroutes"] if (r["vrf"], r["hop"]) in peers]
    return (
        bool(peers) and peers == {(r["vrf"], r["hop"]) for r in rows},
        label(project(rows, "vrf prefix hop")),
        project(rows, "vrf prefix"),
    )


@check(
    "evpn",
    "EVPN",
    "EVPN adjacency",
    "evpn",
    "Distinguish a failed BGP session from an established session missing a route type. Check loopback reachability first.",
)
def evpn_session(a, b):
    rows = a["evpn"]
    return len(rows) == 1 and rows[0]["state"] == "Established", label(project(rows, "peer state"))


@check(
    "reflect",
    "EVPN",
    "Reciprocal router IDs",
    "evpn",
    "Check that this pair is directly peered. Confirm update sources and unique EVPN router IDs.",
)
def reciprocal(a, b):
    here, there = evpn(a), evpn(b)
    return here["peer"] == value(there["router_id"]) and here["peer"] != here[
        "router_id"
    ], f"{here['router_id']} → {here['peer']}"


@check(
    "asn",
    "EVPN",
    "EVPN autonomous systems",
    "evpn",
    "Check configured remote and local AS numbers at both endpoints before examining import policy.",
)
def asn(a, b):
    here, there = evpn(a), evpn(b)
    return value(here["remote_as"]) == value(there["local_as"]), f"{here['local_as']} → {here['remote_as']}"


def route_type(kind, title, action):
    @check("type" + kind, "EVPN", title, "evpn evpntable", action)
    def read(a, b):
        counts = {str(r["type"]): r["count"] for r in a["received"]}
        n = counts.get(kind, 0)
        return type(n) is int and n > 0, f"{n} received", n


route_type(
    "2",
    "Type 2 MAC and IP routes",
    "Inspect MAC/IP ownership and compare both access VLANs. A count difference may reflect asymmetric host placement.",
)
route_type(
    "3", "Type 3 membership", "Check IMET import and the remote ingress replication list per L2 VNI."
)
route_type(
    "5",
    "Type 5 IP prefixes",
    "Review the tenant route export and import policy, then verify the selected routes. Asymmetric advertisements can be intentional.",
)


@check(
    "vtep",
    "VXLAN",
    "Distinct, active VTEPs",
    "nved",
    "Check the NVE source loopback and control-plane learning. This profile expects independent VTEPs.",
)
def source(a, b):
    addr = vtep(a)
    r = a["nved"][0]
    return addr != vtep(b) and r["state"] == "Up" and r["learning"] == "Control-Plane" and r[
        "encapsulation"
    ] == "VXLAN", f"{addr} · {r['source']} · {r['learning']} · {r['state']}"


@check(
    "nve",
    "VXLAN",
    "Reciprocal tunnel endpoints",
    "nved nve",
    "Check the affected peer against the actual remote source and verify the underlay /32 before changing VXLAN.",
)
def remote(a, b):
    rows = a["nve"]
    return any(r["state"] == "Up" and r["ip"] == vtep(b) and r["learning"] == "CP" for r in rows), label(
        project(rows, "ip state learning")
    )


@check(
    "vni",
    "VXLAN",
    "Operational VNIs",
    "vni",
    "Check NVE membership and VLAN or VRF state on the affected leaf. Inspect any segment missing on just one switch.",
)
def vni(a, b):
    rows = a["vni"]
    return (
        all_rows(rows, lambda r: r["state"] == "Up" and r["mode"] == "CP"),
        label(project(rows, "vni state")),
        project(rows, "vni type"),
    )


def binding(kind, title, action):
    @check(kind.lower() + "-map", "Tenants", title, "vni interface", action)
    def read(a, b):
        rows = project(segments(a, kind), "vni binding vrf")
        return bool(rows) and len({r[0] for r in rows}) == len(rows), label(rows), rows


binding(
    "L2",
    "VLAN to L2 VNI bindings",
    "Compare each local bridge domain with its routed tenant. Confirm any intentional VLAN translation before aligning the mapping.",
)
binding(
    "L3",
    "VRF to L3 VNI bindings",
    "Check the L3 VNI assignment under the tenant VRF and both NVE interfaces.",
)


@check(
    "vrf",
    "Tenants",
    "Tenant VRF state",
    "nxvrf vni",
    "Check the local VRF state, name and L3 VNI, then compare the peer tenant.",
)
def vrf(a, b):
    rows = a["nxvrf"]
    keys = project(rows, "name vni")
    bound = signature((r["binding"], int(r["vni"])) for r in segments(a, "L3"))
    return (
        keys == bound and all_rows(rows, lambda r: r["state"].lower() == "up"),
        label(project(rows, "name vni state")),
        keys,
    )


@check(
    "rd",
    "Tenants",
    "Unique route distinguishers",
    "nxvrf",
    "Confirm distinct RDs for the same VRF on independent VTEPs. Check for a copied router ID.",
)
def rd(a, b):
    here = project(a["nxvrf"], "name rd")
    there = project(b["nxvrf"], "name rd")
    return bool(here) and not set(here).intersection(there), label(here)


@check(
    "replication",
    "VXLAN",
    "Ingress replication targets",
    "vnidata nved vni",
    "Follow the missing target into the IMET table and compare the remote VTEP source.",
)
def replication(a, b):
    target = vtep(b)
    rows = project(a["vnidata"], "vni peer source")
    expected = signature((r["vni"], target, "BGP-IMET") for r in segments(a))
    return bool(rows) and rows == expected, label(rows)


@check(
    "imet",
    "VXLAN",
    "Local and imported IMET membership",
    "evinst nved vni",
    "Verify both local VXLAN origin and BGP import per segment. A working unicast path can mask broken flood delivery.",
)
def imet(a, b):
    rows = project(a["evinst"], "vni ip source")
    expected = signature(
        (r["vni"], addr, source)
        for r in segments(a)
        for addr, source in ((vtep(a), "VXLAN"), (vtep(b), "BGP"))
    )
    return bool(rows) and rows == expected, label(rows)


@check(
    "gateway-mac",
    "Tenants",
    "Anycast gateway MAC",
    "gateway",
    "Verify the approved anycast MAC before a host moves. An isolated switch cannot prove fabric-wide agreement.",
)
def anycast_mac(a, b):
    mac = value(a["gateway"]).lower()
    normal = re.sub("[.:-]", "", mac)
    return (
        bool(re.fullmatch(r"[0-9a-f]{12}", normal)) and normal != "0" * 12 and not int(normal[:2], 16) & 1,
        mac,
        normal,
    )


@check(
    "gateway-ip",
    "Tenants",
    "Anycast IP per VNI",
    "vni interface anycast",
    "Compare gateway addresses and VRF boundaries before changing access VLANs.",
)
def anycast_ip(a, b):
    rows = project(a["gateways"], "vni vrf ip")
    return bool(rows), label(rows), rows


@check(
    "svi",
    "Tenants",
    "Anycast and SVI readiness",
    "vni interface anycast",
    "Check the SVI line protocol, active VLAN members and anycast mode on the affected switch.",
)
def svi(a, b):
    rows = segments(a)
    return all_rows(rows, lambda r: r["svi"] == "up" and r["anycast"] is True), label(
        project(rows, "binding svi anycast")
    )


@check(
    "learn",
    "Endpoints",
    "Common MAC/IP inventory",
    "l2 vni",
    "Compare local and imported MAC/IP rows by tenant and VNI. Confirm host activity before diagnosing an aged entry.",
)
def learned(a, b):
    keys = project(a["l2"], "vrf vni mac ip")
    missing = set(project(b["l2"], "vrf vni mac ip")) - set(keys)
    return (
        bool(keys) and not missing and len(set(keys)) == len(keys),
        f"{len(keys)} bindings"
        + (" · missing " + ", ".join(k[-1] for k in sorted(missing)[:4]) if missing else ""),
        keys,
    )


@check(
    "owner",
    "Endpoints",
    "One owner per endpoint",
    "l2 vni",
    "Check MAC mobility, duplicate attachments and stale local learns. Confirm ownership before taking a port out of service.",
)
def owner(a, b):
    key = "vrf vni mac ip"
    own = project(hosts(a, "local"), key)
    others = project(hosts(b, "local"), key)
    counts = Counter(own + others)
    wrong = [k[-1] for k in project(a["l2"], key) if counts[k] != 1]
    return bool(a["l2"]) and not wrong, "Local " + display([k[-1] for k in own]) + (
        " · disputed " + display(wrong) if wrong else ""
    )


@check(
    "tunnel-owner",
    "Endpoints",
    "Remote MAC via the owning VTEP",
    "l2 nved mac",
    "Trace the remote MAC to the peer's actual source IP and verify its local access port.",
)
def tunnel_owner(a, b):
    key = "vrf vni mac ip"
    owners = set(project(hosts(b, "local"), key))
    rows = hosts(a, "remote")
    expected = vtep(b)
    return bool(owners) and set(project(rows, key)) == owners and all(
        r["hop"] == expected and value(r.get("port")).lower().startswith("nve") for r in rows
    ), label(project(rows, "ip hop"))


@check(
    "arp",
    "Endpoints",
    "ARP on the owning leaf",
    "l2 arp",
    "Refresh traffic from the host and recheck ARP on its owner. Remote ARP absence alone is normal.",
)
def arp(a, b):
    rows = hosts(a, "local")
    return all_rows(rows, lambda r: value(r["arp"]) is True), [
        r["ip"] + (" resolved" if r["arp"] else " unresolved") for r in rows
    ]


@check(
    "access",
    "Endpoints",
    "Local access forwarding",
    "l2 mac links",
    "Check access link state and local MAC learning before troubleshooting the overlay.",
)
def access(a, b):
    rows = hosts(a, "local")
    up = {r["interface"] for r in a["links"] if r["state"] == "connected"}
    return all_rows(rows, lambda r: r["port"] in up), [
        f"{r['ip']} · {r.get('port') or 'unlearned'}" for r in rows
    ]


@check(
    "host-rib",
    "Endpoints",
    "Remote host routes",
    "l2 nved vroutes",
    "Verify the remote host /32 and next hop in the right tenant RIB. Compare the advertised type 2 and the importing VRF.",
)
def host_rib(a, b):
    want = {(r["vrf"], r["ip"] + "/32", vtep(b)) for r in hosts(b, "local") if ":" not in r["ip"]}
    got = set(project(a["vroutes"], "vrf prefix hop"))
    return bool(want) and want <= got, label(signature(want & got)) + [
        "Missing " + k[1] for k in signature(want - got)
    ]


@check(
    "stp",
    "Links",
    "Spanning-tree forwarding",
    "stp vni",
    "Confirm the expected access VLAN has a forwarding port and review any blocked path before changing STP.",
)
def spanning(a, b):
    rows = a["stp"]["vlans"]
    active = {int(r["vlan"]) for r in rows if int(r["forwarding"]) > 0}
    wanted = {int(r["binding"]) for r in segments(a)}
    return (
        bool(wanted) and wanted <= active,
        f"{a['stp']['mode']} · forwarding {display(sorted(active))}",
        a["stp"]["mode"],
    )


@check(
    "capacity",
    "System",
    "CPU and memory headroom",
    "resources",
    "Correlate load with neighbor transitions and collection delays. Review running processes if load is sustained.",
)
def resources(a, b):
    cpu, mem = fields(a["resources"], "cpu memory")
    return 0 <= cpu <= 90 and 0 <= mem <= 90, f"CPU {cpu}% · memory {mem}%"


@check(
    "ipv6",
    "Core",
    "IPv6 BGP sessions",
    "bgp6",
    "Verify IPv6 reachability and address-family activation, then review inbound prefixes.",
    True,
)
def ipv6(a, b):
    rows = a["bgp6"]
    return (
        all_rows(rows, lambda r: r["state"] == "Established" and value(r["prefixes"]) > 0),
        label(project(rows, "vrf peer state prefixes")),
        project(rows, "vrf local_as remote_as"),
    )


@check(
    "lacp",
    "Links",
    "Port-channel members",
    "ports",
    "Inspect suspended members and bundle compatibility on both ends.",
    True,
)
def bundles(a, b):
    rows = a["ports"]
    return (
        all_rows(
            rows, lambda r: "U" in r["flags"] and r["protocol"].upper() == "LACP" and "(P)" in r["members"]
        ),
        label(project(rows, "interface flags members")),
        signature(r["members"].count("(P)") for r in rows),
    )


def first_hop(kind, primary, backup):
    @check(
        kind,
        "Resilience",
        kind.upper() + " election",
        kind,
        "Verify the shared group and virtual address. Check priority and preemption on both switches.",
        True,
    )
    def read(a, b):
        rows = a[kind]

        def key(r):
            # Only compare an unambiguous L2 domain. A routed interface
            # with another name needs a topology binding outside this rule.
            vlan = re.fullmatch(r"(?i)vl(?:an)?(\d+)", value(r["interface"]))
            ip = ipaddress.ip_address(value(r["vip"]))
            if not vlan or ip.is_multicast or ip.is_unspecified or ip.is_loopback:
                raise Missing
            return (value(r["vrf"]), int(vlan[1]), int(value(r["group"])), str(ip))

        own = {key(r) for r in rows}
        remote = {key(r): r["state"].lower() for r in b[kind]}
        if len(own) != len(rows) or len(remote) != len(b[kind]):
            raise Missing
        return (
            all_rows(rows, lambda r: {r["state"].lower(), remote.get(key(r))} == {primary, backup}),
            label(project(rows, "vrf interface group vip state")),
            signature(key(r) for r in rows),
        )


first_hop("hsrp", "active", "standby")
first_hop("vrrp", "master", "backup")


@check(
    "bfd",
    "Resilience",
    "BFD liveliness",
    "bfd",
    "Review session state and timer negotiation. Check for a missing or disabled client before changing timers.",
    True,
)
def bfd(a, b):
    rows = a["bfd"]
    return (
        all_rows(rows, lambda r: r["state"].lower() == "up"),
        label(project(rows, "interface state")),
        len(rows),
    )


@check(
    "pim",
    "Resilience",
    "PIM neighbors",
    "pim",
    "Check multicast-enabled interfaces and the expected PIM neighbor on the other end.",
    True,
)
def pim(a, b):
    rows = a["pim"]
    return bool(rows), label(project(rows, "interface")), len(rows)


def side(obs, expected, now):
    if (
        not isinstance(obs, dict)
        or obs.get("schema") != 1
        or obs.get("device") != expected
        or not re.fullmatch(r"[A-Za-z0-9_.-]{1,63}", expected)
    ):
        raise ValueError("Unexpected switch identity or schema")
    at = obs["at"]
    if (
        type(at) not in (float, int)
        or not math.isfinite(at)
        or not -5 <= now - at <= MAX_AGE
        or obs["state"] not in ("current", "partial")
    ):
        raise ValueError("Stale or unavailable observation")
    tables = obs["tables"]
    if (
        not isinstance(tables, dict)
        or len(tables) > 64
        or any(isinstance(v, list) and len(v) > 64 for v in tables.values())
    ):
        raise ValueError("Invalid tables")
    missing = set()
    for name in ("errors", "trimmed", "disabled"):
        keys = obs[name]
        if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
            raise ValueError("Invalid evidence flags")
        missing.update(keys)
    return Side(expected, tables, missing)


def compare(left, right, expected, now=None):
    now = time.time() if now is None else now
    if not math.isfinite(now) or len(expected) != 2 or expected[0].casefold() == expected[1].casefold():
        raise ValueError("Two distinct, bound identities are required")
    a, b = side(left, expected[0], now), side(right, expected[1], now)
    skew = abs(left["at"] - right["at"])
    if skew > MAX_SKEW:
        raise ValueError("Observations too far apart")
    checks = []
    skipped = []
    for rule in RULES:
        if rule.optional and not any(
            s.tables.get(rule.deps) or rule.deps in o["errors"] or rule.deps in o["trimmed"]
            for s, o in ((a, left), (b, right))
        ):
            skipped.append(rule.code)
            continue
        checks.append(rule.run(a, b))
    counts = Counter(r["state"] for r in checks)
    issues = [r for r in checks if r["state"] != "aligned"]
    # Report the earliest affected dependency, without asserting causality.
    first = next((r for r in issues if r["state"] == "fault"), None) or next(iter(issues), None)
    return dict(
        devices=list(expected),
        collected=[left["at"], right["at"]],
        at=now,
        skew_s=round(skew, 1),
        expires=min(left["at"], right["at"]) + MAX_AGE,
        checks=checks,
        skipped=skipped,
        counts={k: counts[k] for k in ("aligned", "fault", "drift", "unknown")},
        first=first["id"] if first else None,
        next=first["next"]
        if first
        else "Both control-plane views agree on the tested checks. Verify actual host traffic separately.",
    )

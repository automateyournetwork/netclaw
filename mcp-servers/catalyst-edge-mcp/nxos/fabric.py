"""One time-stamped view for the Nexus dashboard, visualizations, chat and MCP."""

from __future__ import annotations

from collections import Counter, deque
from functools import lru_cache
import ipaddress
import json
import math
import os
from pathlib import Path
import stat
import threading
import time

from .collector import COMMANDS, EXTRA_READS, MAX_FILE, MAX_RESULT, SCHEMA
from .operations import CARDS as OP_CARDS, operations
from .parse import parse

# A card with missing dependencies must identify them, even when other reads succeeded.
CARDS = {
    "system": ("Switch health", "host version resources"),
    "features": ("NX-OS features", "feature"),
    "underlay": ("OSPF underlay", "ospf spines portmtu"),
    "isis": ("IS-IS adjacencies", "isis"),
    "bgp": ("IPv4 and IPv6 BGP", "bgp bgp6"),
    "evpn": ("BGP EVPN peers", "evpn"),
    "routes": ("EVPN routes by RD", "evpntable"),
    "tunnels": ("VTEPs and NVE peers", "nved nve vroutes"),
    "segments": ("VXLAN segments", "vni nxvrf vlan interface"),
    "replication": ("Ingress replication and IMET", "vnidata evinst vni"),
    "gateways": ("Distributed gateways", "gateway anycast interface vni"),
    "tenants": ("VRFs and SVIs", "nxvrf interface vni"),
    "rib": ("IPv4 forwarding paths", "vroutes"),
    "endpoints": ("MAC and IP reachability", "l2 mac arp vni interface"),
    "neighbors": ("CDP and LLDP", "cdp lldp"),
    "interfaces": ("Ports and error counters", "links portmtu counters"),
    "stp": ("Spanning tree", "stp"),
    "redundancy": ("vPC and LACP", "vpc ports"),
    "fhrp": ("HSRP and VRRP", "hsrp vrrp"),
    "resilience": ("BFD and PIM", "bfd pim"),
    "telemetry": ("Management feeds", ""),
}
PLATFORM = "eos" if os.environ.get("NETCLAW_EDGE_PLATFORM") == "eos" else "nxos"
if PLATFORM == "eos":
    # Same model, fed by the EOS collector and its JSON parser.
    from eos.collector import COMMANDS
    from eos.parse import CARDS, parse
else:
    CARDS.update(OP_CARDS)
TYPES = {
    "1": "Ethernet auto-discovery",
    "2": "MAC / IP",
    "3": "Inclusive multicast",
    "4": "Ethernet segment",
    "5": "IP prefix",
}


def read_json(path, limit=MAX_FILE):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        meta = os.fstat(fd)
        if not stat.S_ISREG(meta.st_mode) or meta.st_size > limit:
            raise ValueError
        raw = f.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        return json.loads(raw)


def validate(bundle):
    if not isinstance(bundle, dict) or bundle.get("schema") != SCHEMA:
        raise ValueError
    if (
        not isinstance(bundle.get("reads"), dict)
        or not isinstance(bundle.get("errors", {}), dict)
        or not isinstance(bundle.get("disabled", []), list)
    ):
        raise ValueError
    for k, v in bundle["reads"].items():
        if k not in COMMANDS or not isinstance(v, str) or len(v) > MAX_RESULT:
            raise ValueError
    for k in ("started", "finished"):
        if not isinstance(bundle[k], (float, int)) or not math.isfinite(bundle[k]) or bundle[k] <= 0:
            raise ValueError
    if bundle["finished"] < bundle["started"]:
        raise ValueError


@lru_cache(maxsize=4096)
def network(prefix):
    return ipaddress.ip_network(prefix, strict=False)


def lookup(rows, address, vrf):
    """Longest prefix in one VRF, preserving every selected ECMP next hop."""
    ip = ipaddress.ip_address(address)
    best, paths = -1, []
    for row in rows:
        if row["vrf"] != vrf:
            continue
        net = network(row["prefix"])
        if ip in net and net.prefixlen >= best:
            if net.prefixlen > best:
                paths = []
            best = net.prefixlen
            paths.append(row)
    return paths


def enrich(t):
    vlans = {r["vlan"]: r for r in t.get("vlan", [])}
    svis = {r["interface"]: r for r in t.get("interface", []) if r["interface"].startswith("Vlan")}
    segments = {r["binding"]: r for r in t.get("vni", []) if r["type"] == "L2"}
    l3 = {r["binding"]: r["vni"] for r in t.get("vni", []) if r["type"] == "L3"}
    by_interface = {r["interface"]: r.get("vrf") for r in t.get("interface", [])}
    for protocol in ("hsrp", "vrrp"):
        for row in t.get(protocol, []):
            row["vrf"] = row.get("vrf") or by_interface.get(row["interface"])
    anycast = set(t.get("anycast", []))
    for row in t.get("vni", []):
        key = row["binding"]
        if row["type"] == "L2":
            svi = svis.get("Vlan" + key, {})
            row.update(
                vlan=key,
                name=vlans.get(key, {}).get("name"),
                vrf=svi.get("vrf"),
                svi=svi.get("state"),
                gateway=svi.get("ip"),
                anycast="Vlan" + key in anycast if "anycast" in t else None,
            )
        else:
            row["vrf"] = key
    for name, svi in svis.items():
        v = svi["vrf"]
        svi.update(
            vni=segments.get(name[4:], {}).get("vni"),
            l3vni=l3.get(v),
            anycast=name in anycast if "anycast" in t else None,
        )
    macs = {(r["vlan"], r["mac"].lower()): r["port"] for r in t.get("mac", [])}
    arps = {(r["ip"], r["mac"].lower(), r["interface"]) for r in t.get("arp", [])}
    for row in t.get("l2", []):
        vlan, mac = row["vlan"], row["mac"].lower()
        segment = segments.get(vlan, {})
        vrf = segment.get("vrf")
        local = row["hop"].lower() == "local" or "L" in row["flags"].split(",")
        row.update(
            vrf=vrf,
            vni=segment.get("vni"),
            l3vni=l3.get(vrf),
            location="local" if local else "remote",
            port=macs.get((vlan, mac)),
            arp=(row["ip"], mac, "Vlan" + vlan) in arps if "arp" in t else None,
        )
    details = {r["interface"]: r for r in t.get("spines", [])}
    for row in t.get("ospf", []):
        i = row["interface"]
        row.update(
            area=details.get(i, {}).get("area"),
            cost=details.get(i, {}).get("cost"),
            mtu=t.get("portmtu", {}).get(i),
        )
    for row in t.get("nve", []):
        row["paths"] = lookup(t.get("vroutes", []), row["ip"], "default") if "vroutes" in t else None
    for row in t.get("links", []):
        i = row["interface"]
        row.update(mtu=t.get("portmtu", {}).get(i), counters=t.get("counters", {}).get(i))
    # The same cable can carry CDP and LLDP. Keep parallel links separate.
    adjacency = {}
    for proto in ("cdp", "lldp"):
        for r in t.get(proto, []):
            k = (r["local"], r["device"].lower().split(".")[0], r["remote"])
            link = adjacency.setdefault(
                k, dict(local=r["local"], device=r["device"], remote=r["remote"], protocols=[])
            )
            link["protocols"].append(proto.upper())
    t["adjacency"] = list(adjacency.values())
    t["gateways"] = [svis.get(v, {"interface": v, "state": "unknown"}) for v in t.get("anycast", [])]
    if "received" in t:
        return t
    types = Counter()
    for peer in t.get("evpn", []):
        types.update(peer.get("types", {}))
    t["received"] = [
        dict(type=k, name=TYPES.get(k, "Other"), count=v)
        for k, v in types.items()
        if v or k in ("2", "3", "5")
    ]
    return t


def findings(t, errors, intent):
    result = []

    def issue(card, text, detail, level="warning"):
        result.append(dict(card=card, title=text, detail=detail, severity=level))

    if errors:
        issue(
            "system",
            "Incomplete switch data",
            ", ".join(errors) + ". Check the individual reads before relying on totals.",
        )
    r = t.get("resources", {})
    for key in ("cpu", "memory"):
        if r.get(key, 0) > 90:
            issue("system", key.upper() + " over 90%", str(r[key]) + "% used", "critical")
    checks = [
        ("ospf", "underlay", "interface", "FULL"),
        ("isis", "isis", "peer", "UP"),
        ("bgp", "bgp", "peer", "ESTABLISHED"),
        ("bgp6", "bgp", "peer", "ESTABLISHED"),
        ("evpn", "evpn", "peer", "ESTABLISHED"),
        ("nve", "tunnels", "ip", "UP"),
        ("nved", "tunnels", "interface", "UP"),
        ("vni", "segments", "vni", "UP"),
        ("nxvrf", "tenants", "name", "UP"),
        ("bfd", "resilience", "peer", "UP"),
        ("gateways", "gateways", "interface", "UP"),
    ]
    for key, card, identity, normal in checks:
        for row in t.get(key, []):
            if row["state"].upper() != normal:
                issue(
                    card,
                    f"{key.upper()} {row[identity]} · {row['state']}",
                    f"Expected {normal}. Check the local and peer states.",
                    "critical",
                )
            if row.get("inq") or row.get("outq"):
                issue(
                    card,
                    f"Queued updates for {row[identity]}",
                    f"In {row['inq']}, out {row['outq']}. Compare the next sample.",
                )
    # A 9300v can return no text for "show ip ospf neighbors" after losing
    # the last adjacency. Keep that read unknown. Only the independent
    # interface count can establish zero, on a uniquely identified path
    # that the operator actually expects to carry a neighbor.
    brief = t.get("spines", [])
    interface_count = Counter(row["interface"] for row in brief)
    expected = set(intent.get("ospf", []))
    for row in brief:
        zero_on_path = (
            PLATFORM == "nxos"
            and "ospf" in errors
            and "ospf" not in t
            and "spines" not in errors
            and row["interface"] in expected
            and interface_count[row["interface"]] == 1
            and row.get("state", "").lower() == "up"
            and row.get("type", "").upper() == "P2P"
            and row.get("neighbors") == 0
        )
        if row.get("alone") or zero_on_path:
            issue(
                "underlay",
                "No OSPF neighbor on " + row["interface"],
                "The point-to-point interface is up and reports 0 neighbors. Check the far end, area and timers.",
                "critical",
            )
    for row in t.get("nve", []):
        if row["paths"] == []:
            issue(
                "tunnels",
                "No route to " + row["ip"],
                "The default VRF has no matching route for this VTEP.",
                "critical",
            )
        elif row["paths"] and len(row["paths"]) < intent.get("min_ecmp", 1):
            issue(
                "tunnels",
                "Reduced path diversity to " + row["ip"],
                f"{len(row['paths'])} selected next hop(s). Check the underlay.",
            )
    for row in t.get("l2", []):
        if {"Dup", "S", "Bh"} & set(row["flags"].split(",")):
            issue("endpoints", "Endpoint " + row["ip"], "L2RIB flags " + row["flags"])
    for row in t.get("links", []):
        if row["state"].lower().startswith("errdis"):
            issue(
                "interfaces",
                row["interface"] + " error disabled",
                "Inspect the link and its protection settings.",
                "critical",
            )
        errors_seen = {k: n for k, n in (row["counters"] or {}).items() if n > 0}
        if errors_seen:
            issue(
                "interfaces",
                row["interface"] + " has nonzero counters",
                ", ".join(f"{k} {n}" for k, n in errors_seen.items()) + ". Cumulative values, not rates.",
                "info",
            )
    if t.get("anycast") and "gateway" in t and not t["gateway"]:
        issue(
            "gateways",
            "Anycast MAC missing",
            "Anycast SVI mode is present without the global gateway MAC.",
            "critical",
        )
    for v in t.get("vni", []):
        if (
            v["type"] == "L3"
            and "nxvrf" in t
            and not any(r["name"] == v["vrf"] and r["vni"] == int(v["vni"]) for r in t["nxvrf"])
        ):
            issue("tenants", "L3 VNI binding mismatch", v["vni"] + " / " + v["vrf"])
        if (
            v["replication"] == "UnicastBGP"
            and "vnidata" in t
            and t.get("nve")
            and not any(r["vni"] == v["vni"] for r in t["vnidata"])
        ):
            issue(
                "replication",
                "No ingress peers for " + v["vni"],
                "Check type 3 IMET membership for this segment.",
            )
    vpc = t.get("vpc", {})
    if vpc and (
        "peer adjacency formed ok" not in (vpc["peer"] or "").lower() or vpc["consistency"] != "success"
    ):
        issue(
            "redundancy",
            ("Check MLAG domain " if PLATFORM == "eos" else "Check vPC domain ") + vpc["domain"],
            str(vpc["peer"]) + " / " + str(vpc["consistency"]),
        )
    for key, card, ident in (
        ("vni", "segments", "vni"),
        ("nve", "tunnels", "ip"),
        ("ospf", "underlay", "interface"),
        ("isis", "isis", "peer"),
        ("bgp", "bgp", "peer"),
        ("evpn", "evpn", "peer"),
        ("anycast", "gateways", None),
    ):
        if key in t:
            have = {row[ident] if ident else row for row in t[key]}
            for want in set(map(str, intent.get(key, []))) - have:
                issue(card, "Expected " + key + " missing", want, "critical")
    for row in t.get("ospf", []):
        if row["mtu"] and row["mtu"] < intent.get("underlay_mtu", 0):
            issue("underlay", row["interface"] + " MTU below design", str(row["mtu"]) + " bytes")
    if t.get("clock", {}).get("synchronized") is False:
        issue(
            "time",
            "No confirmed clock synchronization",
            "Check the configured NTP peer before correlating times across devices.",
        )
    if t.get("copp", {}).get("policy", "unread") is None:
        issue(
            "controlplane",
            "No attached CoPP policy reported",
            "NX-OS reported no attached policy. Verify the platform and intended control-plane policy. No drop rate can be inferred.",
            "warning",
        )
    for row in t.get("storm", []):
        if row.get("drops", 0) > 0:
            issue(
                "stability",
                "Storm-control discards on " + row["interface"],
                str(row["drops"]) + " cumulative discards. Check for increases.",
            )
    for row in t.get("modules", []):
        if row["state"].lower() not in ("ok", "active", "standby"):
            issue(
                "hardware",
                "Check module " + row["slot"],
                row["model"] + " reports " + row["state"],
                "critical",
            )
    for row in t.get("environment", {}).get("temperatures", []):
        if row["celsius"] >= row["minor"]:
            issue(
                "hardware",
                row["sensor"] + " temperature",
                str(row["celsius"]) + " °C, compare with module thresholds.",
                "critical" if row["celsius"] >= row["major"] else "warning",
            )
    for row in t.get("tree", []):
        if row["state"] in ("BLK", "BLKN", "BKN", "BKN*", "ALT"):
            issue(
                "tree",
                "Non-forwarding STP port " + str(row["port"]),
                "VLAN " + row["vlan"] + " · " + row["state"] + ". Check the expected role.",
                "info",
            )
    return sorted(result, key=lambda r: {"critical": 0, "warning": 1, "info": 2}[r["severity"]])[:80]


def status_map(t):
    out = {}
    for key, ids in (
        ("ospf", ("vrf", "interface", "router")),
        ("isis", ("peer", "interface")),
        ("evpn", ("peer",)),
        ("bgp", ("vrf", "peer")),
        ("nve", ("ip",)),
        ("vni", ("vni",)),
        ("l2", ("vlan", "mac", "ip")),
    ):
        for r in t.get(key, []):
            name = key.upper() + " " + " / ".join(str(r[x]) for x in ids)
            out[name] = r.get("state", r.get("hop"))
    return out


def cards(reads, errors, disabled):
    out = []
    for cid, (name, keys) in CARDS.items():
        names = keys.split()
        failed = {k: errors[k] for k in names if k in errors}
        off = [k for k in names if k in disabled]
        state = "partial" if failed else "disabled" if names and len(off) == len(names) else "observed"
        if names and all(k not in reads for k in names) and failed:
            state = "unknown"
        out.append(
            dict(
                id=cid,
                title=name,
                state=state,
                errors=failed,
                disabled=off,
                sources=[COMMANDS.get(k) or EXTRA_READS[k] for k in names],
            )
        )
    return out


def unavailable(reason):
    return dict(
        platform=PLATFORM,
        state="unavailable",
        reason=reason,
        age=None,
        finished=None,
        tables={},
        changes=[],
        history=[],
        findings=[dict(card="system", title="Switch data unavailable", severity="warning", detail=reason)],
        cards=cards({}, dict.fromkeys({**COMMANDS, **EXTRA_READS}, "unavailable"), []),
        errors={"snapshot": reason},
        disabled=[],
    )


class Fabric:
    """Only fresh, valid snapshots advance the in-memory comparison baseline."""

    def __init__(self, env, clock=time.time):
        self.clock = clock
        self.path = Path(env.get("NETCLAW_NXOS_DIR", "/run/nexus")) / "snapshot.json"
        self.identity = env.get("NETCLAW_NXOS_DEVICE", "")
        self.ttl = int(env.get("NETCLAW_NXOS_MAX_AGE", "150"))
        if not 15 <= self.ttl <= 900:
            raise ValueError("Set a snapshot age between 15 and 900 seconds")
        self.intent = read_json(env["NETCLAW_NXOS_INTENT"], 16384) if env.get("NETCLAW_NXOS_INTENT") else {}
        self.lock = threading.Lock()
        self.changes = deque(maxlen=60)
        self.history = deque(maxlen=240)
        self.last = None
        self.sample = None
        self.signature = None

    def _load(self):
        meta = self.path.lstat()
        signature = (meta.st_ino, meta.st_mtime_ns, meta.st_size)
        if self.signature != signature:
            bundle = read_json(self.path)
            validate(bundle)
            tables, errors, disabled = parse(bundle)
            if not tables.get("host") or tables.get("version", {}).get("name") != tables["host"]:
                return unavailable("Inconsistent switch identity")
            if self.identity and tables["host"].casefold() != self.identity.casefold():
                return unavailable("Unexpected switch identity")
            if self.sample and bundle["finished"] < self.sample["finished"]:
                return unavailable("Older snapshot rejected")
            enrich(tables)
            additional, optional_errors = operations(bundle) if PLATFORM == "nxos" else ({}, {})
            tables.update(additional)
            issues = findings(tables, errors, self.intent)
            self.sample = dict(
                platform=PLATFORM,
                tables=tables,
                finished=bundle["finished"],
                started=bundle["started"],
                duration=round(bundle["finished"] - bundle["started"], 2),
                errors=errors,
                disabled=disabled,
                optional_errors=optional_errors,
                cards=cards(tables, {**errors, **optional_errors}, disabled),
                findings=issues,
            )
            self.signature = signature
        return self.sample

    def view(self):
        with self.lock:
            try:
                s = self._load()
                if s.get("reason"):
                    return s
                now = self.clock()
                age = now - s["finished"]
                if age < -5:
                    return unavailable("Collector clock ahead")
                stale = now - s["started"] > self.ttl
                state = "stale" if stale else "partial" if s["errors"] else "current"
                issues = list(s["findings"])
                if stale:
                    issues.insert(
                        0,
                        dict(
                            card="system",
                            title="Stale snapshot",
                            severity="warning",
                            detail="Historical values only. Check the collector.",
                        ),
                    )
                elif not self.history or self.history[-1]["at"] != s["finished"]:
                    self._record(s)
                return dict(
                    s,
                    state=state,
                    age=max(0, int(age)),
                    changes=list(self.changes),
                    history=list(self.history),
                    findings=issues,
                )
            except (
                OSError,
                ValueError,
                TypeError,
                KeyError,
                IndexError,
                OverflowError,
                RecursionError,
                AttributeError,
            ):
                return unavailable("Missing or invalid collector sample")

    def _record(self, s):
        t = s["tables"]
        now = status_map(t)
        if self.last is not None:
            for key in sorted(now.keys() | self.last.keys()):
                source = key.split(" ", 1)[0].lower()
                if source in s["errors"]:
                    if key in self.last:
                        now[key] = self.last[key]
                    continue
                if now.get(key) != self.last.get(key):
                    self.changes.appendleft(
                        dict(
                            at=s["finished"],
                            item=key,
                            before=self.last.get(key, "absent"),
                            after=now.get(key, "absent"),
                        )
                    )
        self.last = now
        self.history.append(
            dict(
                at=s["finished"],
                cpu=t.get("resources", {}).get("cpu"),
                memory=t.get("resources", {}).get("memory"),
                hottest=max(
                    (r["celsius"] for r in t.get("environment", {}).get("temperatures", [])), default=None
                ),
                endpoints=len(t["l2"]) if "l2" in t else None,
                up=sum(r["state"].lower() == "up" for r in t["vni"]) if "vni" in t else None,
            )
        )

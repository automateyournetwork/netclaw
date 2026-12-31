"""EOS JSON replies to the tables the shared fabric model reads. Never expose the source reply.

Where EOS has no equivalent of a Nexus field, the value says so or is left out. It is never guessed.
"""

from __future__ import annotations

import json
import re

from .collector import ABSENT, COMMANDS

MAX_ROWS = 1024
WHY = ("oversize", "rejected", "timeout", "cycle timeout", "unavailable", "unexpected output")
TYPES = {
    "auto-discovery": 1,
    "mac-ip": 2,
    "imet": 3,
    "ethernet-segment": 4,
    "ip-prefix": 5,
}
NAMES = {
    "1": "Ethernet auto-discovery",
    "2": "MAC / IP",
    "3": "Inclusive multicast",
    "4": "Ethernet segment",
    "5": "IP prefix",
}
CARDS = {
    "system": ("Switch health", "host version resources"),
    "underlay": ("OSPF underlay", "ospf spines portmtu"),
    "isis": ("IS-IS adjacencies", "isis"),
    "bgp": ("IPv4 and IPv6 BGP", "bgp bgp6"),
    "evpn": ("BGP EVPN peers", "evpn"),
    "routes": ("EVPN routes by RD", "evpntable"),
    "tunnels": ("VXLAN tunnel endpoints", "nved nve vroutes"),
    "segments": ("VXLAN segments", "vni nxvrf vlan interface"),
    "replication": ("Ingress replication and IMET", "vnidata evinst vni"),
    "gateways": ("Distributed gateways", "gateway interface vni"),
    "tenants": ("VRFs and SVIs", "nxvrf interface vni"),
    "rib": ("IPv4 forwarding paths", "vroutes"),
    "endpoints": ("MAC and IP reachability", "l2 mac arp vni interface"),
    "neighbors": ("LLDP", "lldp"),
    "interfaces": ("Ports and error counters", "links portmtu counters"),
    "stp": ("Spanning tree", "stp"),
    "redundancy": ("MLAG and LACP", "vpc ports"),
    "fhrp": ("VRRP", "vrrp"),
    "resilience": ("BFD and PIM", "bfd pim"),
    "telemetry": ("Management feeds", ""),
}


def port(name):
    return re.sub(r"^Ethernet(?=\d)", "Eth", name).replace("Port-Channel", "Po")


def mac(address):
    digits = re.sub(r"[.:-]", "", address).lower()
    if not re.fullmatch(r"[0-9a-f]{12}", digits):
        raise ValueError
    return ".".join(digits[i : i + 4] for i in (0, 4, 8))


def per_vrf(reply):
    for name, body in reply["vrfs"].items():
        yield name, body


def host(j):
    if not re.fullmatch(r"[\w.-]{1,64}", j["hostname"]):
        raise ValueError
    return j["hostname"]


def version(j):
    minutes = int(j["uptime"]) // 60
    return {
        "model": j["modelName"],
        "version": j["version"],
        "uptime": f"{minutes // 1440} day(s), {minutes // 60 % 24} hour(s), {minutes % 60} minute(s)",
        "total_kib": j["memTotal"],
        "free_kib": j["memFree"],
    }


def resources(j):
    idle = float(j["cpuInfo"]["%Cpu(s)"]["idle"])
    memory = j["memInfo"]["physicalMem"]
    total, used = int(memory["memTotal"]), int(memory["memUsed"])
    if not 0 <= idle <= 100 or not total or used > total:
        raise ValueError
    return {
        "cpu": round(100 - idle, 2),
        "total_mib": total // 1024,
        "used_mib": used // 1024,
        "free_mib": (total - used) // 1024,
        "memory": round(100 * used / total, 1),
        "status": None,
    }


def ospf(j):
    return [
        dict(
            router=n["routerId"],
            state=n["adjacencyState"].upper(),
            uptime=None,
            address=n["interfaceAddress"],
            interface=port(n["interfaceName"]),
            process=process,
            vrf=vrf,
        )
        for vrf, body in per_vrf(j)
        for process, inst in body["instList"].items()
        for n in inst["ospfNeighborEntries"]
    ]


def ospf_interfaces(j):
    return [
        dict(
            interface=port(name),
            area=i["area"],
            cost=int(i["cost"]),
            type=i["interfaceType"],
            neighbors=int(i["neighborCount"]),
            state=i["state"],
            process=process,
            vrf=vrf,
            # A lost neighbor leaves the neighbor table. The point-to-point link that should have one remains.
            alone=i["state"] == "p2p" and not i["passive"] and not int(i["neighborCount"]),
        )
        for vrf, body in per_vrf(j)
        for process, inst in body["instList"].items()
        for name, i in inst["interfaces"].items()
    ]


def isis(j):
    rows = []
    for vrf, body in per_vrf(j):
        for process, inst in body["isisInstances"].items():
            for system, peer in inst["neighbors"].items():
                for a in peer["adjacencies"]:
                    rows.append(
                        dict(
                            peer=a.get("hostname") or system,
                            level=str(a["level"]).replace("level-", "").replace("level_", ""),
                            state=a["state"].upper(),
                            hold=None,
                            interface=port(a["interfaceName"]),
                            process=process,
                            vrf=vrf,
                        )
                    )
    return rows


def bgp(family):
    def read(j):
        rows = []
        for vrf, body in per_vrf(j):
            local = str(body["asn"])
            for address, p in body["peers"].items():
                up = p["peerState"] == "Established"
                rows.append(
                    dict(
                        peer=address,
                        local_as=local,
                        remote_as=str(p["asn"]),
                        router_id=body["routerId"],
                        vrf=vrf,
                        family=family,
                        kind="iBGP" if str(p["asn"]) == local else "eBGP",
                        state=p["peerState"],
                        prefixes=int(p["prefixAccepted"]) if up else None,
                        uptime=None,
                        inq=int(p["inMsgQueue"]),
                        outq=int(p["outMsgQueue"]),
                    )
                )
        return rows

    return read


def vxlan(j):
    i = j["interfaces"]["Vxlan1"]
    up = i["lineProtocolStatus"] == "up"
    return [
        dict(
            interface="Vxlan1",
            state="Up" if up else "Down",
            encapsulation="VXLAN",
            source=i.get("srcIpIntf") or None,
            ip=i.get("srcIpAddr") or None,
            router_mac=None,
            learning="Data-Plane" if i.get("dataPathLearningMode") else "Control-Plane",
        )
    ]


def vteps(j):
    # EOS lists a remote VTEP while a route or flood entry points at it. It has no separate up/down state.
    return [
        dict(interface=name, ip=ip, state="Up", learning="CP", uptime=None, router_mac=None)
        for name, i in j["interfaces"].items()
        for ip in i["vteps"]
    ]


def vnis(j):
    rows = []
    for name, i in j["vxlanIntfs"].items():
        for number, b in i["vniBindings"].items():
            rows.append(
                dict(
                    interface=name, vni=str(number), replication="", state="Up", mode="CP", type="L2",
                    binding=str(b["vlan"]), flags="",
                )
            )
        for number, b in i["vniBindingsToVrf"].items():
            rows.append(
                dict(
                    interface=name, vni=str(number), replication="", state="Up", mode="CP", type="L3",
                    binding=b["vrfName"], flags="",
                )
            )
    return rows


def flood(j):
    return [
        dict(interface="Vxlan1", vlan=str(vlan), peer=peer, uptime=None)
        for vlan, entry in j["floodMap"].items()
        for peer in entry["vteps"]
    ]


def vrfs(j):
    return [
        dict(name=n, id=v.get("vrfId"), state=v["vrfState"].capitalize(), rd=v["routeDistinguisher"] or None, vni=None)
        for n, v in per_vrf(j)
    ]


def vlans(j):
    return [dict(vlan=str(n), name=v["name"], state=v["status"]) for n, v in j["vlans"].items()]


def ip_interfaces(j):
    rows = []
    for name, i in j["interfaces"].items():
        address = i["interfaceAddress"]
        address = address[0] if isinstance(address, list) else address
        primary, virtual = address["primaryIp"], address["virtualIp"]
        rows.append(
            dict(
                interface=port(name),
                vrf=i["vrf"],
                ip=virtual["address"] if primary["address"] == "0.0.0.0" else primary["address"],
                virtual=None if virtual["address"] == "0.0.0.0" else virtual["address"],
                state="up" if i["lineProtocolStatus"] == "up" else "down",
                link="up" if i["interfaceStatus"] == "connected" else "down",
                admin="up" if i["enabled"] else "down",
            )
        )
    return rows


def virtual_routers(j):
    return {
        "mac": mac(j["virtualMac"]) if j.get("virtualMac") else None,
        "interfaces": {port(r["interface"]): list(r["virtualIps"]) for r in j["virtualRouters"]},
    }


def links(j):
    rows = []
    for name, i in j["interfaceStatuses"].items():
        v = i["vlanInformation"]
        speed = i["bandwidth"] // 1_000_000
        rows.append(
            dict(
                interface=port(name),
                name=i["description"][:32],
                state=i["linkStatus"],
                vlan=str(v["vlanId"]) if "vlanId" in v else v.get("vlanExplanation") or v["interfaceMode"],
                duplex=i["duplex"].replace("duplex", "").lower(),
                speed=f"{speed // 1000}G" if speed and not speed % 1000 else f"{speed}M" if speed else "unknown",
            )
        )
    return rows


def lldp(j):
    return [
        dict(
            protocol="LLDP",
            device=n["neighborDevice"][:64],
            local=port(n["port"]),
            remote=port(n["neighborPort"]),
            hold=int(n["ttl"]),
        )
        for n in j["lldpNeighbors"]
    ]


def stp(j):
    # EOS reports ports per instance, so the per-VLAN rows are filled in later from the VLAN list.
    instances = j["spanningTreeInstances"]
    ports = {n: {port(p): s["state"] for p, s in i["interfaces"].items()} for n, i in instances.items()}
    modes = sorted({i["protocol"] for i in instances.values()})
    return dict(mode="/".join(modes) or "none", roots=None, vlans=[], ports=ports)


def counters(j):
    return {port(n): {k: int(v) for k, v in c.items()} for n, c in j["interfaceErrorCounters"].items()}


def active_paths(j):
    for name, route in j["evpnRoutes"].items():
        for path in route["evpnRoutePaths"]:
            if path["routeType"]["active"]:
                yield route["routeKeyDetail"], path


def source(path):
    if not path["nextHop"]:
        return "local"
    return {"Internal": "iBGP", "External": "eBGP"}.get(path["asPathEntry"].get("asPathType"), "other")


def evpn_routes(j):
    rows = []
    for key, path in active_paths(j):
        kind = TYPES[key["nlriType"]]
        label = {
            2: " · ".join(x for x in (key.get("mac"), key.get("ipGenAddr")) if x),
            3: key.get("ipGenAddr"),
            5: key.get("ipGenPrefix"),
        }.get(kind) or key["nlriType"]
        rows.append(
            dict(type=kind, rd=key["rd"], vni=None, route=label, source=source(path), hop=path["nextHop"] or "local")
        )
    return rows


def vni_of(path):
    return str(int(path["routeDetail"]["label"]["value"]))


def imet(j):
    return [
        dict(vlan=None, vni=vni_of(p), source="VXLAN" if source(p) == "local" else "BGP", ip=k["ipGenAddr"])
        for k, p in active_paths(j)
    ]


def mac_routes(j):
    rows = []
    for key, path in active_paths(j):
        local = source(path) == "local"
        # A switch advertises its own router MAC as sticky. That is not a host.
        if "EvpnMacMobility:sticky" in path["routeDetail"].get("extCommunities", []) and not key.get("ipGenAddr"):
            continue
        rows.append(
            dict(
                vlan=None,
                vni=vni_of(path),
                mac=mac(key["mac"]),
                ip=key.get("ipGenAddr") or "-",
                producer="Local" if local else "BGP",
                flags="L" if local else "Rcv",
                sequence="0",
                hop="Local" if local else path["nextHop"],
            )
        )
    return rows


def macs(j):
    return [
        dict(vlan=str(r["vlanId"]), mac=mac(r["macAddress"]), port=port(r["interface"]))
        for r in j["unicastTable"]["tableEntries"]
        if r["interface"] != "Cpu"  # the switch's own gateway address, not a host
    ]


def arps(j):
    return [
        dict(ip=n["address"], mac=mac(n["hwAddress"]), interface=n["interface"].split(",")[0])
        for vrf, body in per_vrf(j)
        for n in body["ipV4Neighbors"]
    ]


def routes(j):
    rows = []
    for vrf, body in per_vrf(j):
        for prefix, r in body["routes"].items():
            for via in r["vias"]:
                rows.append(
                    dict(
                        vrf=vrf,
                        prefix=prefix,
                        hop=via.get("nexthopAddr") or via.get("vtepAddr"),
                        interface=port(via["interface"]) if via.get("interface") else None,
                        distance=r.get("preference", 0),
                        metric=r.get("metric", 0),
                        protocol=r["routeType"].lower(),
                        vni=str(via["vni"]) if via.get("vni") else None,
                    )
                )
    return rows


def mlag(j):
    peer = j["negStatus"] == "connected" and j["peerLinkStatus"] == "up" and j["state"] == "active"
    return {
        "domain": j["domainId"],
        # The shared model looks for this wording. The switch's own values follow it.
        "peer": ("peer adjacency formed ok" if peer else "peer not formed")
        + f" ({j['state']}, {j['negStatus']}, peer link {j['peerLinkStatus']})",
        "keepalive": None,
        "consistency": "success" if j["configSanity"] == "consistent" else j["configSanity"],
        "role": None,
    }


def channels(j):
    rows = []
    for name, c in j["portChannels"].items():
        good = [m for m, s in c["ports"].items() if s["lagMember"] and not s["linkDown"] and not s["suspended"]]
        rows.append(
            dict(
                id=re.sub(r"\D", "", name),
                interface=port(name),
                flags="U" if c["linkState"] == "up" else "D",
                type="Eth",
                protocol=c["protocol"].upper(),
                members=" ".join(f"{port(m)}({'P' if m in good else 'D'})" for m in c["ports"]),
            )
        )
    return rows


def vrrp(j):
    return [
        dict(
            protocol="VRRP",
            interface=port(r["interface"]),
            group=int(r["groupId"]),
            priority=int(r["priority"]),
            state=r["state"].capitalize(),
            addresses=[a for a in (r.get("masterAddr"), r.get("virtualIp")) if a],
        )
        for r in j["virtualRouters"]
    ]


def bfd(j):
    rows = []

    def walk(node, peer, interface):
        # The nesting differs between a single-hop session seen through `peerStats` and one grouped under `peers`.
        for key, value in node.items():
            if isinstance(value, dict) and "status" in value and "localDisc" in value:
                rows.append(
                    dict(
                        local=None,
                        peer=peer,
                        state={"up": "Up", "adminDown": "AdminDown"}.get(value["status"], value["status"].capitalize()),
                        interface=port(value.get("l3intf") or interface or ""),
                    )
                )
            elif isinstance(value, dict):
                walk(value, peer, interface)

    for vrf, body in per_vrf(j):
        for family in ("ipv4Neighbors", "ipv6Neighbors"):
            for peer, node in body.get(family, {}).items():
                walk(node, peer, None)
    return rows


def pim(j):
    return [
        dict(peer=a, interface=port(n.get("intf", "")), uptime=None, expires=None)
        for a, n in j["neighbors"].items()
    ]


READERS = {
    "host": host,
    "version": version,
    "resources": resources,
    "ospf": ospf,
    "spines": ospf_interfaces,
    "isis": isis,
    "evpn": bgp("L2VPN EVPN"),
    "bgp": bgp("IPv4 Unicast"),
    "bgp6": bgp("IPv6 Unicast"),
    "nved": vxlan,
    "nve": vteps,
    "vni": vnis,
    "vnidata": flood,
    "nxvrf": vrfs,
    "vlan": vlans,
    "interface": ip_interfaces,
    "gateway": virtual_routers,
    "links": links,
    "portmtu": lambda j: {port(n): int(i["mtu"]) for n, i in j["interfaces"].items()},
    "lldp": lldp,
    "stp": stp,
    "counters": counters,
    "evpntable": evpn_routes,
    "evinst": imet,
    "l2": mac_routes,
    "mac": macs,
    "arp": arps,
    "vroutes": routes,
    "vpc": mlag,
    "ports": channels,
    "vrrp": vrrp,
    "bfd": bfd,
    "pim": pim,
}


def join(t):
    """Facts EOS spreads over several replies. Each needs every table it uses, otherwise it stays absent."""
    if "host" in t and "version" in t:
        t["version"]["name"] = t["host"]
    vni = t.get("vni")
    if vni is not None:
        to_vlan = {r["vni"]: r["binding"] for r in vni if r["type"] == "L2"}
        to_vni = {v: k for k, v in to_vlan.items()}
        for key in ("evinst", "l2"):
            for row in t.get(key, []):
                row["vlan"] = to_vlan.get(row["vni"], "-")
        # A route for a segment this switch does not carry is not a member of the replication or endpoint tables.
        for key in ("evinst", "l2"):
            if key in t:
                t[key] = [r for r in t[key] if r["vlan"] != "-"]
        for row in t.get("vnidata", []):
            row["vni"] = to_vni.get(row["vlan"], "-")
        if "evinst" in t:
            learned = {(r["vni"], r["ip"]) for r in t["evinst"] if r["source"] == "BGP"}
            for row in t.get("vnidata", []):
                row["source"] = "BGP-IMET" if (row["vni"], row["peer"]) in learned else "other"
        bound = {r["binding"]: int(r["vni"]) for r in vni if r["type"] == "L3"}
        for row in t.get("nxvrf", []):
            row["vni"] = bound.get(row["name"])
        if t.get("nved") and t["nved"][0]["state"] != "Up":
            for row in vni:
                row["state"] = "Down"
        for row in vni:
            if row["type"] == "L2" and "evinst" in t:
                row["replication"] = "UnicastBGP"
    if "gateway" in t and "interface" in t:
        shared = t.pop("gateway")
        t["gateway"] = shared["mac"]
        svis = [r for r in t["interface"] if r["interface"].startswith("Vlan")]
        for row in svis:
            row["virtual"] = row["virtual"] or (shared["interfaces"].get(row["interface"]) or [None])[0]
        t["anycast"] = [r["interface"] for r in svis if r["virtual"]]
        for row in svis:
            row["ip"] = row["virtual"] or row["ip"]
    elif "gateway" in t:
        t["gateway"] = t["gateway"]["mac"]
    if "stp" in t:
        instances = t["stp"].pop("ports")
        for name, states in instances.items():
            numbers = [name[2:]] if name.startswith("VL") else [r["vlan"] for r in t.get("vlan", [])]
            values = list(states.values())
            for vlan in numbers if name == "MST0" or name.startswith("VL") else []:
                t["stp"]["vlans"].append(
                    dict(
                        vlan=vlan,
                        blocking=str(values.count("discarding") + values.count("blocking")),
                        forwarding=str(values.count("forwarding")),
                        active=str(len(values)),
                    )
                )
    if "evpntable" in t:
        seen = {}
        for row in t["evpntable"]:
            if row["source"] != "local":
                seen.setdefault(str(row["type"]), set()).add((row["rd"], row["route"]))
        t["received"] = [
            dict(type=k, name=NAMES[k], count=len(seen.get(k, ())))
            for k in NAMES
            if seen.get(k) or k in ("2", "3", "5")
        ]
    return t


def parse_one(key, reply):
    return READERS[key](json.loads(reply) if isinstance(reply, str) else reply)


def parse(bundle):
    """An unreadable protocol must never become a successful empty table."""
    tables, errors, disabled = {}, {}, []
    reads = bundle["reads"]
    for key in COMMANDS:
        if key in bundle.get("disabled", []) and (key in ABSENT or key == "vpc"):
            disabled.append(key)
            continue
        if key not in reads:
            why = bundle.get("errors", {}).get(key)
            errors[key] = why if why in WHY else "missing"
            continue
        try:
            value = parse_one(key, reads[key])
            if isinstance(value, (list, dict)) and len(value) > MAX_ROWS:
                raise OverflowError
            tables[key] = value
        except (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError) as exc:
            errors[key] = "row limit" if isinstance(exc, OverflowError) else "unrecognized"
    return join(tables), errors, disabled

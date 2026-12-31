"""Observations shared with individually authorized, certificate-verified peers.

No credentials, free-form logs, interface descriptions, raw CLI or control paths.
The paired profile is for two directly connected VTEPs and a common core.
"""

import json

# Only these columns can cross the agent boundary.
FIELDS = {
    "ospf": "router process area state interface cost mtu vrf address",
    "isis": "peer state interface level vrf",
    "evpn": "peer router_id local_as remote_as state prefixes types vrf",
    "bgp": "peer router_id local_as remote_as state prefixes vrf",
    "bgp6": "peer router_id local_as remote_as state prefixes vrf",
    "nved": "interface ip state encapsulation source learning",
    "nve": "ip interface state learning paths",
    "vni": "vni type state mode binding vrf replication gateway anycast svi",
    "vnidata": "vni peer source",
    "evinst": "vni ip source",
    "nxvrf": "name state rd vni",
    "gateways": "vrf interface ip vni l3vni anycast state",
    "adjacency": "device local remote protocols",
    "links": "interface state speed mtu",
    "l2": "mac ip vlan location hop vrf vni l3vni port arp",
    "received": "type count",
    "vroutes": "vrf prefix protocol hop metric interface",
    "ports": "id interface state protocol members group port flags",
    "hsrp": "interface vrf group state active standby priority vip virtual addresses",
    "vrrp": "interface vrf group state master priority vip virtual addresses",
    "bfd": "peer address state interface",
    "pim": "neighbor peer address state interface",
}


def observation(s):
    t = s["tables"]
    out = {
        "schema": 1,
        "device": t.get("host"),
        "state": s["state"],
        "at": s.get("finished"),
        "errors": sorted(s.get("errors", {})),
        "disabled": sorted(s.get("disabled", [])),
        "trimmed": [],
    }
    if s["state"] not in ("current", "partial"):
        return out
    out["tables"] = data = {}
    for k, names in FIELDS.items():
        if k not in t:
            continue
        rows = t[k]
        if k == "links":
            rows = [r for r in rows if r["state"] == "connected" and r["interface"] != "mgmt0"]
        if k == "vroutes":
            rows = [
                r
                for r in rows
                if r["vrf"] not in ("default", "management") and "bgp" in r["protocol"].lower()
            ]
        if k == "nxvrf":
            rows = [r for r in rows if r["vni"]]
        if len(rows) > 64:
            out["trimmed"].append(k)
        data[k] = [{field: r[field] for field in names.split() if field in r} for r in rows[:64]]
    if "stp" in t:
        data["stp"] = {k: t["stp"].get(k) for k in ("mode", "vlans")}
    if "gateway" in t:
        data["gateway"] = t["gateway"]
    if "resources" in t:
        data["resources"] = {k: t["resources"][k] for k in ("cpu", "memory")}
    if "vpc" in t:
        data["vpc"] = {k: t["vpc"].get(k) for k in ("domain", "peer", "role", "keepalive", "consistency")}
    if len(json.dumps(out, separators=(",", ":")).encode()) > 19000:
        out.pop("tables")
        out.update(state="unavailable", errors=["oversize"])
    return out

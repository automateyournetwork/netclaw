#!/usr/bin/env python3
"""SKETCH (read-only): summarise EVPN neighbours and routes from FRR's JSON, shaped for a NetClaw protocol card.

Not wired into any MCP server (mcp-servers/ is untouched). Input is `vtysh -c 'show bgp l2vpn evpn ... json'` output,
fetched with `docker exec` for the lab; on a real box it would be the same JSON from the IOx FRR app's vtysh (or
NETCONF/RESTCONF for the Catalyst's own BGP). Only `show` commands are ever issued.

  evpn_view_sketch.py [container-prefix=vxevpn] [node=leaf1]
"""
import json, subprocess, sys

PFX = sys.argv[1] if len(sys.argv) > 1 else "vxevpn"
NODE = sys.argv[2] if len(sys.argv) > 2 else "leaf1"


def vtysh(cmd):   # read-only: refuse anything that is not a `show`
    assert cmd.startswith("show "), cmd
    out = subprocess.run(["docker", "exec", f"{PFX}-{NODE}", "vtysh", "-c", cmd], capture_output=True, text=True).stdout
    return json.loads(out or "{}")


def card():
    summ = vtysh("show bgp l2vpn evpn summary json")
    peers = [{"peer": ip, "asn": p.get("remoteAs"), "state": p.get("state"), "prefixes": p.get("pfxRcd"), "up": p.get("peerUptime")}
             for ip, p in summ.get("peers", {}).items()]
    kinds = {"2": 0, "3": 0, "5": 0}
    for rd, rdroutes in vtysh("show bgp l2vpn evpn route json").items():
        if isinstance(rdroutes, dict) and rd not in ("numPrefix", "numPaths"):
            for prefix in rdroutes:
                if prefix.startswith("["):
                    kinds[prefix[1]] = kinds.get(prefix[1], 0) + 1
    vnis = vtysh("show evpn vni json")
    remote_vteps = {v for x in vnis.values() for v in (x.get("remoteVteps") or [])}   # learnt from type-3 (IMET)
    return {"node": NODE, "evpn_peers": peers, "route_counts_by_type": kinds, "remote_vteps": sorted(remote_vteps),
            "vnis": vnis, "healthy": bool(peers) and all(p["state"] == "Established" for p in peers)}


if __name__ == "__main__":
    print(json.dumps(card(), indent=1, default=str))

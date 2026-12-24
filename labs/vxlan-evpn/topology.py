"""Single source of truth for the VXLAN/EVPN lab addressing (lab.py and c9300_gen.py both import this)."""

IMAGE = "quay.io/frrouting/frr:10.2.1"
PREFIX = "vxevpn"          # every container / network is named vxevpn-*, labelled lab=vxlan-evpn
SPINE = {"name": "spine", "lo": "10.255.0.1", "asn": 65000}
OVERLAY_ASN = 65000       # iBGP overlay AS (route-reflector mode) and the RT global admin in both modes
VRF = {"name": "vrf-t1", "table": 1001, "l3vni": 50001}
ANYCAST_MAC = "00:00:5e:00:01:01"
RMAC_NOTE = "L3VNI router MAC is the bridge MAC of br50001 (FRR advertises it in the EVPN router-mac ext. community)"

# l2: list of (vni, gateway/len); host: name, mac, ip (inside the VNI subnet)
LEAVES = [
    {"name": "leaf1", "n": 1, "lo": "10.255.1.1", "l2": [(10010, "192.168.10.1/24")],
     "host": {"name": "hostA", "mac": "aa:c1:ab:00:00:11", "ip": "192.168.10.11/24", "gw": "192.168.10.1"}},
    {"name": "leaf2", "n": 2, "lo": "10.255.1.2", "l2": [(10010, "192.168.10.1/24")],
     "host": {"name": "hostB", "mac": "aa:c1:ab:00:00:12", "ip": "192.168.10.12/24", "gw": "192.168.10.1"}},
    {"name": "leaf3", "n": 3, "lo": "10.255.1.3", "l2": [(10020, "192.168.20.1/24")],
     "host": {"name": "hostC", "mac": "aa:c1:ab:00:00:13", "ip": "192.168.20.13/24", "gw": "192.168.20.1"}},
]


def link_net(leaf, iox=False):
    """Spine<->leaf point-to-point network. Returns (cidr, spine_ip, leaf_ip)."""
    # /29 (not /30: docker's bridge needs one address): .1 spine, .2 leaf, .6 docker bridge (unused)
    n = leaf["n"]
    return f"10.1.{n}.0/29", f"10.1.{n}.1", f"10.1.{n}.2"


def leaf_asn(leaf, underlay):
    return OVERLAY_ASN if underlay == "ospf" else 65100 + leaf["n"]

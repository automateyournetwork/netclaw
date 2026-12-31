"""Private builder clients can import these normal operator questions.

Each expected result is a relation or measured value, never an answer template.
The switches do not load this file. Real addresses stay in the caller's input.
"""

FABRIC_QUESTIONS = {
    "cdp": "Compare the port pairs advertised by CDP. Do both switches see the same cables?",
    "lldp": "Does LLDP agree on the parallel links at both ends? Compare the advertisements.",
    "speed": "Are the transit interfaces running at the same speed on both leaves?",
    "ospf": "Do both switches have parallel OSPF neighbors in FULL state?",
    "router": "Compare the OSPF neighbor router IDs with the far end.",
    "area": "Are both sides using the same OSPF area?",
    "mtu": "Compare the underlay MTU. Are these jumbo links?",
    "cost": "How do the OSPF path costs compare on the two switches?",
    "ecmp": "Is there equal cost multipath toward both VTEPs?",
    "isis": "Compare IS-IS adjacencies. Are both switches seeing the same campus neighbor?",
    "level": "Compare the IS-IS circuit levels at both sites.",
    "external": "Are tenant eBGP sessions established on both leaves?",
    "import": "Compare the accepted tenant prefix counts from upstream.",
    "core-rib": "Compare selected prefixes in the core IPv4 RIB on both switches.",
    "evpn": "What state is the overlay EVPN adjacency in on both sides?",
    "reflect": "Compare EVPN router identifiers. Do the peer addresses point back to each other?",
    "asn": "Which EVPN autonomous system numbers do both leaves use?",
    "type2": "Compare type 2 MAC and IP advertisements.",
    "type3": "How does type 3 multicast membership compare?",
    "type5": "Do both leaves see type 5 IP prefixes?",
    "vtep": "Compare tunnel source addresses. Are the VTEPs distinct?",
    "nve": "Are both sides learning the reciprocal remote NVE peer?",
    "vni": "Compare the operational state of the VXLAN VNIs.",
    "l2-map": "Do VLANs map to the same L2 VNI on both switches?",
    "l3-map": "Which VRF to L3 VNI bindings are present across the fabric?",
    "vrf": "What is the tenant VRF status on both leaves?",
    "rd": "Compare route distinguishers. Are they unique?",
    "replication": "Compare ingress replication targets for broadcast traffic.",
    "imet": "Do both leaves see the local and imported IMET membership?",
    "gateway-mac": "Compare the distributed anycast gateway MAC.",
    "gateway-ip": "Do both switches agree on the anycast IP per VNI?",
    "svi": "Is each SVI ready for anycast forwarding on both leaves?",
    "learn": "Compare the learned MAC and IP inventory between switches.",
    "owner": "Does each endpoint have one owner across the fabric?",
    "tunnel-owner": "Compare remote MAC entries to the owning VTEP.",
    "arp": "Compare local ARP entries on the owning leaf.",
    "access": "Do both leaves have forwarding local access ports?",
    "host-rib": "How do the remote host routes compare in the tenant RIB?",
    "stp": "Compare spanning tree forwarding on the access VLANs.",
    "capacity": "How much CPU and memory headroom do both leaves have?",
}


# Per-probe prompts. Each address is supplied by a private, independently
# collected test run. Do not send the probe result or pass condition to chat.
PATH_QUESTIONS = {
    "http": "Can {src} reach the HTTP service on {dst} in VRF {vrf}? Explain the path.",
    "large": "Can a 1472-byte ICMP payload go from {src} to {dst} in VRF {vrf}?",
    "next-hop": "For {src} to {dst} in VRF {vrf}, will the host choose the gateway?",
    "gateway": "Can {src} ping its first hop {dst} in VRF {vrf}?",
    "campus": "What route would a ping from {src} to the campus address {dst} use in VRF {vrf}?",
    "neighbor": "What should appear in the ARP cache of {src} for {dst} in VRF {vrf}?",
    "return": "Will a reverse ping from the IOS core at {src} to {dst} in VRF {vrf} work?",
    "df": "Can I ping {dst} from {src} with DF and 1550 bytes over the underlay in VRF {vrf}?",
    "isis-core": "What backs an IS-IS ping to {dst} in VRF {vrf} on {leaf}?",
    "campus-rib": "Which BGP next hop is selected for {dst} in VRF {vrf} on {leaf}?",
    "return-ecmp": "Can you verify the IOS core return ECMP paths to {dst} in VRF {vrf}?",
}

UNVERIFIED = {
    "http": ["HTTP service"],
    "large": ["ICMP delivery", "path MTU"],
    "next-hop": ["host routing decision"],
    "gateway": ["ICMP delivery"],
    "campus": ["ICMP delivery"],
    "neighbor": ["host ARP cache"],
    "return": ["ICMP delivery", "core return path"],
    "df": ["ICMP delivery", "path MTU"],
    "isis-core": ["ICMP delivery"],
    "campus-rib": ["End-to-end delivery"],
    "return-ecmp": ["core return path"],
}


def grade_reply(reply, installation, features, limits=()):
    """Require provenance, facts and explicit limits. Missing evidence fails the check."""
    if (
        not installation
        or reply.get("installationId") != installation
        or reply.get("confirmed") is not True
        or reply.get("source") != "nxos"
        or reply.get("fromGateway") is not False
        or not isinstance(reply.get("response"), str)
    ):
        raise ValueError("Expected a local answer from the authenticated installation")
    text = reply["response"]
    if not features or not all(isinstance(x, str) and x for x in features):
        raise ValueError("A private observation is required")
    missing = [x for x in features if x not in text]
    if limits:
        last = text.strip().splitlines()[-1] if text.strip() else ""
        if "unverified" not in last or "No probe was sent" not in last:
            missing.append("probe boundary")
        missing.extend(x for x in limits if x not in last)
    return missing

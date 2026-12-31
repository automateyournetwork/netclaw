"""Rank observed relationships using operator terms. Evidence always comes from the current comparison."""

import re

SYNONYMS = {
    "cdp": "Cisco discovery advertised cable",
    "lldp": "link layer discovery advertised cable",
    "speed": "duplex transit interface link speeds mismatch",
    "ospf": "ospf circuits neighbors full links",
    "router": "ospf router ids neighbor rid",
    "area": "ospf area backbone",
    "mtu": "jumbo packet transit mtu bytes",
    "cost": "ospf transit metric costs",
    "ecmp": "underlay equal cost multipath next hops redundancy",
    "isis": "is-is campus adjacency core",
    "level": "isis is-is levels circuit",
    "external": "external autonomous system bgp upstream eBGP core",
    "import": "import accepted routes ebgp prefixes learned upstream",
    "core-rib": "core selected ipv4 routes reachability campus rib next hops",
    "evpn": "overlay ibgp bgp session establishment",
    "reflect": "overlay evpn bgp reciprocal router identifiers",
    "asn": "overlay evpn bgp AS number asn",
    "type2": "evpn type2 mac addresses advertisement mobility",
    "type3": "evpn type3 inclusive multicast route",
    "type5": "evpn type5 ip prefix routes",
    "vtep": "tunnel source loopback vtep encapsulation",
    "nve": "vxlan nve remote peer tunnel",
    "vni": "segments vxlan up state",
    "l2-map": "layer2 bridge domain mapped mapping vlan segment",
    "l3-map": "layer3 routed mapping tenant binding",
    "vrf": "vrfs tenant operational status",
    "rd": "rd unique distinguisher",
    "replication": "ingress flood list replication peers bum",
    "imet": "imet imported inclusive multicast",
    "gateway-mac": "distributed anycast virtual mac",
    "gateway-ip": "distributed gateway ip addresses",
    "svi": "svi interface ready up",
    "learn": "mac ip learn learned inventory clients endpoints",
    "owner": "endpoint ownership duplicate move hosts",
    "tunnel-owner": "remote mac learned tunnel owner",
    "arp": "arp ip resolution cache local bindings",
    "access": "attachment access ports forwarding locally",
    "host-rib": "remote host prefix ipv4 rib imported",
    "stp": "stp rstp blocked forwarding vlans",
    "capacity": "resources utilization cpu memory pressure",
    "lacp": "aggregation bundle channel lacp",
    "hsrp": "hsrp role active standby virtual",
    "vrrp": "vrrp master backup virtual",
    "bfd": "bfd active session",
    "pim": "pim multicast routing",
    "ipv6": "ipv6 unicast bgp",
}
COMMON = set(
    "compare differences between show check what which have their the and both are how do two switches leaves leaf switch other each peer peers this about from can with does they match status agreement remote our side".split()
)


def terms(text):
    text = re.sub(r"\btype[- ]+([1-5])\b", r"type\1", text.lower())
    text = re.sub(r"\blayer[- ]+([23])\b", r"l\1", text)
    return {
        x for x in re.findall(r"[a-z0-9]+", text.replace("is-is", "isis")) if len(x) > 1 and x not in COMMON
    }


def rank(checks, question):
    wanted = terms(question)

    def score(c):
        title = terms(c["title"])
        names = terms(SYNONYMS.get(c["id"], ""))
        overlap = wanted & (names | title)
        explicit = (
            c["id"]
            in {"lldp", "cdp", "vrrp", "hsrp", "stp", "bfd", "pim", "imet", "arp", "lacp", "nve", "ecmp"}
            and c["id"] in wanted
        )
        return (
            (8 if explicit else 0)
            + len(overlap) * 3
            + len(wanted & title)
            + sum(
                2
                for term in overlap
                if term
                in {
                    "hsrp",
                    "vrrp",
                    "ospf",
                    "cdp",
                    "lldp",
                    "bfd",
                    "arp",
                    "isis",
                    "ecmp",
                    "imet",
                    "type2",
                    "type3",
                    "type5",
                }
            )
        )

    return sorted((r for r in checks if score(r)), key=score, reverse=True)

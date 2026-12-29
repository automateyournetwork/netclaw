"""Operator impact and troubleshooting guidance by fabric check."""

GUIDE = {
    "cdp": (
        "Two reciprocal CDP links",
        "Physical port pairs identify which end to inspect if a transit path disappears.",
    ),
    "lldp": (
        "Two reciprocal LLDP links",
        "LLDP independently describes the cabling. Missing advertisements can mean discovery is disabled.",
    ),
    "speed": (
        "Matching speeds on each transit link",
        "An unequal link can change path capacity even when routing neighbors stay up.",
    ),
    "ospf": (
        "At least two FULL peers on each leaf",
        "Parallel adjacencies give the overlay a second route if one transit link fails.",
    ),
    "router": (
        "Each OSPF neighbor ID identifies the far leaf",
        "This design reuses the EVPN router ID, which helps detect an unintended neighbor.",
    ),
    "area": (
        "Matching OSPF area on paired ports",
        "Disagreement prevents neighbor formation on an otherwise connected link.",
    ),
    "mtu": (
        "Equal MTUs across the transit paths",
        "Encapsulation adds overhead. Check a large packet with DF before relying on a matched setting.",
    ),
    "cost": (
        "Symmetric OSPF cost on paired links",
        "A cost difference can make return traffic follow a different path.",
    ),
    "ecmp": (
        "Two equal-cost OSPF paths to the far VTEP",
        "One working route can conceal the loss of underlay redundancy. Installed paths do not prove load distribution.",
    ),
    "isis": (
        "Both leaves report an UP adjacency to the same core",
        "The common neighbor helps distinguish a shared core issue from a local handoff problem.",
    ),
    "level": (
        "Level 2 adjacency to the same system",
        "IS-IS circuit levels determine which link-state database the two systems exchange.",
    ),
    "external": (
        "Established tenant eBGP to the expected AS pair",
        "A session enables tenant route exchange. Its state alone cannot prove any route was accepted.",
    ),
    "import": (
        "Positive and comparable tenant prefix counts",
        "A live neighbor with zero received routes points to advertisements or import policy.",
    ),
    "core-rib": (
        "The same tenant prefixes via the respective core peers",
        "The leaves should select their own core next hops for the shared destinations.",
    ),
    "evpn": (
        "One established EVPN neighbor per leaf",
        "The EVPN session distributes reachability while VXLAN carries the frames.",
    ),
    "reflect": (
        "Remote EVPN peer matches the other leaf’s router ID",
        "A reciprocal match guards against comparing a different peering in this direct topology.",
    ),
    "asn": (
        "The remote AS equals the opposite local AS",
        "The two agents can verify both sides of the autonomous system relationship.",
    ),
    "type2": (
        "Positive, comparable type 2 counts",
        "MAC and IP advertisements locate endpoints across the overlay. Uneven host placement can also change counts.",
    ),
    "type3": (
        "Positive, comparable type 3 counts",
        "Inclusive multicast routes tell the ingress VTEP which other VTEPs participate in flooding.",
    ),
    "type5": (
        "Positive, comparable type 5 counts",
        "Imported IP prefixes extend tenant routing beyond individually learned hosts.",
    ),
    "vtep": (
        "Distinct, operational VXLAN source addresses with control-plane learning",
        "Each independent tunnel endpoint needs its own reachable source.",
    ),
    "nve": (
        "Each leaf sees the far VTEP up with control-plane learning",
        "One local NVE status cannot prove the reverse tunnel exists.",
    ),
    "vni": (
        "All VNIs up in control-plane mode with matching inventories",
        "A single down segment can isolate one tenant while other VNIs continue to work.",
    ),
    "l2-map": (
        "Consistent VLAN, VNI and VRF bindings",
        "A VLAN must enter the intended bridge domain at either end of this fabric.",
    ),
    "l3-map": (
        "Consistent tenant to routed VNI bindings",
        "The routed VNI identifies the tenant context for inter-subnet forwarding.",
    ),
    "vrf": (
        "Each routed VNI has a matching active tenant VRF",
        "A down VRF can break routed traffic while bridging still works.",
    ),
    "rd": (
        "Distinct route distinguishers for the same tenant",
        "Independent VTEPs must be able to originate distinct VPN routes for the same prefix.",
    ),
    "replication": (
        "The far VTEP is an IMET replication target per L2 VNI",
        "Ingress replication carries broadcast and unknown traffic to the remote endpoint.",
    ),
    "imet": (
        "One local and one imported participant per L2 VNI",
        "Both VTEPs must participate for this fabric’s flood lists to be complete.",
    ),
    "gateway-mac": (
        "A valid, shared anycast gateway MAC",
        "A moving host should keep a usable first-hop neighbor entry.",
    ),
    "gateway-ip": (
        "The same anycast gateway IP per tenant and VNI",
        "Hosts on a stretched subnet should use the same default gateway on either leaf.",
    ),
    "svi": (
        "Each access SVI up in anycast mode",
        "An operational SVI provides the local routed hop out of that subnet.",
    ),
    "learn": (
        "Same unique MAC and IP inventory in each tenant and VNI",
        "Missing or duplicated records can hide asymmetric reachability or ordinary aging.",
    ),
    "owner": (
        "One local owner for every binding",
        "An absent or duplicate owner warrants checking moves and attachment before changing a port.",
    ),
    "tunnel-owner": (
        "Each remote endpoint points to its actual owner’s VTEP",
        "The remote forwarding entry must lead back to the leaf that learned the host locally.",
    ),
    "arp": (
        "Local ARP resolved on the owning leaf",
        "Remote hosts need not appear in local ARP when the owning VTEP supplies the binding.",
    ),
    "access": (
        "Locally learned endpoints on connected ports",
        "Checking the host-facing link first can rule out a local cause before investigating EVPN.",
    ),
    "host-rib": (
        "A remote host route per IPv4 endpoint via the owning VTEP",
        "Routed access across subnets depends on selected tenant routes.",
    ),
    "stp": (
        "Each access VLAN has a forwarding port and both leaves use the same STP mode",
        "A blocked access path can stop delivery even with a healthy overlay.",
    ),
    "capacity": (
        "CPU and memory at or below 90% on each device",
        "Sustained high load may delay both control traffic and observation. A single sample does not show duration.",
    ),
    "ipv6": (
        "Established IPv6 peers receiving routes",
        "Check IPv6 activation and prefix exchange independently of IPv4.",
    ),
    "lacp": (
        "Operational LACP bundles with participating links",
        "A suspended member reduces forwarding capacity.",
    ),
    "hsrp": (
        "One active and one standby peer for each group",
        "A split first-hop election can create conflicting gateway owners.",
    ),
    "vrrp": (
        "One master and one backup per group",
        "VRRP role agreement preserves a single forwarding owner.",
    ),
    "bfd": ("Matching counts of up sessions", "A failed liveliness probe may precede routing withdrawal."),
    "pim": (
        "Neighbor presence on both leaves",
        "A lost multicast adjacency can limit multicast tree formation.",
    ),
}

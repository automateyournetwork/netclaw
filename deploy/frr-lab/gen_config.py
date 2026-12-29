#!/usr/bin/env python3
"""Generate /etc/frr/daemons and /etc/frr/frr.conf for ONE FRR role app (spec 9000).

Three small apps share one image; the role comes from the environment (set per app with `run-opts "-e FRR_ROLE=ospf ..."`):
    FRR_ROLE = ospf | isis             each also runs BGP and LLDP (LLDP is started by entry.sh)
    FRR_IP   = this app's address on the 172.31.254.0/29 link (VLAN 3999), e.g. 172.31.254.3
    FRR_VRRP = optional first-hop redundancy: "<vrid>:<virtual ip>[:<priority>[:preempt][:legacy]]", e.g. 2:172.31.254.4:90:legacy (VRRPv3 on eth0, vrrpd).
               legacy = checksum WITHOUT the IPv4 pseudo-header, which IOS XE 26.02 uses; without it FRR and a Catalyst both stay Master
Everything is in the global table (no VRFs: VRF VLANs on the AppGig trunk crash IOxman on this platform).
Every protocol owns its own prefix and nothing is redistributed.  Stdlib only.
"""
import ipaddress, os, re, sys

SWITCH, BORDER = "172.31.254.1", "172.31.254.2"
SWITCH_ASN, BORDER_ASN = 65020, 65010
# role -> (router-id, BGP ASN, BGP prefix (static Null0, advertised by BGP only), protocol prefix interface, protocol prefix)
ROLES = {
    "ospf":  {"rid": "10.255.101.1", "asn": 65101, "bgp_net": "10.255.100.0/24", "proto_net": "10.255.101.1/32"},
    "isis":  {"rid": "10.255.102.1", "asn": 65103, "bgp_net": "10.255.105.0/24", "proto_net": "10.255.102.1/32"},
}
DAEMON_FOR_ROLE = {"ospf": "ospfd", "isis": "isisd"}
ALL_DAEMONS = ("bgpd", "ospfd", "ospf6d", "ripd", "ripngd", "isisd", "pimd", "pim6d", "ldpd", "nhrpd", "eigrpd", "babeld", "sharpd",
               "pbrd", "bfdd", "fabricd", "vrrpd", "pathd", "staticd")


def parse_vrrp(spec):
    """'2:172.31.254.4:90:preempt' -> {vrid, vip, priority, preempt}, or None when unset. Raises ValueError on a bad value."""
    if not (spec or "").strip():
        return None
    if not re.fullmatch(r"[0-9]{1,3}:[0-9.]{7,15}(?::[0-9]{0,3}(?::(?:preempt|legacy)){0,2})?", spec):
        raise ValueError("FRR_VRRP requires vrid:ipv4[:priority[:preempt][:legacy]]")
    p = spec.split(":")
    address = ipaddress.IPv4Address(p[1])
    if address.is_multicast or address.is_unspecified or address.is_loopback or address.is_reserved or len(set(p[3:])) != len(p[3:]):
        raise ValueError("FRR_VRRP requires a unicast VIP and unique options")
    vrid, vip = int(p[0]), p[1]
    prio = int(p[2]) if len(p) > 2 and p[2] else 100
    if not 1 <= vrid <= 255 or not 1 <= prio <= 254:
        raise ValueError(f"FRR_VRRP {spec!r}: need vrid 1-255, an IPv4 address, priority 1-254")
    return {"vrid": vrid, "vip": vip, "priority": prio, "preempt": "preempt" in p[3:], "legacy": "legacy" in p[3:]}


def daemons(role, vrrp=None):
    on = {"bgpd", "staticd", DAEMON_FOR_ROLE[role]} | ({"vrrpd"} if vrrp else set())
    opt = " -u root -g root -A 127.0.0.1"          # IOx gives the container no capability to drop to the frr user
    out = ["zebra=yes", "mgmtd=yes"] + [f"{d}={'yes' if d in on else 'no'}" for d in ALL_DAEMONS]
    out += ["vtysh_enable=yes", f'zebra_options="{opt} -s 90000000"', f'mgmtd_options="{opt}"']
    out += [f'{d}_options="{opt}"' for d in sorted(on)]
    return "\n".join(out) + "\n"


def frr_conf(role, ip, vrrp=None):
    r = ROLES[role]
    c = ["frr defaults traditional", f"hostname frr-{role}", "log stdout", "service integrated-vtysh-config", "!",
         f"! frr-{role}: {role.upper()} + BGP (AS {r['asn']}) + LLDP on {ip}; spec 9000 lab, no redistribution, global table only.", "!",
         "interface lo", f" ip address {r['rid']}/32" if role == "ospf" else " description loopback", "!"]
    if role == "isis":
        c += ["interface is0", f" ip address {r['proto_net']}", " ip router isis LAB", " isis passive", "!",
              "interface eth0", " ip router isis LAB", "!"]
    if role == "ospf":
        c += ["router ospf", f" ospf router-id {r['rid']}", " network 172.31.254.0/29 area 0", f" network {r['proto_net']} area 0", "!"]
    if vrrp:
        c += ["interface eth0", f" vrrp {vrrp['vrid']} version 3", f" vrrp {vrrp['vrid']} priority {vrrp['priority']}",
              f" vrrp {vrrp['vrid']} advertisement-interval 1000", f" vrrp {vrrp['vrid']} ip {vrrp['vip']}"]
        c += [f" {'' if vrrp['preempt'] else 'no '}vrrp {vrrp['vrid']} preempt"]
        if vrrp["legacy"]:
            c += [f" no vrrp {vrrp['vrid']} checksum-with-ipv4-pseudoheader"]
        c += ["!"]
    if role == "isis":
        c += ["router isis LAB", " net 49.0001.0000.0000.0100.00", " is-type level-2-only", " metric-style wide", "!"]
    c += [f"router bgp {r['asn']}", f" bgp router-id {r['rid']}", " no bgp ebgp-requires-policy",
          f" neighbor {SWITCH} remote-as {SWITCH_ASN}", f" neighbor {BORDER} remote-as {BORDER_ASN}",
          " address-family ipv4 unicast", f"  network {r['bgp_net']}", " exit-address-family", "!",
          f"ip route {r['bgp_net']} Null0", "!", "line vty", "!"]
    return "\n".join(c) + "\n"


def main(argv=None):
    role = (os.environ.get("FRR_ROLE") or "").strip().lower()
    if role not in ROLES:
        print(f"gen_config: FRR_ROLE must be one of {', '.join(ROLES)} (got {role!r})", file=sys.stderr)
        return 2
    ip = (os.environ.get("FRR_IP") or "").strip() or "172.31.254.3"
    out = argv[0] if argv else "/etc/frr"
    try:
        vrrp = parse_vrrp(os.environ.get("FRR_VRRP"))
    except ValueError as exc:
        print(f"gen_config: {exc}", file=sys.stderr)
        return 2
    with open(os.path.join(out, "daemons"), "w") as f:
        f.write(daemons(role, vrrp))
    with open(os.path.join(out, "frr.conf"), "w") as f:
        f.write(frr_conf(role, ip, vrrp))
    print(f"gen_config: role={role} ip={ip} asn={ROLES[role]['asn']} written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

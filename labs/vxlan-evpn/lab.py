#!/usr/bin/env python3
"""Docker-only BGP-EVPN/VXLAN fabric with FRR 10.2.1 (spine route reflector + 3 leaves + 3 hosts).

  lab.py up    [--underlay ospf|ebgp] [--profile lab|iox] [--caps minimal|privileged|nosysadmin] [--mem MB]
  lab.py verify            run the proof (control plane, data plane, failure case); writes build/evidence-*.txt
  lab.py show  <node> <vtysh command...>
  lab.py fail [leaf2] | restore [leaf2]
  lab.py down              remove every vxevpn-* container and network

Everything created is named vxevpn-* and labelled lab=vxlan-evpn. No host network config is touched.
Stdlib only. Never reads .env.
"""
import argparse, json, os, subprocess, sys, time, textwrap
from pathlib import Path
import topology as T

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
STATE = BUILD / "state.json"
LABEL = "lab=vxlan-evpn"


def sh(cmd, check=True, quiet=False):
    r = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"FAILED: {cmd}\n{r.stdout}{r.stderr}")
    return (r.stdout + r.stderr) if not quiet else r.stdout


def cname(n): return f"{T.PREFIX}-{n}"
def nname(n): return f"{T.PREFIX}-{n}"


# ---------------------------------------------------------------- config generation
def daemons(underlay):
    return textwrap.dedent(f"""\
        bgpd=yes
        ospfd={'yes' if underlay == 'ospf' else 'no'}
        vtysh_enable=yes
        zebra_options="  -A 127.0.0.1 -s 90000000"
        bgpd_options="   -A 127.0.0.1"
        ospfd_options="  -A 127.0.0.1"
        """)


def spine_conf(underlay, iox):
    s = T.SPINE
    out = ["frr defaults datacenter", f"hostname {s['name']}", "service integrated-vtysh-config", "!"]
    if underlay == "ospf":
        out += ["router ospf", f" ospf router-id {s['lo']}", f" network {s['lo']}/32 area 0"]
        out += [f" network {T.link_net(l, iox)[0]} area 0" for l in T.LEAVES]
        out += ["!", "@IFACES@", "!"]
        out += ["router bgp 65000", f" bgp router-id {s['lo']}", f" bgp cluster-id {s['lo']}",
                " no bgp default ipv4-unicast", " neighbor LEAFS peer-group", " neighbor LEAFS remote-as 65000",
                " neighbor LEAFS update-source lo"]
        out += [f" neighbor {l['lo']} peer-group LEAFS" for l in T.LEAVES]
        out += [" address-family l2vpn evpn", "  neighbor LEAFS activate", "  neighbor LEAFS route-reflector-client",
                " exit-address-family"]
    else:  # ebgp underlay: spine AS 65000, leaves 651xx, EVPN rides the same link sessions, next-hop kept
        out += ["router bgp 65000", f" bgp router-id {s['lo']}", " no bgp ebgp-requires-policy",
                " no bgp default ipv4-unicast"]
        for l in T.LEAVES:
            out.append(f" neighbor {T.link_net(l, iox)[2]} remote-as {T.leaf_asn(l, underlay)}")
        out += [" address-family ipv4 unicast", f"  network {s['lo']}/32"]
        out += [f"  neighbor {T.link_net(l, iox)[2]} activate" for l in T.LEAVES]
        out += [" exit-address-family", " address-family l2vpn evpn"]
        for l in T.LEAVES:
            ip = T.link_net(l, iox)[2]
            out += [f"  neighbor {ip} activate", f"  neighbor {ip} route-map NH-UNCHANGED out"]
        out += [" exit-address-family", "!", "route-map NH-UNCHANGED permit 10", " set ip next-hop unchanged"]
    out.append("!")
    return "\n".join(out) + "\n"


def leaf_conf(leaf, underlay, iox):
    asn = T.leaf_asn(leaf, underlay)
    lo = leaf["lo"]
    v = T.VRF
    out = ["frr defaults datacenter", f"hostname {leaf['name']}", "service integrated-vtysh-config", "!",
           f"vrf {v['name']}", f" vni {v['l3vni']}", "exit-vrf", "!"]
    if underlay == "ospf":
        out += ["router ospf", f" ospf router-id {lo}", f" network {lo}/32 area 0",
                f" network {T.link_net(leaf, iox)[0]} area 0", "!", "@IFACES@", "!"]
    out += [f"router bgp {asn}", f" bgp router-id {lo}", " no bgp default ipv4-unicast"]
    if underlay == "ospf":
        out += [f" neighbor {T.SPINE['lo']} remote-as 65000", f" neighbor {T.SPINE['lo']} update-source lo"]
        peer = T.SPINE["lo"]
    else:
        peer = T.link_net(leaf, iox)[1]
        out += [" no bgp ebgp-requires-policy", f" neighbor {peer} remote-as 65000"]
        out += [" address-family ipv4 unicast", f"  network {lo}/32", f"  neighbor {peer} activate", " exit-address-family"]
    out += [" address-family l2vpn evpn", f"  neighbor {peer} activate", "  advertise-all-vni"]
    for vni, _ in leaf["l2"]:
        out += [f"  vni {vni}", f"   route-target import {T.OVERLAY_ASN}:{vni}", f"   route-target export {T.OVERLAY_ASN}:{vni}", "  exit-vni"]
    out += [" exit-address-family", "!", f"router bgp {asn} vrf {v['name']}", " no bgp ebgp-requires-policy" if underlay == "ebgp" else " !",
            " address-family ipv4 unicast", "  redistribute connected", " exit-address-family",
            " address-family l2vpn evpn", "  advertise ipv4 unicast",
            f"  route-target import {T.OVERLAY_ASN}:{v['l3vni']}", f"  route-target export {T.OVERLAY_ASN}:{v['l3vni']}",
            " exit-address-family", "!"]
    return "\n".join(out) + "\n"


COMMON_INIT = r'''#!/bin/sh
# generated by lab.py - runs as the container entrypoint (so `docker start` rebuilds the dataplane)
ifn() { ip -o -4 addr show | awk -v p="$1" '{split($4,a,"/"); if (index(a[1],p)==1) {print $2; exit}}'; }
cp /lab/daemons /etc/frr/daemons; echo "service integrated-vtysh-config" > /etc/frr/vtysh.conf
chown frr:frr /etc/frr/daemons /etc/frr/vtysh.conf
'''

FRR_START = r'''
# ---- render frr.conf (interface stanzas depend on the names docker gave the veths)
: > /tmp/ifaces
for p in $OSPF_PREFIXES; do i=$(ifn $p); [ -n "$i" ] && printf 'interface %s\n ip ospf network point-to-point\n ip ospf hello-interval 1\n ip ospf dead-interval 4\n!\n' "$i" >> /tmp/ifaces; done
{ sed '/@IFACES@/,$d' /lab/frr.conf; cat /tmp/ifaces; sed '1,/@IFACES@/d' /lab/frr.conf; } > /etc/frr/frr.conf
chown frr:frr /etc/frr/frr.conf; chmod 640 /etc/frr/frr.conf
exec /sbin/tini -- /usr/lib/frr/docker-start
'''


def spine_init(iox):
    pf = " ".join(f"10.1.{l['n']}." for l in T.LEAVES)
    return (COMMON_INIT + f"ip addr add {T.SPINE['lo']}/32 dev lo\nOSPF_PREFIXES='{pf}'\n" + FRR_START)


def leaf_init(leaf, iox):
    v, n = T.VRF, leaf["n"]
    h = leaf["host"]
    s = [COMMON_INIT, f"ip addr add {leaf['lo']}/32 dev lo", f"UP=$(ifn 10.1.{n}.)",
         # IP forwarding: docker --sysctl in the lab profile; the iox profile gets no --sysctl, so try to set it here
         "[ \"$(cat /proc/sys/net/ipv4/ip_forward)\" = 1 ] || sysctl -w net.ipv4.ip_forward=1 >/dev/null 2>&1 || echo 'WARN: cannot set ip_forward' >&2",
         f"ip link add {v['name']} type vrf table {v['table']}", f"ip link set {v['name']} up"]
    for vni, gw in leaf["l2"]:
        s += [f"ip link add br{vni} type bridge", f"ip link set br{vni} addrgenmode none address {T.ANYCAST_MAC} master {v['name']}",
              f"ip addr add {gw} dev br{vni}",
              f"ip link add vxlan{vni} type vxlan id {vni} dstport 4789 local {leaf['lo']} nolearning",
              f"ip link set vxlan{vni} addrgenmode none master br{vni}",
              f"bridge link set dev vxlan{vni} neigh_suppress on learning off",
              f"ip link set vxlan{vni} up", f"ip link set br{vni} up",
              # test host = network namespace (needs CAP_SYS_ADMIN, which FRR needs anyway); docker bridges are hairpin on
              # under OrbStack, which would reflect flooded frames and flap MACs, so the access side is a local veth
              f"ip netns del {h['name']} 2>/dev/null; rm -f /var/run/netns/{h['name']}; ip netns add {h['name']}",
              f"ip link add veth-{h['name']} type veth peer name eth0 netns {h['name']}",
              f"ip link set veth-{h['name']} mtu 1450 master br{vni} up",
              f"ip netns exec {h['name']} sh -c 'ip link set lo up; ip link set eth0 address {h['mac']} mtu 1450 up; "
              f"ip addr add {h['ip']} dev eth0; ip route add default via {h['gw']}'"]
    L3 = v["l3vni"]
    s += [f"ip link add br{L3} type bridge", f"ip link set br{L3} addrgenmode none master {v['name']}",
          f"ip link add vxlan{L3} type vxlan id {L3} dstport 4789 local {leaf['lo']} nolearning",
          f"ip link set vxlan{L3} addrgenmode none master br{L3}",
          f"bridge link set dev vxlan{L3} neigh_suppress on learning off",
          f"ip link set vxlan{L3} up", f"ip link set br{L3} up", f"OSPF_PREFIXES='10.1.{n}.'"]
    return "\n".join(s) + "\n" + FRR_START


# ---------------------------------------------------------------- docker orchestration
def run_opts(caps):
    if caps == "privileged":
        return ["--privileged"]
    # FRR 10.2.1 zebra/bgpd/ospfd refuse to start without CAP_SYS_ADMIN (privs_init: they request it as a permitted cap),
    # so NET_ADMIN+NET_RAW alone is NOT enough. "nosysadmin" exists only to reproduce that failure.
    caps = ["NET_ADMIN", "NET_RAW"] + ([] if caps == "nosysadmin" else ["SYS_ADMIN"])
    return [x for c in caps for x in ("--cap-add", c)]


def up(a):
    iox = a.profile == "iox"
    down(quiet=True)
    BUILD.mkdir(exist_ok=True)
    nodes = {"spine": (spine_conf(a.underlay, iox), spine_init(iox))}
    for l in T.LEAVES:
        nodes[l["name"]] = (leaf_conf(l, a.underlay, iox), leaf_init(l, iox))
    for name, (conf, init) in nodes.items():
        d = BUILD / name
        d.mkdir(exist_ok=True)
        (d / "frr.conf").write_text(conf); (d / "init.sh").write_text(init); (d / "daemons").write_text(daemons(a.underlay))
        os.chmod(d / "init.sh", 0o755)
    labels = ["--label", LABEL]
    for l in T.LEAVES:   # one spine<->leaf /29 per leaf: the leaf's ONLY vnic (single-vnic, IOx style)
        cidr, sp, lf = T.link_net(l, iox)
        sh(["docker", "network", "create", "--internal", "--subnet", cidr, "--gateway", sp.rsplit(".", 1)[0] + ".6", *labels, nname(f"link{l['n']}")])
    base = run_opts(a.caps)
    if a.profile == "lab":
        base += ["--sysctl", "net.ipv4.ip_forward=1", "--sysctl", "net.ipv4.conf.all.rp_filter=0", "--sysctl", "net.ipv4.conf.default.rp_filter=0"]
    mem = a.mem if a.mem is not None else (256 if iox else 0)
    base += ["--memory", f"{mem}m", "--memory-swap", f"{mem}m"] if mem else []
    base += ["--entrypoint", "/bin/sh"]
    first = T.LEAVES[0]
    sh(["docker", "create", "--name", cname("spine"), "--hostname", "spine", *labels, *base,
        "--network", nname("link1"), "--ip", T.link_net(first, iox)[1], "-v", f"{BUILD/'spine'}:/lab:ro", T.IMAGE, "/lab/init.sh"])
    for l in T.LEAVES[1:]:
        sh(["docker", "network", "connect", "--ip", T.link_net(l, iox)[1], nname(f"link{l['n']}"), cname("spine")])
    for l in T.LEAVES:
        sh(["docker", "create", "--name", cname(l["name"]), "--hostname", l["name"], *labels, *base,
            "--network", nname(f"link{l['n']}"), "--ip", T.link_net(l, iox)[2], "-v", f"{BUILD/l['name']}:/lab:ro", T.IMAGE, "/lab/init.sh"])
    for n in ["spine"] + [l["name"] for l in T.LEAVES]:
        sh(["docker", "start", cname(n)])
    STATE.write_text(json.dumps({"underlay": a.underlay, "profile": a.profile, "caps": a.caps}))
    print(f"up: underlay={a.underlay} profile={a.profile} caps={a.caps} mem={str(mem) + 'MB' if mem else 'unlimited'}")


def down(quiet=False):
    ids = sh(["docker", "ps", "-aq", "--filter", f"label={LABEL}"], quiet=True).split()
    if ids:
        sh(["docker", "rm", "-f", *ids], quiet=True)
    nets = sh(["docker", "network", "ls", "-q", "--filter", f"label={LABEL}"], quiet=True).split()
    for n in nets:
        sh(["docker", "network", "rm", n], quiet=True)
    if not quiet:
        left = sh(["docker", "ps", "-aq", "--filter", f"label={LABEL}"], quiet=True).split()
        print(f"down: removed containers/networks (remaining labelled containers: {len(left)})")


def vt(node, cmd, json_out=False):
    return sh(["docker", "exec", cname(node), "vtysh", "-c", cmd + (" json" if json_out else "")], check=False)


HOST_LEAF = {l["host"]["name"]: l["name"] for l in T.LEAVES}


def ex(node, *cmd):
    if node in HOST_LEAF:   # test hosts are network namespaces inside their leaf container
        return sh(["docker", "exec", cname(HOST_LEAF[node]), "ip", "netns", "exec", node, *cmd], check=False)
    return sh(["docker", "exec", cname(node), *cmd], check=False)


# ---------------------------------------------------------------- proof
class Evidence:
    def __init__(self): self.lines = []
    def sec(self, t): self.lines.append(f"\n===== {t} =====")
    def cmd(self, node, c, out):
        self.lines.append(f"\n[{node}] $ {c}\n{out.rstrip()}")
        print(f"\n[{node}] $ {c}\n{out.rstrip()}")
    def note(self, t): self.lines.append(t); print(t)


def wait(fn, timeout=90, step=2):
    end = time.time() + timeout
    while time.time() < end:
        if fn(): return True
        time.sleep(step)
    return False


def evpn_peers_up(node="spine", want=3):
    try:
        j = json.loads(vt(node, "show bgp l2vpn evpn summary", True))
        peers = j.get("peers", {})
        return sum(1 for p in peers.values() if p.get("state") == "Established") >= want
    except Exception:
        return False


def have_route(node, text):
    return text in vt(node, "show bgp l2vpn evpn route")


def ping(node, ip, n=3):
    out = ex(node, "ping", "-c", str(n), "-W", "2", ip)
    return out, (" 0% packet loss" in out)


def verify(a):
    st = json.loads(STATE.read_text())
    tag = f"{st['underlay']}-{st['profile']}-{st['caps']}"
    E = Evidence(); results = {}
    E.sec(f"lab: underlay={st['underlay']} profile={st['profile']} caps={st['caps']}")
    ok = wait(lambda: evpn_peers_up("spine", 3))
    results["evpn_sessions_up"] = ok
    E.cmd("spine", "show bgp l2vpn evpn summary", vt("spine", "show bgp l2vpn evpn summary"))
    if st["underlay"] == "ospf":
        E.cmd("spine", "show ip ospf neighbor", vt("spine", "show ip ospf neighbor"))
    wait(lambda: have_route("leaf1", f"[3]:[0]:[32]:[{T.LEAVES[1]['lo']}]") and have_route("leaf1", "192.168.10.12"), 60)
    E.sec("control plane: leaf1 view")
    E.cmd("leaf1", "show bgp l2vpn evpn route type multicast", vt("leaf1", "show bgp l2vpn evpn route type multicast"))
    E.cmd("leaf1", "show bgp l2vpn evpn route type macip", vt("leaf1", "show bgp l2vpn evpn route type macip"))
    E.cmd("leaf1", "show evpn vni", vt("leaf1", "show evpn vni"))
    E.cmd("leaf1", "show evpn mac vni 10010", vt("leaf1", "show evpn mac vni 10010"))
    E.cmd("leaf1", "bridge fdb show dev vxlan10010", ex("leaf1", "bridge", "fdb", "show", "dev", "vxlan10010"))
    results["type3_imet"] = have_route("leaf1", f"[3]:[0]:[32]:[{T.LEAVES[1]['lo']}]")
    results["type2_remote_mac_ip"] = have_route("leaf1", "[2]:[0]:[48]:[aa:c1:ab:00:00:12]")
    E.sec("data plane")
    o, results["l2_hostA_to_hostB"] = ping("hostA", "192.168.10.12"); E.cmd("hostA", "ping -c3 192.168.10.12 (L2, VNI 10010)", o)
    o, results["l3_hostA_to_gw"] = ping("hostA", "192.168.10.1", 2); E.cmd("hostA", "ping -c2 192.168.10.1 (anycast gw)", o)
    o, results["l3_hostA_to_hostC"] = ping("hostA", "192.168.20.13"); E.cmd("hostA", "ping -c3 192.168.20.13 (symmetric IRB, L3VNI 50001)", o)
    E.cmd("hostC", "ping -c3 192.168.10.11 (reverse)", ping("hostC", "192.168.10.11")[0])
    E.sec("after traffic: MAC/IP type-2 routes and VXLAN counters")
    E.cmd("leaf1", "show bgp l2vpn evpn route type macip", vt("leaf1", "show bgp l2vpn evpn route type macip"))
    results["type2_with_ip"] = have_route("leaf1", "[2]:[0]:[48]:[aa:c1:ab:00:00:13]:[32]:[192.168.20.13]")
    E.cmd("leaf1", "ip -s link show vxlan10010 / vxlan50001 (kernel VXLAN counters)", ex("leaf1", "sh", "-c", "ip -s link show vxlan10010; ip -s link show vxlan50001"))
    E.cmd("leaf1", "show bgp l2vpn evpn route type prefix", vt("leaf1", "show bgp l2vpn evpn route type prefix"))
    E.cmd("leaf1", "show ip route vrf vrf-t1", vt("leaf1", "show ip route vrf vrf-t1"))
    E.cmd("leaf1", "show evpn vni 50001", vt("leaf1", "show evpn vni 50001"))
    E.cmd("leaf1", "show bgp vrf vrf-t1 ipv4 unicast (routes learnt across the L3VNI)", vt("leaf1", "show bgp vrf vrf-t1 ipv4 unicast"))
    # prove it is really VXLAN on the wire: capture on spine while pinging
    E.sec("failure case: stop leaf2")
    sh(["docker", "stop", cname("leaf2")], quiet=True)
    gone = wait(lambda: not have_route("leaf1", "aa:c1:ab:00:00:12") and not have_route("leaf1", f"[{T.LEAVES[1]['lo']}]"), 60, 1)
    results["withdraw_after_leaf2_stop"] = gone
    E.cmd("spine", "show bgp l2vpn evpn summary", vt("spine", "show bgp l2vpn evpn summary"))
    E.cmd("leaf1", "show bgp l2vpn evpn route type macip", vt("leaf1", "show bgp l2vpn evpn route type macip"))
    E.cmd("leaf1", "show evpn mac vni 10010", vt("leaf1", "show evpn mac vni 10010"))
    E.cmd("leaf1", "bridge fdb show dev vxlan10010", ex("leaf1", "bridge", "fdb", "show", "dev", "vxlan10010"))
    o, p = ping("hostA", "192.168.10.12", 2); results["ping_fails_while_down"] = not p; E.cmd("hostA", "ping -c2 192.168.10.12 (leaf2 down)", o)
    E.sec("restore: start leaf2")
    sh(["docker", "start", cname("leaf2")], quiet=True)
    back = wait(lambda: evpn_peers_up("spine", 3) and have_route("leaf1", f"[3]:[0]:[32]:[{T.LEAVES[1]['lo']}]"), 120)
    # the host must speak again so the MAC is relearned
    ex("hostB", "ping", "-c", "2", "-W", "1", "192.168.10.1")
    results["sessions_back"] = back
    ok2 = wait(lambda: ping("hostA", "192.168.10.12", 1)[1], 30)
    results["ping_restored"] = ok2
    E.cmd("leaf1", "show bgp l2vpn evpn route type macip", vt("leaf1", "show bgp l2vpn evpn route type macip"))
    o, _ = ping("hostA", "192.168.10.12"); E.cmd("hostA", "ping -c3 192.168.10.12 (restored)", o)
    E.sec("capabilities / memory")
    E.cmd("leaf1", "cap check", sh(f"docker inspect {cname('leaf1')} --format 'Privileged={{{{.HostConfig.Privileged}}}} CapAdd={{{{.HostConfig.CapAdd}}}}'", check=False))
    E.cmd("leaf1", "FRR RSS (kB)", ex("leaf1", "sh", "-c", "for p in zebra bgpd ospfd watchfrr; do for d in /proc/[0-9]*; do [ \"$(cat $d/comm 2>/dev/null)\" = $p ] && echo $p $(grep VmRSS $d/status); done; done"))
    E.cmd("leaf1", "container memory", sh(f"docker stats --no-stream --format '{{{{.Name}}}} {{{{.MemUsage}}}}' {cname('leaf1')}", check=False))
    E.sec("RESULT")
    E.note(json.dumps(results, indent=1))
    (BUILD / f"evidence-{tag}.txt").write_text("\n".join(E.lines) + "\n")
    print(f"\nevidence: {BUILD / ('evidence-' + tag + '.txt')}")
    sys.exit(0 if all(results.values()) else 1)


def main():
    p = argparse.ArgumentParser(); sp = p.add_subparsers(dest="c", required=True)
    u = sp.add_parser("up"); u.add_argument("--underlay", choices=["ospf", "ebgp"], default="ospf")
    u.add_argument("--profile", choices=["lab", "iox"], default="lab",
                   help="iox = IOx-style: no docker --sysctl, 256 MB limit, no --privileged")
    u.add_argument("--caps", choices=["minimal", "privileged", "nosysadmin"], default="minimal")
    u.add_argument("--mem", type=int, default=None, help="per FRR container memory limit in MB (default: none for lab, 256 for iox)")
    sp.add_parser("verify"); sp.add_parser("down")
    s = sp.add_parser("show"); s.add_argument("node"); s.add_argument("vtysh", nargs="+")
    f = sp.add_parser("fail"); f.add_argument("node", nargs="?", default="leaf2")
    r = sp.add_parser("restore"); r.add_argument("node", nargs="?", default="leaf2")
    a = p.parse_args()
    if a.c == "up": up(a)
    elif a.c == "down": down()
    elif a.c == "verify": verify(a)
    elif a.c == "show": print(vt(a.node, " ".join(a.vtysh)))
    elif a.c == "fail": sh(["docker", "stop", cname(a.node)]); print("stopped", a.node)
    elif a.c == "restore": sh(["docker", "start", cname(a.node)]); print("started", a.node)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Apply the spec 9000 routing lab to the Catalyst 9300 by direct CLI, one verified stage at a time (LAB MODE, never a reload).

    python3 scripts/catalyst-edge/catalyst_edge_routing_lab.py --dry-run            # print every stage, touch nothing
    python3 scripts/catalyst-edge/catalyst_edge_routing_lab.py                      # run every stage, stop at the first failed check
    python3 scripts/catalyst-edge/catalyst_edge_routing_lab.py --only ospf          # one stage
    python3 scripts/catalyst-edge/catalyst_edge_routing_lab.py --verify             # read-only: run every check, change nothing

Stages (order matters): lldp, bgp, ospf, isis (EIGRP dropped; VRFs/trunk are optional and not in the default run). After each stage's config the script waits, runs read-only `show`
checks, and only then runs `write memory`. Credentials come from .env (0600). It never reloads, erases or formats (catalyst_edge.Cli refuses).
Needs the frr_lab app running (172.31.254.3, image deploy/frr-lab) for the checks to pass. `trunk` needs frr_lab's vnics for VLANs
3901-3903 to exist first; it only ADDS to the trunk's allowed list, so VLAN 3999 (netclaw_edge) is never removed.
Lessons: app-hosting (IOx) has one manager, so never run two app-hosting commands at once; change vnics and upgrade images in separate steps.
"""
from __future__ import annotations
import argparse, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # scripts/, where catalyst_edge.py lives
sys.path.insert(0, str(HERE))

LINK = "172.31.254.3"


def _vrf(n, name, vlan, pid, area):
    return [f"vrf definition {name}", "address-family ipv4", "exit-address-family", "exit",
            f"vlan {vlan}", f"name {name}-link", "exit",
            f"interface Vlan{vlan}", f"vrf forwarding {name}", f"ip address 172.31.{n}.1 255.255.255.248", "no shutdown", "exit",
            f"interface Loopback{200 + n}1", f"description {name} area 0 prefix", f"vrf forwarding {name}", f"ip address 10.{n}.0.1 255.255.255.255", "exit",
            f"interface Loopback{200 + n}2", f"description {name} area {area} prefix", f"vrf forwarding {name}", f"ip address 10.{n}.{area}.1 255.255.255.255", "exit",
            f"router ospf {pid} vrf {name}", f"router-id 10.{n}.0.1", f"network 172.31.{n}.0 0.0.0.7 area 0",
            f"network 10.{n}.0.1 0.0.0.0 area 0", f"network 10.{n}.{area}.1 0.0.0.0 area {area}", "exit"]


# stage -> (config lines, [(show command, regex that must match, what it proves)], seconds to wait before the checks)
STAGES = {
    "lldp": (["lldp run"], [("show lldp", r"Tx state|Rx state", "LLDP enabled (neighbour check is separate)")], 5),
    "bgp": (["interface Loopback100", "description BGP-only prefix", "ip address 10.255.10.1 255.255.255.255", "exit",
             "router bgp 65020", "bgp router-id 10.255.10.1", "bgp log-neighbor-changes",
             f"neighbor {LINK} remote-as 65100", "neighbor 172.31.254.2 remote-as 65010",
             "address-family ipv4", "network 10.255.10.1 mask 255.255.255.255",
             f"neighbor {LINK} activate", "neighbor 172.31.254.2 activate", "exit-address-family", "exit"],
            [("show ip bgp summary", rf"^{re.escape(LINK)}\s+4\s+65100\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+\d+\s*$", "BGP Established with FRR (AS 65100)")], 60),
    "ospf": (["interface Loopback101", "description OSPF-only prefix", "ip address 10.255.11.1 255.255.255.255", "exit",
              "router ospf 1", "router-id 10.255.10.1", "network 172.31.254.0 0.0.0.7 area 0", "network 10.255.11.1 0.0.0.0 area 0", "exit"],
             [("show ip ospf neighbor", r"FULL/", "OSPF FULL with FRR")], 50),
    "isis": (["interface Loopback102", "description IS-IS-only prefix", "ip address 10.255.12.1 255.255.255.255", "ip router isis LAB", "exit",
              "router isis LAB", "net 49.0001.0000.0000.0010.00", "is-type level-2-only", "metric-style wide", "exit",
              "interface Vlan3999", "ip router isis LAB", "no isis network point-to-point", "exit"],
             [("show isis neighbors", r"\bL2\b.*\bUP\b", "IS-IS L2 adjacency UP"),
              ("show ip route isis", r"10\.255\.102\.1", "IS-IS learned FRR's own prefix")], 60),
    "vrfs": (_vrf(1, "RED", 3901, 11, 1) + _vrf(2, "BLUE", 3902, 12, 2) + _vrf(3, "GREEN", 3903, 13, 3),
             [("show vrf", r"RED[\s\S]*BLUE[\s\S]*GREEN", "VRFs exist"), ("show ip ospf 11", r"area border router", "switch is an ABR in RED")], 5),
    "trunk": (["interface AppGigabitEthernet1/0/1", "switchport trunk allowed vlan add 3901-3903", "exit"],
              [("show interfaces trunk", r"Ap1/0/1\s+3901-3903,3999", "trunk carries 3901-3903 and still 3999"),
               ("show ip ospf 11 neighbor", r"FULL/", "RED OSPF FULL"), ("show ip ospf 12 neighbor", r"FULL/", "BLUE OSPF FULL"),
               ("show ip ospf 13 neighbor", r"FULL/", "GREEN OSPF FULL")], 75),
}
ORDER = [k for k in STAGES if k not in ('vrfs', 'trunk')]   # VRF VLANs on the AppGig trunk crash IOxman on this platform; stages stay for --only


def check(cli, checks):
    """Run read-only checks; returns [(proof, ok)]."""
    out = []
    for cmd, rx, proof in checks:
        text = cli.run(cmd, 4)
        out.append((proof, bool(re.search(rx, text, re.M | re.I))))
    return out


def run_stage(cli, name, sleep=time.sleep, say=print):
    lines, checks, wait = STAGES[name]
    say(f"[{name}] applying {len(lines)} lines")
    cfg = cli.config(lines, 1.0)
    bad = [l for l in cfg.splitlines() if "% " in l or "Invalid input" in l]
    if bad:
        say(f"[{name}] FAILED: switch rejected: {bad[0][:100]}")
        return False
    sleep(wait)
    res = check(cli, checks)
    for proof, ok in res:
        say(f"[{name}]   {'ok  ' if ok else 'FAIL'} {proof}")
    if not all(ok for _, ok in res):
        say(f"[{name}] checks failed: NOT saving. Investigate (show commands only), roll back with the stage's `no` lines if needed.")
        return False
    cli.run("write memory", 6)
    say(f"[{name}] saved (write memory)")
    return True


def run_stage_config_only(cli, name, say=print):
    """Apply a stage's config and save it, WITHOUT the protocol checks (frr_lab is not up yet). Stops on any switch rejection.
    Verify afterwards with --verify once frr_lab is running; nothing here is destructive (additive config, rollback lines in the handoff)."""
    lines = STAGES[name][0]
    say(f"[{name}] config only: applying {len(lines)} lines")
    cfg = cli.config(lines, 1.0)
    bad = [l for l in cfg.splitlines() if "% " in l or "Invalid input" in l]
    if bad:
        say(f"[{name}] FAILED: switch rejected: {bad[0][:100]}")
        return False
    cli.run("write memory", 6)
    say(f"[{name}] saved (write memory); checks deferred until frr_lab is running (--verify)")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--only", choices=ORDER); ap.add_argument("--from", dest="start", choices=ORDER)
    ap.add_argument("--verify", action="store_true", help="read-only: run every check, change nothing")
    ap.add_argument("--config-only", action="store_true", help="apply and save the config of the chosen stages WITHOUT checks (use before frr_lab is up; then --verify)")
    a = ap.parse_args(argv)
    names = [a.only] if a.only else ORDER[ORDER.index(a.start):] if a.start else ORDER
    if a.dry_run:
        for n in names:
            print(f"== {n}\n  " + "\n  ".join(STAGES[n][0]) + "\n  checks: " + "; ".join(p for _, _, p in STAGES[n][1]))
        return 0
    import catalyst_edge as ce
    cli = ce.Cli(ce.load_env(str(HERE.parent / ".env")))
    try:
        if a.verify:
            allok = True
            for n in names:
                for proof, ok in check(cli, STAGES[n][1]):
                    print(f"[{n}] {'ok  ' if ok else 'FAIL'} {proof}"); allok &= ok
            return 0 if allok else 1
        for n in names:
            if not (run_stage_config_only(cli, n) if a.config_only else run_stage(cli, n)):
                return 1
        return 0
    finally:
        cli.close()


if __name__ == "__main__":
    sys.exit(main())

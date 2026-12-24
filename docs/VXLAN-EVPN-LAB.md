# VXLAN / BGP-EVPN lab (FRR 10.2.1, Docker only)

A local fabric built entirely from `quay.io/frrouting/frr:10.2.1` containers, to be reused later with a
Catalyst 9300 as one VTEP and an FRR container (IOx app) as another. **Phase A is proven (outputs below).
Phase B (Catalyst config, IOx feasibility) is design only and UNVERIFIED: no switch was touched or available.**

Code: `labs/vxlan-evpn/` (`lab.py`, `topology.py`, `c9300_gen.py`, `tools/evpn_view_sketch.py`).
Raw run outputs: `labs/vxlan-evpn/evidence/`. Generated Catalyst text: `labs/vxlan-evpn/c9300-generated/`.
Nothing here reads `.env`, touches a network device, or changes the Docker host network; everything is named
`vxevpn-*`, labelled `lab=vxlan-evpn`, and removed by `lab.py down`.

## Phase A: the proven fabric

```
                   spine  lo 10.255.0.1   AS 65000  (EVPN route reflector)
          10.1.1.0/29 |  10.1.2.0/29 |  10.1.3.0/29        (one docker /29 per link, .1 spine, .2 leaf)
              leaf1       leaf2          leaf3
         lo .1.1      lo .1.2        lo .1.3          VTEP = loopback, UDP 4789
       VNI 10010     VNI 10010      VNI 10020
        hostA .11     hostB .12      hostC .20.13     (hosts = network namespaces inside each leaf)
   all leaves: VRF vrf-t1, L3VNI 50001 (symmetric IRB), anycast gateway 00:00:5e:00:01:01 on .1 of each subnet
```

| Item | Value |
|---|---|
| Underlay | `ospf` (default; area 0, p2p, hello 1/dead 4; leaves iBGP to the spine loopback) or `ebgp` (spine AS 65000, leaves 65101-65103, EVPN on the link sessions, `set ip next-hop unchanged` on the spine) |
| Overlay | `ospf` mode: iBGP AS 65000, spine is a route-reflector. `ebgp` mode: eBGP, spine is a transit that keeps the VTEP next-hop (so it is not an RR) |
| L2 segments | VNI 10010 `192.168.10.0/24` (leaf1, leaf2), VNI 10020 `192.168.20.0/24` (leaf3) |
| L3 | VRF `vrf-t1`, L3VNI 50001, `advertise ipv4 unicast`, explicit RTs `65000:<vni>` (explicit, so they also match in the eBGP mode and on IOS XE) |
| Linux data plane | per VNI: `bridge brNNNNN` (enslaved to the VRF for SVIs) + `vxlanNNNNN` (`nolearning`, `neigh_suppress on`); FRR installs remote FDB entries and neighbours |

```bash
cd labs/vxlan-evpn
python3 lab.py up [--underlay ospf|ebgp] [--profile lab|iox] [--caps minimal|privileged|nosysadmin] [--mem MB]
python3 lab.py verify          # control plane, data plane, failure case; exit 0 only if every check passes
python3 lab.py show leaf1 show bgp l2vpn evpn route type macip
python3 lab.py fail leaf2 ; python3 lab.py restore leaf2
python3 lab.py down            # removes every vxevpn-* container and network
```

### Results (3 runs, every check passed)

| Run | Evidence file | Result |
|---|---|---|
| OSPF underlay, iBGP RR, `lab` profile | `evidence/evidence-ospf-lab-minimal.txt` | 11/11 checks true |
| eBGP underlay/overlay, `lab` profile | `evidence/evidence-ebgp-lab-minimal.txt` | 11/11 true |
| OSPF, `iox` profile (256 MB limit, no `--sysctl`, no `--privileged`) | `evidence/evidence-ospf-iox-minimal.txt` | 11/11 true |

Checks: EVPN sessions up, type-3, type-2 MAC, type-2 MAC+IP, L2 ping, anycast gateway ping, routed ping, withdrawal on
leaf failure, ping fails while down, sessions return, ping restored.

**Control plane (leaf1, OSPF run).** Type-3 (IMET), one per remote VTEP, with RT and `ET:8` (VXLAN):

```
Route Distinguisher: 10.255.1.2:2
 *>i [3]:[0]:[32]:[10.255.1.2]
                    10.255.1.2(spine)            0    100      0 i
                    RT:65000:10010 ET:8
Route Distinguisher: 10.255.1.3:2
 *>i [3]:[0]:[32]:[10.255.1.3]
                    RT:65000:10020 ET:8
```

Type-2, MAC only before traffic, MAC+IP with the L3VNI RT and router MAC after traffic:

```
 *>  [2]:[0]:[48]:[aa:c1:ab:00:00:11]:[32]:[192.168.10.11]
                    10.255.1.1(leaf1)   ET:8 RT:65000:10010 RT:65000:50001 Rmac:5a:96:fe:1a:2e:d3
 *>i [2]:[0]:[48]:[aa:c1:ab:00:00:13]:[32]:[192.168.20.13]
                    10.255.1.3(spine)   RT:65000:10020 RT:65000:50001 ET:8 Rmac:de:21:cd:90:a7:7d
```

The type-3 next hop prints `(spine)` because the RR reflected it; the next hop itself is the leaf VTEP loopback.
Type-5 prefixes for both subnets also exist, with the L3VNI RT.

**MAC learned remotely**, kernel and FRR agree:

```
[leaf1] show evpn mac vni 10010
aa:c1:ab:00:00:12 remote       10.255.1.2
aa:c1:ab:00:00:11 local        veth-hostA
[leaf1] bridge fdb show dev vxlan10010
aa:c1:ab:00:00:12 dst 10.255.1.2 self extern_learn
00:00:00:00:00:00 dst 10.255.1.2 self permanent        <- BUM head-end replication entry from the type-3
```

**Data plane.** hostA to hostB (same VNI) 3/3; hostA to hostC (different subnet, symmetric IRB) 3/3 with
`ttl=62` (two routed hops: ingress leaf and egress leaf) and the reverse 3/3. `show ip route vrf vrf-t1` on leaf1:
`B>* 192.168.20.13/32 [200/0] via 10.255.1.3, br50001 onlink`. Kernel counters on `vxlan10010`/`vxlan50001` move.
(There is no packet capture of the encapsulated frames, `tcpdump` is not in the image; the counters and the
FDB/route state are the evidence that traffic really crossed VXLAN.)

**Failure case** (`docker stop vxevpn-leaf2`, then `start`):

```
leaf2(10.255.1.2) 4  65000 ... 00:00:00  Idle        0          <- spine, session gone
[leaf1] show bgp l2vpn evpn route type macip   -> only leaf1 and leaf3 routes remain (leaf2's type-2/type-3 withdrawn)
[leaf1] show evpn mac vni 10010                -> only aa:c1:ab:00:00:11 local
[hostA] ping 192.168.10.12                     -> 100% packet loss
... start leaf2: session re-establishes, type-3/type-2 return, ping 3/3
```

The withdrawal was fast because stopping the container closes the TCP session; **hold-timer/BFD detection of a
silent failure (cable pull, hung VTEP) was not exercised.**

### Things the lab taught (each of these bit during the build)

1. **FRR 10.2.1 will not start with only `NET_ADMIN` + `NET_RAW`.** zebra, bgpd and ospfd call `privs_init` and request
   `cap_sys_admin` as a permitted capability; without it they exit (`evidence/evidence-caps-without-sysadmin.txt`:
   `Wanted caps: cap_net_admin,cap_net_raw,cap_sys_admin=p ... initial cap_set_proc failed`). The working minimum is
   `NET_ADMIN, NET_RAW, SYS_ADMIN` with no `--privileged`. For IOx this is the key question: does the app profile allow `CAP_SYS_ADMIN`? (Unverified.)
2. **Docker bridge networks are `hairpin on` under OrbStack** (checked with `bridge -d link` in the host namespace).
   With hosts as separate containers on a docker "access" bridge, flooded frames were reflected back into the leaf, hosts' MACs
   flapped between VTEPs (sequence numbers in the hundreds) and pings failed. The hosts are therefore network namespaces
   inside the leaf, joined by a veth. (Creating a namespace needs `SYS_ADMIN`, which FRR needs anyway.)
3. `docker network create` takes `.1` for its bridge, so every link is a `/29` (`.6` bridge, `.1` spine, `.2` leaf), not a `/30`.
4. Per-VNI auto route-targets use `<local AS>:<VNI>`; with an eBGP fabric they would not match, so RTs are explicit in both modes.
5. Interface order inside the container is not stable (`eth0` was the access net in one run, the uplink in the next); the entrypoint finds
   the uplink by address, never by name. Because the data plane is built by the entrypoint, `docker start` rebuilds a leaf from scratch (the restore test).
6. `ip_forward` read `1` in a bare container on this runtime and `/proc/sys` stays read-only even with `SYS_ADMIN`. So IOx forwarding
   must be confirmed, it cannot be assumed from this lab.

IOx-style run: FRR RSS on a leaf with OSPF + BGP + EVPN and 3 VNIs: zebra 8.5 MB, bgpd 12.2 MB, ospfd 6.6 MB, watchfrr 4.6 MB;
container total about 26 MB of a 256 MB cgroup limit, with five routes of each kind. That is a tiny table: it says nothing about scale.

## Phase B: Catalyst 9300 as a leaf (UNVERIFIED)

### B1. Templated IOS XE configuration

`python3 labs/vxlan-evpn/c9300_gen.py [--lo 10.255.1.4 --uplink Vlan3999 --uplink-ip 10.1.4.2/29 --spine-ip 10.1.4.1 --underlay ospf|ebgp ...]`
writes `c9300-leaf.cfg` (apply), `c9300-leaf-verify.txt` (read-only `show` list) and `c9300-leaf-remove.cfg` (removal block).
Samples for the default addressing are in `labs/vxlan-evpn/c9300-generated/`. The script only writes files; it never connects to anything.
It mirrors the lab exactly (same RTs `65000:10010` / `65000:50001`, same anycast MAC, same spine loopback RR), as: `vlan`/`vrf definition`,
`Loopback1` VTEP, uplink + OSPF (or BGP network statement), `l2vpn evpn` + `l2vpn evpn instance ... vlan-based` + `vlan configuration ... member evpn-instance ... vni`,
`interface nve1` (`source-interface`, `host-reachability protocol bgp`, `member vni ... ingress-replication`, `member vni ... vrf`), L2 and L3VNI SVIs,
`router bgp` with `address-family l2vpn evpn` to the spine and `address-family ipv4 vrf` with `advertise l2vpn evpn`.

**This was written from knowledge of the IOS XE EVPN syntax and has never been parsed by a switch.** Known uncertain points to check against the
configuration guide for the exact release: `replication-type` keyword and where it lives (global vs. per-instance, `static` vs. `ingress`),
the `stitching` route-targets under the VRF, `member vni ... ingress-replication` on `nve1`, `default-gateway advertise`, whether the SVI MAC is set with
`mac-address` or `l2vpn evpn ... default-gateway`, and the `show platform` VXLAN command names. Apply only through the propose/approve/apply (confirmed commit) flow.

Interoperability points to prove on the lab before trusting it with FRR: route-target format accepted by both sides, the router-MAC extended community
for the L3VNI, IRB type-2 vs type-5 behaviour, and that the Catalyst accepts FRR's `ET:8` / `Rmac` attributes without a `route-map`.

### Platform checks (do these first; they decide whether Phase B is possible at all)

1. **Licence.** `show license summary` / `show version`: VXLAN BGP-EVPN on the C9300 is, to my knowledge, a Network Advantage feature. *Not verified for this switch.*
2. **Release and platform support.** In the running IOS XE release, does the C9300-48T support `interface nve`, `l2vpn evpn` and `member vni`? Check the release's configuration guide and the CLI itself (`show platform`, `nve1` accepted?). Support is not uniform across Catalyst 9000 models and releases; the deployed one is IOS XE 26.02.01 on a C9300-48T per `docs/NETCLAW-ON-CATALYST.md`, and the project has not tested VXLAN on it.
3. **TCAM / scale templates.** Some Catalyst platforms need an SDM template change (and a reload) for VXLAN. A reload is the owner's decision, NetClaw never reloads.
4. **VXLAN termination from the AppGigabitEthernet port.** The decisive hardware question: VXLAN packets from the IOx app arrive on the internal AppGig port addressed to the switch's own loopback VTEP. Whether the ASIC decapsulates them in hardware (or punts them to the CPU, or drops them) is **unknown** and must be tested, not assumed.

### B2. IOx-style leaf container (proven in Docker, not on IOx)

`python3 lab.py up --profile iox` runs every FRR container with: a single vnic per node, `--cap-add NET_ADMIN --cap-add NET_RAW --cap-add SYS_ADMIN`,
**no `--privileged`**, **no `--sysctl`**, `--memory 256m --memory-swap 256m`. The full evidence run (11/11) is `evidence/evidence-ospf-iox-minimal.txt`.
What this proves: FRR can create bridge, vxlan, VRF and veth/netns devices and run EVPN inside a container with only those three capabilities.
What it does not prove: that IOx grants `SYS_ADMIN` (without it FRR 10.2.1 fails to start, see above), that it allows `ip netns` or the kernel
features used (VRF, vxlan modules), that `ip_forward` can be enabled, or that the IOx guest kernel is the same as OrbStack's 7.2 kernel.
If `SYS_ADMIN` is refused, the options are an FRR build without Linux capabilities, or running only the EVPN control plane in FRR and
leaving the data plane to the switch. On the real app the single vnic carries both the underlay (private /29 trunk) and the VXLAN UDP traffic; the lab
does not reproduce the hairpin/VLAN trunk behaviour of the real app port.

### B3. Feasibility: what one physical C9300 plus virtual FRR VTEPs can and cannot show

**Can (if the platform checks pass):** EVPN control-plane interoperability (Cisco and FRR exchanging type-2/3/5 with matching RTs); a real
hardware VTEP learning remote MACs from FRR VTEPs; L2 extension and symmetric IRB between a hardware leaf and software leaves; withdrawal/convergence
when an FRR VTEP disappears; a read-only EVPN view in the protocol cards.

**Cannot:** hardware-rate forwarding performance (the software leaves cap the throughput and a 256 MB app has no scale); multi-hardware-vendor
or multi-ASIC behaviour (one switch); EVPN multihoming/ESI, MLAG or multi-spine ECMP in hardware (one box); realistic underlay failure
(the underlay would be a single switch plus docker links); and, if the IOx app cannot use `SYS_ADMIN`, an FRR VTEP *on* the switch at all.

**Risks.**
- *Shared lab.* The change touches VLANs, a VRF, SVIs, `nve1` and `router bgp` on a shared device. Use a confirmed commit and a test VLAN/VNI range; do not reuse production VLANs.
- *Memory.* The Border already uses 1792 MB of the ~2048 MB IOx budget, so FRR's 256 MB is the whole remainder. The lab run used about 26 MB for FRR with a tiny table, so memory is likely fine for the lab; it was not measured on the switch.
- *CPU.* A software VTEP in an IOx app shares the ~25% CPU budget with the Border.
- *Hardware path from the app port.* See platform check 4. If VXLAN from the app port is punted, the data-plane proof fails while the control plane still works: report them separately.
- *Containers on `eth0`.* IOx app vnics are VLAN-attached; MTU 1450 for the overlay hosts, and the underlay MTU of the /29 trunk needs a check (50-byte VXLAN overhead).
- *Reload and persistence.* `write memory` and a reload survival test remain the owner's.

### B4. Staged on-switch test plan (control plane first)

Preconditions: platform checks 1-4 reviewed, a maintenance window, the owner present, a recent backup of the running configuration, no production VLAN/VNI reuse.

| Stage | Action | Pass | Abort / roll back |
|---|---|---|---|
| 0 | Read-only: licence, release, `show platform`, `nve`/`l2vpn evpn` command acceptance in `?` help | all present | any missing: stop, Phase B ends |
| 1 | Lab only: spine + FRR leaves on the workstation; the switch is not involved | `lab.py verify` exit 0 | any failure |
| 2 | Underlay: loopback + link + OSPF (or eBGP) to the spine, no EVPN | spine loopback pings from the switch, adjacency Full | adjacency flaps, any effect on management reachability |
| 3 | Control plane: `router bgp` + `address-family l2vpn evpn` only (no `nve1`, no VNI yet) | session Established, no unexpected routes | session flaps, CPU above 70% for 5 min |
| 4 | Add `l2vpn evpn`/VLAN/VNI + `nve1`, no data traffic | type-3 from the switch visible on the spine; remote type-3 on the switch (`show nve peers`) | any error message from IOS XE, `nve1` not up |
| 5 | Data plane L2: one test host behind an FRR leaf, one test endpoint on the switch VLAN; ping | ping works, MAC learned both ways | switch punts to CPU (CPU spike), or encapsulated traffic from the app port is dropped: record and stop, control-plane result stands |
| 6 | Data plane L3: L3VNI + VRF, routed ping between subnets | ping works, `ttl` shows routed hops | as above |
| 7 | Failure: stop one FRR VTEP, watch withdrawal on the switch; restore | routes withdrawn, then back | switch does not recover without a manual clear |
| 8 | Removal: `c9300-leaf-remove.cfg` under confirmed commit; verify the switch is back to its baseline | `show running-config` diff clean | any residue: restore the backup config |

Global abort criteria: loss of management access, any CPU/memory alarm on the switch, a change affecting non-lab traffic, a platform check that fails,
or the owner asking to stop. Every stage is reversible by the removal block, and no stage includes a reload.

### Optional: read-only EVPN view sketch

`labs/vxlan-evpn/tools/evpn_view_sketch.py` is a runnable sketch (not integrated; `mcp-servers/` was not edited). It issues only `show ... json`
vtysh commands against a lab node and prints one card-shaped JSON: EVPN peers and state, route counts by type, remote VTEPs, VNIs, a `healthy` flag. Tested against the lab:

```
"evpn_peers": [{"peer": "10.255.0.1", "asn": 65000, "state": "Established", "prefixes": 6}],
"route_counts_by_type": {"2": 5, "3": 3, "5": 2}, "remote_vteps": ["10.255.1.2"], "healthy": true
```

## What is and is not verified

| Claim | Status |
|---|---|
| FRR 10.2.1 EVPN/VXLAN (type-2/3/5), symmetric IRB, RR and eBGP modes, failure/restore in Docker | **Proven** (3 runs, 11/11) |
| FRR works in Docker with `NET_ADMIN`+`NET_RAW`+`SYS_ADMIN`, no `--privileged`, 256 MB limit | **Proven in Docker** |
| FRR with `NET_ADMIN`+`NET_RAW` only | **Fails** (reproduced) |
| Hold-timer/BFD silent-failure detection, scale, performance, packet captures of VXLAN | Not tested |
| The generated IOS XE configuration and `show` commands | **UNVERIFIED**, never applied or parsed |
| C9300 licence/release support for VXLAN-EVPN; VXLAN termination from the AppGig port | **UNKNOWN** |
| IOx permits `SYS_ADMIN`, netns, VRF/vxlan kernel features, forwarding sysctl | **UNKNOWN** |

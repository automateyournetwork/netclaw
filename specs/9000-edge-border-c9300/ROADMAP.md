# ROADMAP: spec 9000 (CatClaw / NetClaw 2.2)

Kept current by the protocols session. Last update: 2026-12-24. LAB MODE, not PROD MODE. No reload, ever.

| Item | Status | Blocker | Owner decision needed | Next step |
|---|---|---|---|---|
| BGP (overlay) | Not started. Switch: "BGP not active". FRR config has the right AS plan (switch 65020, FRR 65100, Border 65010) but bgpd is not running | frr_lab daemons cannot start: container lacks CAP_SYS_ADMIN (see Findings) | Approve `--cap-add=SYS_ADMIN` on frr_lab (stop/deactivate/activate/start frr_lab only) | Fix FRR, then propose switch `router bgp 65020` through the change engine |
| OSPF (underlay) | Not started. Switch has no OSPF process; ospfd in frr_lab cannot start | Same CAP_SYS_ADMIN issue | Same as BGP | After BGP: OSPF area 0 on Vlan3999 + Loopback100 |
| EIGRP | Not started on the switch. eigrpd in frr_lab is the only routing daemon alive, but with no zebra it has no interfaces | Same | none beyond BGP/OSPF order | After OSPF |
| IS-IS | Not started. isisd cannot start | Same | none | After EIGRP |
| VXLAN | DROPPED by owner 2026-12-24. Finding kept: the IOx kernel (6.12.32) has no `vxlan` link type, so no app on this switch can be a kernel VTEP; options were OVS user-space datapath or a Border-side EVPN speaker | n/a | none | none |
| VRF (per-VRF protocols) | Idea added 2026-12-24 by owner. FRR container supports `vrf` links; 9300 has VRF-lite | Needs design (which protocols per VRF, address plan) | Confirm scope after the five global-table protocols are real | After EIGRP/IS-IS: a lab VRF on both routers with its own BGP/OSPF; NetClaw polls it via RESTCONF (native + oper models), SNMP (CISCO-VRF-MIB, MPLS-L3VPN-STD-MIB, BGP4/OSPF/EIGRP/ISIS/IP-FORWARD MIBs) and gNMI; per-VRF cards on /edge and /edge/viz |
| LLDP | Not started. No LLDP speaker in protocol-mcp | Verify LLDP frames (link-local 01:80:c2:00:00:0e) reach both containers over the AppGig vnic before building | Confirm build of AF_PACKET 0x88cc speaker modelled on the IS-IS one, plus lldpd in the frr_lab image | Switch `lldp run` check, then frame-reach test (read-only first) |
| Opt-out peering model | Not started | Needs at least one real protocol to autodetect against | Confirm per-protocol and overall toggles, default ON, audited, shown on /edge | Design against BGP first, build once BGP is real |
| 25 protocol questions video (RECORDING-PLAN section E) | Recorded later by the owner; questions marked [V] need confirming | Protocols must be live first | Owner records after protocols are real | Confirm [V] questions once each protocol has real neighbours |
| NetBox first-time/missing-device handling | Open. The sync skill is locked to interfaces + IPs | Other session owns the NetBox card | Decide whether to widen the sync skill beyond interfaces + IPs | Owned by the live-test session; revisit after it hands over |
| One-step Model box | Built in repo or in progress by the other session; not shipped | Ship batch | Say when recording and live testing are over | Other session |
| Chat copy/paste keys | Open | Ship batch | none | Other session |
| Tokenomics dashboards and viz | Open | Ship batch | none | Later |
| Slack for CatClaw | Deferred by owner | Needs Slack app tokens in `.env` | Provide tokens when ready (egress widening already approved) | Wait |
| VS Code and Mobile | Open | Release gate: nothing published without owner approval | Approve any client build | Later |
| DefenseClaw viability | Open (read-only assessment) | none | none | Later |
| Image rebuild as source of truth | Open (REBUILD-NOTES 2, 4, 5) | Ship batch, not during recording | Say when | Rebuild `deploy/catalyst-edge/build.sh`; add FRR image fix at the same time |
| All-green screenshot for `~/Desktop/NetClaw 2.2 Videos/` | Not taken | Everything above | none | After the protocols and cards are green |

## Findings

**frr_lab routing daemons (2026-12-24, read-only diagnosis).** Running in the container: `watchfrr`, `eigrpd`, `staticd`. Not running: `zebra`, `mgmtd`, `bgpd`, `ospfd`, `isisd`. Starting any of them by hand fails with `privs_init: initial cap_set_proc failed: Operation not permitted`. Their privilege set includes `cap_sys_admin`; the container's bounding set (`CapBnd 0xa00035fb`) does not. `eigrpd` and `staticd` do not ask for it, which is why only they survive. Without zebra there is no kernel interface or route state, so even eigrpd cannot do useful work.

Candidate fix on the switch (frr_lab only, not netclaw_edge): `app-resource docker` / `run-opts 1 "--cap-add=SYS_ADMIN"`, which requires `app-hosting stop`, `deactivate`, config, `activate`, `start` for `frr_lab`. IOx may refuse the flag; if so, the fallback is an FRR image built without capability support, via `deploy/frr-lab/build.sh`.

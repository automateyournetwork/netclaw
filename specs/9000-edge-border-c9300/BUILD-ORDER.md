# NetClaw 2.2 Edge Border: build order for the NEXT (fresh) build

Owner decision 2026-12-24: build the network first, prove every protocol green, THEN bring NetClaw up and peer into it. LAB MODE, not PROD MODE.
Each phase has a GATE. Do not start the next phase until the gate passes. One `app-hosting` command at a time, always (IOx has ONE manager).
Never reload. Credentials only from `.env`. Rollback lines for every switch change are in `PROTOCOLS-HANDOFF.md` section 4.

| # | Phase | How | GATE (read-only proof) |
|---|---|---|---|
| 0 | New sandbox, `.env` has `C9K_HOST/USERNAME/PASSWORD` | owner | `catalyst_edge.py preflight` passes; IOx running (`show iox-service`: IOxman Running) |
| 1 | Switch base: PKI, AppGig VLAN 3999 network, egress allow-list | `catalyst_edge_rebuild.py --only preflight`, `pki`, `base` | `show app-hosting list` answers; SSH and RESTCONF work |
| 2 | **FRR router app up** (`frr_lab`): fresh install, vnics for VLANs 3999 + 3901-3903 set at install | build image `deploy/frr-lab/build.sh`; `app-hosting install` (never an upgrade); activate; start | `frr_lab` RUNNING; in it `ps` shows zebra mgmtd bgpd ospfd isisd eigrpd staticd lldpd; `ip -br link` shows eg0 is0 RED BLUE GREEN |
| 3 | **Switch L2/L3 plumbing**: VLANs, SVIs, AppGig trunk add 3901-3903 | `catalyst_edge_routing_lab.py --only trunk` (after vrfs) | `show interfaces trunk` lists 3999,3901-3903; SVIs up/up |
| 4 | **Configure the router fully, all protocols green** | `catalyst_edge_routing_lab.py` (stages lldp, bgp, ospf, eigrp, isis, vrfs, trunk; each checked, then `write memory`) | `--verify` passes: BGP Established, OSPF FULL, EIGRP neighbour, IS-IS L2 UP, OSPF FULL in RED/BLUE/GREEN, LLDP lists frr-lab |
| 4b | **Feature stages point the switch at the Border**: monitoring (order 10: syslog, SNMPv3 traps, NETCONF/RESTCONF/gNMI, LLDP/CDP, NTP only if `C9K_NTP_SERVER`), then QoS and NetFlow stages as they land | apply: `python3 scripts/catalyst_edge_features_lab.py` (`--dry-run` first; `--only NAME`, `--from NAME`); each stage is checked, then `write memory`, and the run stops at the first failed check. Rollback: `--rollback NAME` (applies that stage's `no` lines, verifies absence, saves). SNMP needs `C9K_SNMPV3_AUTH_PASSWORD` / `C9K_SNMPV3_PRIV_PASSWORD` in `.env`; without them SNMP is skipped | `catalyst_edge_features_lab.py --verify` passes (read-only; best-effort trap keywords may show `warn`, never `FAIL`) |
| 5 | **Freeze the network**: save and record evidence | `write memory`; capture `show` outputs into `PROTOCOL-EVIDENCE-*.md` | evidence file committed; nothing red |
| 6 | **Bring NetClaw up** (`netclaw_edge`): image (OpenClaw 2026.12.20), install, settings, ARP, tunnel | `catalyst_edge_rebuild.py --from image` | `/edge/api/state` 401; tunnel connected; Border `openai/gpt-6.3-astra`, members `claude-sonnet-5-5`; one real chat turn passes |
| 7 | **Peer**: Border speakers on, per protocol (BGP AS 65010 to the switch 65020 on 179, OSPF/IS-IS/EIGRP/LLDP per `docs/EDGE-LOCAL-PEERING.md`) | Border env from `risk_init.border_env`; opt-out model (default ON for what the switch runs) | Border shows each protocol's neighbour UP; the switch's `show bgp summary`, `show ip ospf neighbor`, etc. list the Border; `/edge` protocol cards green |
| 8 | Members + dashboards | warmer first-run (CVE, PSIRT first, then pyATS, NetBox) | all four members up; Tests card populated; CVE/PSIRT verdicts real |
| 9 | Federation (owner approves each peer; never Elliot Conner's NetClaw) | owner | `/n2n/status` shows approved peers only |
| 10 | Record | owner | only after 6, 7 and 8 gates are green |

## Rules learned the hard way (do not relearn)
- `frr_lab` is a FRESH install with all four VLAN vnics, never an in-place upgrade; never change vnics and upgrade in the same step.
- IOx stuck? `show iox-service` (IOxman). `no iox`, wait 2 minutes, `iox`. Reload loses the sandbox (it did, twice).
- The AppGig trunk only gets `add 3901-3903`; never remove 3999 (that is the Border's link).
- Border AS is 65010 (`NETCLAW_LOCAL_AS`); `routing.py` defaults to 65001, so it must be set.
- LLDP: FRR to switch works; the switch's own LLDP does not reach the app on this platform, so the Border learns the switch from RESTCONF/SNMP.
- VXLAN is dropped (the IOx kernel has no vxlan).

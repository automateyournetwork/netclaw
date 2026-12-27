# HANDOFF to the agent building the new Border image: protocols, LLDP and the integrations queue

From the protocols session, 2026-12-24 (evening). LAB MODE, not PROD MODE. Nothing here was pushed or published. Everything below under "Repo" is uncommitted in the working tree of branch `9000-edge-border-c9300`. Read `RESUME-PROMPT.md`, `REBUILD-NOTES.md`, `ROADMAP.md` and `PROTOCOL-EVIDENCE-BGP-OSPF.md` in this folder as well.


## 0. UPDATE (end of session): fresh sandbox, replay instead of rebuild

The owner is moving to a **fresh sandbox because app-hosting (IOx) got stuck**. My `frr_lab` image upgrade and a competing `netclaw_edge` upgrade wedged the single IOx manager for over an hour; the owner's `no iox` / `iox` restart cleared it, but IOx went unresponsive again afterwards. Sections 1 and 2 describe the OLD sandbox and are history. What to carry over:

* **`scripts/catalyst_edge_routing_lab.py`** (new, 8 tests pass) replays the whole switch side by direct CLI: stages `lldp, bgp, ospf, eigrp, isis, vrfs, trunk`, each with config, wait, read-only checks, then `write memory` only if the checks pass. `--dry-run` prints everything, `--verify` is read-only. It needs `frr_lab` running first.
* **FRR image** (`deploy/frr-lab`, `build.sh`): capability shim, root daemons, `entry.sh` (veths `eg0`/`is0`, VRFs RED/BLUE/GREEN, LLDP via NetClaw's own Python speaker copied in from `mcp-servers/protocol-mcp/lldp` by `build.sh`), full `frr.conf`. Built to `build/frr-lab-shim/frr-lab.tar` (83 MB); local test with SYS_ADMIN and SYS_CHROOT dropped: 7 FRR daemons plus the speaker start; the LLDP frame was decoded correctly by `lldpd` as an independent check. `lldpd` itself is NOT used: it needs CAP_SYS_CHROOT, which IOx does not grant (inferred from the capability bounding set, not proven).
* **Install order on the new box** (learned the hard way):
  1. Install `frr_lab` with its vnics **already configured for all four VLANs** (3999 plus 3901 to 3903, guest-interface 0 to 3, addresses 172.31.254/1/2/3.3/29), as a fresh `app-hosting install`, not an upgrade.
  2. Create the VLANs and SVIs, then **add the VLANs to the AppGig trunk**: `interface AppGigabitEthernet1/0/1` then `switchport trunk allowed vlan add 3901-3903`. IOx only put 3999 on the trunk; without this the VRF SVIs stay `line protocol down` and OSPF never forms. Always use `add`, never replace the list (3999 carries netclaw_edge).
  3. Then run the routing-lab script.
* **IOx rules**: one `app-hosting` command at a time and wait for it to return; never change vnics and upgrade an image in the same step; never run two agents' app-hosting operations at once; if IOx stops answering for 3 minutes, stop and report instead of queueing more commands. SCP of an 85 MB image takes 3 to 4 minutes; do it while the app runs.
* Not done on the old box and therefore still open: LLDP switch-to-app delivery (platform blocks it; learn the switch from RESTCONF/SNMP), the Border-side peering env (section 6, item 1), and everything in the integrations queue.

## 1. (OLD sandbox) What was live on the box (verified read-only at the time shown)

Switch cat9300 (10.10.20.181; credentials only in git-ignored `.env`) and frr_lab (172.31.254.3). Applied by direct CLI at the owner's instruction, never through NetClaw, and saved with `write memory` (BGP, OSPF, EIGRP, IS-IS, LLDP verified in the startup config; the VRF block was applied last and **was not saved**, see section 4).

| Protocol | Switch config | Result at last check (about 17:00 EST) |
|---|---|---|
| BGP overlay | `router bgp 65020`, router-id 10.255.10.1, neighbours .3 (65100) and .2 (65010) | switch to FRR **Established**, 1 prefix each way. Border (.2) is `Active`: no Border speaker is configured yet |
| OSPF underlay | `router ospf 1`, area 0 on 172.31.254.0/29 and Loopback101 (10.255.11.1) | **FULL** with FRR |
| EIGRP | named mode `router eigrp LAB`, AS 100, Loopback103 (10.255.13.1) | **neighbour up**, own prefix learned, 100 percent ping (verified once after a clean FRR reset) |
| IS-IS | `router isis LAB`, L2 only, wide metrics, Vlan3999 point-to-point, Loopback102 (10.255.12.1) | **L2 adjacency UP**, own prefix learned, 100 percent ping |
| LLDP | `lldp run` (global) | **Partial.** FRR to switch works (the switch listed `frr-lab` on Ap1/0/1). Switch to app does NOT arrive (section 3). The switch listed 0 neighbours at the last check because the test frames had aged out |
| RED / BLUE / GREEN VRFs | `vrf definition`, Vlan3901/3902/3903 (172.31.1/2/3.1/29), Lo2x1 (area 0) and Lo2x2 (areas 1/2/3), `ospf 11/12/13 vrf ...` | Switch side only. **No neighbours yet**: the FRR side needs the new image and the three extra vnics |

Design rule the owner wants: every protocol owns its own prefix and nothing is redistributed. Prefixes: BGP 10.255.10.1/32 and 10.255.100.0/24; OSPF 10.255.11.1 and 10.255.101.1; IS-IS 10.255.12.1 and 10.255.102.1; EIGRP 10.255.13.1 and 10.255.103.1. The shared transit /29 is in all three IGPs.

Dropped by the owner: **VXLAN** (the IOx kernel 6.12.32 has no `vxlan` link type, so no app can be a kernel VTEP).

## 2. UNKNOWN at handoff: the frr_lab image upgrade

I started an in-place upgrade of `frr_lab` (new image with the changes in section 5). The IOx manager is single-threaded and the other agent's `netclaw_edge` upgrade is holding it ("The process for the command is not responding"), so my `app-hosting upgrade` is queued or hung. A background script (scratchpad `frrdeploy2.py`, log `frrdeploy2.out`) may still run `activate` and `start` when IOx answers. **Check before doing anything else:**

1. `show app-hosting list` (is `frr_lab` RUNNING, DEPLOYED or ACTIVATED?) and `show app-hosting detail appid frr_lab` (is the vnic list now eth0 plus VLANs 3901 to 3903?).
2. In frr_lab (`app-hosting connect appid frr_lab session /bin/sh`): `ps` should show zebra, mgmtd, bgpd, ospfd, isisd, eigrpd, staticd and `lldpd`; `ip -br link` should show `eg0`, `is0`, `RED`, `BLUE`, `GREEN`.
3. The IS-IS neighbour's system-id changed during the session, so the FRR container was re-created at least once.

If the new image is not in place, the lab still has all four protocols running on the **previous** image; the veth interfaces (`eg0`, `is0`) used by EIGRP/IS-IS exist only until that container restarts.

## 3. Findings you must know

| Finding | Detail |
|---|---|
| FRR needs `cap_sys_admin`, IOx will not grant it | `app-resource docker` `run-opts "--cap-add=SYS_ADMIN"` is refused at activate ("System cap sys_admin ... not User configurable"). Fix in the image: `deploy/frr-lab/capshim.c` (LD_PRELOAD that makes `cap_set_proc` a no-op) plus daemons run as root (`-u root -g root` in `daemons`) and root added to `frrvty` and `frr` groups. Tested locally with SYS_ADMIN dropped: all 7 daemons start |
| `eigrpd` only advertises an interface's first address | A secondary address on `lo` is ignored. The EIGRP prefix lives on a veth (`eg0`). Set `eigrp router-id` explicitly, and after config changes do `no router eigrp 100` then re-add it: eigrpd showed duplicate successors and a stale route until it was reset |
| FRR kernel support | `veth`, `bridge`, `macvlan`, `vrf` work; `vxlan` and `dummy` do not |
| LLDP asymmetry | Frames from the app reach the switch (it learns the neighbour). The switch's own LLDP (01:80:c2:00:00:0e) never reaches the app in a 70 s capture, although Cisco multicast (PVST, CDP-family) does. So the Border cannot learn the switch by listening. Learn it from the switch: RESTCONF `Cisco-IOS-XE-lldp-oper`, SNMP LLDP-MIB, or `show lldp neighbors detail` |
| IOx has one manager | Two agents running `app-hosting` at once queue and hang each other (about 15 minutes seen). Coordinate; do not issue app commands while another upgrade runs |
| Image push speed | SCP is about 0.5 MB/s: an 85 MB image takes 3 to 4 minutes, then the in-place `app-hosting upgrade` |
| AS plan | switch 65020, FRR 65100, Border **65010**. `routing.py` `ident_from_env` defaults `NETCLAW_LOCAL_AS` to **65001**: set it to 65010 in the Border env |
| Border dials the switch | IOS cannot dial the Border's 1179, so the Border initiates to the switch on 179. Border link IP 172.31.254.2 (eth1) |

## 4. Things still to do on the switch (owner has approved the direction; LAB MODE, no reload)

* **Save the VRF block**: it was applied and is running but `write memory` has not been run since. Run it after checking `show ip route vrf RED`, etc.
* After the new frr_lab image is in: verify OSPF in all three VRFs (`show ip ospf 11 neighbor`, 12, 13), expect inter-area routes on FRR (switch is an ABR for areas 1, 2, 3).
* LLDP: `show lldp neighbors` should list `frr-lab` (from `lldpd` in the image) and, once the Border speaker runs, `netclaw-edge`.
* Rollback lines: `no router bgp 65020`, `no router ospf 1`, `no router eigrp LAB`, `no router isis LAB`, `no router ospf 11 vrf RED` (12 BLUE, 13 GREEN), `no vrf definition RED|BLUE|GREEN`, `no interface Vlan3901..3903`, `no interface Loopback100..103,2011..2032`, `no lldp run`.

## 5. Repo changes (uncommitted)

| Path | What |
|---|---|
| `deploy/frr-lab/Dockerfile`, `capshim.c`, `daemons`, `entry.sh`, `frr.conf` | Capability shim, root daemons, `lldpd` and `iproute2`, start-up script (creates `eg0`, `is0`, RED/BLUE/GREEN VRFs with their veths, enslaves eth1 to eth3, starts `lldpd`), full per-protocol `frr.conf`. Built to `build/frr-lab-shim/frr-lab.tar` and tested locally on amd64 |
| `mcp-servers/protocol-mcp/lldp/` (`pdu.py`, `transport.py`, `speaker.py`, `tools.py`, `__main__.py`) and `tests/test_lldp.py` | New LLDP (802.1AB) speaker. Advertises the Border and records neighbours, TTL ageing, shutdown PDU. MCP tools `lldp_get_neighbors`, `lldp_get_status`, started from `NETCLAW_LLDP`. **5 tests pass** (no sockets) |
| `mcp-servers/protocol-mcp/server.py` | Registers the LLDP tools (same pattern as IS-IS). Syntax-checked only |
| `mcp-servers/catalyst-edge-mcp/tool_trace.py` and `tests/catalyst_edge/test_tool_trace.py` | New. Parses OpenClaw trajectory export into tool and member calls, footer line, per-user trace store, redacted HTML page. **6 tests pass**. **Not wired into `chat_app.py` yet** (section 6) |
| `deploy/frr-lab/switch-routing.cfg` (modified earlier), `specs/9000-edge-border-c9300/ROADMAP.md`, `PROTOCOL-EVIDENCE-BGP-OSPF.md`, this file | Docs. The roadmap has the protocol and VRF rows |

Test venv with pytest for protocol-mcp and catalyst_edge: the session scratchpad `venv` may be gone; `python3.12 -m venv` plus `pip install pytest starlette httpx` recreates it. Run: `NETCLAW_DATA=/tmp/nc-test-data <venv>/bin/python -m pytest tests/catalyst_edge -q` (not re-run in full by me after my additions; the 596 baseline is from the previous session).

## 6. Queue for the Border build (owner's order: fixes, LLDP, then NetClaw integrations)

1. **Border-side peering config** in `risk_init.border_env` (the other session's file, I did not touch it): `NETCLAW_LOCAL_AS=65010`, BGP/OSPF/IS-IS/EIGRP neighbour settings per `docs/EDGE-LOCAL-PEERING.md`, and the LLDP speaker: `NETCLAW_LLDP='{"interface":"eth1","port_id":"eth1","sys_name":"netclaw-edge","mgmt_ipv4":"172.31.254.2","tx_interval":30}'`. The Border env is regenerated at every start, so this needs a Border restart (owner: restarting the Border is fine right now). The container needs CAP_NET_RAW (IS-IS already does).
2. **Opt-out peering model**: default ON for every protocol autodetected on the switch (per protocol and overall switch, visible on /edge, audited, reversible; switch-side changes go through the change engine). Not started.
3. **/edge cards** for each protocol: neighbours, RIB, FIB (and RIB/FIB agreement), default routes, protocol database (OSPF LSDB per area, IS-IS LSDB, EIGRP topology, BGP table), timers/config, health findings (including a prefix learned by two protocols), per-VRF view (RED/BLUE/GREEN with area data), LLDP table and a NetClaw to switch to FRR line. Data sources: `show` commands, RESTCONF oper models, SNMP MIBs (BGP4, OSPF, CISCO-EIGRP, ISIS, IP-FORWARD, CISCO-VRF, MPLS-L3VPN-STD, LLDP), gNMI, and the Border speakers' neighbour views. Existing code to extend: `protocols.py`, `routing.py`, `routing_internal.py`, `neighbour_view.py`, `edge_cards.py`, `hud_page.py` (`#protos` container, card layout code near `LAY`).
4. **/edge layout**: sections and dividers, whole sections movable in free mode, locked/non-dynamic mode keeps groups; maximize, collapse, minimize, normal and original-size controls on every card. Not started.
5. **/edge/viz**: neighbour graph and per-protocol views for the same data (`ui/netclaw-visual/src/viz-edge`, `viz_app.py`). Not started.
6. **/chat**: (a) preload header context (the `_posture_header` in `chat_app.py` for new conversations) must list the APIs and tools for these protocols (protocol-mcp tools incl. `lldp_get_*`, RESTCONF/SNMP/gNMI paths, the VRF names and AS plan). (b) Wire `tool_trace`: before and after `gw.complete`, call `tool_trace.export(env, task["gatewayKey"])`, keep the new calls, add a `TraceStore` entry, append `tool_trace.footer(...)` to the answer text, add `toolCalls` to the JSON, and add `GET /api/chat/trace/{id}` returning `tool_trace.page(...)` behind `guard`. The footer is a plain markdown link, so it works in any chat renderer. The trajectory export format was not observable from here; `extract_calls` is tolerant but **must be checked against a real `openclaw sessions export-trajectory --session-key K --json` output**.
7. **One-step Model box** (owner asked again: "make this easy"): provider list, write-only key field, model list, Test then Apply in one step in LAB MODE with privilege 15, audited, previous setting kept for one-click revert, egress-host hint, key only in `secrets/model.env` (0600), Border and members set separately; production keeps the approval flow. The destructive banner and propose/approve/type-exactly flow are still what the box shows. Files: `model_config.py`, `hud_page.py` (the other session's).
8. Remaining items in `ROADMAP.md` (NetBox first-time handling, Slack deferred, tokenomics, VS Code and Mobile, DefenseClaw, image as source of truth, all-green screenshot).

## 7. Rules that stay in force

NetClaw never runs reload, write erase, format or delete /force; never reload DevNet sandbox switches; say "LAB MODE, not PROD MODE". Credentials only from `.env` (0600, git-ignored); never print secrets, the tunnel secret or the daemon API key. Never touch other apps on the switch or uninstall `netclaw_edge`. No push, publish or upload without the owner's approval; never run or chase CI. The Itential Workshop Platform is off-limits; do not federate with Elliot Conner's NetClaw. After any switch change: neighbours checked, `https://10.10.20.182:8443/edge/api/state` still answers 401, tunnel connected. Helper scripts used by me were in the session scratchpad (`swq.py` runs show commands through `scripts/catalyst_edge.py` `Cli`; `frrq.py` runs commands in frr_lab via `app-hosting connect`) and may be gone; they are small and easy to recreate from `scripts/catalyst_edge.py`.

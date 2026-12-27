# Prompt: dedicated PROTOCOLS + ROADMAP session (spec 9000, CatClaw / NetClaw 2.2)

Paste everything in the fenced block into a NEW Claude Code session in /Users/john.capobianco/netclaw (branch 9000-edge-border-c9300).

```
Dedicated session: ROUTING PROTOCOLS and the ROADMAP for spec 9000 (NetClaw Edge Border on a Catalyst 9300, "CatClaw", NetClaw 2.2).
Repo /Users/john.capobianco/netclaw, branch 9000-edge-border-c9300.

READ FIRST, in order: specs/9000-edge-border-c9300/RESUME-PROMPT.md (rules, AS plan, goals), specs/9000-edge-border-c9300/REBUILD-NOTES.md,
docs/EDGE-LOCAL-PEERING.md, deploy/frr-lab/frr.conf + switch-routing.cfg, mcp-servers/catalyst-edge-mcp/{protocols,routing,routing_internal,neighbour_view,routing_compare,change_engine}.py.
Then `git status` and `git log -3`. Do not ask me to repeat anything in those files.

ANOTHER SESSION IS LIVE-TESTING THE APP RIGHT NOW (models, CVE/PSIRT/pyATS/NetBox cards, an OpenClaw upgrade). To avoid collisions:
- Do NOT restart netclaw_edge, the RISK supervisor, the tunnel, or any member, and do not run catalyst_edge_rebuild.py or the overlay/ship script. Ask me first.
- Do NOT edit these files (the other session owns them): deploy/catalyst-edge/risk_warm.py, risk_init.py, mcp-servers/catalyst-edge-mcp/{edge_app,member_delegate,model_config,hud_page,edge_cards}.py, anything under pyats_tests/.
- You MAY: add NEW files, edit protocols.py / routing*.py / neighbour_view.py, FRR and switch configs, tests, docs, and new viz modules (ask before touching hud_page.py or viz sources shared with the other session).
- Code you write ships later, in one batch, when I say so. Verify with: NETCLAW_DATA=/tmp/nc-test-data <venv>/bin/python -m pytest tests/catalyst_edge -q  (596 pass at handoff).

STATE AT HANDOFF (2026-12-24, ~16:00 EST) - verified read-only:
- Switch cat9300 (10.10.20.181, creds only in git-ignored .env): NO routing process. `show ip protocols summary` = static, connected only. `show ip bgp summary` = "BGP not active". Vlan3999 = 172.31.254.1/29 (the AppGig link to both apps).
- frr_lab app RUNNING at 172.31.254.3. Its /etc/frr/frr.conf already has the right AS plan (FRR 65100; neighbours 172.31.254.1 remote-as 65020, 172.31.254.2 remote-as 65010).
  BUT only zebra, eigrpd and staticd are alive. bgpd, ospfd, isisd are `=yes` in /etc/frr/daemons and not running: FIND OUT WHY FIRST (read-only: watchfrr logs, `vtysh -c "show daemons"`, container logs).
  Reach it with: app-hosting connect appid frr_lab session /bin/sh   (helper pattern: scripts/catalyst_edge.py Cli; see scratchpad frrq.py idea: send `app-hosting connect ... session /bin/sh`, then `vtysh -c ...`).
- AS plan: switch 65020, FRR 65100, NetClaw Border 65010. IOS cannot dial the Border's 1179, so the Border dials the switch on 179. Border link IP 172.31.254.2 (eth1), router-id from env.
- Border speakers read-only by design (docs/EDGE-LOCAL-PEERING.md): BGP, OSPFv2, IS-IS, EIGRP in mcp-servers/protocol-mcp. Border env is regenerated at each start from risk_init.border_env, so Border-side peering config needs a Border restart (ask me).
- NO LLDP speaker exists anywhere in protocol-mcp. Topology I want: FRR <-> switch <-> NetClaw (two LLDP adjacencies at the switch). Switch: `lldp run`; check what the AppGig/vnic path actually passes (LLDP is link-local; verify frames reach the containers before promising it). Likely needs a new AF_PACKET 0x88cc speaker modelled on the IS-IS one, plus lldpd or equivalent in frr_lab (image rebuild: deploy/frr-lab/build.sh).

GOALS (owner, unchanged):
1. REAL routing first: BGP overlay + OSPF underlay, then EIGRP, IS-IS, VXLAN, then LLDP as a protocol next to BGP and OSPF. LAB MODE, no reload, approved by the owner, one protocol at a time.
   Pattern per protocol: propose -> approve -> apply through the change engine (/edge/api/change/*; a signed-in approver does approve/apply), verify REAL neighbours on the switch AND in /edge, `write memory`, confirm the app still answers 401 and the tunnel is connected, then build the /edge cards (several per protocol where useful: neighbours, routes/RIB, timers/database, findings) and the /edge/viz additions, with tests. Hold UI changes for the ship batch.
2. NetClaw peers with its parent BY DEFAULT, OPT-OUT: for every protocol discovered on the device the Border assumes it should peer/neighbour/monitor/operate it, unless the operator opts out (per protocol AND overall), visible on /edge, audited, reversible. Autodetect first (read the switch's running protocols), then peer; switch-side changes go through the change engine; nothing discovered = nothing peered.
3. Sync NetClaw with each protocol in every way available: neighbour view, internal view, twin/mirror, cards, viz, heartbeat, events, NetBox where it makes sense.

ROADMAP DELIVERABLE (write it, then keep it current): specs/9000-edge-border-c9300/ROADMAP.md with a table: item | status | blocker | owner decision needed | next step. Cover at least:
protocols (BGP, OSPF, EIGRP, IS-IS, VXLAN, LLDP), opt-out peering model, the 25 protocol questions video (RECORDING-PLAN section E), NetBox first-time/missing-device handling (sync skill is locked to interfaces+IPs), the one-step Model box, chat copy/paste keys, tokenomics dashboards and viz, Slack for CatClaw (deferred), VS Code and Mobile, DefenseClaw viability, image rebuild as source of truth, and the all-green screenshot for ~/Desktop/NetClaw 2.2 Videos/.

RULES THAT STAY IN FORCE:
- NetClaw never runs reload, write erase, format, or delete /force. Never reload DevNet sandbox switches. Say "LAB MODE, not PROD MODE".
- Credentials only from .env (0600, git-ignored); never print secrets, tunnel secret or daemon API key. Never read an exit code through a pipe.
- Never touch other apps on the switch; never uninstall netclaw_edge. Egress allow-list changes are deliberate and need my OK.
- No push, publish or upload without asking. Never run or chase CI. Itential Workshop Platform is off-limits; do not federate with Elliot Conner's NetClaw.
- After ANY change on the switch: show ip bgp/ospf/etc. neighbours, app still 401 on https://10.10.20.182:8443/edge/api/state, tunnel connected. Roll back at the first sign of disruption.

Drive to done, show progress in tables ("what is happening now / next"), start with the read-only FRR daemon diagnosis and report before any switch change.
```

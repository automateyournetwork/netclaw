# CatClaw build agent handoff: IOS XE endpoint explorer (owner request 2026-12-30)

Status: QUEUED as BUILD-ORDER phase 11. Starts only after the rebuild (phases 0-9) is green. Separate CatClaw feature: do not change the running Nexus lab, Gateway or release branch. Work in an isolated worktree via the Spec Kit flow; check branches and uncommitted work first.

Goal: CatClaw answers "Where is this endpoint, what did the switch actually learn, and what changed?" directly from the Catalyst switch, bringing the useful parts of NexusClaw's endpoint experience back to CatClaw.

Reference (read without switching branches): `git show 9001-nexusclaw:mcp-servers/catalyst-edge-mcp/nxos/static/fabric.js` (PR 595). Paths are relative to `mcp-servers/catalyst-edge-mcp/` unless noted.

| Inspect first | Reuse or adapt |
|---|---|
| nxos/collector.py, nxos/parse.py, nxos/fabric.py | mac, arp and l2 datasets, source coverage, freshness, endpoint joins. IOS XE grammar and outputs. Carry VRF and VLAN keys through every join (overlapping address space). |
| nxos/static/fabric.js | "Dynamic MAC table", "ARP", linkLookup, endpoint detail dialog. Reuse interaction and evidence links in native CatClaw cards. |
| nxos/answer.py, paths.py, insights.py | Local lookup, path evidence, ARP comparison, interpretation and limits. Never assume every endpoint has an EVPN route. |
| diag.py | Has parse_arp, parse_mac_table and scoped route/CEF/ARP/IPv6 ND/MAC lookups (single-target). Add bounded table readers without breaking callers. |
| ext_portfacts.py, ext_l2stability.py, ext_vrf.py, ext_cdp.py, ext_protocols.py | Reuse read-only collection, per-port MAC counts, switchport/trunk and VRF evidence, move indicators, CDP/LLDP. Share each read across consumers. Keep the count-only port contract. |
| card_ext.py, cardkit.py, edge_cards.py, hud_page.py, explain_cards.py, chat_app.py, viz_app.py | Register and wire cards, evidence, safe local answers, bounded views, permissions. Follow an existing extension from collector to rendering and kit. |
| ui/netclaw-visual/src/viz-edge/ (nexus.js, nexus-layers.js, faceplate.js, portlayers.js, ext.js, extdata.js) | Catalyst endpoint selection and port highlighting in the existing viz. Rebuild shipped assets. |
| tests/catalyst_edge/, tests/nexus_edge/ | Follow test_card_ext.py, diagnostic tests, test_fabric_contract.py, test_operations.py, test_operator_boundary.py. |

## Deliverables

1. Searchable Dynamic MAC and ARP cards, IPv6 ND where supported, linked endpoint explorer. Show VRF, VLAN, IP, MAC, interface or port-channel, entry type, age/state, sample time. Filters, sort, pagination, total and displayed counts. Dotted, dashed and colon MAC lookups. Never present incomplete, static, multicast, gateway, CPU or unresolved entries as a learned host.
2. Row click traces IP -> scoped ARP/ND -> MAC and VLAN -> egress port or bundle -> access/trunk status and learned neighbour -> interface oper state, errors, STP state. Reverse trace from port, VLAN or MAC. Keep all candidates on ambiguity. A forwarding port, trunk or remote VTEP alone cannot prove physical attachment. Distinguish the switch's gateway from an endpoint.
3. Audit other useful Nexus features missing on Catalyst: VLAN and SVI view, VLAN-to-port membership, EtherChannel and member health, per-VRF routes with longest-prefix match and next hop, MAC movement and duplicate-IP evidence, local vs remote EVPN endpoints only when supported. Capability detection; mark what is already covered. DHCP snooping, device tracking, 802.1X, port security only if authorized and available. Preserve existing QoS, capture, flow, redundancy, diagnostics and member views.
4. Each card: Why/Evidence action and Ask action with a scoped local answer. Exercise: "What port did this MAC come from?", "Is this IP on an access port or behind a trunk?", "What moved since the last sample?", "Which addresses are unresolved?", "Why are these tables different?". Keyboard-accessible and mobile visualization of the selected endpoint chain. View changes local; preserve search, focus and scroll through polling. Never require remote inference.
5. Only authenticated, bounded, read-only IOS XE data from the approved Catalyst; verify command syntax live first; collector permissions read-only; respect data isolation and admin visibility. Never send raw client identifiers or tables to a model, federation, logs or public artifacts by default. No new generic CLI, device writes, endpoint scanning, tests in the UI or mock runtime values. Distinguish successful empty, stale, partial, unsupported, failed reads. Label retained history. Never infer a move from disappearing data or from comparing different VRFs or VLANs.
6. Tests: same IP in multiple VRFs, repeated MAC across VLANs, bundles, trunk vs access, down ports, partial evidence, rejected command, expiry, input escaping, permissions, truncation, large tables; offline parsing with sanitized fixtures. Acceptance: live Catalyst results compared with the underlying switch reads, authenticated desktop and phone click-through, chat answers, the packaged kit. Report unavailable hardware features explicitly. Per-feature evidence matrix, operator docs, reviewable diff, verified timings, redacted screenshots. Publication, device changes and unapproved deployments need explicit authorization.

# Endpoint explorer: per-feature evidence matrix (2026-12-30, worktree branch 9003-catclaw-endpoint-explorer)

Status key: DONE = built, offline-tested and (where noted) read live. OPEN = not built yet. The card was later deployed to the live lab Border on 2026-12-30 with the owner's approval (see verification in docs/releases/2.2.9.md).

| # | Feature (handoff item) | Status | Evidence |
|---|---|---|---|
| 1 | Dynamic MAC, ARP and IPv6 neighbour tables, search (dotted, dashed, colon, partial MAC), filters, sort, pagination, total/matched/shown counts | DONE (card + routes) | tests/catalyst_edge/test_endpoints.py, test_endpoint_card.py (35 tests). Live read of the C9300: MAC 26 rows (switch says 26), ARP 7 rows (switch says 7), IPv6 neighbours empty (reported `empty`, not `unsupported`) |
| 1b | Incomplete, static, multicast, gateway, CPU, unresolved rows are never shown as learned hosts | DONE | kinds host/gateway/unresolved/static/arp_only/multicast/invalid/routed; tested; live: the two stale ARP rows (FRR removed) show as `arp_only`, the switch SVI as `gateway` |
| 2 | Click trace IP to ARP/ND to MAC+VLAN to port/bundle to access/trunk and neighbour; reverse from MAC, port, VLAN; ambiguity keeps all candidates; gateway distinct from endpoint | DONE for access/trunk/bundle/neighbour and port mode. OPEN: interface errors and STP state per port | verdicts access_direct, access_shared, behind_trunk/bundle/neighbour, ambiguous, no_l2_entry, switch; live: AppGig trunk port gives behind_trunk |
| 2b | VRF and VLAN carried through every join; same IP in two VRFs, same MAC in two VLANs | DONE | tests `same_ip_in_two_vrfs`, `same_mac_in_two_vlans`; live VRFs read from `show vrf` (default + Mgmt-vrf) |
| 3 | Audit of other Nexus features: VLAN/SVI view, VLAN-to-port membership, EtherChannel health, per-VRF routes with longest-prefix match, MAC move and duplicate-IP evidence, EVPN | PARTIAL. DONE: MAC move, duplicate-IP evidence, EtherChannel membership as evidence. OPEN: VLAN/SVI view, VLAN-to-port page, per-VRF LPM routes, DHCP snooping / device tracking / 802.1X correlation (live: snooping table present and empty, device-tracking empty), EVPN capability check | CatClaw already has the VRF card, STP tree, port facts, QoS, capture, NetFlow, redundancy and diagnostics: all untouched |
| 4 | Why/Evidence and Ask actions; the five questions; local only; keyboard accessible; keeps search, focus and scroll through polling | DONE for card + local answers (`Ask`, `Evidence`). OPEN: chat window routing, phone layout check, endpoint-chain visualization | tests cover all five questions; inputs and scroll are kept by the existing card redraw guard; the card route carries counts only |
| 5 | Read-only, authenticated, bounded; no raw identifiers to a model, federation, logs; no generic CLI or writes; empty/stale/partial/unsupported/failed distinct | DONE | every command passes `policy.check_show`; rows only on session-guarded no-store routes; shared card route and posture cache hold counts only (tested); input whitelisted and bounded (tested) |
| 5b | Move needs same VLAN+MAC on a different port; disappearance is not a move; retained history labelled | DONE | tests `disappearing_or_other_vlan_is_not_a_move`, `one_sample_or_failed_read` |
| 6 | Test matrix: multi-VRF IP, repeated MAC, bundles, trunk vs access, down ports, partial evidence, rejected command, expiry, input escaping, permissions, truncation, large tables | DONE offline. OPEN: ARP expiry age edge, desktop and phone click-through, chat answers, packaged kit, redacted screenshots, timings on the box | whole catalyst_edge suite 1695 passed |

## Verified timings (from a laptop over the lab VPN, cold cache, every read through one console session)
- First `collect`: about 68 s (17 sequential reads, many shared with other cards). On the box the reads are local to the app; the real number must be measured after deployment.
- Warm (inside the 20 s share window): effectively instant.

## Honest limits
- Deployed on 2026-12-30 (read-only card). Timings on the box: cold 3.3 s, warm 0.3 s. The statements below this line about the table were written before deployment.
- Lab switch has no endpoints besides the Border, so DHCP-snooping, device-tracking and 802.1X correlation could not be exercised with real rows.
- The VLAN/SVI, per-VRF routing and viz pieces are not built yet.

## Live read-only parser check (2026-12-31, lab C9300, `show` commands only through the same `policy.check_show` gate)
Raw row counts were compared with parsed counts. No addresses are recorded here.

| Parser | Raw rows | Parsed |
|---|---|---|
| `show vlan brief` | 12 | 12 |
| `show ip interface brief` (Vlan interfaces) | 2 | 2 |
| `show spanning-tree` (port rows) | 2 | 2 |
| `show interfaces counters errors` | 1 port with a non-zero counter | 1 |
| `show ip route vrf Mgmt-vrf <addr>` | connected route | found, source connected, 1 next hop |
| `show ip route <addr>` not in the table | not found | found = false |

Limits of this check: the lab has only two SVIs and two spanning-tree ports, none blocking or learning, so non-forwarding spanning-tree states and wrapped VLAN port lists were not exercised live (they are covered by fixtures only). Row counts were checked, not every field value. IPv6 route lookup was not run.

## Combined build proof (reported by Codex, 2026-12-31)
The exact git merge of `9001-nexusclaw` at 1150b25e with this branch at 4feaf762 compiled, passed the Canvas size budget and passed all 82 viz-edge tests, using matching installed dependencies in a private scratch directory. That result is Codex's, not re-run here.

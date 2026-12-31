# Tasks

- [x] T1 Pure logic: parse, join, classify, trace, moves, Ask and Evidence (`endpoints.py`)
- [x] T2 Card and four guarded routes; counts-only card route
- [x] T3 Offline tests, including repeated MAC, same IP in two VRFs, trunk versus bundle, partial and rejected reads, input escaping
- [x] T4 Live read on the lab switch and deployment to the Border (2026-12-30)
- [x] T5 90 s federation re-advertise, skipping Nexus-covered peers, with tests
- [x] T6 Build hygiene check ignores `secret(...)` calls
- [x] T7 Operator guide `docs/EDGE-ENDPOINTS.md`
- [x] T8 Retrospective spec artifacts (this directory), released as source 2.2.9 / NetClaw 2.3
- [x] T9 VLAN/SVI view and VLAN-to-port membership (`/edge/api/endpoints/vlans`; parsers tested on documented layouts, NOT yet compared with live output)
- [x] T10 Per-VRF route lookup: runs the switch's own `show ip[v6] route [vrf X] <addr>` and reports its answer (`/edge/api/endpoints/route`); the explorer does not compute longest-prefix match itself. Not yet compared with live output
- [x] T11 Interface error counters and spanning-tree role/state shown in the trace port facts and a VLAN step in each chain. Not yet compared with live output
- [ ] T12 Endpoint chain in the visualisation (rebuild `deploy/catalyst-edge/viz-dist`). Deferred: the bundles are generated, and the #595 branch also changes build outputs, so a rebuild here would conflict
- [ ] T13 Chat-window routing for the five questions
- [ ] T14 DHCP snooping, device tracking and 802.1X correlation. Blocked: the lab switch has no endpoints besides the Border (snooping and device-tracking tables are present and empty), so it cannot be verified
- [ ] T15 Desktop and phone click-through, redacted screenshots, packaged kit

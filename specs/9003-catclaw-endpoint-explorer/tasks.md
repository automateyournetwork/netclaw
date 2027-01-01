# Tasks

- [x] T1 Pure logic: parse, join, classify, trace, moves, Ask and Evidence (`endpoints.py`)
- [x] T2 Card and four guarded routes; counts-only card route
- [x] T3 Offline tests, including repeated MAC, same IP in two VRFs, trunk versus bundle, partial and rejected reads, input escaping
- [x] T4 Live read on the lab switch and deployment to the Border (2026-12-30)
- [x] T5 90 s federation re-advertise, skipping Nexus-covered peers, with tests
- [x] T6 Build hygiene check ignores `secret(...)` calls
- [x] T7 Operator guide `docs/EDGE-ENDPOINTS.md`
- [x] T8 Retrospective spec artifacts (this directory), released as source 2.2.9 / NetClaw 2.3
- [x] T9 VLAN/SVI view and VLAN-to-port membership (`/edge/api/endpoints/vlans`; parsers tested on documented layouts, compared with live output on 2026-12-31, see EVIDENCE.md)
- [x] T10 Per-VRF route lookup: runs the switch's own `show ip[v6] route [vrf X] <addr>` and reports its answer (`/edge/api/endpoints/route`); the explorer does not compute longest-prefix match itself. Compared with live output on 2026-12-31, see EVIDENCE.md
- [x] T11 Interface error counters and spanning-tree role/state shown in the trace port facts and a VLAN step in each chain. Compared with live output on 2026-12-31, see EVIDENCE.md
- [x] T12 (source) Endpoint chain card in the viz page (`endpointchain.js`, card `c-endpoints`): follows one typed IP or MAC through the existing signed-in `/edge/api/endpoints/trace` route, rendered with textContent only, no new API, nothing stored. Node tests cover input validation, the unavailable/empty/ok distinction and hostile text. The generated `deploy/catalyst-edge/viz-dist` bundle is NOT rebuilt or committed; rebuild once with #595 merged
- [x] T13 Chat routing: an endpoint question in the CatClaw chat is answered from the switch's own tables (`Runtime.endpoint_local`, called by the chat; chat_app.py itself stays free of device code, gate `endpoints.is_endpoint_question`), never sent to the model; anything else goes to the agent as before. Tested through the real chat route
- [x] T14 DHCP snooping, device tracking and 802.1X / MAB views (`/edge/api/endpoints/access`, card button, port facts). Live read-only check on the lab C9300 proved the empty states (snooping disabled, 0 bindings, empty device-tracking, no sessions); populated rows are proven on sample output only because the lab has no attached clients
- [x] T15a Kit verified in isolation (2026-12-31, built outside the repo with `catclaw_kit.py --no-hud`, 1493 files): checksums verify, it contains the explorer sources, and no secret-named file entered. The HUD part of the kit (needs `npm ci`, network) was NOT built here.
- [ ] T15b Desktop and phone click-through and redacted screenshots. Open: needs the new build on the Border and a person on a desktop and a phone. No screenshots were made: there are no stored real lab captures with a known observation time, and the UI must not be shown with mock values

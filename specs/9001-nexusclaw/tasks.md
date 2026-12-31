# Spec 9001 implementation and qualification tasks

Each checked item requires a recorded observation or passing test. Live, fixture and unqualified results remain distinct. Paths that start with `nxos/` are relative to `mcp-servers/catalyst-edge-mcp/`.

## Phase 1 · Setup

- [x] T001 Verify the on-switch preview cleanup, preserve the lab record and check `tests/nexus_edge/test_operator_boundary.py`.
- [x] T002 Confirm independent CI discovery in `tests/contract-suites.json` and check repository ignore rules.

## Phase 2 · Foundations

- [x] T003 [P] Inventory core and extended CatClaw capabilities in `specs/9001-nexusclaw/parity.md`.
- [x] T004 [P] Build independent fixtures and builder-only fault grading in `tests/nexus_edge/`. Exclude test artifacts from both images.
- [x] T005 Add authority and freshness regressions in `tests/nexus_edge/` for missing, conflicting, ambiguous and stale samples.

## Phase 3 · US1 · Local operation

**Goal** A signed-in operator can reason from current measurements on either leaf. **Independent check** Exercise two accounts, two leaves, both display widths and a repeated tenant IP.

- [x] T006 [US1] Scope login, layout and chat context to a device and account in `edge_app_main.py`, `nxos/app.py` and `nxos/static/`.
- [x] T007 [US1] Add movable, resizable, lockable and recoverable card layouts with keyboard and narrow-screen support in `nxos/static/fabric.js` and `fabric.css`.
- [x] T008 [P] [US1] Correct VRF, vPC and FHRP identity handling in `nxos/parse.py`, `peer.py`, `insights.py` and the endpoint lookup.
- [x] T009 [US1] Add bounded NX-OS hardware, identity, clock, QoS, Layer 2, control-plane and resource evidence in `nxos/collector.py`, `parse.py` and `fabric.py`.
- [x] T010 [US1] Expose operational cards, diagnostics, trends and a filterable evidence timeline in `nxos/app.py` and `nxos/static/`.
- [x] T011 [P] [US1] Extend the live Nexus visualization with measured topology, STP and event or resource history in `ui/netclaw-visual/src/viz-edge/`.
- [x] T012 [US1] Add evidence-based route, endpoint, comparison and follow-up answers in `nxos/answer.py` and `nxos/federation.py`.
- [x] T013 [US1] Test and adapt safe existing client discovery and read contracts in `chat_app.py`, `vscode_profile.py` and `tests/nexus_edge/`. Document remaining native gaps.

## Phase 4 · US2 · Shared troubleshooting

**Goal** Existing agents detect and report supported incidents without a receiver. **Independent check** Isolated two-agent fault, lost evidence, repeat, recovery and denied delivery.

- [x] T014 [US2] Exercise uncertainty, deduplication, expiry and corroboration in `tests/nexus_edge/test_watch.py`.
- [x] T015 [US2] Implement durable, per-entity incident transitions and bounded follow-up reads in `nxos/watch.py` and `deploy/catalyst-edge/nexus/report.py`.
- [x] T016 [US2] Add per-recipient health publication, version-matched acknowledgements and denial tests in `mcp-servers/protocol-mcp/bgp/federation/` and `tests/nexus_edge/`.
- [x] T017 [US2] Show evidence, impact, recovery and actual parent delivery in existing dashboard, agents and chat surfaces in `nxos/`.
- [x] T018 [US2] Exercise isolated peers and record bounded fault, uncertainty and recovery evidence in `specs/9001-nexusclaw/verification.md`.

## Phase 5 · US3 · Specialists and changes

**Goal** Preserve least privilege and review. **Independent check** Test fresh, failed and revoked member responses and all approved resource transitions.

- [x] T019 [US3] Verify specialist contracts, invalidation and interpretations in `nxos/federation.py`, `deploy/catalyst-edge/nexus/` and `tests/nexus_edge/`.
- [x] T020 [P] [US3] Re-run bounded change, policy and denial checks in `tests/nexus_edge/test_nx_changes.py`. Verify the permitted loopback result against the existing pre-change and restored state.
- [x] T021 [US3] Verify both sets of members, trust, feed receipts, on-demand reads and access boundaries in `specs/9001-nexusclaw/verification.md`.

## Phase 6 · US4 · Reproducible installation and proof

**Goal** Assemble, deploy, inspect and document the release. **Independent check** Verify the clean package and both lab instances against external observations.

- [x] T022 [US4] Align `VERSION`, runtime version, browser assets, catalog, skill and environment references for 2.2.8. Validate catalog and registrations.
- [x] T023 [US4] Implement a pinned-source kit, manifest, permission and preflight checks in `scripts/catalyst-edge/` and `deploy/catalyst-edge/nexus/`. Verify both image contents.
- [x] T024 [US4] Update the two approved on-switch software installations one at a time. Record rollback, sessions, parent receipts, peers and fabric health in `specs/9001-nexusclaw/verification.md`.
- [x] T025 [US4] Run the 100 network checks, 100 ordinary question assessments and 100 offline fault checks with builder-only tooling under `tests/nexus_edge/` and private captures. Preserve failures.
- [x] T026 [US4] Update `README.md`, `docs/nexusclaw/README.md`, `docs/releases/2.2.8.md`, `CHANGELOG.md` and the MCP guide.
- [x] T027 [P] [US4] Prepare and validate the article and LinkedIn and short posts under `modern_website/content/`. Keep them in draft.

## Phase 7 · Cross-cutting qualification

- [x] T028 Run the affected Python, federation, JS, packaging, browser and regression checks. Record measured limits and CI in `specs/9001-nexusclaw/verification.md`.
- [x] T028a Verify clean shutdown of the four machine-only roles on normal Docker stop, during reconnect and with a live Border. Recheck identities, databases and member access after restart.
- [x] T029 Reconcile the capability inventory and artifact checklist, verify Git hygiene, commit, push the authorized branch and open a review PR. Preserve the GAIT log and `memory/` notes.

## Phase 8 · Live operator follow-up

- [x] T030 Enumerate CatClaw core, conditional, extension and visualization panels. Check every Nexus view on both installed switches. Record switch queue responses, exporter support and the two authenticated inventories.
- [x] T031 Restore the four private connections, parent freshness, syslog and authenticated traps. Protect SNMPv3 elapsed time across UTC corrections.
- [x] T032 Cover the live queuing output, absent hardware counters, flow records and capture boundaries under `tests/nexus_edge/` before integrating `nxos/collector.py`, parsing and answers.
- [x] T033 Verify real paired-leaf and parent skill discovery, permission loss, session-bound task status and bounded outputs in the Border and Edge paths.
- [x] T034 Extend the Nexus cards, visualization, evidence and question handoff. Rebuild the checked-in visualization and exercise desktop and phone views.
- [x] T035 Build a clean kit, stage reversible updates on both devices, verify fresh live results independently, and preserve unsupported or unverified details.
- [x] T036 Update the full per-card comparison, release and setup documentation, private evidence and the existing review branch. Reconcile current test and CI results.

The [December 30 qualification](verification.md) records what ran live and what remains platform-dependent. The [per-card comparison](card-parity.md) names two unavailable workflows. Completing the inventory does not imply exact parity.

## Parent dashboard integration

- [x] T037 Bind topic-level check results and the device link to one local snapshot and the existing pinned parent. Test read revocation, incomplete samples, old evidence, path rejection and session isolation.
- [x] T038 Verify the two on-box publications against the parent inventory and open both authenticated device links. Record separate results for the HUD model, browser and deployed Gateway.
- [x] T039 Test 40 parent checks, including healthy heartbeats with unresolved security results, ambiguous inventory, missing sensors, failed reads and aged provider evidence. Reject mismatched identities and unsafe mounts.
- [x] T039a Exercise the same four specialist outcomes through the signed-in overview, visualization and local questions. Cover provider age, incomplete evidence, revoked roles and disclosure limits in `tests/nexus_edge/`.
- [x] T039b Share typed results across those surfaces, rebuild Viz and verify that reading a summary cannot start a task. Check the release against the saved observations and distinguish this from a new switch read.
- [x] T039c Test and explain the scope of the existing incident-only peer report in the switch overview, Agents and local answers. Cover missing and incomplete reports, critical incidents, and a peer with no open incidents alongside local specialist warnings.
- [x] T039d Test Cisco cache age through a provider restart, release changes, incomplete references and independent NVD and CISA failures. Verify dated KEV coverage and lookup labels on the local and remote results, chat and bounded parent handoff. Qualify the provider separately from live device acceptance.
- [x] T039e Qualify the seven AEtest sections with both original NX-OS samples, a missing measurement and a failed predicate. Verify that a passing suite cannot hide a parser disagreement and matching counts cannot hide a failed section. Check the local, remote, Viz, chat and parent projections.
- [x] T040 Verify the complete assessment on both live switches, each parent receipt, both dashboard links and the Gateway's stale and current rendering. Record uncertainties separately from open incidents. [Live observations and browser limits](verification.md#live-parent-verification-on-december-31).

## Dependencies and parallel opportunities

Setup precedes fixtures and eligibility gates. US1 provides evidence for US2 and US3. US2 and US3 converge on the release package. US4 requires fresh live evidence before finalizing claims. T003 and T004 are independent. The US1 parser fixtures can proceed with layout design, US2 delivery denials with ledger tests, US3 change tests with member qualification, and US4 editorial drafting with kit checks. Only one controlled session may address a lab console at once. Run final browser checks against the exact release assets.

**Delivery slices** First preserve the operator boundary and local lookup. Then verify loss and recovery between agents, qualify specialists and approved changes, and finally verify the installed pair and editorial material.

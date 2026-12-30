# Tasks: NetClaw Edge Border on a Catalyst 9300

**Input**: Design documents from `/specs/9000-edge-border-c9300/`
**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md
**Tests**: Included. The plan specifies pytest unit and contract tests plus a live qualification run (`verification.md`).
**Organization**: Grouped by user story. Stories US1–US3 are P1, US4 is P2, US5–US6 are P3, US7 is P4 (later phase).

## Format: `- [ ] [ID] [P?] [Story?] Description with file path`

- **[P]**: parallelizable (different files, no dependency on an incomplete task)
- **[USn]**: user story label (story phases only)
- **DEVICE**: touches the real switch. Always starts with a read-only preflight (T007), never runs `reload`, `write erase` or `format`, and never touches the lab's `opera_xe` app.
- **ASK**: an external or hard-to-reverse action. Stop and get the operator's explicit go-ahead first.

## Path Conventions

`deploy/catalyst-edge/`, `mcp-servers/catalyst-edge-mcp/`, `scripts/`, `ui/netclaw-visual/`, `tests/catalyst_edge/`, `docs/`, `workspace/skills/catalyst-edge-border/`

---

## Phase 1: Setup

- [ ] T001 Create the skeleton: `deploy/catalyst-edge/ios-xe/`, `mcp-servers/catalyst-edge-mcp/`, `tests/catalyst_edge/fixtures/`, `workspace/skills/catalyst-edge-border/`
- [ ] T002 [P] Write `mcp-servers/catalyst-edge-mcp/requirements.txt` (fastmcp 4.1.2, ncclient, paramiko, httpx; pins match `config/python-components/n2n.txt`) and add `config/python-components/catalyst-edge.txt`
- [ ] T003 [P] Add the new variable names to `.env.example` (`C9K_HOST`, `C9K_USERNAME`, `C9K_PASSWORD`, `NETCLAW_EDGE_*`, `GODADDY_PAT`), names and descriptions only, no values
- [ ] T004 [P] Add pytest config and a fake-switch fixture skeleton in `tests/catalyst_edge/conftest.py`
- [ ] T005 Coordination gate: ask the operator to agree a work window with the other NetClaw session that is also using 10.10.20.181; record the outcome in `specs/9000-edge-border-c9300/verification.md` (first entry)

---

## Phase 2: Foundational (blocks every story)

- [ ] T006 Implement the env loader with hygiene rules (reads `.env`, never logs or echoes values, refuses a group- or world-readable file) in `scripts/catalyst_edge.py`
- [ ] T007 Implement the read-only **preflight** in `scripts/catalyst_edge.py`: IOS-XE version, IOx and app state, `opera_xe` presence, SSD and DRAM free, management addressing, AAA mode, logged-in users, recent config events, held config lock. It prints findings and never changes the device (FR-025)
- [ ] T008 [P] Write the device client (SSH show, RESTCONF GET, NETCONF session helper) in `mcp-servers/catalyst-edge-mcp/device.py` with a command allow-list and the forbidden-command guard (`reload`, `write erase`, `format`)
- [ ] T009 [P] Implement the audit writer (GAIT append-only records per data-model.md) in `mcp-servers/catalyst-edge-mcp/audit.py`
- [ ] T010 [P] Implement the install-manifest model (entries, `pre_state`, removal, ownership, drift detection) in `scripts/catalyst_edge.py` per `contracts/ios-xe-install-manifest.md`
- [ ] T011 [P] Unit tests for T006 hygiene, T008 allow-list and forbidden commands, T010 idempotence and drift refusal in `tests/catalyst_edge/test_foundation.py`
- [ ] T012 Run T007 against 10.10.20.181 **(DEVICE, read-only)** and save the output into `verification.md`; confirm IOx state and whether another session holds a lock

**Checkpoint**: preflight works against the real switch and the fake one; hygiene tests pass.

---

## Phase 3: User Story 1 - Border lives on the switch and stays healthy (P1) 🎯 MVP

**Goal**: A lean Border container installed through Application Hosting that starts, reports health, restarts, and stays inside its budget.
**Independent Test**: Install, see `RUNNING` and `/healthz` OK, run `app-hosting stop/start` and an IOx service cycle, confirm recovery within 10 minutes and resource use within limits.

### Tests for US1

- [ ] T013 [P] [US1] Test the manifest renderer and removal ordering in `tests/catalyst_edge/test_install_manifest.py`
- [ ] T014 [P] [US1] Test `/healthz` contract (no auth, no device data) in `tests/catalyst_edge/test_health.py`

### Implementation for US1

- [ ] T015 [US1] Spike **(DEVICE, ASK first: it enables IOx and installs a trivial app)**: install a tiny docker-save tarball through `app-hosting install/activate/start`, prove the flow on 26.02.01, and record auto-restart behaviour, signature setting and `show app-hosting resource/infra` limits in `verification.md` (research R1, R9, R10)
- [ ] T016 [US1] Spike **(DEVICE)**: attach the trivial app to the management network with a static address after an ARP and ping preflight; prove the container-to-switch and switch-to-container paths both ways (research R3). If hairpin fails, record the fallback chosen
- [ ] T017 [P] [US1] Write `deploy/catalyst-edge/Dockerfile` (`python:3.12-slim`, Node 24, supervisor, tini, isolated venvs, non-root, no secrets)
- [ ] T018 [P] [US1] Write `deploy/catalyst-edge/supervisord.conf` (border, syslog, snmptrap, gnmi, edge-mcp, hud; pyATS `autostart=false`)
- [ ] T019 [P] [US1] Write `deploy/catalyst-edge/entrypoint.sh` (reads injected secrets, creates the data directories, starts supervisor, refuses to start with world-readable secrets)
- [ ] T020 [US1] Write `deploy/catalyst-edge/build.sh` (stage tracked files, `docker buildx --platform linux/amd64`, `docker save`, check size ≤ 2.5 GB, run the hygiene scan)
- [ ] T021 [US1] Add the `/healthz` endpoint and Border status (version, uptime, feed booleans) in `mcp-servers/catalyst-edge-mcp/server.py`
- [ ] T022 [US1] Implement `install`, `activate`, `start`, `stop`, `uninstall` flows and the resource profile (cpu 3700, memory 1536, vcpu 2) in `scripts/catalyst-edge-install.sh` driving `scripts/catalyst_edge.py`; installer takes the exclusive lock and snapshots first
- [ ] T023 [US1] Implement `remove` (reverse manifest order, verify a clean config comparison per SC-010) in `scripts/catalyst_edge.py`
- [ ] T024 [US1] Build the image, install it for real **(DEVICE, ASK first)**, record RUNNING, memory and CPU after 30 minutes idle in `verification.md`
- [ ] T025 [US1] Exercise stop/start and an IOx service cycle **(DEVICE)** and record the recovery time; write the operator-initiated reload procedure into `docs/NETCLAW-ON-CATALYST.md` (NetClaw never issues `reload`)

**Checkpoint**: a Border runs on the switch, reports healthy, recovers from restarts, is removable.

---

## Phase 4: User Story 2 - Always-on listening (P1)

**Goal**: Syslog, traps, key MIB values and telemetry arrive continuously, normalized and searchable.
**Independent Test**: Generate harmless events; each is searchable within 10 seconds; feed stalls are flagged; overload sheds low severity only.

### Tests for US2

- [ ] T026 [P] [US2] Test event normalization (severity, category, component, `time_uncertain` when NTP is off) in `tests/catalyst_edge/test_events.py`
- [ ] T027 [P] [US2] Test shedding order and the shed record, and 24 h retention trim, in `tests/catalyst_edge/test_shedding.py`
- [ ] T028 [P] [US2] Test gap detection for a stalled telemetry feed in `tests/catalyst_edge/test_feed_gaps.py`

### Implementation for US2

- [ ] T029 [P] [US2] Configure `syslog-mcp` for the container (UDP 514, `SYSLOG_RETENTION_HOURS=24`, rate limit) in `deploy/catalyst-edge/supervisord.conf` and `deploy/catalyst-edge/runtime.env.example`
- [ ] T030 [P] [US2] Configure `snmptrap-mcp` for the container (UDP 162, link/config/auth trap set) in `deploy/catalyst-edge/supervisord.conf`
- [ ] T031 [P] [US2] Configure `gnmi-mcp` dial-in subscriptions with reconnect and backoff for interfaces, CPU, memory, temperature and power in `deploy/catalyst-edge/subscriptions.json`
- [ ] T032 [US2] Implement the normalizer, feed registry and gap detector in `mcp-servers/catalyst-edge-mcp/events.py` and the `events_search`/`feeds_status` tools in `server.py`
- [ ] T033 [US2] Render the feeder entries 4–6 of the manifest (logging host, SNMP host, gNMI enablement; applied automatically with snapshot and lock, per the clarification) in `deploy/catalyst-edge/ios-xe/feeders.j2` and wire into the installer
- [ ] T034 [US2] Apply the feeders **(DEVICE, ASK first)**; generate a harmless event (config-mode entry/exit and an interface description) and measure arrival latency into `verification.md`
- [ ] T035 [P] [US2] Add the events and feed-status panel to the HUD in `ui/netclaw-visual/src/`

**Checkpoint**: the switch's signals reach NetClaw and are searchable; stalls and shedding are visible.

---

## Phase 5: User Story 3 - HUD on the device with device sign-in (P1)

**Goal**: Operators browse to the Border and sign in with device accounts over a trusted certificate.
**Independent Test**: Good, bad, locked-out and unreachable-device sign-ins all behave per `contracts/hud-device-auth.md`; certificate validates for `netclawoncatalyst.automateyournetwork.com`.

### Tests for US3

- [ ] T036 [P] [US3] Contract tests for login, privilege mapping (15 approver, 1–14 read-only, 0 refused), rate limit, idle expiry and fail-closed on unreachable device in `tests/catalyst_edge/test_device_auth.py`
- [ ] T037 [P] [US3] Test that no password or token reaches logs or audit records in `tests/catalyst_edge/test_auth_hygiene.py`

### Implementation for US3

- [ ] T038 [US3] Confirm where the existing HUD server accepts an auth provider (specs 209/210) and record the decision in `research.md` R4
- [ ] T039 [US3] Implement the device-delegated authenticator (SSH check, `show privilege`, role mapping) in `mcp-servers/catalyst-edge-mcp/auth.py`
- [ ] T040 [US3] Implement rate limiting, session tokens and idle timeout, and wire the provider into `ui/netclaw-visual/server.js`
- [ ] T041 [US3] Build the sign-in page and the role-aware navigation in `ui/netclaw-visual/src/`
- [ ] T042 [US3] **(ASK first)** Prove DNS write permission by creating the single A record `netclawoncatalyst.automateyournetwork.com` → the container address, using `GODADDY_PAT` (map from `GODADDY_API_KEY` if needed) via `scripts/ha-dns-godaddy.py`; record the result
- [ ] T043 [US3] **(ASK first)** Issue the certificate on the workstation with the existing lego DNS-01 tooling (`scripts/ha-r10-acme-hook.py`), deliver cert and key to the container volume (`0600`), and add an operator-side renewal job in `scripts/catalyst-edge-install.sh`
- [ ] T044 [US3] Implement the labelled self-signed fallback with fingerprint display in `deploy/catalyst-edge/entrypoint.sh`
- [ ] T045 [US3] **(DEVICE)** Live check: sign in with the real device account, attempt a bad password and a blocked source, and confirm audit records; record in `verification.md`

**Checkpoint**: HUD reachable over the VPN at the real hostname, signed in with device credentials.

---

## Phase 6: User Story 4 - CRUD on the real device, safely (P2)

**Goal**: Propose, approve, snapshot, apply under lock, verify, roll back automatically on failure.
**Independent Test**: Create then delete a VLAN end to end; a deliberately bad change and a management-path-severing change both roll back automatically.

### Tests for US4

- [ ] T046 [P] [US4] Tests for the change state machine (proposed → approved → locked → snapshotted → applied → verified, and every failure branch) against the fake switch in `tests/catalyst_edge/test_change_engine.py`
- [ ] T047 [P] [US4] Tests for refusals (privilege 0, read-only caller, protected target without elevated approval, held lock, unexpected device state, forbidden commands) in `tests/catalyst_edge/test_refusals.py`
- [ ] T048 [P] [US4] Tests for audit completeness (one record per proposal, approval, apply, verify, rollback) in `tests/catalyst_edge/test_change_audit.py`

### Implementation for US4

- [ ] T049 [US4] Spike **(DEVICE, ASK first)**: prove NETCONF candidate datastore, `lock`, and confirmed-commit timer behaviour on 26.02.01, including what a second session sees while locked (research R5)
- [ ] T050 [US4] Implement the change engine (diff, protected-target classification, lock, snapshot to `usbflash1:`, confirmed-commit, verify, commit or `configure replace` rollback) in `mcp-servers/catalyst-edge-mcp/change_engine.py`
- [ ] T051 [US4] Implement `device_get`, `device_show`, `change_propose`, `change_approve`, `change_apply`, `change_rollback`, `install_manifest` in `mcp-servers/catalyst-edge-mcp/server.py` per `contracts/catalyst-edge-mcp-tools.md`
- [ ] T052 [US4] Add the approval and diff review view to the HUD in `ui/netclaw-visual/src/` (shows the exact diff; elevated approval for protected targets)
- [ ] T053 [US4] **(DEVICE, ASK first)** Live CRUD cycle: create VLAN, verify, delete; save the audit trail and timing to `verification.md` (SC-007)
- [ ] T054 [US4] **(DEVICE, ASK first)** Induced-failure tests: an invalid change, and a change that severs the management path; confirm automatic restore and management regained within 5 minutes (SC-008)

**Checkpoint**: real changes on the real switch, approved, audited, and reversible.

---

## Phase 7: User Story 5 - Guest Shell path (P3)

**Goal**: On-box commands through Guest Shell under the same approval, audit and rollback rules.
**Independent Test**: A read-only on-box command returns output and is audited; a configuration command requires approval; the path degrades gracefully when Guest Shell is off.

- [ ] T055 [P] [US5] Tests for Guest Shell routing, fallback to the network path and the refusal when unavailable in `tests/catalyst_edge/test_guestshell.py`
- [ ] T056 [US5] Implement `guestshell_run` (SSH to the switch, `guestshell run …`, configuration commands routed through the change engine) in `mcp-servers/catalyst-edge-mcp/guestshell.py`
- [ ] T057 [US5] **(DEVICE, ASK first)** Enable Guest Shell, run a read-only command and a `cli` module configuration command, then restore the prior Guest Shell state; record in `verification.md`

---

## Phase 8: User Story 6 - Risk with an on-box pyATS Member (P3)

**Goal**: The Border routes capture, compare and health-check work to an on-demand pyATS Member.
**Independent Test**: A before-and-after capture around a harmless change runs on the switch and is used as verify evidence while listeners keep working and the Member is idle at no CPU.

- [ ] T058 [P] [US6] Tests for on-demand start/stop, one-job-at-a-time, wall-clock and memory ceilings, and that a runaway job cannot affect listeners in `tests/catalyst_edge/test_pyats_member.py`
- [ ] T059 [US6] Form the Risk and enroll Member `edge-pyats` using the spec 056 pattern in `deploy/catalyst-edge/risk.json` and `deploy/catalyst-edge/supervisord.conf`
- [ ] T060 [US6] Generate the pyATS testbed for the host switch from `C9K_*` at start time (no credentials on disk) in `mcp-servers/catalyst-edge-mcp/testbed.py`
- [ ] T061 [US6] Implement `risk_capture` and the verify-evidence hook in `mcp-servers/catalyst-edge-mcp/change_engine.py`
- [ ] T062 [US6] **(DEVICE)** Measure capture latency, peak memory and CPU on the switch; tune the ceilings in `contracts/runtime-config.md` and `verification.md`

---

## Phase 8b: Client surfaces - Chat, Mobile, VS Code, Slack (added 2026-12-23, before federation)

**Goal**: Operators reach the on-box Border from a chat tab, the NetClaw Mobile app, VS Code and Slack, all talking only to the Border agent (which delegates to the Risk members). Order is fixed: chat tab, mobile, VS Code, Slack. Each ends in an owner checkpoint.
**Independent Test**: from each surface, ask for CVE, PSIRT, NetBox and pyATS answers and a change proposal; every answer names the member that produced it, and no change is applied without approval.

- [ ] T085 [US8] Serve the real NetClaw Canvas bundle (Adam Mason, `ui/netclaw-visual/src/canvas-chat`) at `/chat` with the Border-backed routes it needs and the full HUD optional (`NETCLAW_EDGE_HUD`), in `mcp-servers/catalyst-edge-mcp/chat_app.py`
- [ ] T086 [US8] **(OWNER CHECKPOINT)** Owner tries `/chat` on `https://netclawoncatalyst.automateyournetwork.com:8443/chat` and signs off
- [ ] T087 [US8] Mobile: enroll the NetClaw Mobile app as an NCFED edge node of this Border over the real certificate; chat, approvals with biometrics and push work against the Border; document the enrollment token flow in `docs/NETCLAW-ON-CATALYST.md`
- [ ] T088 [US8] Test that an enrolled edge node reaches only the fixed `EDGE_METHODS` and never a member directly in `tests/catalyst_edge/test_edge_clients.py`
- [ ] T089 [US8] VS Code: read how `extensions/netclaw-vscode` connects, point it at the Border over the real certificate and the Edge sign-in, and verify chat and change proposals; document in `docs/NETCLAW-ON-CATALYST.md`
- [ ] T090 [US8] Slack: add a Slack channel to the Border gateway with its tokens delivered through the private secrets path (never in argv, logs or the switch config); **(OWNER APPROVAL)** egress allow-list gains only Slack's hosts; replies come from the Border agent; changes need approval from the Edge approval flow, not a Slack reaction
- [ ] T091 [US8] Test that Slack input is treated as untrusted (prompt injection, mention spoofing, channel allow-list, per-user rate limit) in `tests/catalyst_edge/test_slack_channel.py`
- [ ] T092 [US8] **(DEVICE, OWNER CHECKPOINT)** Verify all three clients against the live switch; record in `verification.md`

---

## Phase 9: User Story 7 - Federation (P4, later)

**Goal**: Keep the design compatible with later enrollment under NCFED; no federation behaviour in this release.

- [ ] T063 [US7] Review the Border identity, listener and keys layout against NCFED requirements and document the follow-up in `docs/NETCLAW-ON-CATALYST.md` (no code)
- [ ] T064 [US7] Add a test proving every story works with federation disabled in `tests/catalyst_edge/test_federation_off.py`

---

## Phase 9b: Live telemetry visualization tab (LAST: owner said "do this AFTER all things", after federation; built offline early, deployed last)

**Goal**: A separate `/edge/viz` tab with real-time three.js visualizations (interface I/O rates and counters, CPU/memory/temperature history, syslog event rate, box and member memory) from the switch's real counters, behind the same sign-in. Never simulated data: no data shows "no data".
**Independent Test**: with the switch's counters flowing, every port tower height matches its measured bit rate within the sampling interval, counter resets and wraps never show negative or spike rates, and the tab costs the switch no more than one RESTCONF request per sample.

- [ ] T093 [US9] Metrics sampler and bounded in-memory ring buffer (RESTCONF interface and platform stats, gNMI when the telemetry feed is up, events and member memory) in `mcp-servers/catalyst-edge-mcp/metrics.py`
- [ ] T094 [US9] Rate maths tests (counter wrap, reset, missed samples, 64-bit and 32-bit) in `tests/catalyst_edge/test_metrics.py`
- [ ] T095 [US9] Streaming and history API plus the `/edge/viz` page with the three.js scenes in `mcp-servers/catalyst-edge-mcp/viz_app.py`
- [ ] T096 [US9] **(OWNER CHECKPOINT)** Owner views `/edge/viz` against the live switch and signs off
- [ ] T097 [US9] LLM usage section of the telemetry tab (owner request 2026-12-24): tokens in/out, estimated cost and latency per Border and per member and per model, from the `usage` object the gateway returns on every completion plus OpenTelemetry spans/metrics where OpenClaw emits them; first check what the gateway and members actually expose, show "no data: reason" for anything missing, never estimate silently, store counts only (no prompt or answer text) in the bounded ring buffer in `mcp-servers/catalyst-edge-mcp/metrics.py` and `viz_app.py`, tests in `tests/catalyst_edge/test_metrics.py`

---

- [ ] T100 [US9] **Packet capture + analysis (owner request 2026-12-24, approved design)**: (a) Change-engine action `capture` on the switch's Embedded Packet Capture (`monitor capture`), bounded by duration, size and packet count, mandatory filter, propose/approve/apply/stop/export/delete, peers propose only; (b) a `packet` RISK member (Packet Buddy MCP + `packet-analysis` skill + RAG), on demand, no switch write access and no credentials; (c) a `/edge` Pcap card (capture list, Capture proposes, Analyze delegates, chat links, results feed `edge_posture`); (d) hard caps (about 50 MB per pcap, 3 kept, SSD option), pcaps private to the Border unless granted. **Open, verify before building**: how a pcap leaves flash (owner suggests the app-hosting shared data directory or Guest Shell; check `app-hosting data appid netclaw_edge copy` in the other direction and Guest Shell flash mounts on IOS XE 26.02), memory cost of a fifth member against 1792 MB, and what file inputs Packet Buddy's tools accept.
- [ ] T101 [US9] **Protocol integration phase (owner request 2026-12-24)**: NetClaw-to-host integration for VRF, BGP, OSPF, EIGRP, IS-IS, LLDP (and CDP if FRR/host can speak it; else read the switch's CDP table), with opt-out peering (GOAL 2). Source of truth for state and design: `PROTOCOLS-HANDOFF.md`. Deliverables: `/edge` cards per protocol, `/chat` header preamble from state (extends T100-era `edge_posture`), new MIBs, syslog monitors, NETCONF endpoints, telemetry and RFC subscriptions across the board, new `/edge/viz` sections and visuals. Each with tests.
- [ ] T102 [US9] **Hardware and L2 telemetry (owner request 2026-12-24)**: real spanning-tree state (root, ports, blocked/forwarding, topology changes), bootflash/flash/usbflash disk usage, power supplies, fans, temperatures and other environmentals, as `/edge` cards, `edge_posture` inputs and viz sections.
- [ ] T103 [US9] **Recording pack, round two**: a new set of 25 ADVANCED questions covering T100-T102, plus recording plans for each updated integration (extends `RECORDING-PLAN.md`). Deliver after the features exist; round-one questions stay as they are.
- [ ] T104 [US9] **Skills and MCPs the Edge agent should carry (owner request 2026-12-24)**: build an Edge skill manifest from what already exists (`hardware-health-check`, `pyats-health-check`, `gnmi-telemetry`, `telemetry-ops`, `syslog-receiver`, `snmptrap-receiver`, `ipfix-receiver`, `packet-analysis`, `rfc-lookup`, `bgp-registry-intel`, `suzieq`, plus new per-card skills for protocols/hardware/STP/CDP/QoS/NetFlow) so the Border's workspace has them and `edge_posture` points at them; verify each against the pruned `src` tree on the box.
- [ ] T105 [US9] **Two stock default agents (owner request)**: (a) a small **Jev** decision-making RISK member (Science Officer, see `docs/JEV-SCIENCE-OFFICER.md`, skills `jev-*`, tools `jev_status|jev_evaluate|jev_assessment`; needs `TYPESAFE_API_KEY`/`JEV_API_KEY` and `JEV_ENABLED`; default spend caps $5/day, $0.25/case; Border consults it for change review, incident triage, diagnostics); (b) an **RFC** member on the IETF RFC MCP (`rfc-mcp`, `rfc-lookup`): confirm the package is the official IETF source, then direct access to every RFC.
- [ ] T106 [US9] **QoS** (owner question): MQC policy/class state, per-class counters and drops, queue stats, DSCP marking; read via `show policy-map interface`, platform QoS queue stats and the policy YANG oper models (gNMI/RESTCONF); card, viz section, chat/posture insight (drops, no-policy interfaces, priority-queue starvation). Change-engine action for service-policy attach (propose/approve). Verify what the 9300 image serves before building.
- [ ] T107 [US9] **NetFlow/IPFIX local collector** (owner question): reuse `mcp-servers/ipfix-mcp` (flow_parser, store, rate limiter) on the Border; switch side via change engine (flow exporter to the Border over the AppGig VLAN, flow record/monitor on chosen interfaces, sampling); bounded memory and 24 h aggregates (top talkers, protocols, conversations, DSCP mix); card, viz section, anomaly and capacity insights into `edge_posture`; verify licence, direction and IPFIX support on this image first.
- [ ] T098 [US9] Video series for NetClaw 2.2 CatalystClaw (owner request 2026-12-24): follow `specs/9000-edge-border-c9300/video/VIDEO-ROADMAP.md` and record from `JOHN-RECORDINGS-SCRIPTS.md`; nothing is published without owner approval
- [ ] T099 **(FINAL STEP)** Refresh the NetClaw self-description to match the finished work: update `HEARTBEAT.md`, `SOUL.md`, `IDENTITY.md`, `USER.md`, the memory index and `docs/NETCLAW-ON-CATALYST.md`, then re-capture the Anatomy video (A01) and the URL tour (S10) and rebuild the trailer last

## Phase 10: Polish and cross-cutting (constitution XI, XII)

- [ ] T065 [P] Write `docs/NETCLAW-ON-CATALYST.md` (architecture, install, certificate, VPN access, removal, reload procedure, shared-switch etiquette)
- [ ] T066 [P] Write `mcp-servers/catalyst-edge-mcp/README.md` (tools, env vars, transport, privilege)
- [ ] T067 [P] Write `workspace/skills/catalyst-edge-border/SKILL.md`
- [ ] T068 [P] Update `README.md`, `SOUL.md`, `TOOLS.md`, `.env.example`, and `config/openclaw.json` only if registered
- [ ] T069 Add the catalog entry in `scripts/lib/catalog.sh` and `component_install_catalyst_edge()` in `scripts/lib/install-steps.sh`, plus the documented exemption in `scripts/verify-catalog-coverage.py`; run `python3 scripts/reconcile-mcp.py` and the coverage script (exit codes read directly, not through a pipe)
- [ ] T070 Add the HUD node for the edge Border in `ui/netclaw-visual/`
- [ ] T071 Run the credential-hygiene scan over the repository, image, logs and audit trail; expect zero hits (SC-009)
- [ ] T072 Run the full `quickstart.md` validation on the real switch and fill `specs/9000-edge-border-c9300/verification.md` with the result for every success criterion SC-001 to SC-010
- [ ] T073 Draft the WordPress milestone post for owner review (do not publish)
- [ ] T074 Final cleanup question for the operator: keep or remove the installed Border, certificate and DNS record

---

## Dependencies and execution order

- Phase 1 → Phase 2 → stories. T005 and T012 gate every DEVICE task.
- **US1 is the MVP and blocks US2–US6** (they need a running Border). After US1: US2 and US3 can proceed in parallel (US3 needs the DNS and certificate steps T042 and T043 only for the final live check). US4 depends on US3 (sign-in and roles) and Phase 2. US5 depends on US4's change engine. US6 depends on US4 (verify hook) and US1. US7 depends on all.
- Within a story: tests, then models and services, then HUD, then live checks.

## Parallel examples

- Setup: T002, T003, T004 together.
- Foundation: T008, T009, T010, T011 together after T006.
- US1: T013, T014, T017, T018, T019 together; T015 and T016 are sequential DEVICE spikes.
- US2: T026–T031 together; T035 alongside T033.
- US3: T036, T037 together; T042 and T043 only after you say go.

## Implementation strategy

1. **MVP**: Phases 1–3 (a healthy Border on the switch). Stop and show it.
2. Add US2 and US3 (it listens; you can sign in). This is the demo you described.
3. Add US4 (real CRUD), then US5 and US6, then polish.
4. Every DEVICE, ASK step pauses for explicit approval; none runs unattended.

---

## Phase 11: Analysis remediation (added after `speckit.analyze`)

Order notes: T075 and T076 must finish before T050; T038 must finish before T036; T043 requires T024; T078 must finish before T029.

- [ ] T075 [US4] Implement `NETCLAW_EDGE_MODE` (`lab` default, `production`): writes fail closed in production until a CR hook is configured; test in `tests/catalyst_edge/test_mode_gate.py`; files `mcp-servers/catalyst-edge-mcp/mode.py` (FR-026, constitution III)
- [ ] T076 Implement the session and install-run audit summary commit in `mcp-servers/catalyst-edge-mcp/audit.py` with a test in `tests/catalyst_edge/test_session_summary.py` (FR-027, constitution IV)
- [ ] T077 [P] Model configuration and degraded mode: inject the key and model `claude-sonnet-5-5` from the environment, add the "model unreachable" state to `mcp-servers/catalyst-edge-mcp/server.py` and the HUD, test it in `tests/catalyst_edge/test_model_degraded.py` (FR-023)
- [ ] T078 [US2] Implement severity-ordered shedding, the never-drop-critical rule and the shed record in `mcp-servers/catalyst-edge-mcp/events.py` (FR-008)
- [ ] T079 [US1] Implement the preflight refusal when the budget cannot be granted, with a test in `tests/catalyst_edge/test_preflight_refusal.py` (FR-028)
- [ ] T080 [P] Implement credential reload without redeploy (signal or file watch) in `mcp-servers/catalyst-edge-mcp/device.py` with a test in `tests/catalyst_edge/test_cred_reload.py` (FR-028)
- [ ] T081 In-container egress test (DNS and HTTPS to the model and certificate endpoints) and record the result; decide the approved egress path in `research.md` R12 (FR-023)
- [ ] T082 **(DEVICE)** Sustained-load measurement of switch control-plane CPU and memory with the Border under event load; record in `verification.md` (SC-005)
- [ ] T083 Record the operator-initiated reload result in `verification.md` when the operator runs one (SC-002)
- [ ] T084 Repeat install from scratch after a remove and record the time (SC-001); confirm stalled-feed detection live (SC-004)

## Field fixes (found running the Edge on a Catalyst 8000V)

- [X] T108 Reuse up to three SSH sessions for `show` commands in `mcp-servers/catalyst-edge-mcp/device.py` and `cli_sessions.py`, with tests in `tests/catalyst_edge/test_cli_sessions.py`
- [X] T109 Give the Border agent's device tools 30 seconds to start in `deploy/catalyst-edge/risk_init.py`, with a test in `tests/catalyst_edge/test_tool_start_timeout.py`
- [ ] T110 **(DEVICE)** Repeat both checks on a Catalyst 9300; record in `verification.md`

## Summary

102 tasks: Setup 5, Foundational 7, US1 13, US2 10, US3 10, US4 9, US5 3, US6 5, US7 2, US8 8, US9 7, Polish 10, Remediation 10, Field fixes 3.

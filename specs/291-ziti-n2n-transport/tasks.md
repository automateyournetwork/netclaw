# Tasks: N2N over OpenZiti

**Input**: specs/291-ziti-n2n-transport/ (spec, plan, research, data-model, contracts, quickstart)

## Phase 1: Foundation

- [X] T001 SDK probes: bind + asyncio server, dial, two-identity crash, caller identity on accept (research R1, R3, R5)
- [X] T002 `ziti_transport.py` by service name; registry `ziti` entries without routing/bind fields; exporter TLS `sock=`
  (FR-001 to FR-003, FR-007, FR-008)

## Phase 2: US2, registry Border and members

- [X] T003 [US2] Service dial paths and registry daemon listeners (FR-004)
- [X] T004 [US2] Transport label and readiness (FR-005, FR-006)
- [X] T005 [US2] `netclaw peering transport` lifecycle for ziti registries (FR-013)

## Phase 3: US1, classic Border and members

- [X] T006 [US1] Classic Border and member (FR-009, FR-010); migrate flags (FR-011)
- [X] T007 [US1] `netclaw peering ziti enroll|status` (FR-012)
- [X] T008 [US1] No TCP mesh listener by default on a claw that uses OpenZiti (FR-018)

## Phase 4: US3, classic eN2N between Borders

- [X] T009 [US3] Mesh listener, `/n2n/connect`, BGP peers by identity name, MD5 refusal, NCTUN (FR-014 to FR-017)

## Phase 5: US4 and verification

- [X] T010 [P] [US4] Offline tests for every FR; the existing transport suites still pass
- [X] T011 [P] Guide, lab, before and after pages
- [X] T012 [P] README section, `.env.example` variables
- [X] T013 Live: classic, registry and classic eN2N on `ziti edge quickstart`; no listeners; no-Dial negative
- [X] T015 Review fixes: caller name rule (FR-019), identity file mode (FR-020), enrollment order (FR-021), classic
  settings checked before start with exit 2 (FR-009), SDK errno mapped to `ZitiUnavailable`, no-listener default logged
  (FR-018), FR-008 and the caller-name claims corrected, lab setup safe to rerun, hashed requirement
- [X] T016 Opt-in live test `labs/openziti/test_ziti_live.py` (skips unless `NETCLAW_ZITI_LAB=1`)
- [X] T017 Guide trial fixes: `transport init` (FR-022), `netclaw env set` (FR-023), n2n Python and start wait
  (FR-024), guide sections 1 to 6 rewritten and walked live
- [X] T018 Guide trial 2 fixes: CA key usage, second claw on one host, installer prompts, classic settings checked
  before the registry is read (FR-009)
- [X] T019 Guide trial 3 fixes: stop the daemon before `transport start` when changing from section 3,
  `--skip-health`, readiness reasons, setup menu
- [X] T020 Guide trial 4 fixes: private claw home, undo `BGP_LISTEN_HOST`, before and after page, enroll hint
- [X] T021 Blind review fixes: an explicit `BGP_LISTEN_HOST` opens TCP beside `N2N_MESH_ZITI_SERVICE` (FR-018);
  a dial the caller cancels or times out closes its socket; SDK dial errors retry only while the identity is fresh;
  a strict dial that fails before TLS starts closes its OpenZiti socket
- [ ] T014 Maintainer scope review: protected enrollment over OpenZiti, installer support for `requirements-ziti.txt`,
  status and HUD wording

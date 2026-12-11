# Tasks: NetScaler (Citrix ADC) MCP integration (spec 218)

**Input**: spec.md, research.md, plan.md, data-model.md, contracts/
**Tests**: required by FR-013; written with each story.

## Phase 1: Research and setup

- [X] T001 Pull and inspect the pinned upstream image; record env, tools, catalogue, defects (research.md R2)
- [X] T002 Try NetScaler CPX on this host; record the outcome precisely (research.md R6)
- [X] T003 Create `mcp-servers/netscaler-mcp/` with `requirements.txt`, `config/python-components/netscaler.txt`, `.gitignore` negation

## Phase 2: Foundational

- [X] T004 `ns_policy.py`: classify read/write/denied, sensitive reads, never-list, argument validation
- [X] T005 `ns_config.py`: env parsing, fail-closed URL/TLS/lab rules, bounds
- [X] T006 `ns_upstream.py`: verified-TLS MCP client, bounded responses, safe error description
- [X] T007 `ns_shape.py`: payload outcome classification, pagination, character budget
- [X] T008 `ns_gates.py`: ServiceNow CR check (fail closed), redaction, GAIT JSONL

## Phase 3: US1 Why is vserver X DOWN (P1)

- [X] T009 [US1] `Service.vserver_diagnose` (lb, cs, gslb, vpn) with likely-cause findings
- [X] T010 [P] [US1] Tests in `tests/netscaler/test_service.py` (all-down, nothing bound, SSL no cert, disabled, partial, cs targets, not found)

## Phase 4: US2 Health overview (P1)

- [X] T011 [US2] `ha_status`, `ssl_expiry`, `system_health`, `gateway_overview`, `status`, `discover`, `get`
- [X] T012 [P] [US2] Tests for each, including truncation, empty and untrusted content

## Phase 5: US3 Safe connection (P1)

- [X] T013 [US3] `scripts/netscaler_mcp.py` + `scripts/netscaler-mcp.sh`: policy, set-secret, tls-init, up, down, status, diagnose
- [X] T014 [P] [US3] `tests/netscaler/test_launcher.py`; TLS/bearer/HTTP-lab tests in `test_transport.py`

## Phase 6: US4 Writes refused (P1)

- [X] T015 [US4] `Service.change` with distinct gates, baseline, verify, GAIT
- [X] T016 [P] [US4] Write-denied tests (default, via read tool, never-list, each gate, secondary, unknown role)

## Phase 7: Integration surfaces (docs/ADDING-AN-MCP.md)

- [X] T017 `config/openclaw.json` registration via `scripts/component-launch.py netscaler`; `config/installer-access.json`
- [X] T018 `config/components/catalog.json` (component + skill), `scripts/build-catalog.py`, `effects.json`, `install-steps.sh`, `plan-steps.sh`, `install.sh` verify, `catalog-baseline.json`
- [X] T019 `config/mcp-env-defaults.json`, `.env.example`, `ui/netclaw-visual/server.js` + `env-map.js`
- [X] T020 README.md, SOUL.md, SOUL-SKILLS.md, TOOLS.md counts and text; `mcp-servers/netscaler-mcp/README.md`
- [X] T021 `workspace/skills/citrix-netscaler-adc-ops/SKILL.md`; `docs/NETSCALER.md`
- [X] T022 `tests/contract-suites.json` entry; unit-test count updates (`test_mcp_env_defaults.py`, dependency floors)

## Phase 8: Verification and release

- [X] T023 Offline suite, reconcile-mcp, verify-spec-artifacts, skill limits, catalog checks
- [X] T024 Docker lab: real upstream image + mock NITRO over verified TLS; teardown
- [X] T025 `verification.md`, `docs/releases/2.0.7.md`

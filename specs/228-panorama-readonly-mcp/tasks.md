# Tasks: Palo Alto Panorama MCP, read-only (spec 228)

**Input**: spec.md, research.md, plan.md
**Tests**: required by FR-010; written with each story.

## Phase 1: Foundation

- [X] T001 `panos.py`: single GET `/api/`, `X-PAN-KEY`, no redirects, 403 stops the target, rate and concurrency limits
- [X] T002 `guard.py`: FR-003 allow list and FR-004 redaction
- [X] T003 [P] Guard tests: every write request type refused before I/O (US5)
- [X] T004 `keygen.py` with hidden prompt and private env writer (FR-008)

## Phase 2: US2 Health (P1)

- [X] T005 `panorama_health`, `managed_firewalls`, `device_groups`, `jobs`
- [X] T006 [P] Fixture tests incl. out-of-sync firewall and failed push

## Phase 3: US1 Flow checks (P1)

- [X] T007 `find_rules` (all rulebases) and `find_object` with nested-group resolution and caching
- [X] T008 `policy_match` via `test security-policy-match` on the firewall
- [X] T009 [P] Fixture tests for nested groups, disconnected firewall, pre/post rulebases

## Phase 4: US3 Audit comments (P2)

- [X] T010 `rule_audit_comments`, `audit_comment_check` from config logs, renames followed
- [X] T011 [P] Fixture tests for each verdict

## Phase 5: US4 Live state and logs (P2)

- [X] T012 `firewall_show`, `logs` (validated filters), `top_report` (allow-listed reports)
- [X] T013 [P] Tests: free-text filter refused; report job polling; truncation

## Phase 6: Integration surfaces

- [X] T014 `server.py` registry; manifest ceiling test (<= 5,000 tokens)
- [X] T015 Remove PyPI install and preflight source; new install function and runtime file
- [X] T016 `openclaw.json`, catalog, effects, installer-access, env defaults; regenerate `catalog.sh` and `env-map.js`
- [X] T017 Rewrite `paloalto-panorama/SKILL.md`
- [X] T018 README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example` (with `PANOS_*` migration note), counts
- [X] T019 Declare `tests/panorama` in `tests/contract-suites.json`; update baselines
- [X] T020 Run `verify-spec-artifacts.py`, `reconcile-mcp.py`, `verify-catalog-coverage.py`, contract suite
- [X] T021 verification.md with every gate and an honest list of what is not live-validated
- [X] T022 Live read-only run against a real Panorama (contributor), recorded without site details
- [X] T023 Update VERSION and CHANGELOG for [2.1.6](../../docs/releases/2.1.6.md) ([PR #462](https://github.com/automateyournetwork/netclaw/pull/462))

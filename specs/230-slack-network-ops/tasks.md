# Tasks

## Phase 1 — Scope and prerequisites

- [X] T001 Trace the original Slack turn, confirm the read-only member boundary and record opt-in scope in [spec.md](spec.md).
- [X] T002 Verify the installed session API, Work Center route and native Slack hook in [research.md](research.md).

## Phase 2 — Private launch boundary

- [X] T003 Implement trusted configuration, definition review and bounded HTTPS access in `mcp-servers/netclaw-border-mcp/slack_ops/connections.py`.
- [X] T004 Implement the persistent request and notification state in `mcp-servers/netclaw-border-mcp/slack_ops/reports.py`.

## Phase 3 — US1, one read-only start

- [X] T005 [US1] Verify request parsing and original sender checks in `tests/itential-gateway/test_slack_ops.py`.
- [X] T006 [US1] Add the private MCP entry point and Slack dispatch hook in `mcp-servers/netclaw-border-mcp/slack_ops/`.
- [X] T007 [US1] Provision only the opted-in Border in `deploy/itential-gateway/netclaw_gateway_init.py` and test ordinary conversation fallback.

## Phase 4 — US2, human approvals

- [X] T008 [US2] Verify item ownership and same-thread reporting in `slack_ops/reports.py` and `tests/itential-gateway/test_slack_ops.py`.
- [X] T009 [US2] Exercise the pinned plugin, real stdio transport and link rendering without granting approval authority in `tests/itential-gateway/`.

## Phase 5 — US3, safe recovery

- [X] T010 [US3] Test duplicated and uncertain submissions, restart, timeout and delivery failure in `tests/itential-gateway/test_slack_ops.py`.
- [X] T011 [US3] Document activation, rollback and limits in `docs/NETCLAW-ON-ITENTIAL-GATEWAY.md` and the server README.

## Phase 6 — Verification

- [X] T012 Record contract, installed gateway and permission-specific live evidence in [verification.md](verification.md).

T001–T002 establish scope. T003–T004 precede the feature stories. US2 relies on US1, US3 covers both. Run the final checks after the three stories.

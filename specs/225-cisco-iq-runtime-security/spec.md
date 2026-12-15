# Feature Specification: Cisco IQ Runtime Security and Multi-Account Support

**Feature Branch**: `225-cisco-iq-runtime-security` (stacked on `224-cisco-iq-assessment-correctness`)
**Created**: 2026-12-15
**Status**: Implemented (mock-tested, not live-validated)
**Release**: 2.1.3
**Input**: GitHub issue #444 (child of #442). Keep policy classification, technical read-only enforcement and account binding apart, and qualify each one on its own, separately from connectivity. Support several accounts through separately bound members, never by switching inside one runtime.

## Clarifications

### Session 2026-12-15 (autonomous defaults)

- **Q: How is account identity established without guessing from the region?**
  - A: The administrator records the expected account id per binding (`--account`, stored as `CISCO_IQ_ACCOUNT_ID`, not a secret). `qualify` reads `entity:iam.account` once (`select: [id]`, `max: 2`) and requires exactly that one id. `iam.account` is a documented `list:` root (spec 223 route matrix). Whether a service-account owner's role may read it is not documented: a failure is `ACCOUNT_UNVERIFIED` (not ready), never a pass.
- **Q: Is an advertised `mutate` "ready"?**
  - A: No. Readiness means every advertised tool is a verified read tool. NetClaw has no technical per-tool gate (DefenseClaw is optional and its blocks are not verified by this check). An administrator key that advertises `mutate` is therefore not read-only-ready, even though policy denies it.
- **Q: How is `suggestedRequest` scope-checked?**
  - A: `suggestion_keeps_scope()` requires the same `from`, every scoping literal of the original filter (ids, asset ids, serials, hostnames, account), and a `select` no wider. `error_action` returns `review_suggested_request` otherwise. The skill applies the same rule to `fix` and `alternatives`.
- **Q: New tenant router or credential service?**
  - A: No (out of scope per the issue). Multiple accounts = multiple NetClaw homes or Risk members, each with its own registration, using the existing federation and member authorization.

## User Scenarios & Testing

### User Story 1 - Honest policy report (P1)

1. An allowlist entry with `verified: false` is reported as `unverified`, not `allowed` (issue reproduction 1).
2. Deny wins over a verified allow.
3. `policy-check` prints read-only readiness and the enforcement level separately from the classification.

### User Story 2 - Qualified binding (P1)

1. Expected account seen alone: `BOUND`, ready, exit 0.
2. Another account, or two accounts: `ACCOUNT_MISMATCH` before any business query.
3. Account read refused: `ACCOUNT_UNVERIFIED`, not ready.
4. No expected account: `BINDING_UNKNOWN`; no call is made.
5. `mutate` advertised: not ready; no read is made.
6. `OPENCLAW_CONFIG_PATH` outside the home: `CONFIG_OVERRIDE_CONFLICT`; no network call.

### User Story 3 - Isolation (P2)

Two same-region homes with different accounts: rotating A leaves B's `.env` and `openclaw.json` byte-identical, and each keeps its account (issue reproduction 2).

### User Story 4 - Scope-keeping corrections (P1)

A synthetic `suggestedRequest` that drops the approved-asset predicate is not sent (issue reproduction 3). An enum-only fix is sent.

## Requirements

- **FR-001**: `classify` requires `verified: true`; new bucket `unverified`.
- **FR-002**: `read_only_readiness()`; `policy-check` reports readiness and enforcement.
- **FR-003**: `--account` on `enable`/`update`; `qualify` with the statuses above; exit 0 only when bound and ready.
- **FR-004**: `suggestion_keeps_scope()`; `error_action(..., original)`; `explain-error --request`.
- **FR-005**: SKILL.md policy items 5–6 and the corrected error rule; `references/tool-errors.md`.
- **FR-006**: `docs/CISCO-IQ.md`: the three reports, one account per binding, the unverified vendor enforcement.
- **FR-007**: Tests for all of the above; the old test that expected an unverified entry to be allowed is corrected.

## Success Criteria

- **SC-001**: `tests/cisco-iq/run-tests.sh` passes offline.
- **SC-002**: No path reports an unverified, unknown or write-capable tool set as read-only-ready.
- **SC-003**: SKILL.md stays under 12 KB.

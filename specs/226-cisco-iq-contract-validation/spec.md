# Feature Specification: Cisco IQ API Coverage and Contract Validation

**Feature Branch**: `226-cisco-iq-contract-validation` (stacked on `225-cisco-iq-runtime-security`)
**Created**: 2026-12-15
**Status**: Implemented (offline; authenticated live evidence pending an approved test account)
**Release**: 2.1.4
**Input**: GitHub issue #445 (child of #442). Two diagnostic misclassifications, fixture drift and explicit evidence boundaries.

## Clarifications

### Session 2026-12-15 (autonomous defaults)

- **Q: Which protocol versions are compatible?** A: `2024-11-05`, `2025-03-26` and `2025-06-18`. The client offers `2025-03-26`; any other negotiated value is `INCOMPATIBLE_PROTOCOL`.
- **Q: Partner Viewer's tool set?** A: Not quoted anywhere NetClaw can read (the guide returns 403 to automation). The row is added with "not quoted" cells and a pointer to `policy-check --live`. Nothing is invented.
- **Q: Scope of C1 (full operation inventory)?** A: The spec 223 route matrix already covers every GET/HEAD read across all seven specs. This spec adds:
  - the seven-namespace field fixture;
  - structural `x-actions` list extraction, including hyphenated namespaces;
  - order-independent merging of relationship annotations, with the published variants recorded.

  Read-only POST and `x-forge-selected-operations` are left to a later inventory pass (recorded in verification).
- **Q: Native-runtime qualification suite?** A: The native OpenClaw client is not NetClaw code. Results are recorded for the administrative client only. The native client stays "not qualified" in the evidence table.

## User Scenarios & Testing

### User Story 1 - Correct diagnostics (P1)

1. A JSON-RPC error on `tools/list` gives `RPC_ERROR`, not `ZERO_TOOLS`.
2. An empty `describe` envelope gives `MALFORMED_RESPONSE`, not `OK`.
3. `NOT_FOUND` is labelled connectivity only.

### User Story 2 - Protocol handling (P1)

1. An `initialize` error stops before any other call.
2. An incompatible version is rejected.
3. On SSE, the response whose id matches is used, not a notification that arrives first.
4. Every `nextCursor` page is consumed before classification; a repeated cursor fails.
5. The session id is carried.

### User Story 3 - Tool-specific fixtures (P2)

1. The mock requires `intent` for discover and `name` for describe.
2. The probe is skipped if describe requires more than `name`.

### User Story 4 - Extractor coverage (P2)

1. The fixture covers all seven namespaces.
2. `list:service-delivery.workspace` and `list:automation.testcase` are extracted.
3. Relationship annotations survive both import orders.

### User Story 5 - Evidence boundaries (P1)

1. `docs/CISCO-IQ.md` has the four evidence levels and the Partner Viewer row.
2. The `traceparent` trace id is shown when present, never fabricated.
3. An HTML 403 is a pre-API transport failure.

## Requirements

- **FR-001**: `RpcFailure` and `rpc_result()`. New findings: `RPC_ERROR`, `MALFORMED_RESPONSE`, `INCOMPATIBLE_PROTOCOL`.
- **FR-002**: `open_session` validates initialize. `list_tools_paged` follows `nextCursor`, with at most 20 pages and repeat detection.
- **FR-003**: `_parse_body(..., want_id)` matches SSE ids.
- **FR-004**: The probe validates its envelope and labels its evidence. `probe_arguments` honours `required`.
- **FR-005**: `trace_id_of()` and `before_api` in `http_finding`.
- **FR-006**: Extractor changes: seven namespaces, structural list actions, `merge_schemas`, and a `relationship_variants` fixture section.
- **FR-007**: The mock gains tool-specific inputs, `method_errors`, `raw_replies`, `tool_pages` and `sse_notification_first`.
- **FR-008**: Docs: the evidence-levels section, the new statuses and the Partner Viewer row.

## Success Criteria

- **SC-001**: The offline suite passes, including `test_contract_validation.py`.
- **SC-002**: No malformed reply or RPC error produces a successful probe or an empty tool list.

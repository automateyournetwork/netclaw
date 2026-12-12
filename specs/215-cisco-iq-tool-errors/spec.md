# Feature Specification: Cisco IQ Tool Errors

**Feature Branch**: `215-cisco-iq-tool-errors` (stacked on `214-cisco-iq-query-workflows`)
**Created**: 2026-12-11
**Status**: Implemented (mock-tested, not live-validated)
**Release**: 2.0.4
**Input**: GitHub issue #393. Handle the documented MCP tool-error model (`isError` + `problems[]`) in the cisco-iq skill and in `diagnose --live`.

## Source of truth

- The guide's "Tool Errors" section (https://iq.cisco.com/apidocs/mcp-server), quoted verbatim in issue #393 and read 2026-12-08. The HTML returns 403 to automation, so the quoted text is the source.
- The error codes also appear in `std.ErrorCode` in the OpenAPI specs (fetched 2026-12-11).
- **Not documented: the wire nesting.** The guide does not say whether `problems` arrives in `structuredContent` or in a JSON text content block. No real error response has been captured, because there is no key. The fixtures are therefore marked `unverified-wire-shape`, and the parser accepts both nestings.

## Clarifications

### Session 2026-12-11 (autonomous defaults; owner brief)

- **Q: How does `diagnose --live` observe tool-level `isError` without a write and without guessing?**
  - A: After `tools/list` shows the documented read set, it makes one read-only `tools/call` of `describe` with `{"name": "assessment.finding"}`.
  - The `name` member is the documented required input of describe (`REQUIRED_FIELD` example). The value is a published entity.
  - The probe is opt-out with `--no-tool-probe`. It is skipped when describe's advertised input schema has no `name`.
  - A `NOT_FOUND` result means the tool path works, so it counts as `OK` with a note. Any other `isError`, or a JSON-RPC error, gives `TOOL_ERROR`.
- **Q: Is `mutate` in `tools/list` drift?**
  - A: No. The guide documents `mutate` for administrator roles. It stays denied by policy, and diagnose adds a note recommending a service-account-owned key.
  - Drift means a missing documented read tool or an undocumented tool.
- **Q: Does `ZERO_TOOLS` stay?**
  - A: Yes, as the explicit empty case of drift (an undocumented outcome). `TOOL_LIST_DRIFT` covers a partial or extra set.
- **Q: How is the stop rule represented offline?**
  - A: `error_action(error, seen)` takes the earlier `(code, at)` pairs.
  - The second occurrence gives `describe_then_retry`. Any later occurrence gives `stop_report`.
  - An `explain-error` CLI subcommand applies this to a captured result file, so an administrator can classify a real response.

## User Scenarios & Testing

### User Story 1 - Agent handles a failed query correctly (Priority: P1)

The agent sends a query with a typo and a wrong enum value. Cisco IQ returns `isError` with four problems and a `suggestedRequest`.

**Acceptance Scenarios**:

1. **Given** a result with `suggestedRequest`, **Then** the agent sends it, and states any change in meaning.
2. **Given** the same `code` at the same `at` a second time, **Then** the agent calls `describe` before retrying. A third time, it stops and reports.
3. **Given** `FORBIDDEN`, **Then** the agent stops and asks for an administrator. It never retries or works around it.
4. **Given** `RATE_LIMITED`, `TIMEOUT` or `SERVICE_UNAVAILABLE`, **Then** the agent waits and makes the call smaller. It never retries in a tight loop.
5. **Given** any lost page or device, **Then** the agent reports coverage state C, never "no data".

### User Story 2 - Administrator gets a distinct diagnosis (Priority: P1)

**Acceptance Scenarios**:

1. Unreachable endpoint gives `TRANSPORT_FAILURE`.
2. HTTP 400, 401 or 403 gives the spec 213 statuses.
3. A tool set different from the documented one gives `TOOL_LIST_DRIFT`.
4. The describe probe returning `isError` (not `NOT_FOUND`) or a JSON-RPC error gives `TOOL_ERROR`.
5. All four are distinct. The key is never printed.

### User Story 3 - Classify a captured response (Priority: P3)

`explain-error --file result.json [--seen ...]` prints the parsed problems and the documented action.

### Edge Cases

- Only `warning` problems: the result stands, with notes.
- A `gateway` problem with a `traceId`: quote the trace id.
- `alternatives` without `fix`: choose one, and ask the user if the choice changes the meaning.
- Unknown code, such as `INTERNAL_SERVER_ERROR`: report, do not loop.
- A warning-carrying success result (`isError` false): not an error.

## Requirements

- **FR-001**: The SKILL.md Errors section MUST cover:
  - `isError` and `problems[]`
  - `suggestedRequest`
  - the stop rule
  - `FORBIDDEN` as terminal
  - wait-and-shrink
  - unknown codes: report, don't loop
  - errors as coverage state C
- **FR-002**: `references/tool-errors.md` MUST carry the member table, the full code table with the documented actions, the worked example and the `unverified-wire-shape` note.
- **FR-003**: `diagnose --live` MUST report `TRANSPORT_FAILURE`, the HTTP auth statuses, `TOOL_LIST_DRIFT` and `TOOL_ERROR` as distinct statuses.
- **FR-004**: The mock server MUST serve an error tool result with `problems[]` and `suggestedRequest` (the guide's 4-problem example) in both nestings. The fixtures MUST be marked `unverified-wire-shape`.
- **FR-005**: Offline tests MUST assert the skill text, the code table, the stop rule, FORBIDDEN as terminal, and the four distinct statuses.
- **FR-006**: Live checks stay opt-in. The probe is read-only and never prints the key.
- **FR-007**: `docs/CISCO-IQ.md` and `docs/releases/2.0.4.md`.

## Success Criteria

- **SC-001**: The cisco-iq suite passes offline. The new tests cover all 10 documented codes plus one undocumented code.
- **SC-002**: SKILL.md stays under 12 KB, and skill-limits passes.

## Assumptions

- The MCP `tools/call` result follows the MCP spec (`isError`, `content`, optional `structuredContent`).
- Out of scope: capturing the real wire shape (needs a key), and any write.

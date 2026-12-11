# Research: Cisco IQ Tool Errors (spec 215)

## R1. Documented model (issue #393, guide read 2026-12-08)

- A failure is a normal tool result marked as an error. The HTTP request succeeds.
- `query` and `mutate` return all problems at once. Problem members: `code`, `severity`, `at`, `span`, `found`, `message`, `validValues`, `closest`, `fix` (JSON Patch), `alternatives`, `source` (`validator` | `gateway`), `traceId`.
- `suggestedRequest` is present when each error has exactly one fix. The server checks it; the agent sends it.
- Other failures return `code`, `message` and optionally `details`.
- Stop rule: the same `code` at the same `at` two times means `describe` before trying again.
- The code table has 10 codes, with documented meanings and actions.

## R2. Cross-check with the OpenAPI specs (2026-12-11)

`std.ErrorCode` in the published specs includes every code in the table: `REQUIRED_FIELD`, `FORBIDDEN`, `NOT_FOUND`, `BAD_USER_INPUT`, `VALIDATION_FAILED`, `CONFLICT`, `RATE_LIMITED`, `TIMEOUT`, `DATA_FETCH_ERROR` and `SERVICE_UNAVAILABLE`. It also includes `INTERNAL_SERVER_ERROR` and others. Those are the API's codes; the MCP problem codes (`query.*`, `filter.*`) are not in the OpenAPI specs.

## R3. Wire nesting (open)

The MCP specification lets a tool result carry `content[]` (for example `text`) and an optional `structuredContent`. The guide does not say which one Cisco IQ uses for `problems`.

- **Decision:** the parser reads `structuredContent` first, then any JSON `text` block. Tests exercise both nestings.
- **Status:** marked `unverified-wire-shape` until a real response is captured.
- **Rejected:** guessing one shape.

## R4. Live probe choice

- **Option A, chosen:** a read-only `describe` call with `name` = `assessment.finding`.
  - `describe` is a documented read tool, and `name` is its documented input.
  - The entity is published (`list:assessment.finding`).
  - A `NOT_FOUND` result still proves the tool path works, because the naming convention of describe is unknown without a key.
- **Option B, rejected:** a minimal `query`. It is heavier and touches account data, and the request shape needs live confirmation (spec 214).
- **Option C, rejected:** no probe. That cannot meet "tool-level `isError` as a distinct status".

## R5. Live attempt

None. There is no key. The only live call in this job was the spec 213 unauthenticated probe, which returned 401.

# Contract: diagnose outcome layers

Each step runs only if the one before it passes.

1. Transport: HTTP status → `REGION_SIGNAL_MISSING`, `AUTH_FAILURE`, `AUTH_HEADER_MISSING`, `TRANSPORT_FAILURE`. An HTML body sets `before_api`.
2. RPC validity: `initialize` result and version, then a `result` object on each `tools/list` page → `RPC_ERROR`, `MALFORMED_RESPONSE`, `INCOMPATIBLE_PROTOCOL`.
3. Availability: the valid list across all pages → `ZERO_TOOLS` (empty) or `TOOL_LIST_DRIFT`.
4. Lookup: the describe probe → `TOOL_ERROR` (JSON-RPC or `isError`), `MALFORMED_RESPONSE` (no content), or `OK` with `probe.evidence`.

A tool-level error inside HTTP 200 is never success, and a `suggestedRequest` is never replayed by diagnose.

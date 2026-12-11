# Contract: diagnose --live and explain-error (spec 215)

## diagnose --live order

1. Run the offline checks. Failures return the spec 191/213 statuses.
2. `initialize`, then `tools/list`. On an HTTP error, map it with the spec 213 table (400, 401, 403). On a connection failure, return `TRANSPORT_FAILURE`.
3. If no tools are listed, return `ZERO_TOOLS`.
4. If `discover`, `describe` or `query` is missing, or an undocumented tool is listed, return `TOOL_LIST_DRIFT` with `drift`. `mutate` alone only adds a note.
5. Unless `--no-tool-probe` is given, call `tools/call` for `describe` with `{"name": "assessment.finding"}`. This is skipped when the input schema has no `name`.
   - A JSON-RPC `error` returns `TOOL_ERROR` (`probe.jsonrpc_error`).
   - `isError` with `NOT_FOUND` returns `OK`, with a note and `probe.code`.
   - `isError` with any other code returns `TOOL_ERROR` (`probe.code`, `probe.wire`), with hints naming the documented action. For `FORBIDDEN`, the hints say it is terminal.
6. Otherwise return `OK`, listing the tool names.

The exit code is 0 only for `OK`. The output passes the redactor, and the key never appears.

## explain-error

`explain-error --file F [--seen JSON] [--json]` reads a tool `result`, or a JSON-RPC envelope containing one.

- Not an error: `{isError: false, action: "none"}`, with a note that an empty result is a coverage statement.
- Error: the parsed fields plus `{action, reason}`, following the order in `references/tool-errors.md`.

It is offline and always exits 0.

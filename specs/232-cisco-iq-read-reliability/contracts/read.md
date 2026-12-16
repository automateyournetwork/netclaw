# Read boundary

The trusted operator supplies an expected account, approved read inputs and a finite total call limit. The existing helper opens one MCP session. Initialization, notification and tool enumeration are protocol overhead. Each `tools/call`, including the first account query, costs one. The service must advertise the required read tools. Unknown or write-capable tools cannot extend the approved surface.

Business inputs can use `discover`, `describe` or `query`. Keep exact schema identifiers, filters, grouping, order, field projections and page limits. Follow only a validated cursor for the identical query. Never infer a complete response from missing or invalid pagination evidence. Stop by default. A tool-level `RATE_LIMITED` can receive a single identical retry if the operator explicitly disabled the first-error rule and chose a delay. Never retry HTTP or uncertain transport errors. Selection repairs are offline recommendations only. Require an approved append to a nonempty selection, the same verified account and a remaining call, with no cursor at any level.

The result identifies completion or the first stopping reason and accounts for spent calls. Compact summaries may leave raw evidence in local memory. No credential, raw error body or guessed capability belongs in a status message. A direct interactive gateway, arbitrary subprocess or newly launched run cannot inherit or reset a strict allowance. Deny those paths when a strict policy is required.

## Request and response

The [operator example](../../../docs/CISCO-IQ.md#run-an-approved-bounded-read) is executable with an approved account. Use a JSON object up to 1 MiB with `account`, `maxCalls` (1–256), `calls` (1–256) and optionally the pair `stopOnError: false` and `retryAfterSeconds` (1–60). Each element has `name` and `arguments`. Discovery also requires `focus`. Description accepts `fields`. Both lists select 1–12 exact names. Query optionally names a single `followRelationship`. Caller-provided cursors, action bodies and extra keys are invalid. Review every predicate before dispatch.

Return `status`, `backendCalls`, `maxCalls`, `retries`, `completedReads`, `requestedReads` and bounded per-call `evidence`. Only `COMPLETE` exits 0 after execution. The run has no resume or reset command. A dry run makes no connection. Raw data is retained only in an explicit private evidence destination or the trusted caller's local callback. A workflow-level failure cannot erase the fact that earlier backend calls occurred.

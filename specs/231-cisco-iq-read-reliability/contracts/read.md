# Read boundary

The trusted operator supplies an expected account, approved read inputs and a finite total call limit. The existing helper opens one MCP session. Initialization, notification and tool enumeration are protocol overhead. Each `tools/call`, including the first account query, costs one. The service must advertise the required read tools. Unknown or write-capable tools cannot extend the approved surface.

Business inputs can use `discover`, `describe` or `query`. Keep exact schema identifiers, filters, grouping, order, field projections and page limits. Follow only a validated cursor for the identical query. Never infer a complete response from missing or invalid pagination evidence. Stop by default. Any optional recovery is limited to one explicitly allowed equivalent selection repair without a cursor. No other retry, transport switch or account fallback is implicit.

The result identifies completion or the first stopping reason and accounts for spent calls. Compact summaries may leave raw evidence in local memory. No credential, raw error body or guessed capability belongs in a status message. A direct interactive gateway, arbitrary subprocess or newly launched run cannot inherit or reset a strict allowance. Deny those paths when a strict policy is required.

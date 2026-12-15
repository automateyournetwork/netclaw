# Cisco IQ tool errors (spec 215)

Source: the guide's "Tool Errors" section (https://iq.cisco.com/apidocs/mcp-server), quoted verbatim in issue #393 and read 2026-12-08. The HTML returns 403 to automation. **Mock-tested, not live-validated.**

## The model

"When a tool call fails, the server returns a normal tool result and marks it as an error. The MCP request itself succeeds, so the agent must read the tool result, not the HTTP status of the MCP request."

- Check every tool result for `isError` and `problems[]`, even when the MCP call returned HTTP 200.
- `query` (and `mutate`, which NetClaw denies and never calls) return all the problems of a request in one response.
- Other failures "return a result that holds `code` and `message`, and for some errors, `details`". For example, `details.field` for `REQUIRED_FIELD`.

**Wire nesting: unverified-wire-shape.** The guide names the members but not where they sit inside the MCP tool result. They may be in `structuredContent`, or serialized as JSON in a `text` content block. Read both. No real error response has been captured, because there is no live key.

## Problem members

| Member | Meaning (guide) |
|---|---|
| `code` | The problem code, such as `filter.invalid_enum_value`, or the problem ID the API returned |
| `severity` | `error` stops the request. `warning` does not; it returns with the result as a note |
| `at` | A JSON Pointer to the request member with the problem, such as `/filter` or `/apply/_count/source` |
| `span` | For a problem inside a filter, the character range of the token |
| `found` | The token that caused the problem |
| `message` | One sentence that states the rule |
| `validValues` | The enum values of the field, for an enum problem |
| `closest` | Up to three names near `found`, for an unknown name |
| `fix` | The edits that correct the problem, as **JSON Patch** operations |
| `alternatives` | Two or more lists of edits, when the agent must choose one |
| `source` | `validator` (the MCP server found it) or `gateway` (the Cisco IQ API rejected a request the server had accepted) |
| `traceId` | The Cisco IQ API trace identifier, for a `gateway` problem. Quote it when reporting |

## suggestedRequest

"When each error has exactly one fix, the response of `query` also holds `suggestedRequest`: the request with all the fixes applied. The server checks suggestedRequest before it includes it. The server does not send it. The agent sends it, so the request that runs is always a request that the agent sent."

**Send it only if it keeps the approved scope (spec 225).** The server checks that a `suggestedRequest` is valid, not that it is still the request you were allowed to make. Before sending it, or a `fix`, or an `alternatives` list, check that it keeps:

- the same `from` (root);
- every scoping predicate (approved asset ids, serials, hostnames, account);
- a `select` that is no wider;
- the purpose of the question.

Otherwise do not send it: correct the original request yourself, or report. A fix can also change the meaning of a request, for example `FAILED` becomes `FAIL`; state any such change in the answer. `scripts/cisco-iq-enable.sh explain-error --file result.json --request original.json` applies the scope check offline.

## Order of handling

1. `FORBIDDEN` anywhere: stop. It is terminal; see the code table.
2. Only `warning` problems: the result stands. Report the warnings as notes.
3. **Stop rule (verbatim):** "When the agent gets the same `code` at the same `at` two times, it calls `describe` for the entity before it tries again." If the same code comes back at the same `at` after `describe`, stop and report it.
4. `suggestedRequest` is present: send it if it keeps the approved scope (above).
5. Otherwise apply each problem's `fix`. With `alternatives`, choose one list of edits, and ask the user when the choice changes the meaning.
6. Otherwise follow the code table.

## Code table

| Code | Meaning (guide) | Action (guide) |
|---|---|---|
| `REQUIRED_FIELD` | A required input is missing, such as intent for discover or name for describe. `details.field` names it | Add the value and call again |
| `FORBIDDEN` | The role of the key's owner does not allow this tool, or Cisco IQ could not read the owner's permissions. The API can also reject the call with 403 | The agent cannot fix this. Ask an administrator. **Terminal**: never retry, never rephrase to get around it |
| `NOT_FOUND` | `describe` has no record of the name (the message gives up to three close names), or the API returned 404 | Use a close name, or call `discover`. For a record, check the id and that the key is for the right account |
| `BAD_USER_INPUT` | The API rejected the arguments with 400 | Compare the arguments with the result of `describe` |
| `VALIDATION_FAILED` | The API rejected the arguments with 422, or with another 4xx status that has no code of its own | Compare the arguments with the result of `describe` |
| `CONFLICT` | The call conflicts with the current state of the record (409) | Read the record again before you try again |
| `RATE_LIMITED` | Too many requests (429). No Retry-After is returned | Wait before the next call |
| `TIMEOUT` | The API timed out (408 or 504) | Wait a short time and try again. If a large call fails again, make it smaller |
| `DATA_FETCH_ERROR` | The response was not JSON, or it was too large | Make the response smaller with `max`, `select` and `filter`. Try one more time. If it fails again, report it |
| `SERVICE_UNAVAILABLE` | The API did not answer in time, could not be reached, or had a fault without a code | Wait a short time and try again. If a large call fails again, make it smaller |

Any other code, for example `INTERNAL_SERVER_ERROR`: report it and do not loop.

**Wait and shrink.** Wait before retrying; never retry in a tight loop. Then make the call smaller with a lower `max`, a narrower `select`, a tighter `filter`, or fewer ids per batch. Make at most one or two further attempts for the same request, then report it. Any page or device left unread is coverage state **C** (incomplete).

## Worked example (guide)

The agent sends:

```json
{"from": "entity:assessment.finding",
 "filter": "severty == 'CRITICAL' && result == 'FAILED'",
 "apply": {"count": {"fn": "COUNT_DISTINCT", "source": "asset"}}}
```

`query` returns four problems, each with a fix:

| code | at | found | fix |
|---|---|---|---|
| `query.aggregate_alias_prefix` | `/apply/count` | `count` | move to `/apply/_count` |
| `query.aggregate_source_unsupported` | `/apply/count/source` | `asset` | use `asset.id`, add expand `asset` |
| `query.member_not_accessible` | `/filter` | `severty` | replace with `severity` |
| `filter.invalid_enum_value` | `/filter` | `FAILED` | replace with `'FAIL'` |

It also returns a checked `suggestedRequest`, which the agent sends:

```json
{"from": "entity:assessment.finding",
 "filter": "severity == 'CRITICAL' && result == 'FAIL'",
 "expand": {"asset": {}},
 "apply": {"_count": {"fn": "COUNT_DISTINCT", "source": "asset.id"}}}
```

## Not errors

- An empty `items[]` after a successful `query` is a coverage statement, not an error. Apply the three-state rule in SKILL.md.
- HTTP 400, 401 and 403 on the MCP request itself are connection problems, not tool errors. Tell the user to have an administrator run `scripts/cisco-iq-enable.sh diagnose --live`.

## Administrator tooling

- `scripts/cisco-iq-enable.sh diagnose --live` reports each failure class as a separate status:
  - `TRANSPORT_FAILURE`
  - the HTTP auth statuses
  - `TOOL_LIST_DRIFT`
  - `TOOL_ERROR`
- `scripts/cisco-iq-enable.sh explain-error --file <result.json>` classifies a captured tool result offline. It applies the order and table above.

# Implementation plan

Add the editor to the existing Studio view only for `capabilities.studioEditor === true`. Keep browsing separate. Send JSON by POST to `/api/hud/studio/editor` with a matching `X-NetClaw-Installation` header and owner session. Use a fixed isolated Python reader with JSON on stdin. The server handles authorization, concurrency and one-use tickets. The Python action rechecks eligibility, types, definitions and approved scope before every commit.

## Shared contract

`draft` is `{name, base, engine, routers, steps}`. Use integer base 0 for new and the selected positive version for updates. Engine is native or swamp. Routers is a list of one to six approved aliases, empty for local. Steps are `{id, op, after, argument}`. Dependencies are earlier IDs and unused arguments are empty strings. Include the final `studio.report` depending on every operation.

| Browser request | Response |
|---|---|
| `{action:"catalog"}` | `{operations:[{op,provider,output,argument,dependency,effect,local}]}` |
| `{action:"load",name,version}` | `{draft,definition}` |
| `{action:"preview",draft}` | `{draft,version,review,ticket}` with full definition digest |
| `{action:"save",ticket}` | `{name,version,definition}` |
| `{action:"prepareRun",name,version,definition,engine}` | `{name,version,definition,engine,routers,steps,ticket}` |
| `{action:"run",ticket}` | `{report}` with verified `netclaw.report.v1` and direct trigger |

Only Node adds tickets. For save, reconstruct `{action:"save",draft,review,approve:true}`. For run, reconstruct `{action:"run",name,version,definition,engine,approve:true}`. Never auto-retry. Return only fixed public errors, with a recovery path for uncertain commits.

Keep at most one pending review per owner session. A new review supersedes the earlier one. Discard a ticket on consumption and reject it at five minutes. When the index reaches its 100-version limit, use the same exact `load` action to open an omitted version. Compare any indexed definition against the returned digest before showing it.

## Execution and recovery

The Python reader returns `{error: code}` for a refusal. The agreed codes are `invalid`, `unavailable`, `unsupported`, `stale`, `draft`, `scope`, `review`, `approval`, `busy` and `uncertain`. The HTTP layer can also reject expired tickets and forbidden requests. Suppress child diagnostics and unexpected response fields.

Generate the preview without replacing an existing chat draft. Validate the review and save the next version in a single Composer transaction. Use the scheduled writer gate through the GAIT workspace readback. Run the selected immutable version through the direct command with a pinned definition and return the exact evaluation. Never substitute an engine. The editor has its own explicit opt-in, independent of webchat execution settings.

Warn operators about possible scheduling delays from a long run. Preserve the ten-minute admission window for queued schedules. The [operator guide](../../docs/WORKFLOW-EDITOR.md) covers setup, separate approvals, snapshots and recovering a lost response.

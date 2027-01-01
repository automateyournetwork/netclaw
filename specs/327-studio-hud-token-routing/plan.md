# Implementation plan

## Shared read contract

Reserve `GET /api/hud/studio` for an owner-bound, no-store JSON index. Require the authenticated local owner session and a matching `X-NetClaw-Installation` request header on both endpoints. Return `{workflows: [{name, version, definition, steps: [{id, op, after}]}]}`. Version is a positive integer. Definition is the saved SHA-256. Show up to 100 saved versions in name order, newest version first per name. The list can be empty.

Use `GET /api/hud/studio/runs?name=NAME&version=1&limit=10&offset=0` for a bounded selection. Accept limits 2, 10, 20 and 40, default 10. Offset defaults to zero and may advance in multiples of the limit through 200. Return `{name, version, definition, runs, comparisons, offset, hasMore}`. Each page freezes its own newest-first selection. Each entry is a verified `netclaw.report.v1` projection plus `trigger` equal to `direct`, `scheduled`, `assisted` or `unknown`. A scheduled run includes `schedule: {id, slot}`. Direct and scheduled runs have no model turn. Use null counters for unknown usage. No live cron access is required.

The `comparisons` object maps the strings `1`, `5`, `10` and `20` to valid Studio comparison objects computed from the newest corresponding adjacent pairs on the current page in chronological order. Omit an unavailable or mixed-trigger selection. Never skip a row to improve the comparison. Use a generic non-success response if evidence cannot be verified. Expose availability only as `capabilities.studio` on the existing runtime response.

## Delivery

Reuse HUD installation and owner checks before a bounded invocation of a fixed Python reader. Enforce supported local runtime and tenant boundaries at the server. Render escaped content, keep verified runs in memory, clear stale selections and avoid automatic retries. Never send a command from this view.

Keep explicit intent recognition in the OpenClaw plugin and use its existing dispatch guard. Confirm no model turn on a direct invocation separately from successful execution. Qualify against an isolated Linux checkout. Keep earlier daily trials isolated.

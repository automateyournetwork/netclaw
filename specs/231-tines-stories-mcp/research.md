# Research: Tines stories MCP (spec 231)

Sources checked 2026-12-16 against the Tines docs: <https://www.tines.com/api/> (authentication, stories,
story runs, events, actions, teams, folders, drafts, change control, rate limits),
<https://www.tines.com/docs/mcp-server/>, <https://www.tines.com/docs/actions/types/webhook/>,
<https://www.tines.com/docs/actions/templates/mcp-server/>.

## R1. Hosted Tines Stories MCP or a NetClaw-authored server

**Decision**: both. NetClaw installs and registers its own stdio `tines-mcp`; the hosted server is an external remote/OAuth integration.
**Rationale**: Tines hosts an official "Tines Stories MCP server" at `https://<tenant>.tines.com/mcp` with Workbench build-mode capabilities (read and change stories, create and update actions, validate, run actions where permitted), audited in Tines. It uses OAuth only, and its tool names are not published, so NetClaw cannot pin its tool set, test it offline, or add the switches, team scope and previews a headless agent needs. No official Tines MCP package exists on PyPI or npm (`tines-mcp` is 404 on PyPI); `@tines/workbench-cli`, the Go SDKs and the Terraform provider are not MCP servers.
**Alternatives**: hosted only (rejected as the only path: no gating, OAuth on a headless host); a third-party package (none found).

## R2. API surface

**Decision**: REST API v1, `Authorization: Bearer <key>` (Tines also accepts `x-user-token`).
**Routes used** (all relative to the tenant):

| Kind | Route |
|---|---|
| read | `GET /api/v1/teams`, `/folders`, `/stories`, `/stories/{id}`, `/stories/{id}/export`, `/stories/{id}/runs`, `/stories/{id}/runs/{guid}`, `/stories/{id}/runs/{guid}/summary`, `/actions`, `/actions/{id}`, `/events/{id}` |
| write | `POST /api/v1/stories`, `POST /api/v1/stories/import` (`mode` `new` / `versionReplace`), `PUT /api/v1/stories/{id}` |
| run | `POST /webhook/{path}/{secret}`, `POST /webhook/{path}` (team/tenant-auth webhook, with the API key), `POST /api/v1/events/{id}/reemit` |

Lists page with `per_page` (max 500) and `page`; `meta.next_page_number` is null on the last page.

## R3. Running a story

**Decision**: through the story's webhook action.
**Rationale**: there is no documented REST endpoint that runs a story or an action. A webhook action starts a run when it receives a request at `https://<tenant>/webhook/<path>/<secret>`; if the story reaches an exit action within 30 s, the response is that event. Limits: 500 requests/min per webhook, 1,250/min per tenant. Send to Story is configured on stories, not callable through the API.

## R4. Writing a story

**Decision**: import with full export JSON; settings through `PUT /stories/{id}` with an allow-list.
**Rationale**: import keeps `<<formula>>` expressions and links in one request. `versionReplace` matches the existing story by name within the team, so the server refuses when several stories share the name. `mode` (LIVE/TEST) cannot be set through update. With change control on, imports go to a draft (`draft_name`); promotion needs an approved change request in Tines. `POST /stories/{id}/disable` bypasses change-control approval, so it is not used.

## R5. Secrets in exports

**Decision**: redact literal secret option values (by field name, e.g. a webhook's `secret`, `x-api-key`, `password`) unless the value is a `<<CREDENTIAL.x>>` / `<<RESOURCE.x>>` reference; restore them on replace by action guid and option path.
**Rationale**: the model must be able to edit a story without seeing or losing its secrets. Refusing unmatched placeholders guarantees nothing is imported with `<redacted:tines>` in it.

## R6. Permissions and errors

A key without access to a resource gets 404, not 403. Rate limit: 2,500 requests/min per tenant (actions 100/min); slow requests count against a time budget; 429 carries `Retry-After`. A team API key with Viewer (reads) or Editor (writes) is the least privilege that works; the server's switches and team scope are on top of it.

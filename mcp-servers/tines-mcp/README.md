# tines-mcp

NetClaw-authored MCP server for [Tines](https://www.tines.com) stories (spec 231): read, build, change
and run Tines automation stories from NetClaw. Transport: stdio (FastMCP). Tines REST API v1 with a
Tines API key.

Tines also hosts its own **Tines Stories MCP server** at `https://<tenant>.tines.com/mcp`, which signs in
with OAuth only. NetClaw lists it as an optional remote integration (`tines-stories-hosted`); see
[Hosted Tines Stories MCP](#hosted-tines-stories-mcp) below. This server is the one NetClaw installs and
controls: API-key auth, fixed routes, writes and runs off by default.

## Tools (13)

| Tool | Kind | Use |
|---|---|---|
| `tines_health()` | read | API key works, teams visible, story count, write/run switches and allowed teams |
| `tines_list_teams(include_folders, limit)` | read | Team IDs and names (and story folders) |
| `tines_list_stories(team_id, search, folder_id, tag, status, order, limit)` | read | Find stories |
| `tines_get_story(story_id, draft_id)` | read | Settings and the action flow (no option values) |
| `tines_export_story(story_id, draft_id)` | read | Full export with formulas; secret values `<redacted:tines>` |
| `tines_list_runs(story_id, since, until, limit)` | read | Recent runs |
| `tines_get_run(story_id, run_guid, include_payloads, limit)` | read | One run's summary and events |
| `tines_get_event(event_id)` | read | One event and its payload |
| `tines_create_story(name, team_id, description, story, folder_id, tags, confirm)` | write | Empty story, or one imported from export JSON |
| `tines_update_story(story_id, changes, confirm)` | write | Name, description, enable/disable, priority, tags, folder, retention |
| `tines_replace_story(story_id, story, draft_name, confirm)` | write | Replace actions and links from an edited export (diff in the preview) |
| `tines_run_story(story_id, payload, webhook, confirm)` | run | POST a payload to the story's webhook action |
| `tines_reemit_event(event_id, confirm)` | run | Run the actions after an event again on the same payload |

## Safety model

- **Fixed routes.** `tines_mcp/client.py` lists every method and path it can call (`ROUTES`); the caller
  supplies IDs only, which are checked. There is **no delete route** (stories, actions, events, drafts),
  and no route that reads or changes credentials, resources, records, users or audit logs. Redirects are
  never followed, so the API key cannot be carried to another host.
- **Switches.** Reads are always on. Writes need `TINES_ALLOW_WRITES=true`; runs need `TINES_ALLOW_RUN=true`.
  Both are off by default and checked twice (tool and client).
- **Scope.** Writes and runs only touch stories in `TINES_ALLOWED_TEAM_IDS` (default: `TINES_TEAM_ID`).
  `TINES_RUN_STORY_IDS` narrows runs to named stories. Disabled and locked stories are refused.
- **Preview, then confirm.** Every write and run returns a preview (the request, secrets redacted; a diff
  by action for a replace) unless `confirm=true`. The skill asks the user to approve the preview first.
- **Secrets.** Literal secret option values in exports (webhook secrets, typed-in keys) reach the model as
  `<redacted:tines>`; `<<CREDENTIAL.name>>` references are kept. `tines_replace_story` restores
  placeholders from the live story by action guid and option path and refuses any it cannot match. A new
  story may not contain a placeholder. Answers are also redacted by field name and value.
- **Formulas survive.** Writes go through story import (`/api/v1/stories/import`), which keeps
  `<<formula>>` expressions intact; actions are never created one by one.
- **Change control.** On a story with change control, a replace goes to a draft (`draft_name`, default
  `NetClaw edit`); making it live needs a change request approved in Tines. The `/disable` endpoint, which
  skips change-control approval, is not used: disabling goes through the normal update.
- **Running.** The Tines API has no "run story" endpoint; a story runs when its webhook action receives a
  request. `tines_run_story` finds the story's enabled webhook in its export and POSTs to
  `/webhook/<path>/<secret>` without the API key; a webhook set to team/tenant access gets the API key
  instead. Stories without a webhook cannot be run from NetClaw.

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `TINES_TENANT` | — | Tenant domain (`example-tenant-1234.tines.com`) or `https://` URL |
| `TINES_API_TOKEN` | — | Tines API key (secret). Team key or personal key; `TINES_TOKEN` is read as a fallback |
| `TINES_TEAM_ID` | — | Default team for listings and new stories; the only write team unless `TINES_ALLOWED_TEAM_IDS` is set |
| `TINES_ALLOW_WRITES` | `false` | Allow create, import, update, replace |
| `TINES_ALLOW_RUN` | `false` | Allow running stories and re-emitting events |
| `TINES_ALLOWED_TEAM_IDS` | — | Comma-separated team IDs writes and runs may touch |
| `TINES_RUN_STORY_IDS` | — | Comma-separated story IDs that may be run (empty: any in an allowed team) |
| `TINES_TIMEOUT` | `30` | Seconds per request |
| `TINES_MAX_CHARS` | `100000` | Answers longer than this (JSON characters) are cut and reported |

Use a **team API key** for the team NetClaw works in, with the Editor role when writes are on and
Viewer when they are off. A key without access to a story gets 404 from Tines, not 403.

## Install and check

```bash
./scripts/install.sh   # select the "tines" component
python3 mcp-servers/tines-mcp/probe.py
```

The probe makes read requests only (teams, stories, one export, runs, actions) and prints a JSON
report without story names, payloads or secrets.

## Hosted Tines Stories MCP

Tines' own server (`https://<tenant>.tines.com/mcp`) exposes Workbench build-mode capabilities: read and
change stories, create and update actions, validate, and run actions where permitted. It uses OAuth
(consent screen "Tines Stories MCP server") and writes tool use to the Tines audit log. NetClaw does not
install or gate it: connect it from an MCP client that supports remote OAuth servers, and rely on the
Tines account's role for limits. Docs: <https://www.tines.com/docs/mcp-server/>.

Stories can also publish their own tools to MCP clients with the **MCP server** template
(`https://<tenant>.tines.com/mcp/<path>`, Streamable HTTP). Those are separate per-story servers.

## Tests

Offline: `python3 scripts/dev/run-contract-tests.py --suite tines --prepare` (`tests/tines/`). A fake Tines
answers every request; the tests check the routes called, the switches, the team and run scope, the
preview, secret redaction and restore, and the MCP manifest.

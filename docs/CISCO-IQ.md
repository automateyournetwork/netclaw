# Cisco IQ remote MCP

Spec 232 follows specs 191, 213–215 and 223–226, including [issue #465](https://github.com/automateyournetwork/netclaw/issues/465). NetClaw connects to Cisco's official Cisco IQ remote MCP server
through its existing native remote MCP support. There is no custom adapter, no local Cisco IQ server
and no credential service. Everything below can be run by an administrator without an AI operator.

## Sources and what was verified

- **Official guide** (https://iq.cisco.com/apidocs/mcp-server). It returns HTTP 403 to automated
  clients (checked 2026-11-11 and 2026-12-11). Its sections on key permissions, tools, connection
  and the HTTP status table were read in a browser on **2026-12-08** and are quoted verbatim in
  issue #391. See the authorization conflict below. Spec 213 corrected the rules that spec 191 had
  taken from issue #346 before the guide was readable.
- **OpenAPI specs** (`https://iq.cisco.com/model/openapi/en/iq-<name>.openapi-en.yaml` for
  `assessment`, `asset`, `product`, `system`, `iam`) can be fetched without authentication (HTTP 200,
  2026-12-16). They confirm the `X-IQ-Region` rule for the global host.
- **Live probe without a credential** (2026-12-11): each regional `/mcp` host and the global host
  answered a request with no `Authorization` header with HTTP **401**
  (`www-authenticate: Bearer realm="Cisco IQ", Session realm="Cisco IQ"`). The guide documents
  **403** for that case. `diagnose` maps both (see below).
- **Not live-validated**: no Cisco IQ API key was available. Acceptance of a real key, the tool list
  of a real account, and every skill workflow are mock-tested, not live-validated.

## Contract

| Item | Value |
|---|---|
| Transport | Streamable HTTP (Claude Code and VS Code call it `http`); registration sets `"transport": "streamable-http"` |
| EMEA | https://eu-central-1.iq.cisco.com/mcp |
| US | https://us-west-2.iq.cisco.com/mcp |
| APJC | https://ap-southeast-2.iq.cisco.com/mcp |
| Global host (optional) | `https://iq.cisco.com/mcp` plus `X-IQ-Region: US`, `EMEA` or `APJC` on every request that carries the key |
| Authentication | one `Authorization: Bearer <API_KEY>` header; the key starts with `iqb_`; no OAuth or token exchange |
| Tools | `discover`, `describe`, `query` (read) and `mutate` (write) |

The region is chosen explicitly by the administrator. It is never inferred from the NetClaw
server's location, locale, timezone or DNS.

## Which key to use

Use a dedicated **service-account-owned key** for unattended reads. Grant exactly the role and
resource groups needed. Keys expire. Confirm the effective tools with `policy-check --live` and
prove the expected single account with `qualify`. A role name alone establishes neither.

**Cisco's sources disagree.** The [MCP guide](https://iq.cisco.com/apidocs/mcp-server), as
reported in #391 and #465, describes tool selection using the owner's current roles.
[Authentication](https://iq.cisco.com/apidocs/authentication),
[Authorization](https://iq.cisco.com/apidocs/authorization) and the
[IAM schema](https://iq.cisco.com/model/openapi/en/iq-iam.openapi-en.yaml) describe
`iam.ApiKey.roleAssignment` on the key itself, independent of the owner's current assignments.
The selected role's current policies apply. We confirmed the schema independently. Effective MCP
behavior needs vendor or authorized live confirmation. Changing the owner's roles alone does
**not establish revocation**. Disable or revoke the old key explicitly in Cisco IQ, rotate the
installation credential, discard prior sessions, qualify again and confirm intended row visibility.
Local `disable` or `rotate` alone cannot revoke a vendor key.

The following historical guide matrix is useful for review. Verify each installation independently.

| Role | User-owned key | Service-account-owned key |
|---|---|---|
| Customer Account Administrator | discover, describe, query, mutate | discover, describe, query |
| Customer Viewer | discover, describe, query | discover, describe, query |
| Customer Partner Resell Administrator | discover, describe, query | discover, describe, query |
| Customer Partner Resell Viewer | discover, describe, query | discover, describe, query |
| Partner Partner Administrator | discover, describe, query, mutate | discover, describe, query |
| Partner Viewer | not quoted (role reported in issue #445; the guide returns 403 to automation) | not quoted: treat as read tools only after `policy-check --live` |

Partner Resell service-account role assignments and API keys require platform administration;
customer principals cannot assign those roles to service accounts or create keys that select them.

## Set up

```bash
printf '%s' "$CISCO_IQ_KEY" | scripts/integrations/cisco-iq-enable.sh enable --region us --account "$ACCOUNT_ID" --key-stdin
# or run without --key-stdin in a terminal for a hidden prompt
scripts/integrations/cisco-iq-enable.sh enable --region us --dry-run          # redacted preview
# optional: global host with X-IQ-Region (the region is still required)
printf '%s' "$CISCO_IQ_KEY" | scripts/integrations/cisco-iq-enable.sh enable --region emea --account "$ACCOUNT_ID" --host global --key-stdin
```

`enable` and `rotate` warn when the key does not start with `iqb_` (the key is stored anyway and
never printed). They write `CISCO_IQ_API_KEY` and `CISCO_IQ_REGION` to the private runtime `.env`
(mode 0600, atomic write, same literal-dotenv rules as `docs/ENVIRONMENT-FILES.md`), and add this
registration to the runtime `openclaw.json` (`~/.openclaw/openclaw.json`, or
`~/.openclaw/config/openclaw.json` if that is where yours lives):

```json
"cisco-iq-mcp": {
  "url": "https://us-west-2.iq.cisco.com/mcp",
  "transport": "streamable-http",
  "toolFilter": {"include": ["discover", "describe", "query"]},
  "headers": {"Authorization": "Bearer ${CISCO_IQ_API_KEY}"},
  "env": {"CISCO_IQ_API_KEY": "${CISCO_IQ_API_KEY}"}
}
```

New OpenClaw registrations use `mcp.servers`. Existing `mcpServers` layouts remain editable
for legacy clients. Do not run both layouts together. OpenClaw 2026.10.35 rejected the legacy
top level in our test. Migrate it through your existing configuration management and validate
the native configuration. Use `--home` for the selected state directory. Align `OPENCLAW_STATE_DIR`
and `OPENCLAW_CONFIG_PATH`. The client refuses cross-home configuration overrides. Existing
custom settings and tool filters survive updates. Resolve a restrictive or conflicting filter
with the administrator before attempting a read.

With `--host global` the URL is `https://iq.cisco.com/mcp` and `headers` also holds
`"X-IQ-Region": "EMEA"` (or `US`, `APJC`). The header is a template; the resolved value is never
written to configuration. It is not pre-seeded in `config/openclaw.json` because the region is
mandatory. Reload the OpenClaw MCP runtime afterwards.

**Upgrading from 2.0.0:** run `scripts/integrations/cisco-iq-enable.sh update`. It rewrites the registration with
`"transport": "streamable-http"` (OpenClaw otherwise selects legacy SSE for a URL-only entry, see
spec 201) and keeps the region, host and key.

## Activate one customized specialist

A package update can leave an agent's private workspace unchanged. From the reviewed source checkout,
identify the actual Cisco workspace, Border workspace, state directory and configuration used by the
running Gateway. Use separate workspaces. An installation-wide skill directory or `skills.load.extraDirs`
can make a skill visible elsewhere. Do not point a shared loader at the whole bundled tree.

1. Set `CISCO_WORKSPACE` to the specialist workspace and `STATE` to the installation's private state
   directory. Run `openclaw skills list --agent cisco --json` and the equivalent for `border`. Save
   the existing effective policies and configuration privately. Substitute the actual agent IDs.
2. Preview just the eight bundled files. Review any customized files in the target before applying.

```bash
python3 scripts/deploy-skills.py --source workspace/skills/cisco-iq \
  --destination "$CISCO_WORKSPACE/skills/cisco-iq" --backups "$STATE/skill-backups" --preview
python3 scripts/deploy-skills.py --source workspace/skills/cisco-iq \
  --destination "$CISCO_WORKSPACE/skills/cisco-iq" --backups "$STATE/skill-backups"
```

3. Retain the printed recovery directory. If the specialist has an explicit skills list, append
   `cisco-iq` to `agents.entries.cisco.skills`. A per-agent list replaces the inherited list.
   Preserve the effective entries when deriving one from defaults. Leave other agents, tool
   permissions, account registrations and session policies unchanged.
4. Validate with `openclaw config validate --json`. Reload through your normal maintenance procedure
   and start a fresh reply. Repeat both agent listings. On OpenClaw 2026.10.35 check `modelVisible`
   and `blockedByAgentFilter`. The Cisco skill must be visible to the intended specialist alone.
   `eligible` can be true even when the agent filter hides it. Check that unrelated skills and
   native tools retained their access. Skill visibility and MCP authorization are separate.
5. To roll back, restore the previous agent policy and use
   `python3 scripts/deploy-skills.py --restore "$RECOVERY_DIRECTORY"` with the printed generation.
   Resolve any later edits reported by the guarded restore before rechecking both agents.

## Run an approved bounded read

Use `read` from a trusted operator process for an enforced call limit. It uses the existing MCP
client, one installation, one credential snapshot and one ordered set of exact arguments. Prepare the
JSON in a private directory. This synthetic example illustrates the accepted shape. Substitute the
reviewed account, predicate and fields after confirming the advertised schema.

```json
{
  "account": "example-account",
  "maxCalls": 5,
  "calls": [
    {"name": "discover", "arguments": {"intent": "locate physical inventory"}, "focus": ["asset.physicalAsset"]},
    {"name": "describe", "arguments": {"name": "asset.physicalAsset"}},
    {"name": "query", "arguments": {
      "from": "entity:asset.physicalAsset",
      "filter": "id == 'approved-example-id'",
      "select": ["id", "product"],
      "expand": {"product": {"select": ["productId", "family"]}},
      "orderby": "id asc",
      "max": 1
    }}
  ]
}
```

```bash
scripts/integrations/cisco-iq-enable.sh read --home "$STATE" --file approved.json --dry-run
scripts/integrations/cisco-iq-enable.sh read --home "$STATE" --file approved.json --json --evidence-dir "$PRIVATE/new-run"
```

The dry run performs local input checks. The second command sends live reads. Omit `--evidence-dir`
to retain only compact output. An explicit new private directory receives each validated business
result and its approved arguments with time and source. Treat those files as sensitive and apply your
retention policy. Never send raw inventories or credentials into model context.

- `maxCalls` is an integer from 1 to 256. The account query consumes the first call. Every
  `tools/call` including discovery, description, pages and retries consumes one before I/O.
  Initialization, notification and paged tool enumeration are protocol overhead. A one-call run
  cannot read business data. The client refuses redirects and malformed, oversized or miscorrelated
  responses. Its 8 MiB response limit is independent of a model's display limit.
- Omit discovery for known approved roots. When requesting discovery list up to 12 exact names in
  `focus`. On a description call add `"fields": ["id", "product"]` beside `arguments` to return
  only those fields' compact type, target, filterability and nullability metadata where available.
  The local extractor searches complete JSON for unambiguous named objects. A description
  must confirm the exact bare `name`, `kind: entity` and matching `urn` before a business query.
  These conservative evidence shapes were tested on fixtures. An unfamiliar vendor shape stops as
  `INCOMPLETE_SCHEMA` for review. It cannot establish absence or authorize a fallback.
- Each query starts without a cursor. Ordinary and grouped root continuations retain the original
  inputs and apply the count rules. To follow one expanded collection, add
  `"followRelationship": "coverages"` alongside the call's `arguments`. This requires a single
  parent selected by an exact `id == '…'` predicate, `id` in the projection and `max: 1`. The
  fixture uses `{items, next}`. Other pending child pages need their own approved scope.
- The first error stops the run by default. The sole optional automatic retry requires both
  `"stopOnError": false` and `"retryAfterSeconds": 5` (1–60 seconds). Only a tool-level
  `RATE_LIMITED` permits one identical retry within the remaining allowance. A mixed refusal,
  HTTP error, timeout or unavailable result is terminal. `COMPLETE` refers to execution of the
  reviewed reads. Use the coverage rules before making claims about visibility or assessment.
- `explain-error` is offline advice. For a prior `query.expand_not_selected` error, supply
  `--request original.json --approved-account ID --bound-account ID --remaining-calls 1
  --allow-projection-repair` only when this accurately represents recorded approval and evidence
  from the same session. `--stop-on-error` vetoes a recommendation. The helper checks every input
  and accepts only the exact missing alias additions, including eligible JSON Patch appends.
  These flags cannot bind a live session. Review and separately authorize any other change.

### Delegation and Code Mode

Keep a single trusted request owner across delegation and repeated guest cells. Delegates may advance
the same in-memory `ReadRun`. Give them no raw MCP registration, shell, credentials, alternate
transport, new-run capability or second delegate with independent access. A fresh process starts a new
run. The CLI alone cannot police an unrestricted Gateway or prevent a caller from launching it again.
If isolation is unavailable, decline a strict run. The [native acceptance](../specs/232-cisco-iq-read-reliability/verification.md)
uses a test-only callback over the same owner. It creates no installed plugin or global policy.

OpenClaw's [Code Mode guest API](https://docs.openclaw.ai/tools/code-mode/guest-api) can process
large values inside the original reply. Prefer reducing the complete result in the first cell.
If a capped return explicitly supplies `value.reference.id`, use that exact ID with `results.load` in
a later `exec` of the **same reply and catalog**. The real Gateway test loaded skill text from
`value.content` and discovery rows from `value.structuredContent.entities` on the loaded object.
Check the actual response shape. A text-only MCP result needs validated JSON parsing. A preview,
truncation notice, path, trace ID or tool-call ID is insufficient.

Saved values are local to the originating result store. They cannot move between agents, replies,
restarts or replacement catalogs. Cancellation and permission changes can invalidate them.
The pinned runtime defaults to 64 saved results and 10 MiB per store. Saving can fail, including when
the store is full. Do not assume automatic saving in headless or restart-safe contexts. A failed
load is a local result error. Report incomplete evidence, stop the owner and avoid implicit refetch.
[Tool admission hooks](https://docs.openclaw.ai/plugins/hooks/tool-policy) can intercept nested
tools, but a guest can catch a local load failure before any hook fires. A pending-call limit
controls concurrency. An interactive tool filter, elapsed timeout, repeated-error rule or model
instruction cannot impose a cumulative cross-agent limit. Only trusted cells which report local
errors to the owner can support the strict policy.

## Credential handling

- Key only in the private `.env`; never on a command line (flags such as `--key` are refused), in a
  prompt to the agent, in committed files, or in examples (`.env.example` has names only).
- Previews, `status`, `diagnose`, errors and `--json` output pass through a redactor that removes the
  key and any Bearer value.
- Do not `source` the `.env` file.

## Operate

| Task | Command |
|---|---|
| Status (no values) | `scripts/integrations/cisco-iq-enable.sh status` |
| Diagnose offline | `scripts/integrations/cisco-iq-enable.sh diagnose` |
| Diagnose with the network | `scripts/integrations/cisco-iq-enable.sh diagnose --live` (opt-in; MCP initialize, tools/list and one read-only `describe` probe; `--no-tool-probe` skips the probe) |
| Classify a captured tool result | `scripts/integrations/cisco-iq-enable.sh explain-error --file result.json [--seen '[["code","/at"]]'] [--request original.json]` (offline; documented error model; `--request` checks that `suggestedRequest` keeps the approved scope) |
| Explain coverage and entitlement for a saved asset | `scripts/integrations/cisco-iq-enable.sh explain-coverage --file asset.json [--as-of YYYY-MM-DD]` (offline; spec 223 rules: the source line status governs, inclusive UTC dates, highest tier by ordinal, a null tier hides findings) |
| Lint a query body | `scripts/integrations/cisco-iq-enable.sh lint-query --file query.json` (offline; spec 224: documented string methods, nulls in lists, `max`, `count` with `after`, grouped and nested rules) |
| Rotate the key | `printf '%s' "$NEW" | scripts/integrations/cisco-iq-enable.sh rotate --key-stdin` (backs up the env file privately, changes only the key) |
| Change region or host | `scripts/integrations/cisco-iq-enable.sh update --region emea` / `update --host global` |
| Disable | `scripts/integrations/cisco-iq-enable.sh disable` (keeps the key) or `disable --purge-credential` |
| Qualify a binding before use | `scripts/integrations/cisco-iq-enable.sh qualify [--expect-account ID]` (live, read-only: config override, connectivity, read-only readiness, one `iam.account` read) |
| Tool policy report | `scripts/integrations/cisco-iq-enable.sh policy-check --documented`, `--live` or `--tools-file tools.json` |

### Diagnose statuses

`diagnose` reports exactly one status. `--json` is the support output; it is redacted.

| Status | Meaning (documented cause where Cisco IQ documents one) | Action |
|---|---|---|
| `NOT_ENABLED` | no registration, or an unknown URL | `enable --region <emea\|us\|apjc>` |
| `KEY_UNSET` | no key in the private env file | `rotate --key-stdin` |
| `ENV_PERMISSIONS` | env file readable by others | `chmod 600` |
| `DUPLICATE_AUTH_HEADER` | the registration has more than one `Authorization` header; Cisco IQ answers 401 | `update` |
| `REGION_SIGNAL_MISSING` | global host without a valid `X-IQ-Region`, or HTTP 400 `{"error":"Missing required region signal"}` | use the regional host, or `update --region` |
| `AUTH_FAILURE` | HTTP 401. Documented causes: key malformed, unknown, expired, revoked or deactivated; inactive owner/account or unusable key assignment; host or `X-IQ-Region` not the account's region; more than one `Authorization` header | check the key's `status` and `expiresAt`, the owner and account, the region |
| `AUTH_HEADER_MISSING` | HTTP 403: per the guide, the request had no `Authorization` header | check proxies and the registration header |
| `TRANSPORT_FAILURE` | DNS, TLS, timeout, or another HTTP status | check reachability |
| `ZERO_TOOLS` | authenticated, a valid empty tool list (every page). Not a documented outcome: every supported role gets at least `discover`, `describe`, `query` | ask an administrator to check the key assignment; `policy-check --live` |
| `RPC_ERROR` | `initialize` or `tools/list` returned a JSON-RPC error (spec 226) | a protocol failure, not a permissions problem; check gateways, retry |
| `MALFORMED_RESPONSE` | no result object, no tools array, a repeated cursor, or an empty probe envelope | check proxies between this host and Cisco IQ |
| `INCOMPATIBLE_PROTOCOL` | `initialize` negotiated a protocol version this client does not speak | update NetClaw; report the version |
| `TOOL_LIST_DRIFT` | authenticated, but the advertised tools differ from the documented set (`discover`, `describe`, `query`, plus `mutate` for an administrator role): a read tool is missing or an undocumented tool appears. Undocumented tools stay blocked | `policy-check --live`; review the policy before allowing anything |
| `TOOL_ERROR` | HTTP 200, but the read-only `describe` probe (`{"name": "assessment.finding"}`) returned a tool result marked `isError` (for example `FORBIDDEN`), or a JSON-RPC error. A `NOT_FOUND` from the probe counts as `OK`, because the tool path works | act on the reported code (see the skill's `references/tool-errors.md`); `FORBIDDEN` means the owner's role |
| `OK` | offline checks pass (offline), or the documented tools are listed and the describe probe answered (`--live`) | - |

For a response, the report adds `http_status`, `www_authenticate` and `invalid_token`. The guide says
a 401 to a request that carries an `Authorization` header has
`WWW-Authenticate: Bearer realm="Cisco IQ", error="invalid_token"`, and that a malformed header gets
401, not 403. `invalid_token: true` means the key reached Cisco IQ and was rejected. A 401 without it
is what the 2026-12-11 probe saw for a request with no header at all, so diagnose then suggests
checking that nothing strips the header. `key_prefix_ok` reports whether the stored key starts with
`iqb_`.

## Agent policy

`config/cisco-iq-policy.json` is read-only and deny-by-default:

- **Allowed**: `discover`, `describe`, `query` (`verified: true`, source: the guide's Tools section as
  quoted in issue #391, read 2026-12-08). An allowlist entry counts **only with `verified: true`**;
  an unverified entry is reported as `unverified` and stays blocked (spec 225).
- **Denied by name**: `mutate`, the only documented write tool. Deny always wins over the allowlist.
- **Denied by pattern**: names containing a mutating verb segment (including `mutate` and
  `deactivate`), and names that start with `run` or `apply`. Inner segments such as
  `get_run_history` are not matched.
- **Unlisted**: any other advertised tool is blocked until an administrator reviews
  `policy-check --live` and adds it with `verified: true`.

Three things are reported separately and never inferred from each other:

| Report | Meaning | Command |
|---|---|---|
| Connectivity | The endpoint answers and the key authenticates | `diagnose --live` |
| Policy classification | Each advertised tool: allowed, denied, unverified, unlisted | `policy-check` |
| Read-only readiness | All three verified reads must be present. An advertised `mutate` (an administrator key) or any unknown or unverified tool means **not ready** | `policy-check`, `qualify` |

`scripts/integrations/cisco-iq-enable.sh policy-check --documented` prints `allowed: discover, describe, query`,
`denied: mutate` and `read-only ready: no`, because the documented set includes `mutate`. A tool list alone proves neither
row-level access nor an active DefenseClaw policy. A native server filter limits exposed tools.
The offline policy file classifies names and grants no access by itself.

### One account per binding (spec 225)

Bind each key to the intended account. The region selects only an endpoint. For
several customer accounts, use one binding each:

- one isolated runtime (its own NetClaw home or Risk member), so each has its own `openclaw.json`
  and private `.env`;
- one account and one dedicated service-account-owned key, with no account switching inside a runtime;
- the expected account recorded: `enable --region <r> --account <account-id>` (or `update --account`),
  stored as `CISCO_IQ_ACCOUNT_ID`, which is not a secret;
- `scripts/integrations/cisco-iq-enable.sh qualify` passing before any business query. It checks, in order:
  - configuration within the selected home,
  - private credential permissions, unambiguous headers, transport, region and connectivity,
  - read-only readiness,
  - one read of `entity:iam.account` with exactly one valid row matching the expected ID and an explicit null `after`. Missing, malformed, additional, duplicate or paged identities fail. `--expect-account` may supply an absent administrator expectation but cannot override a configured account. The bounded runner always requires the stored account.

  An unsafe installation returns its diagnostic finding. Other outcomes include `BOUND`, `ACCOUNT_MISMATCH`, `ACCOUNT_UNVERIFIED` (for example a `FORBIDDEN` account
  read), `BINDING_UNKNOWN` or `CONFIG_OVERRIDE_CONFLICT`. Exit status is zero only when bound and ready.

Route each request to the member bound to that account through the existing federation and member
authorization. Do not infer the account from region or tool names. On any change of user, customer,
member, account or key, discard cached rows and metadata and reauthorize. Conversation context can
narrow a request, never grant access. Rotating one member's key leaves the others' files untouched
(tested with two same-region homes).

Vendor-side enforcement (that Cisco IQ refuses a write, or rows outside the account) is **not
verified**: there is no live key. The `iam.account` probe is mock-tested only; the key assignment may
not be allowed to read it, which `qualify` reports as `ACCOUNT_UNVERIFIED` (not ready).

## Evidence levels (spec 226)

Every capability claim names its level. They are not interchangeable:

| Level | What it shows | Example |
|---|---|---|
| Documented | The guide or OpenAPI publishes it | `list:asset.physicalAsset` in `x-actions` |
| Advertised | The selected session lists the tool or confirms a name | `tools/list` and `describe` |
| Authorized | The caller has approval and fresh evidence for this account and population | A role name by itself is insufficient |
| Runtime-tested | A real Gateway and controlled provider processed synthetic evidence | Capped skill and discovery recovery |
| Unavailable or incomplete | The result cannot support a claim | Expired reference, incomplete child page or hidden finding |
| Static inspection | NetClaw's text and fixtures use only published names | field-table test against `openapi-fields.json` |
| Offline execution | NetClaw's code behaves correctly on synthetic replies | RPC error is `RPC_ERROR`, not `ZERO_TOOLS` |
| Authenticated live | A real key against a real account returned it | none yet (no approved test account) |

With no authorization, live checks are **skipped, never passed**. A published field is not proof that
it can be filtered, sorted or used as a `query` root; a list action is metadata, not permission to
call it. `product.Product` is the schema type and `product.product` is its wire discriminator, but the Product API has no top-level list,
so whether `query.from` accepts `entity:product.product` is unverified: reach products through
relationships.

`diagnose --live` keeps outcomes apart:

- transport (HTTP, TLS, proxies; an HTML 403 is `TRANSPORT_FAILURE` before the API);
- RPC validity (`RPC_ERROR`, `MALFORMED_RESPONSE`, `INCOMPATIBLE_PROTOCOL`);
- tool availability (`ZERO_TOOLS` only for a valid empty list, every `nextCursor` page consumed);
- lookup: the `describe` probe reports `NOT_FOUND` as connectivity only, not name resolution.

A `traceparent` trace id is shown when the response carries one, and never invented. These checks
use synthetic fixtures, not captured Cisco IQ traffic.

## Validate without credentials

```bash
bash tests/cisco-iq/run-tests.sh
python3 scripts/dev/run-contract-tests.py --suite cisco-iq
```

Offline only: a loopback mock stands in for the endpoint. Live connectivity is reported as
`NEEDS_LIVE_CREDENTIALS` and is not counted as a pass.

## Skill

**Spec 224 (#443):** a device counts as assessed only when it is visible, fully read **and** has
evaluation evidence for the asked check (`PASS`, `FAIL`, `WARNING` or `NOT_APPLICABLE`). `ERROR`, an
empty list or an unrelated `PASS` is not evidence, and a null effective tier hides findings. W2 reads
all results, not FAIL only. Page two of an ordinary read drops `count`; grouped and nested paging are
distinct. Plain `startsWith`/`endsWith` are not supported. Null handling is always stated explicitly.
A requested severity filter is never widened. See `references/assessment-evidence.md`.

**Spec 223 (#442):** the skill plans any question from the schema instead of starting from assets.
It writes down the population, facts and evidence, then uses `discover` and `describe` to choose a
path. With explicit approval and remaining calls it may try up to three equivalent paths (expand, reference read, inverse
filter). `FORBIDDEN` ends that fact. It never joins sources on hostname alone. Every answer carries
a ledger of requested, covered and unresolved records with sources. New references:
`query-planning.md`, `coverage-entitlement.md`, and `api-coverage.md`. The [read matrix](../workspace/skills/cisco-iq/references/api-coverage.md)
covers 166 current GET/HEAD operations from five schemas. It identifies 64 candidate roots,
28 relationships, 64 record routes and ten gaps. The comparison with 171 historical reads
retains the 13 Automation and Service Delivery rows absent from the downloads and eight additions.
The supported workflows are mock-tested, not live-validated.


`workspace/skills/cisco-iq/SKILL.md` (spec 214) covers assets, vulnerability findings on approved
devices, advisories, field notices, end-of-life and coverage, bugs, and correlation with an
investigation, using only the documented read tools. Its rules:

- **Describe first**: the agent calls `describe` on an entity before its first `query`, and
  uses only the fields it returns.
- **Paging**: `max` of 100 or less, a stable `orderby`, and the agent follows `after` until it
  is `null`.
- **Null severity**: a severity filter drops findings without a severity unless the request adds
  `|| severity == null`.
- **Three-state coverage**: each device is reported as assessed, not found or not visible, or
  incomplete. An empty result is never "all clear".

Request examples and the field table are in `workspace/skills/cisco-iq/references/`. Every field
was checked against the OpenAPI specs (fetched 2026-12-11; the derived list is
`tests/cisco-iq/fixtures/openapi-fields.json`, regenerated with
`tests/cisco-iq/extract_openapi_fields.py`). Paths the schema cannot prove are marked
"confirm via describe".

None of the workflows is live-validated (mock-tested, not live-validated). Availability of any
field depends on the account's data and the effective key permissions. Row-level policy can hide
records, so an empty answer is not proof of absence.

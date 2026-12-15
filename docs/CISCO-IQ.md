# Cisco IQ remote MCP

Specs 191 and 213 (issues #346, #391). NetClaw connects to Cisco's official Cisco IQ remote MCP server
through its existing native remote MCP support. There is no custom adapter, no local Cisco IQ server
and no credential service. Everything below can be run by an administrator without an AI operator.

## Sources and what was verified

- **Official guide** (https://iq.cisco.com/apidocs/mcp-server). It returns HTTP 403 to automated
  clients (checked 2026-11-11 and 2026-12-11). Its sections on key permissions, tools, connection
  and the HTTP status table were read in a browser on **2026-12-08** and are quoted verbatim in
  issue #391. This document follows those quotes. Spec 213 corrected the rules that spec 191 had
  taken from issue #346 before the guide was readable.
- **OpenAPI specs** (`https://iq.cisco.com/model/openapi/en/iq-<name>.openapi-en.yaml` for
  `assessment`, `asset`, `product`, `system`, `iam`) can be fetched without authentication (HTTP 200,
  2026-12-11). They confirm the `X-IQ-Region` rule for the global host.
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

For an agent that runs without a person, the guide says to use a **service-account-owned key** whose
owner has **exactly the role the agent needs**. A service-account-owned key receives only `discover`,
`describe` and `query`, never `mutate`, which matches NetClaw's read-only policy.

The key has no role of its own: it acts as its owner, with the owner's permissions at the time of
each call. If the owner has more than one role, Cisco IQ selects one, so use an owner with exactly
one. Cisco IQ checks the key and its owner on every call; a change to the key or to the owner's role
applies to the next call, even in a session that is already open. Keys expire.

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
printf '%s' "$CISCO_IQ_KEY" | scripts/cisco-iq-enable.sh enable --region us --key-stdin
# or run without --key-stdin in a terminal for a hidden prompt
scripts/cisco-iq-enable.sh enable --region us --dry-run          # redacted preview
# optional: global host with X-IQ-Region (the region is still required)
printf '%s' "$CISCO_IQ_KEY" | scripts/cisco-iq-enable.sh enable --region emea --host global --key-stdin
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
  "headers": {"Authorization": "Bearer ${CISCO_IQ_API_KEY}"},
  "env": {"CISCO_IQ_API_KEY": "${CISCO_IQ_API_KEY}"}
}
```

With `--host global` the URL is `https://iq.cisco.com/mcp` and `headers` also holds
`"X-IQ-Region": "EMEA"` (or `US`, `APJC`). The header is a template; the resolved value is never
written to configuration. It is not pre-seeded in `config/openclaw.json` because the region is
mandatory. Reload the OpenClaw MCP runtime afterwards.

**Upgrading from 2.0.0:** run `scripts/cisco-iq-enable.sh update`. It rewrites the registration with
`"transport": "streamable-http"` (OpenClaw otherwise selects legacy SSE for a URL-only entry, see
spec 201) and keeps the region, host and key.

## Credential handling

- Key only in the private `.env`; never on a command line (flags such as `--key` are refused), in a
  prompt to the agent, in committed files, or in examples (`.env.example` has names only).
- Previews, `status`, `diagnose`, errors and `--json` output pass through a redactor that removes the
  key and any Bearer value.
- Do not `source` the `.env` file.

## Operate

| Task | Command |
|---|---|
| Status (no values) | `scripts/cisco-iq-enable.sh status` |
| Diagnose offline | `scripts/cisco-iq-enable.sh diagnose` |
| Diagnose with the network | `scripts/cisco-iq-enable.sh diagnose --live` (opt-in; MCP initialize, tools/list and one read-only `describe` probe; `--no-tool-probe` skips the probe) |
| Classify a captured tool result | `scripts/cisco-iq-enable.sh explain-error --file result.json [--seen '[["code","/at"]]'] [--request original.json]` (offline; documented error model; `--request` checks that `suggestedRequest` keeps the approved scope) |
| Explain coverage and entitlement for a saved asset | `scripts/cisco-iq-enable.sh explain-coverage --file asset.json [--as-of YYYY-MM-DD]` (offline; spec 223 rules: the source line status governs, inclusive UTC dates, highest tier by ordinal, a null tier hides findings) |
| Lint a query body | `scripts/cisco-iq-enable.sh lint-query --file query.json` (offline; spec 224: documented string methods, nulls in lists, `max`, `count` with `after`, grouped and nested rules) |
| Rotate the key | `printf '%s' "$NEW" | scripts/cisco-iq-enable.sh rotate --key-stdin` (backs up the env file privately, changes only the key) |
| Change region or host | `scripts/cisco-iq-enable.sh update --region emea` / `update --host global` |
| Disable | `scripts/cisco-iq-enable.sh disable` (keeps the key) or `disable --purge-credential` |
| Qualify a binding before use | `scripts/cisco-iq-enable.sh qualify [--expect-account ID]` (live, read-only: config override, connectivity, read-only readiness, one `iam.account` read) |
| Tool policy report | `scripts/cisco-iq-enable.sh policy-check --documented`, `--live` or `--tools-file tools.json` |

### Diagnose statuses

`diagnose` reports exactly one status. `--json` is the support output; it is redacted.

| Status | Meaning (documented cause where Cisco IQ documents one) | Action |
|---|---|---|
| `NOT_ENABLED` | no registration, or an unknown URL | `enable --region <emea\|us\|apjc>` |
| `KEY_UNSET` | no key in the private env file | `rotate --key-stdin` |
| `ENV_PERMISSIONS` | env file readable by others | `chmod 600` |
| `DUPLICATE_AUTH_HEADER` | the registration has more than one `Authorization` header; Cisco IQ answers 401 | `update` |
| `REGION_SIGNAL_MISSING` | global host without a valid `X-IQ-Region`, or HTTP 400 `{"error":"Missing required region signal"}` | use the regional host, or `update --region` |
| `AUTH_FAILURE` | HTTP 401. Documented causes: key malformed, unknown, expired, revoked or deactivated; owner or account not active, or owner has no role; host or `X-IQ-Region` not the account's region; more than one `Authorization` header | check the key's `status` and `expiresAt`, the owner and account, the region |
| `AUTH_HEADER_MISSING` | HTTP 403: per the guide, the request had no `Authorization` header | check proxies and the registration header |
| `TRANSPORT_FAILURE` | DNS, TLS, timeout, or another HTTP status | check reachability |
| `ZERO_TOOLS` | authenticated, a valid empty tool list (every page). Not a documented outcome: every supported role gets at least `discover`, `describe`, `query` | ask an administrator to check the owner's role; `policy-check --live` |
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
| Read-only readiness | Every advertised tool is a verified read tool. An advertised `mutate` (an administrator key) or any unknown or unverified tool means **not ready** | `policy-check`, `qualify` |

`scripts/cisco-iq-enable.sh policy-check --documented` prints `allowed: discover, describe, query`,
`denied: mutate` and `read-only ready: no`, because the documented set includes `mutate`. A
service-account key without `mutate` is ready. NetClaw's native remote client has no per-tool gate,
so enforcement is the skill's instructions plus DefenseClaw when it is enabled
(`defenseclaw tool block <name>`; the policy report prints the commands). This check does not verify
DefenseClaw's blocks. Without DefenseClaw the policy is not a hard technical control.

### One account per binding (spec 225)

Cisco IQ keys act as their owner in one account. The region is an endpoint, not an identity. For
several customer accounts, use one binding each:

- one isolated runtime (its own NetClaw home or Risk member), so each has its own `openclaw.json`
  and private `.env`;
- one account and one dedicated service-account-owned key, with no account switching inside a runtime;
- the expected account recorded: `enable --region <r> --account <account-id>` (or `update --account`),
  stored as `CISCO_IQ_ACCOUNT_ID`, which is not a secret;
- `scripts/cisco-iq-enable.sh qualify` passing before any business query. It checks, in order:
  - no conflicting `OPENCLAW_CONFIG_PATH`;
  - connectivity;
  - read-only readiness;
  - one read of `entity:iam.account` that must return exactly the expected account.

  It reports `BOUND`, `ACCOUNT_MISMATCH`, `ACCOUNT_UNVERIFIED` (for example a `FORBIDDEN` account
  read), `BINDING_UNKNOWN` or `CONFIG_OVERRIDE_CONFLICT`, and exits 0 only when bound and ready.

Route each request to the member bound to that account through the existing federation and member
authorization. Do not infer the account from region or tool names. On any change of user, customer,
member, account or key, discard cached rows and metadata and reauthorize. Conversation context can
narrow a request, never grant access. Rotating one member's key leaves the others' files untouched
(tested with two same-region homes).

Vendor-side enforcement (that Cisco IQ refuses a write, or rows outside the account) is **not
verified**: there is no live key. The `iam.account` probe is mock-tested only; an owner role may
not be allowed to read it, which `qualify` reports as `ACCOUNT_UNVERIFIED` (not ready).

## Evidence levels (spec 226)

Every capability claim names its level. They are not interchangeable:

| Level | What it shows | Example |
|---|---|---|
| Documented | The guide or OpenAPI publishes it | `list:service-delivery.workspace` in `x-actions` |
| Static inspection | NetClaw's text and fixtures use only published names | field-table test against `openapi-fields.json` |
| Offline execution | NetClaw's code behaves correctly on synthetic replies | RPC error is `RPC_ERROR`, not `ZERO_TOOLS` |
| Authenticated live | A real key against a real account returned it | none yet (no approved test account) |

With no authorization, live checks are **skipped, never passed**. A published field is not proof that
it can be filtered, sorted or used as a `query` root; a list action is metadata, not permission to
call it. `product.product` is a valid concrete model name, but the Product API has no top-level list,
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
python3 scripts/run-contract-tests.py --suite cisco-iq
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
path. When a path fails it tries at most three equivalent paths (expand, reference read, inverse
filter). `FORBIDDEN` ends that fact. It never joins sources on hostname alone. Every answer carries
a ledger of requested, covered and unresolved records with sources. New references:
`query-planning.md`, `coverage-entitlement.md`, and `api-coverage.md`. The last lists all 171
documented reads in the seven OpenAPI specs with their candidate MCP routes and 10 gaps; all are
documented, not live-verified. Mock-tested, not live-validated.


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
field depends on the account's data and the key owner's permissions. Row-level policy can hide
records, so an empty answer is not proof of absence.

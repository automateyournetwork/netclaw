# Data model: NetAPI threat check (spec 217)

All entities are in-memory JSON produced by `workspace/skills/netapi-threat-check/scripts/netapi_plan.py`. Nothing is persisted.

## Candidate

| Field | Type | Notes |
|---|---|---|
| `value` | string | Normalized IP (IPv4-mapped IPv6 unwrapped) or lower-case domain |
| `kind` | `ip` \| `domain` | |
| `count` | integer | Hits / bytes / flows from the source export; 0 when absent. Ranking key |

## Exclusion

| Field | Type | Notes |
|---|---|---|
| `value` | string | As given (truncated to 120 characters) |
| `reason` | enum | `private`, `shared-cgnat`, `loopback`, `link-local`, `multicast`, `documentation`, `benchmarking`, `reserved`, `unspecified`, `unique-local`, `not-global`, `internal-domain`, `operator-excluded`, `invalid` |

## BatchPlan (`plan` output)

| Field | Type | Notes |
|---|---|---|
| `tool` | `check_compromised` | |
| `queued` | Candidate[] | At most `cap` entries, ranked by `count` desc, then input order |
| `excluded` | Exclusion[] | Never sent |
| `truncated` | integer | Public candidates over the cap: **not checked** |
| `duplicates` | integer | Repeated inputs merged (counts summed) |
| `batches` | string[][] | At most `per_minute` values each |
| `pace_seconds` | integer | 60: wait between batches |
| `limits` | object | The published limits the plan respects |

## BrandPlan (`brands` output)

| Field | Type | Notes |
|---|---|---|
| `tool` | `search_new_domains` | |
| `queued` | string[] | At most 6 terms, 4-100 chars, `[a-z0-9.-]` |
| `rejected` | `{value, reason}`[] | `too-short`, `too-long`, `invalid-characters`, `duplicate`, `over-cap` |

## LookupResult (`classify` output, one per indicator)

| Field | Type | Notes |
|---|---|---|
| `value` | string | Bounded, control characters removed |
| `status` | enum | `listed-now`, `listed-earlier`, `not-listed`, `not-assessed` |
| `detail` | object | Only `type`, `first_seen`, `last_seen`, `block_reason`, `threat_type`, `matched_value`, all bounded strings or null |
| `reason` | string | For `not-assessed`: `rate-limited`, `tool-error`, `unparseable` |

The `classify` summary adds `counts` per status, the fixed `not_listed_means` sentence and the `attribution` string.

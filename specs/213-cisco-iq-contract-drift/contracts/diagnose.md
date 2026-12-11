# Contract: `scripts/cisco-iq-enable.sh diagnose` (spec 213)

Exit 0 only for `OK`; 1 for every other status. `--json` prints the report; every string passes through `redact()`.

## Offline checks (in order; first match wins)

| Status | Condition |
|---|---|
| `NOT_ENABLED` | no `cisco-iq-mcp` registration, or the URL is neither a regional endpoint nor the global host |
| `KEY_UNSET` | `CISCO_IQ_API_KEY` missing from the private env file |
| `ENV_PERMISSIONS` | env file mode has group/other bits |
| `DUPLICATE_AUTH_HEADER` | the registration has more than one header named `authorization` (any case) |
| `REGION_SIGNAL_MISSING` | global host and `X-IQ-Region` missing or not `US`/`EMEA`/`APJC` |
| `OK` (offline) | all of the above pass and `--live` was not given |

## Live mapping (`--live`: MCP `initialize`, `notifications/initialized`, `tools/list`)

| HTTP / result | Status | Documented cause (issue #391) |
|---|---|---|
| 400 with body `Missing required region signal`, or any 400 on the global host | `REGION_SIGNAL_MISSING` | global host without a valid `X-IQ-Region` |
| 401 | `AUTH_FAILURE` | one of: key malformed/unknown/expired/revoked/deactivated; owner or account not active, or owner has no role; host or `X-IQ-Region` not the account's region; more than one `Authorization` header |
| 403 | `AUTH_HEADER_MISSING` | the request had no `Authorization` header |
| other HTTP status, DNS, TLS, timeout | `TRANSPORT_FAILURE` | - |
| 200 and an empty tool list | `ZERO_TOOLS` | not a documented outcome for any supported role |
| 200 and tools listed | `OK` | - |

Report members added when a response was received: `http_status`, `www_authenticate` (header value, redacted), `invalid_token` (`true` when the header carries `error="invalid_token"`). `key_prefix_ok` is reported whenever a key is stored.

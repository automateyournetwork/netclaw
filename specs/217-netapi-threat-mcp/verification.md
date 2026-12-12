# Verification: NetAPI threat check (spec 217, release 2.0.6)

**Date**: 2026-12-11
**Branch**: `217-netapi-threat-mcp`

## Summary

| Area | Status |
|---|---|
| Public endpoint: `initialize`, `tools/list`, `check_compromised` (8.8.8.8, example.com) | **Live-validated**, 2026-12-11 |
| Account endpoint without a token answers 401 | **Live-validated** (one unauthenticated `initialize`) |
| `scripts/netapi-enable.sh diagnose --live` and `policy-check --live` (public mode) | **Live-validated** (`initialize` + `tools/list` only) |
| Account mode with `NETAPI_TOKEN` (`/mcp`, bearer header, `lookup_domain`/`lookup_ip`) | **Mock-tested, not live-validated**: no NetAPI token was available |
| `search_new_domains` and the context tools | **Mock-tested, not live-validated**: deliberately not called (benign-input rule; only `check_compromised` on two public values was allowed) |
| Registration inside a running OpenClaw gateway | **Not exercised**: no gateway in this environment. The entry has the same shape as the live-proven `nerdgram-mcp` fix (1.27.1) |
| Planner, classifier, policy, admin script, joins, docs | Offline contract suite, 66/66 |

## Live run (public endpoint, benign inputs only)

Command: `NETAPI_LIVE=1 bash tests/netapi/live-api.sh --transcript ...`, run at 2026-12-11T21:31:56Z from a developer workstation. No `NETAPI_TOKEN` in the environment. Requests sent, in order and nothing else:

1. `POST https://mcp.netapi.com/mcp/public` `initialize` (protocol `2025-06-18`): **200**, `application/json`, 387 ms
2. `notifications/initialized`: **202**
3. `tools/list`: **200**, 9 tools
4. `tools/call check_compromised {"value": "8.8.8.8"}`: **200**
5. `tools/call check_compromised {"value": "example.com"}`: **200**
6. `POST https://mcp.netapi.com/mcp` `initialize`, no Authorization header: **401**

Redacted transcript: [`evidence/live-transcript-20261211.json`](evidence/live-transcript-20261211.json) (sha256 `3ffd52ad91452025efe94d9a9ec787b19cffee9c0d3c5c8e9c786dfac36a7116`). It holds the full request and response bodies; no Authorization header was sent, and the script redacts any bearer value if one is set.

Script output:

```
### NetAPI live check against https://mcp.netapi.com/mcp/public (keyless) ###
  ok   initialize -> 200 (got 200)
  info protocolVersion=2025-06-18 serverInfo={"name": "netapi", "version": "0.3.0"}
  ok   tools/list -> 9 tools
  info tools: check_compromised, dns_provider_info, domain_rank, list_zones, registrar_info, search_new_domains, tld_stats, top_1m, top_websites
  ok   public tool set is exactly the 9 free tools
  ok   no account-only tool on the public endpoint
  ok   every tool is annotated readOnlyHint (9/9)
  ok   check_compromised 8.8.8.8 -> 200, parseable JSON (got 200)
  info 8.8.8.8: keys=['block_reason', 'first_seen', 'last_seen', 'listed_ever', 'listed_now', 'lists', 'matched_value', 'note', 'registrar', 'source', 'threat_type', 'type', 'value']
  info 8.8.8.8: listed_now=False listed_ever=False
  ok   check_compromised example.com -> 200, parseable JSON (got 200)
  info example.com: keys=[... same 13 keys ...]
  info example.com: listed_now=False listed_ever=False

### Account endpoint https://mcp.netapi.com/mcp ###
  ok   initialize without a token -> 401 (got 401)
  info NETAPI_TOKEN unset: account tools/list not exercised
FAIL: 0
```

### Recorded facts

| Fact | Value |
|---|---|
| Protocol version | `2025-06-18` |
| Server | `netapi` `0.3.0`; capabilities `tools.listChanged`, `resources.listChanged` |
| Session | Stateless: no `Mcp-Session-Id`; JSON responses (not SSE) |
| Tool list (public) | `check_compromised`, `dns_provider_info`, `domain_rank`, `list_zones`, `registrar_info`, `search_new_domains`, `tld_stats`, `top_1m`, `top_websites` (9; all `readOnlyHint: true`) |
| `check_compromised` 8.8.8.8 | `type: ip`, `listed_now: false`, `listed_ever: false`, note "Not in the compromised IP feed (live list or the last 30 days).", source "NetAPI Nightwatch compromised IP feed, updated hourly (CC BY 4.0)" |
| `check_compromised` example.com | `type: domain`, `listed_now: false`, `listed_ever: false`, note "Not in the current or historical compromised feed.", source "NetAPI compromised feed, updated daily (CC BY 4.0)" |
| Account endpoint, no token | 401 `{"error": "", "error_description": "Sign in with your NetAPI account, or use /mcp/public for the free tools without an account."}` |
| Server `instructions` | Asks clients to cite netapi.com. Treated as data; the attribution requirement comes from CC BY 4.0 |

The issue listed seven tools; the live list has nine (`top_1m` and `list_zones` too). Both are allowed by policy and unused by the skill.

### Admin script, live (public mode, temp runtime home)

At 2026-12-11T21:42:42Z: `scripts/netapi-enable.sh diagnose --live` -> `OK`, "Connected (public mode, protocol 2025-06-18); 9 tool(s)". `policy-check --live` -> 9 allowed, 0 denied, 0 unlisted. Each run sent `initialize`, `notifications/initialized` and `tools/list` only.

Live total for the day: 6 requests from the live script plus 6 from the two admin runs, all far inside 30 a minute.

## Offline gates

| Command | Exit |
|---|---|
| `python3 scripts/run-contract-tests.py --suite netapi --prepare` | 0 (PASS, `NEEDS_LIVE_CREDENTIALS` for the opt-in `NETAPI_LIVE`) |
| `python3 scripts/run-contract-tests.py --suite netapi` | 0 (66 passed, 0 failed) |
| `python3 tests/runner/test_run_contract_tests.py` | 0 |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/build-catalog.py --check` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 |
| `python3 scripts/reconcile-mcp.py --surface catalog / dependencies / docs / portability / skill-limits / packages / meraki-ids` | 0 each |
| `python3 scripts/reconcile-mcp.py` (all surfaces) | 1, **startup surface only**: 25 untouched stdio servers cannot import modules missing from this workstation's system Python (`fastmcp_tasks`, `fastmcp.utilities.async_utils`, `networkx`, `pytz`, `tweepy`). `netapi-mcp` is remote and is not launched by that surface. Pre-existing environment state, not caused by this change |
| `pytest tests/unit/test_mcp_env_defaults.py tests/test_setup_catalog.py tests/test_readme_traceability_210.py tests/unit/test_plan_steps_routing.py` (unit contract venv) | 0 (24 passed, 1 skipped) |
| `bash -n scripts/lib/install-steps.sh`, `node --check ui/netclaw-visual/server.js` | 0 |

`ruff` is not installed in this environment; the two new Python files were not linted with it.

## What the offline suite proves

- Shipped registration is exactly `{url: https://mcp.netapi.com/mcp/public, transport: streamable-http}`: no header, env or command.
- `account --token-stdin` writes the bearer **template** into the runtime config, the value only into the private `.env` (0600); a token argument is refused; the value never appears in output; `public --purge-token` restores keyless and removes it; `diagnose` flags a missing `transport`.
- Policy allows the 9 recorded public tools and the 3 account tools, denies `get_download_url`, and leaves unknown tools blocked.
- Planner: every named special-purpose range (RFC 1918, CGNAT, loopback, link-local, multicast, benchmarking, documentation v4/v6, unspecified, reserved, broadcast, ULA, IPv4-mapped private) and internal name is excluded with its reason; nothing non-global is ever queued; default cap 25, hard cap 100, batches of at most 25 per minute; all-private input is "not an all-clear"; brand searches capped at 6.
- Classifier: listed-now / listed-earlier / not-listed / not-assessed (rate-limited, unparseable, non-boolean), the fixed not-listed sentence, the attribution, the incomplete flag; a synthetic prompt-injection string is bounded, stripped of bidi controls, and only known fields survive.

## Known limitations

- Token mode is mock-tested, not live-validated.
- Re-running the installer may restore the keyless template entry over an account-mode runtime entry; the operator re-runs `account`. Falling back is the safe direction.
- Anonymous limits are enforced per client IP by NetAPI; several NetClaws behind one NAT share them.
- `docs/reference/*` was not regenerated (`scripts/build-hud-reference.py` runs at HUD upgrade); regenerating it only shifts line numbers.

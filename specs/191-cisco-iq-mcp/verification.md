# Verification notes: spec 191 (Cisco IQ remote MCP)

Date: 2026-11-11. Host: macOS, Python 3.14 system interpreter (contract runner uses 3.12 per manifest).

## Run, with real results

| Check | Result |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` | 35 tests (14 enable, 13 operate, 8 policy/docs): all pass; offline, loopback mocks only |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | PASS (4.0 s); `NEEDS_LIVE_CREDENTIALS` reported separately, not counted as a pass |
| `python3 tests/runner/test_run_contract_tests.py` | 19 passed, 0 failed |
| `python3 scripts/build-catalog.py` / `check-catalog-metadata.py` | PASS (113 components, 241 skills) |
| `python3 scripts/verify-catalog-coverage.py` | PASS, zero unexplained gaps |
| `python3 scripts/verify-inventory-counts.py` | PASS (241 skills, 179 MCP integrations; README/SOUL updated) |
| `python3 scripts/verify-spec-artifacts.py` | PASS |
| `python3 scripts/check-catalog-links.py` | 0 dead (3 needs_review, pre-existing) |
| `tests/test_setup_*.py` (277 tests, `PYTHONPATH=tests`) | OK (32 skipped). Required updating `config/components/effects.json`, `scripts/lib/plan-steps.sh` and `tests/fixtures/setup/catalog-baseline.json` |
| `python3 scripts/reconcile-mcp.py` (exit read directly) | exit 1, same as main: `dependencies` (humanrail pin) and `startup` (31 servers missing modules on this host). Surfaces `catalog`, `docs`, `portability`, `packages`, `meraki-ids` pass. No cisco-iq entry in any failure |
| Real-endpoint smoke | `diagnose --live` with a deliberately bogus key against the real US endpoint returned `AUTH_FAILURE` (HTTP 401); the key was not printed |

## Findings applied from /speckit.analyze
F1: both `~/.openclaw/openclaw.json` and `~/.openclaw/config/openclaw.json` are detected (tested). I1: non-HTTPS refused, plain HTTP only for loopback overrides (tested).

## NOT verified
- The official Cisco IQ guide (`https://iq.cisco.com/apidocs/mcp-server`) returned HTTP 403 to curl and a web-fetch tool. The contract (endpoints, Bearer, user-principal rule, expiry) is from issue #346 and is unconfirmed.
- No live key: acceptance of a valid Bearer key, MCP `initialize`/`tools/list` behaviour on the real server (the client is tested against a mock only), session handling, SSE vs JSON replies, service-account zero-tool behaviour, expiry and permission inheritance.
- Cisco IQ tool names and schemas: unknown; none asserted. The policy allowlist ships empty. No workflow in the skill has been exercised.
- Whether the OpenClaw gateway resolves `${CISCO_IQ_API_KEY}` in `headers` for an entry written at runtime and reloads it; the shape mirrors the existing `meraki-mcp` entry but was not run against a live gateway.
- Per-tool enforcement: the native client has no gate; policy relies on skill instructions and DefenseClaw (not exercised here).
- SC-001 (under 2 minutes hands-on) is a manual claim, not tested.
- `scripts/trace-skill.py cisco-iq` shows `rag-mcp` as its integration (the tracer appears to match the word "coverage"); cosmetic, not investigated.
- Not done: GAIT session log, WordPress milestone post, HUD node beyond the generated `env-map.js` entry, `scripts/build-hud-reference.py` regeneration (it produces about 14k lines of unrelated churn on this tree, so `docs/reference/*` was left untouched).

## Re-verification 2026-12-08 (spec 213, issue #391)
Resolved from the "NOT verified" list above, using the guide's sections quoted verbatim in issue #391 (read 2026-12-08 in a browser; the page still returns 403 to automation): tool names (`discover`, `describe`, `query`, `mutate`), key ownership (corrected: service-account-owned keys receive the three read tools), the global host with `X-IQ-Region`, the `iqb_` key prefix, and the HTTP status table. The policy allowlist now holds the three read tools and denies `mutate`. Still NOT verified (no live key): acceptance of a real key, a real account's tool list, session handling, SSE vs JSON replies, gateway resolution of `${CISCO_IQ_API_KEY}`, and every skill workflow. Probe on 2026-12-11 without a credential: 401 (not the documented 403) for a request with no `Authorization` header. See `specs/213-cisco-iq-contract-drift/verification.md`.

## Query workflows (spec 214, issue #392)
Issue #392 asks for live `describe`/`query` verification of the vulnerability workflow, recorded here (redacted). **Not possible: no Cisco IQ API key was available on 2026-12-11.** The workflows are offline schema-checked (every example field against the OpenAPI specs fetched 2026-12-11, `tests/cisco-iq/fixtures/openapi-fields.json`) and mock-tested, not live-validated. Opt-in steps for an administrator with a key, to be recorded here with identifiers redacted: (1) `scripts/cisco-iq-enable.sh diagnose --live`; (2) in a NetClaw session ask for `describe` of `assessment.finding` and `asset.physicalAsset` and compare the returned fields with the field table in `workspace/skills/cisco-iq/references/query-workflows.md`, especially the rows marked "confirm via describe" (`asset.id` filter traversal, `procedureDef` `id` filter, tag keys); (3) one minimal `query` on `entity:assessment.finding` with `max: 1` and `count: true`.

## Tool errors (spec 215, issue #393)
Issue #393 asks for one live `describe` and one minimal `query`, and for one real error response to be captured so the mock can use its exact wire nesting. **Not done: no Cisco IQ API key was available on 2026-12-11.** The error handling is mock-tested, not live-validated, and the fixtures are marked `unverified-wire-shape`. Opt-in steps for an administrator with a key are in `specs/215-cisco-iq-tool-errors/quickstart.md`. `diagnose --live` now makes one read-only `describe` call, which `--no-tool-probe` skips.

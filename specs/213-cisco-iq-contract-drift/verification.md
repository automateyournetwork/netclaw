# Verification: spec 213 (Cisco IQ contract drift)

Date: 2026-12-11. Host: macOS, Python 3.14 system interpreter (contract runner per manifest). Branch `213-cisco-iq-contract-drift`.

**Status: mock-tested, not live-validated.** No Cisco IQ API key was available. Nothing below that needs a key was run against Cisco IQ.

## Gates run (exit codes read directly, not through a pipe)

| Command | Result |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` | exit 0. 58 tests: 14 enable, 13 operate, 8 policy/docs, 23 contract-drift (new). Loopback mocks only |
| `python3 scripts/run-contract-tests.py --suite cisco-iq --prepare` then `--suite cisco-iq` | exit 0. `PASS cisco-iq`; `NEEDS_LIVE_CREDENTIALS` (missing `CISCO_IQ_API_KEY`), not counted as a pass |
| `python3 tests/runner/test_run_contract_tests.py` | exit 0, 19 passed |
| `PYTHONPATH=tests pytest -q tests/test_setup_*.py` | exit 0, 262 passed, 33 skipped. Required refreshing `config/components/effects.json` (`sourceSha256` and the `component_install_cisco_iq` hash) after the installer echo text changed |
| `PYTHONPATH=tests pytest -q tests/test_setup_catalog.py tests/unit/test_mcp_env_defaults.py tests/test_readme_traceability_210.py` | exit 0, 22 passed, 1 skipped |
| `python3 scripts/build-catalog.py` / `check-catalog-metadata.py` | PASS (119 components, 245 skills); skill sha256 updated |
| `python3 scripts/verify-catalog-coverage.py` | PASS |
| `python3 scripts/check-catalog-links.py` | 0 dead, 3 needs_review (pre-existing) |
| `python3 scripts/verify-inventory-counts.py` | PASS (counts unchanged) |
| `python3 scripts/verify-spec-artifacts.py` | PASS (204 specs) |
| `python3 scripts/reconcile-mcp.py` | exit 1, same as main before this change: only `startup` fails (host lacks `fastmcp_tasks` and similar modules for 25 unrelated stdio servers). `catalog`, `dependencies`, `docs`, `meraki-ids`, `packages`, `portability`, `skill-limits` pass. No cisco-iq entry in any failure |

## Acceptance criteria (issue #391)

| Criterion | Evidence |
|---|---|
| No repo file claims service-account keys receive no tools, or that a user principal is required | `test_no_shipped_file_carries_the_inverted_rule` scans every tracked `.md/.py/.sh/.json/.js/.txt/.yaml` file (this spec's own folder and the test are excluded because they quote the old rule). It passes |
| `policy-check` against `{discover, describe, query, mutate}` allows exactly the three read tools and denies `mutate` | `policy-check --documented --json` gives `{"allowed": ["discover","describe","query"], "denied": ["mutate"], "unlisted": []}` (`test_documented_set_allows_exactly_the_read_tools`) |
| `diagnose` output matches the documented status causes | One mock test each for 400 region, 401 with and without `invalid_token`, 403, duplicate header (offline), and global host without region (offline). Every status is documented in `docs/CISCO-IQ.md` (test) |
| Spec 191 provenance records the 2026-12-08 re-verification | `specs/191-cisco-iq-mcp/spec.md` "Re-verification 2026-12-08", marked rows, and amended FR-009/FR-010/FR-014. Also `research.md` R9 and `verification.md` |

## Live observations (no credential sent)

On 2026-12-11T21:31Z: one unauthenticated `POST` each to `us-west-2`, `eu-central-1` and `ap-southeast-2` `.iq.cisco.com/mcp`, and two to `iq.cisco.com/mcp` (one without and one with `X-IQ-Region: US`). Every request got **401** `application/problem+json`, code `UNAUTHENTICATED`. The regional hosts sent `www-authenticate: Bearer realm="Cisco IQ", Session realm="Cisco IQ"`. The global host without the region header sent `Session realm` only.

The guide documents **403** for a request with no `Authorization` header. That was not reproduced. diagnose keeps the documented mapping (403 -> `AUTH_HEADER_MISSING`). It also reports a 401 that lacks `error="invalid_token"` as "the server did not see a usable Bearer credential". The OpenAPI specs were fetched with HTTP 200 (hashes in research.md R1).

## NOT verified

- Acceptance of a real key.
- The 401 `invalid_token` header on a real rejected key.
- The 400 region-signal body on a real keyed request to the global host.
- A real account's `tools/list`.
- Whether OpenClaw resolves `${CISCO_IQ_API_KEY}` and honours `transport: streamable-http` for this runtime-written entry. The `transport` behaviour itself was found live by spec 201 for NerdGram; it was not exercised for Cisco IQ.
- DefenseClaw enforcement of the deny list (DefenseClaw not run).
- That the role/tool matrix matches a real tenant (taken from the guide's quote).

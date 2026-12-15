# Verification: Spec 225 (issue #444)

**Mock-tested, not live-validated.** No Cisco IQ key was available. Run on 2026-12-15, stacked on spec 224.

| Check | Exit |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` (10 suites, incl. `test_runtime_security` 18 tests) | 0 |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | 0 after rebase on main with #455 |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 |
| `python3 scripts/prepare-release.py --check` | 0 (2.1.3) |

## Success criteria

- **SC-001**: met.
- **SC-002**: met. Readiness requires a non-empty set of verified read tools and nothing else; tests cover mutate, unknown, unverified and empty.
- **SC-003**: met. SKILL.md is 11,128 bytes.

## Issue #444 reproductions

| Reproduction | Result |
|---|---|
| 1. unverified allow entry | `unverified`, not allowed (`test_policy_docs`, `test_runtime_security`) |
| 2. two same-region members | rotation of A leaves B byte-identical; accounts kept |
| 3. scope-dropping `suggestedRequest` | `review_suggested_request`; enum-only fix still sent |

## Not verified

- Vendor-side refusal of writes and out-of-account rows.
- Whether every supported role may read `entity:iam.account`. A failure is reported as `ACCOUNT_UNVERIFIED`, not ready.
- The DefenseClaw block state. It is reported as unverified enforcement.

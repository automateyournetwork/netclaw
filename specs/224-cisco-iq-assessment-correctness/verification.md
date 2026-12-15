# Verification: Spec 224 (issue #443)

**Mock-tested, not live-validated.** No Cisco IQ key was available. Run on 2026-12-15, stacked on spec 223.

| Check | Exit |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` (9 suites, incl. `test_assessment_correctness` 19 tests) | 0 |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | 0 after rebase on main with #455 (before: manifest mismatch for `itential_gateway`, fixed by #455) |
| `python3 scripts/reconcile-mcp.py` (catalog, dependencies, docs, meraki-ids, packages, portability, skill-limits) | 0 |
| `python3 scripts/verify-spec-artifacts.py` | 0 |
| `python3 scripts/check-catalog-metadata.py` | 0 |
| `python3 scripts/prepare-release.py --check` | 0 (2.1.2) |

## Success criteria

- **SC-001**: met. Offline suite passes.
- **SC-002**: met. `lint-query` flags every published paging and method rule; tests cover each.
- **SC-003**: met. SKILL.md is 11,950 bytes (< 12 KB).
- **SC-004**: met. A/B/C coverage reporting is required by the skill and exercised by the reference assessment.

## Open

- Null semantics are taken from the OpenAPI text. The guide returns 403 to automation, so the explicit-clause rule is used because it is correct under both readings.
- Live paging and grouped-read behaviour need an approved test account.

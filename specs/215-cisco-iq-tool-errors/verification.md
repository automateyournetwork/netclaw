# Verification: spec 215 (Cisco IQ tool errors)

Date: 2026-12-11. Host: macOS, Python 3.14. Branch `215-cisco-iq-tool-errors` (stacked on 214).

**Status: mock-tested, not live-validated.** No Cisco IQ API key was available. The describe probe has never run against Cisco IQ, and no real error response has been captured. The fixtures are marked `unverified-wire-shape`.

## Gates run (exit codes read directly)

| Command | Result |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` | exit 0. 98 tests (75 earlier + 23 new in `test_tool_errors.py`) |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | exit 0. PASS; `NEEDS_LIVE_CREDENTIALS` reported separately |
| `PYTHONPATH=tests pytest -q tests/test_setup_*.py tests/unit/test_mcp_env_defaults.py tests/test_readme_traceability_210.py tests/unit/test_skill_deployment.py tests/unit/test_decorative_labeling.py` | exit 0, 283 passed, 34 skipped |
| `python3 scripts/check-skill-limits.py` | ok (SKILL.md 9.7 KB; description unchanged) |
| `python3 scripts/build-catalog.py --check` / `check-catalog-metadata.py` | PASS |
| `python3 scripts/verify-inventory-counts.py` | PASS |
| `python3 scripts/verify-spec-artifacts.py` | PASS (206 specs) |
| `python3 scripts/reconcile-mcp.py` | exit 1. Only `startup` fails, the same host-environment failure as on main. All other surfaces pass |

## Acceptance criteria (issue #393)

| Criterion | Evidence |
|---|---|
| Skill documents the full code table and the one-retry/stop rule; tests assert the text | `SkillErrorTextTests`: every documented code row, every problem member, JSON Patch, `unverified-wire-shape`, the stop rule, FORBIDDEN terminal, wait-and-shrink, error as state C |
| `diagnose --live` distinguishes transport failure, HTTP auth failures, tool-list drift and tool-level `isError` as distinct statuses | `test_four_classes_are_distinct` gives `TRANSPORT_FAILURE`, `AUTH_FAILURE`, `TOOL_LIST_DRIFT` and `TOOL_ERROR`. 400 and 403 are covered by the spec 213 tests |
| Mock fixtures: an error result with `problems[]` and `suggestedRequest`, marked `unverified-wire-shape` | `tests/cisco-iq/fixtures/tool-error-query-problems.json` (the guide's worked example) and `tool-error-codes.json`. Both nestings are served (`as_text_block`); `test_fixtures_are_marked_unverified_wire_shape` |
| Offline suite passes without network; live checks opt-in; key never printed | All tests use loopback. `test_ok_runs_read_only_describe_probe` asserts the canary key is absent. `--no-tool-probe` is tested |
| Live verification recorded in spec 191 | **Not possible (no key).** Recorded as not done, with the opt-in steps |

## NOT verified

- The real wire nesting of `problems[]` and `suggestedRequest`.
- Whether `describe` accepts `{"name": "assessment.finding"}` or uses another naming form.
- How a real `FORBIDDEN`, `RATE_LIMITED` or other error looks on the wire.
- Agent behaviour in a live session.

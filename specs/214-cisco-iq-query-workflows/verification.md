# Verification: spec 214 (Cisco IQ query workflows)

Date: 2026-12-11. Host: macOS, Python 3.14. Branch `214-cisco-iq-query-workflows` (stacked on 213).

**Status: offline schema-checked and mock-tested, not live-validated.** No Cisco IQ API key was available, so no `describe` or `query` was sent to Cisco IQ.

## Gates run (exit codes read directly)

| Command | Result |
|---|---|
| `bash tests/cisco-iq/run-tests.sh` | exit 0. 75 tests (58 from 191/213 + 17 new in `test_query_workflows.py`) |
| `python3 scripts/run-contract-tests.py --suite cisco-iq` | exit 0. PASS; `NEEDS_LIVE_CREDENTIALS` reported separately |
| `PYTHONPATH=tests pytest -q tests/test_setup_*.py tests/unit/test_mcp_env_defaults.py tests/test_readme_traceability_210.py` | exit 0, 275 passed, 34 skipped |
| `PYTHONPATH=tests pytest -q tests/unit/test_skill_deployment.py tests/unit/test_decorative_labeling.py` | exit 0, 8 passed |
| `python3 scripts/check-skill-limits.py` | ok. Prompt chars 100091 of 122000 (82%; was 100130 before the description change) |
| `python3 scripts/build-catalog.py --check` / `check-catalog-metadata.py` | PASS (skill sha256 and description updated) |
| `python3 scripts/verify-inventory-counts.py` | PASS (counts unchanged) |
| `python3 scripts/verify-spec-artifacts.py` | PASS (205 specs) |
| `python3 scripts/reconcile-mcp.py` | exit 1. Only `startup` fails, the same host-environment failure as on main. All other surfaces pass |

## Acceptance criteria (issue #392)

| Criterion | Evidence |
|---|---|
| Skill contains the describe-first rule, the vulnerability workflow with batching and paging, and the three-state coverage rule | `SkillTextTests` (6 tests) |
| Offline tests: policy allows the workflow's tools; skill requires paging past `max` and forbids empty-as-all-clear | `PolicyForWorkflowsTests`, `test_paging_rule_requires_following_after_until_null`, `test_three_state_coverage_and_no_all_clear` |
| No invented field names: verified against the published OpenAPI schemas or marked "confirm via describe" | `FieldVerificationTests`. Each JSON example's `from`, `select`, `orderby`, filter paths, expand aliases and nested selects resolve to a field-table row. Every `verified` row exists in `tests/cisco-iq/fixtures/openapi-fields.json` (extracted from the five specs, SHA-256 recorded). A self-test proves the checker rejects `finding.name` and `virtualAsset.model` |
| Live `describe`/`query` verification recorded (redacted) in spec 191 verification | **Not possible (no key).** Recorded in `specs/191-cisco-iq-mcp/verification.md` as not done, with opt-in steps |

## Schema facts that changed the workflows (vs. the issue text)

- `asset.virtualAsset` has no `model`. W1 selects `deviceIdentifier` for virtual assets.
- The `procedure`, `securityAdvisory`, `softwareEndOfLifeBulletin`, `product` → `hardwareEndOfLifeBulletin` and `coverages` relationships are published as `x-relationship-targets`. W3 therefore expands them instead of filtering.
- `system.ExpandRelationship` supports `select`, `max` (1-100), nested `expand` and its own `after`. W2 and W3 use nested selects and flag truncated to-many expands.

## NOT verified

- Any request against a real account.
- Whether the MCP `query` tool accepts `system.QueryRequest` exactly. The guide says it mirrors that shape.
- The rows marked "confirm via describe":
  - the `asset.id` filter traversal
  - filtering `procedureDef` on `id`
  - the tag keys missing from the schema description (`securityAdvisories`, `priorityBugs`, `quantumReadiness`)
  - the `affectedProducts.exists(...)` catalog lookup
  - taking an id from the last segment of a reference
- The 100-row page cap is guide prose; the schema bound is 50000.
- How an LLM follows the rules in practice (no live session).

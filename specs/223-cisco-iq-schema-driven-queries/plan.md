# Implementation Plan: Cisco IQ Schema-Driven Queries (spec 223)

**Branch**: `223-cisco-iq-schema-driven-queries` | **Spec**: [spec.md](spec.md) | **Issue**: #442

## Summary

Rewrite the cisco-iq skill's entry point as a planning rule, add three references (planning, coverage and entitlement, route matrix), add `explain-coverage`, and test the rules with a reference planner over a synthetic contract.

## Technical Context

Python 3.10+ standard library (scripts and tests), Markdown skill files. PyYAML only for the maintenance extractor. No new runtime packages. Offline tests only.

## Constitution Check

- Read-only: no new tool, no write path; `mutate` stays denied. PASS
- Skill limits: SKILL.md under 12 KB; detail lives in references. PASS
- Honest evidence: everything labelled mock-tested, not live-validated. PASS

## Files

- `workspace/skills/cisco-iq/SKILL.md`: planning rule; W1–W3 become examples.
- `workspace/skills/cisco-iq/references/query-planning.md` (new)
- `workspace/skills/cisco-iq/references/coverage-entitlement.md` (new)
- `workspace/skills/cisco-iq/references/api-coverage.md` (new, generated)
- `workspace/skills/cisco-iq/references/query-workflows.md`: W3 reads `source.coverageLineStatus`; asset-first wording removed.
- `scripts/cisco_iq.py`: `coverage_assessment()` and `explain-coverage`; `scripts/cisco-iq-enable.sh` passes it through.
- `tests/cisco-iq/extract_read_routes.py`, `render_read_routes.py`, `fixtures/api-read-routes.json`
- `tests/cisco-iq/reference_planner.py`, `test_query_planning.py`, `test_coverage_rules.py`; `run-tests.sh`
- `docs/CISCO-IQ.md`, `docs/releases/2.1.1.md`, `CHANGELOG.md`, `VERSION`

## Tasks

See [tasks.md](tasks.md).

# Implementation Plan: Spec 224

**Branch**: `224-cisco-iq-assessment-correctness` | **Spec**: [spec.md](spec.md) | **Issue**: #443

Python 3.10+ stdlib; Markdown. No new packages. Offline tests only.

## Constitution Check

Read-only, no new tool; SKILL.md under 12 KB; honest evidence labels. PASS.

## Files

- `workspace/skills/cisco-iq/SKILL.md`, `references/query-language.md`, `references/query-workflows.md`, `references/assessment-evidence.md` (new)
- `scripts/cisco_iq.py` (`lint_query`, `next_page_request`, `lint-query`), `scripts/cisco-iq-enable.sh`
- `tests/cisco-iq/reference_assessment.py`, `tests/cisco-iq/test_assessment_correctness.py`, `test_query_workflows.py` (severity rule updated), `run-tests.sh`
- `docs/CISCO-IQ.md`, release files

## Tasks

See [tasks.md](tasks.md).

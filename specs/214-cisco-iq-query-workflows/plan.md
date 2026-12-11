# Implementation Plan: Cisco IQ Query Workflows

**Branch**: `214-cisco-iq-query-workflows` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)
**Input**: Feature specification from `specs/214-cisco-iq-query-workflows/spec.md` (issue #392)

## Summary

Rewrite the cisco-iq skill around the documented `discover` → `describe` → `query` flow. SKILL.md carries the rules: describe first, paging, null severity and three-state coverage. Two reference files carry the query language and the W1-W3 workflows with JSON request examples and a field table. An OpenAPI-derived fixture plus a test prove that every example field is published or explicitly marked "confirm via describe".

## Technical Context

**Language/Version**: Markdown (skill), Python 3.10+ stdlib (tests); PyYAML only for the maintenance extractor
**Primary Dependencies**: none new at runtime
**Testing**: `tests/cisco-iq/test_query_workflows.py` in the existing offline suite
**Constraints**: skill-limits budget (`config/skill-limits.json`, prompt chars at about 82%); SKILL.md < 12 KB; no live key
**Scale/Scope**: one skill, two references, one fixture, one test module, docs

## Constitution Check

- Spec-driven (XVI): all artifacts present.
- Honesty: "Mock-tested, not live-validated" in the skill, references, docs, verification and release notes.
- No invented fields: enforced by test against the published schema.
- Read-only: workflows use only allowlisted tools; `mutate` appears only as forbidden (test).

## Project Structure

### Documentation (this feature)

```text
specs/214-cisco-iq-query-workflows/
├── spec.md, research.md, plan.md, data-model.md, quickstart.md, tasks.md, verification.md
├── contracts/skill-rules.md
└── checklists/requirements.md
```

### Source Code (repository root)

```text
workspace/skills/cisco-iq/SKILL.md
workspace/skills/cisco-iq/references/query-language.md
workspace/skills/cisco-iq/references/query-workflows.md
tests/cisco-iq/fixtures/openapi-fields.json
tests/cisco-iq/extract_openapi_fields.py
tests/cisco-iq/test_query_workflows.py
tests/cisco-iq/run-tests.sh
config/components/catalog.json (+ generated catalog.sh, env-map.js)   # skill description + sha256
docs/CISCO-IQ.md, README.md, SOUL.md
specs/191-cisco-iq-mcp/verification.md
docs/releases/2.0.3.md
```

**Structure Decision**: follow the percepxion-oob `references/` pattern; no new component, counts unchanged.

## Complexity Tracking

The field-check test parses CEL filters with a small tokenizer. It covers only the forms the skill uses (equality, `in`, `exists`, method calls and backtick keys) and has its own self-test.

# Implementation Plan: Cisco IQ Tool Errors

**Branch**: `215-cisco-iq-tool-errors` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

## Summary

Teach the skill the documented tool-error model by adding a short Errors section to SKILL.md and putting the full tables in `references/tool-errors.md`. Extend `scripts/cisco_iq.py` with:

- `parse_tool_error`, which reads both nestings
- `error_action`, which applies the documented order and the stop rule
- a read-only describe probe and tool-list drift check in `diagnose --live`, giving the new statuses `TOOL_LIST_DRIFT` and `TOOL_ERROR`
- an offline `explain-error` command

The mock server gains `tools/call` with fixtures for error results.

## Technical Context

**Language/Version**: Python 3.10+ stdlib; Markdown
**Dependencies**: none new
**Testing**: `tests/cisco-iq/test_tool_errors.py` (23 tests) in the offline suite
**Constraints**: read-only; the key is never printed; the probe is opt-out (`--no-tool-probe`)

## Constitution Check

- Spec-driven: all artifacts are present.
- Honesty: the wire shape is marked unverified, and the status is "mock-tested, not live-validated".
- Least privilege: the probe uses a documented read tool, and `mutate` stays denied.

## Project Structure

```text
scripts/cisco_iq.py                     # parse_tool_error, error_action, live_finding, explain-error
scripts/cisco-iq-enable.sh              # usage comment
tests/cisco-iq/mock_server.py           # tools/call, tool_results, rpc_errors, fixtures
tests/cisco-iq/fixtures/tool-error-*.json
tests/cisco-iq/test_tool_errors.py
tests/cisco-iq/test_query_workflows.py  # excludes tool-errors.md's deliberately invalid example
workspace/skills/cisco-iq/SKILL.md, references/tool-errors.md
docs/CISCO-IQ.md, SOUL.md, catalog (sha)
docs/releases/2.0.4.md
```

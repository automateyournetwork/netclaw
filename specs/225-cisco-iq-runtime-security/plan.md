# Implementation Plan: Spec 225

**Branch**: `225-cisco-iq-runtime-security` | **Spec**: [spec.md](spec.md) | **Issue**: #444

Python 3.10+ stdlib, Markdown, JSON policy. No new packages; offline tests with the loopback mock.

## Constitution Check

Read-only (qualify issues one documented read); secrets never printed (tests assert); honest labels. PASS.

## Files

`scripts/cisco_iq.py`, `scripts/cisco-iq-enable.sh`, `config/cisco-iq-policy.json` (notes), `workspace/skills/cisco-iq/SKILL.md`, `references/tool-errors.md`, `docs/CISCO-IQ.md`, `SOUL.md`, `tests/cisco-iq/test_runtime_security.py`, `test_policy_docs.py`, `test_contract_drift.py`, `run-tests.sh`, release files.

## Tasks

See [tasks.md](tasks.md).

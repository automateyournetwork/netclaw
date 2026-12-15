# Implementation Plan: Spec 226

**Branch**: `226-cisco-iq-contract-validation` | **Spec**: [spec.md](spec.md) | **Issue**: #445

Python 3.10+ stdlib (PyYAML only for the maintenance extractor). No new packages.

## Constitution Check

The change is read-only and honest: synthetic fixtures are labelled as such, and live checks are skipped, never passed. PASS.

## Files

- `scripts/cisco_iq.py`
- `tests/cisco-iq/mock_server.py`
- `extract_openapi_fields.py` and `fixtures/openapi-fields.json`
- `test_contract_validation.py`
- `run-tests.sh`
- `docs/CISCO-IQ.md`
- release files

See [tasks.md](tasks.md).

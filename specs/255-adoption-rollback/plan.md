# Plan

1. `scripts/enterprise-adopt.py`: `records_head`, `records_problems`, `_store_digest`, records in promotions, guarded append-only rollback, `preview`, CLI flags.
2. Tests: `tests/n2n/test_adoption_records_255.py` (real Border and member stores, 8 tests); `tests/enterprise-compat/test_adoption.py` updated for the append-only history.
3. Live: the CLI against a federation database from a spec 254 live run on the lab VM.
4. Docs; correct stale compatibility rows; release 2.1.32.

## Tasks
- [x] Records head and checks
- [x] Guarded rollback and append-only history
- [x] Preview
- [x] Tests
- [x] Live on the lab VM

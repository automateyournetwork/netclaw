# Verification

## Offline
- `tests/n2n/test_adoption_records_255.py`: 8 passed.
  - **End to end on real Border and member stores:** a completed analysis, one with an unknown step, and one left uncertain at the Border by a lost submit reply.
    1. The promotion preview changed nothing on disk.
    2. After promotion, the configuration changed, more analyses ran, and the audit and GAIT grew.
    3. The rollback preview listed the restore.
    4. Rollback restored the configuration. The federation database's bytes, the audit records (valid chain) and the member's rows were unchanged.
    5. The uncertain operation stayed `reconciliation_required` and was not resubmitted on reconcile. The unknown step stayed refused (`prior_step_outcome_unknown`). No read re-ran.
    6. Promotion could resume.
  - **Refusals:** lost audit records, rewritten audit records, a missing uncertain operation, rewritten GAIT history, and a snapshot that carries records. In each case nothing was restored and the stage was unchanged.
  - **Allowed:** resolved uncertain operations and new records.
  - **Preview:** read-only, and it reports problems.
- `tests/enterprise-compat/test_adoption.py`: 10 passed (rollback history is now append-only).
- Protected, HA, named-access and enterprise suites with the new tests: 2,490 passed.

## Live, 2026-12-19, lab VM (x86_64)

Against the border federation database from the spec 254 `skills` live run (operation `a3f03925-…`, 7 audit records):

1. `preview --to 1`: no problems, `mutates: false`; records head audit seq 6.
2. `promote --to 1` recorded the head. The configuration was then changed.
3. `preview --rollback` listed `openclaw.json` as changed and to be restored, with no problems.
4. `rollback` against a copy of the database with the last audit record deleted was refused ("analysis audit records were lost or rewritten"). The configuration was not restored.
5. `rollback` against the real database restored the configuration. The database sha256 was identical before and after (`17e6b375…`), and the audit still held 7 records with a valid chain.
6. The adoption history keeps both entries: the promotion (marked rolled back) and the rollback.

The adoption state is kept privately under `~/.local/share/netclaw/spec255-20261219/`.

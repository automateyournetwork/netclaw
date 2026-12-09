# Contract: `scripts/netclaw-upgrade.py`

| Command | Behaviour |
|---|---|
| `status` | Prints the install record, or the detected 1.x state if there is no record. Read-only |
| `plan [--to PATH]` | Dry run. Prints the steps, the stores to snapshot with their sizes, and any refusal. Writes nothing |
| `upgrade [--to PATH] [--yes]` | Snapshot, journal, migrate stores (existing migrators), switch source, start, verify counts. Every step is checkpointed |
| `resume` | Continues the `pending` journal from its last completed step |
| `rollback [--snapshot STAMP]` | Stops services, restores the snapshot (sha256-verified), restores the prior source ref, starts and verifies. Records `rolled-back` |

**Refusals** (exit 2, nothing changed):
- `unsupported_source_version` (below 1.12.0; names the intermediate step)
- `pending_upgrade` (use `resume` or `rollback`)
- `snapshot_space_insufficient`
- `unsafe_permissions` (state is not owned by the user, or is not private)

**Verify step:** compares conversation, memory, knowledge, audit and GAIT counts with the pre-upgrade values recorded in the snapshot manifest. It fails on any decrease.

As built (Fork I, spec 210 T016):
- **Extra subcommand:** `record [--role R] [--multi-user] [--border-home DIR] [--runtime-kind K]` creates or updates the record without upgrading. Setup uses it.
- **Source layouts:**
  - **side by side:** `--from-source <1.x tree> --to <2.0 tree>`.
  - **in place:** after `git pull`, run the tool from the pulled checkout. The previous commit comes from `--from-commit` or the reflog (`HEAD@{1}`). Rollback checks that commit out again, and refuses with `dirty_checkout`.
- **Steps:** snapshot → switch_source → migrate (the 2.0 code opens the stores and runs its schema migrations, then `PRAGMA quick_check`) → verify → finalize.
- **Counts** are SQLite rows per table, JSON-Lines lines and git commits per repository, over every file in each home.
- **Rollback never deletes:** it sets the current home aside as `<home>.pre-rollback-<stamp>` and copies the verified snapshot back.
- **Further refusals:** `from_version_unknown`, `not_an_upgrade`, `no_pending_upgrade`, `snapshot_missing`, `snapshot_corrupt`, `confirmation_required` and `home_missing`.
- **Test seam:** `NETCLAW_UPGRADE_FAIL_AFTER=<step>` stops after a step. It exists only to test resume and rollback.

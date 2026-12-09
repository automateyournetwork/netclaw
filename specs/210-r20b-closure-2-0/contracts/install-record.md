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

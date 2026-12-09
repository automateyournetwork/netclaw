# Upgrade rehearsal from 1.12.0 (spec 210 T018)

## Method

All of this ran locally at zero cost, in a scratch `HOME` under the session scratchpad. It never touched `~/.openclaw` or the owner's installs.

1. **Source trees:**
   - `src-1.12.0` is a `git worktree` of `tag `v1.12.0` (the oldest supported source; the spec-153 installer first shipped there)`, the 1.x install being upgraded.
   - `src-2.0rc` is a worktree of this branch (`fork-i-210-installer`) with `VERSION` set to `2.0.0` in the scratch copy only. The real bump is T049; until then the branch says 1.27.1.
2. **Seed (`rehearsal.py seed`):** records are written through **the 1.x tree's own storage code**:
   - memory-mcp `SQLiteStore.insert_fact` × 20;
   - rag-mcp `Registry.new_document` × 6;
   - federation `Auditor.record` × 8, which also writes 8 GAIT commits through the 1.x `gait.emit`.

   Session JSON-Lines (15 turns) are written as files, because OpenClaw owns that format and is not run here.
3. **1.x start:** the 1.x federation daemon (`bgp-daemon-v2.py`, Border role, loopback) runs for 15 s on the seeded home.
4. **Upgrade:** `netclaw-upgrade.py upgrade --from-source <1.x tree> --to src-2.0rc --yes` runs the steps snapshot → switch_source → migrate (the 2.0 `FederationManager` opens the stores) → verify (no count may drop) → finalize.
5. **2.0 start and read:** the 2.0 daemon runs for 15 s on the upgraded home, then every record is read back with **2.0 code**.
6. **Rollback:** `netclaw-upgrade.py rollback` verifies the snapshot's sha256 values, sets the 2.0 home aside (never deleted), restores the snapshot and verifies counts.
7. **1.x again:** the 1.x daemon runs for 15 s on the restored home, and every record is read back with **1.x code**.

Scripts (scratchpad, not committed): `rehearsal.py` (seed/read), `start-check.sh` (daemon start), `rehearse.sh` (driver).

## Transcript (scratch paths shortened to `<scratch>`)

```text
== seed (1.12.0 code)
{"facts": 20, "documents": 6, "audit_rows": 8, "gait_commits": 8, "session_lines": 15, "tree": "<scratch>/src-1.12.0"}
== start 1.12.0 daemon (before)
running after 15s; errors: 0
== counts before (record_counts)
25 counted keys; 68 records
== plan
1.12.0 -> 2.0.0 ['snapshot', 'switch_source', 'migrate', 'verify', 'finalize'] [295195] bytes
== upgrade
{
 "upgraded": {
  "from": "1.12.0",
  "snapshot": "20261209T191608Z-41171",
  "to": "2.0.0"
 }
}
rc=0 seconds=1
== start 2.0 daemon (after upgrade)
running after 15s; errors: 0
== read with 2.0 code
{"facts": 20, "documents": 6, "audit_rows": 8, "gait_commits": 8, "session_lines": 15, "tree": "<scratch>/src-2.0rc"}
== rollback
{'rolled_back': {'restored': True, 'set_aside': ['<scratch>/home-1.12.0/.openclaw.pre-rollback-20261209T191624Z'], 'snapshot': '20261209T191608Z-41171', 'to': '1.12.0'}}
== start 1.12.0 daemon (after rollback)
running after 15s; errors: 0
== read with 1.12.0 code
{"facts": 20, "documents": 6, "audit_rows": 8, "gait_commits": 8, "session_lines": 15, "tree": "<scratch>/src-1.12.0"}
== install record
version 1.12.0 pending None
  upgraded 1.12.0 -> 2.0.0
  rolled-back 2.0.0 -> 1.12.0
```

## Result

**PASS.**
- Every record survives the upgrade and the rollback: facts 20, documents 6, audit rows 8, GAIT commits 8, session lines 15. They are read through 2.0 code after the upgrade and through 1.12.0 code after the rollback.
- Both daemons start with 0 errors (no `ERROR` lines, no tracebacks).
- The install record shows `upgraded 1.12.0 -> 2.0.0` then `rolled-back 2.0.0 -> 1.12.0`, and `pending` is null.
- Migration is visible: `federation.db` has 17 tables in the 1.12.0 snapshot and 23 after the upgrade and the 2.0 start. After the rollback it is back to 17.

## Limits

- The OpenClaw gateway is not started: its session files are only counted. A real host also re-runs `scripts/install.sh` from the 2.0 tree, to refresh the MCP registrations that point into the checkout. That step is outside this tool.
- The 1.x install here is a single-user runtime home. A 1.x protected Border home (R15–R19 era) is a separate home: run the tool with `--home <border home>`, or record it with `netclaw-upgrade.py record --border-home` before upgrading, so both homes are snapshotted together.

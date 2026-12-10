# Upgrading to NetClaw 2.0

**Who can upgrade:** installs made by the 1.12 or later installer upgrade directly and keep all their data.

**Older installs:** upgrade to 1.12 first. The upgrade tool refuses older installs with `unsupported_source_version` and changes nothing.

## How

```bash
git pull                                            # or check out the 2.0 source beside your 1.x tree
python3 scripts/netclaw-upgrade.py plan             # dry run: what will be snapshotted and changed
python3 scripts/netclaw-upgrade.py upgrade --yes
```

**The snapshot:** before changing anything, the tool takes a private, verified snapshot of every store under `~/.local/share/netclaw/upgrade/<stamp>/`. That includes the federation database, the identity and HUD state, memory, RAG, GAIT, `openclaw.json`, `.env` and the component list.

**The verify step:** after the upgrade, the counts of conversations, memory, knowledge, audit and GAIT commits must be the same or higher.

**If an upgrade stops partway:** run `resume` to continue, or `rollback` to go back.

```bash
python3 scripts/netclaw-upgrade.py rollback         # restores the snapshot and the previous source
```

Rollback never deletes anything: your current home is set aside as `<home>.pre-rollback-<stamp>`.

**Rehearsed:** upgrade and rollback from v1.12.0 and from 1.27.1, with every record kept ([evidence](../specs/210-r20b-closure-2-0/evidence/)).

## What changes in 2.0

| Change | What you need to do |
|---|---|
| **Version numbers:** the Border/installer, the HUD and the VS Code extension are all 2.0.0, and Mobile is 2.0.0 | Update your clients together. **Clients older than 2.0 cannot sign in to a multi-user (named) Border.** They were released before the version check and cannot show an upgrade message. VS Code 1.6.2 says the address "did not advertise an available open-lab cloud Border", or that the Border refused the request (HTTP 403). Mobile 1.0.4 says "The cloud Border refused access". Update every client to 2.0 before you turn on multi-user. Open-lab Borders were not re-verified with 1.x clients. **From 2.0 on**, the Border reports its version and the oldest client it accepts (`netclaw.version`, `netclaw.minimumClient` in `/api/runtime`). A client that is too old stops with "needs a newer NetClaw" and an **Update NetClaw** button. A 2.0 client connecting to a 1.x Border connects, and warns that the Border should be upgraded. |
| **`NETCLAW_HUD_LEGACY_LOCAL` removed:** the unauthenticated local HUD mode, kept in 1.x for transition, is gone. The HUD refuses to start if the variable is set (`legacy_local_removed`) | Remove the variable. Open the HUD with `netclaw hud open`, which uses the local HUD key ([LOCAL-ACCESS-KEYS.md](LOCAL-ACCESS-KEYS.md)) |
| **Retention defaults are 90 days** for conversations, personal memory (previously 30), audit and shared knowledge | Nothing, unless you need a different value: `scripts/retention-config.py write` ([RETENTION.md](RETENTION.md)) |
| **Audit is exported before it is pruned:** sealed GAIT segments go to a private archive as verified bundles, and NetClaw never deletes the archive | Decide how long to keep the archive. To keep everything locally instead, set `"export": "none"` |
| **Integration credentials live on the member:** NetBox, ISE and ServiceNow reads happen on the member. A Border holding an integration secret refuses to start (`integration_secret_on_border`) | Move those credentials to the member ([INTEGRATION-CREDENTIALS.md](INTEGRATION-CREDENTIALS.md)) |
| **Multi-user setup is guided:** `setup.sh` has a "NetClaw 2.0: multi-user and SSO" choice | Optional. Single-user installs are unchanged |
| **Named member execution is on by default** (members run device tools as the signed-in person) | Nothing, or set `NETCLAW_R17_NAMED_EXECUTION=0` to turn it off ([Admin guide §7](ADMIN-GUIDE.md#7-named-member-execution)) |

## Single-user installs

A single-user install keeps working as before after the upgrade. This includes running NetClaw skills and MCP servers directly from Claude Code or Codex ([RAW-HARNESS.md](RAW-HARNESS.md)). Multi-user features are opt-in.

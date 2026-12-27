# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Add the `stack` bundle upstream with tests, including one that proves down ports stay visible when the summary parses as empty. Run it live and merge.
2. Pin the merge commit in the four managed runtime locations.
3. Add the skill, its test, catalog entry, counts and indexes. Link to it from `pyats-network` and `pyats-platform-health`.
4. Rerun the affected suites, follow the skill on the live switch and prepare the release.

## Constitution check

Read-only. No new tool, server, credential or permission. Role changes, renumbering and reloads are out of scope and named as forbidden in the skill.

## Rollback

Restore the previous NetClaw source and managed runtime together.

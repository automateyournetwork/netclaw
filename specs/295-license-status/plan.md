# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Add the `licensing` bundle upstream with tests, run it live and merge.
2. Pin the merge commit in the four managed runtime locations.
3. Add the skill, its test, catalog entry, counts and indexes, and link to it from `pyats-network`.
4. Rerun the affected suites, follow the skill on the live switch and prepare the release.

## Constitution check

Read-only. No new tool, server, credential or permission. License changes and report exports are out of scope and forbidden in the skill.

## Rollback

Restore the previous NetClaw source and managed runtime together.

# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Prove on the switch that another session can keep or undo a change.
2. Add the three tools upstream, with tests against a fake device that has both datastores. Run them live and merge.
3. Pin the merge commit in the four managed runtime locations, and update the documented tool count.
4. Add the skill, its test, catalog entry, counts and indexes, and link to it from related skills.
5. Rerun the affected suites, run the skill live through the NetClaw bridge and prepare the release.

## Constitution check

The new tools add a safer way to make changes that existing tools already allow. Preview is the default, changes need approval, and no new server or credential is added.

## Rollback

Finish or undo any pending change, then restore the previous NetClaw source and managed runtime together.

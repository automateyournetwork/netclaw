# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Try reads, errors and one reversible change live through the existing tool.
2. Fix JSON bodies upstream, merge, and pin the merge commit in the four managed runtime locations.
3. Add the skill, its test, catalog entry, counts and indexes, and link to it from `pyats-network`.
4. Run the affected suites, run the skill's commands live through the NetClaw bridge and prepare the release.

## Constitution check

No new tool, server, credential or permission. Reads and changes are separate, and changes need approval.

## Rollback

Restore the previous NetClaw source and managed runtime together.

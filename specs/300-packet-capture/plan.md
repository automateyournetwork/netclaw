# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Try the capture commands on the switch, then add the tool upstream with tests. Run it live and merge.
2. Pin the merge commit. Spec 299 already did this, because both tools were merged together.
3. Add the skill, its test, catalog entry, counts and indexes, and link to it from related skills.
4. Rerun the affected suites, run the skill live through the NetClaw bridge and prepare the release.

## Constitution check

The capture is limited, removes itself and changes no configuration. Packets can be sensitive, so each capture needs approval. No new server or credential is added.

## Rollback

Restore the previous NetClaw source. Delete saved pcaps if they are no longer needed.

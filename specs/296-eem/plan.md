# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Fix rollback upstream, test it live and merge.
2. Add the `eem` bundle upstream, test it live and merge.
3. Pin the merge commit in the four managed runtime locations.
4. Add the skill, its test, catalog entry, counts and indexes, and link to it from `pyats-network`.
5. Rerun the affected suites, follow the skill on the live switch through the NetClaw bridge and prepare the release.

## Constitution check

No new tool, server, credential or permission. Reading is separate from changing. Adding or removing an applet needs approval, and applets that act on the network are out of scope.

## Rollback

Remove applets named `NETCLAW-*` from devices, then restore the previous NetClaw source and managed runtime together.

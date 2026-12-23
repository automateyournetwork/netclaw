# Implementation plan

[Requirements](spec.md) · [Research](research.md)

1. Add both tools upstream with tests, run them live and merge.
2. Pin the merge commit in the four managed runtime locations.
3. Add the skill, its test, catalog entry, counts and indexes, and link to it from related skills.
4. Rerun the affected suites, follow the skill on the live switch and prepare the release.

**Constitution check:** both tools only read from devices. They write private files on the NetClaw host.

**Rollback:** restore the previous NetClaw source and managed runtime together. Snapshot files can stay.

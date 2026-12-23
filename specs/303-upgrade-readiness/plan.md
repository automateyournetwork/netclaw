# Implementation plan

[Requirements](spec.md) · [Research](research.md)

1. Add the bundle upstream with the one for spec 301, run it live, merge and pin.
2. Add the skill, its test, catalog entry, counts and indexes, and link to it from related skills.
3. Rerun the affected suites, follow the skill on the live switch and prepare the release.

**Constitution check:** read-only, with no new tool, server, credential or permission.

**Rollback:** restore the previous NetClaw source and managed runtime together.

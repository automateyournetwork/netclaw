# Implementation plan

[Requirements](spec.md) · [Research](research.md)

## Sequence

1. Find out on the switch how Guest Shell passes commands, stops them and reports their exit status.
2. Add one tool upstream, with tests against a stand-in shell. Run it live and merge.
3. Pin the merge commit in the four managed runtime locations, and update the documented tool count.
4. Add the skill, its test, catalog entry, counts and indexes, and link to it from related skills.
5. Rerun the affected suites, run the skill live through the NetClaw bridge, restore the switch and prepare the release.

## Constitution check

A script has the same power as existing configuration tools, so it needs the same approval. The tool never enables anything and never stops another app. No new server or credential is added.

## Rollback

Restore the previous NetClaw source and managed runtime together. The tool leaves nothing on the device.

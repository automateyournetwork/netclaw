# Verified chat excerpts

These are private gateway transcript excerpts from 31 December 2026. Identifiers have been replaced with labels. The one-time example is historical. Choose a new future time before trying it. The test schedules have been removed.

## Daily native registration

`/studio-schedule create birch-fabric v1 native ops daily 22:02 UTC`

```text
Created Studio schedule · OpenClaw cron · no model turn

Schedule [native schedule] · active
birch-fabric v1 native ops · daily 22:02 UTC
Next UTC · 2026-12-31T22:02:00Z
/studio-schedule show [native schedule]
/studio-schedule remove [native schedule]

Reports stay private. Removal keeps history and GAIT evidence.
```

## One-time Swamp registration

`/studio-schedule create birch-fabric v1 swamp ops once 2026-12-31T22:03:20Z`

```text
Created Studio schedule · OpenClaw cron · no model turn

Schedule [swamp schedule] · active
birch-fabric v1 swamp ops · once 2026-12-31T22:03:20Z
Next UTC · 2026-12-31T22:03:20Z
/studio-schedule show [swamp schedule]
/studio-schedule remove [swamp schedule]

Reports stay private. Removal keeps history and GAIT evidence.
```

## Completed job and exact report lookup

`/studio-schedule show [swamp schedule]`

```text
Studio schedule · OpenClaw cron · no model turn

Schedule [swamp schedule] · completed
birch-fabric v1 swamp ops · once 2026-12-31T22:03:20Z
Next UTC · none
Last slot · 2026-12-31T22:03:20Z
/studio-report birch-fabric [swamp run]
/studio-receipt birch-fabric [swamp run]
/studio-schedule show [swamp schedule]
/studio-schedule remove [swamp schedule]

Reports stay private. Removal keeps history and GAIT evidence.
```

## History after removal

`/studio-history birch-fabric v1 3`

```text
Studio history · birch-fabric
v1 · 3 runs · newest first · GAIT verified

[swamp run] · v1 · swamp · ops · HEALTHY
2026-12-31T22:03:44Z · workflow 19293.606 ms · scheduled · no model · slot 2026-12-31T22:03:20Z · schedule [swamp schedule]

[native run] · v1 · native · ops · HEALTHY
2026-12-31T22:02:22Z · workflow 17554.379 ms · scheduled · no model · slot 2026-12-31T22:02:00Z · schedule [native schedule]

[reference] · v1 · native · ops · HEALTHY
2026-12-31T21:11:18Z · workflow 15612.466 ms · direct command · no model
```

## Usage after removal

`/studio-usage birch-fabric v1 2`

```text
Studio usage · birch-fabric
v1 · 2 runs · newest first · GAIT verified
Tokens · cached input / uncached input / output / total

[swamp run] · v1 · swamp · ops · HEALTHY
— / — / — / — · scheduled · no model · slot 2026-12-31T22:03:20Z · schedule [swamp schedule] · workflow 19293.606 ms

[native run] · v1 · native · ops · HEALTHY
— / — / — / — · scheduled · no model · slot 2026-12-31T22:02:00Z · schedule [native schedule] · workflow 17554.379 ms

Engine totals · measured tokens only
native · 0 measured · 1 direct · 0 unknown
— / — / — / —
swamp · 0 measured · 1 direct · 0 unknown
— / — / — / —
```

## Empty schedule list

`/studio-schedule list`

```text
No Studio schedules. Use /studio-schedule help to create one.
```

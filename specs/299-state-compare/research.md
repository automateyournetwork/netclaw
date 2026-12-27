# Research

Read on 2026-12-23 from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with Genie 26.9.

| Finding | Decision |
|---|---|
| `pyats_diff_learned_snapshots` keeps snapshots in memory. NetClaw starts a new process for each call, so the "before" snapshot was gone | Save snapshots as files |
| Two learns of `interface` with nothing changed differed in 60 lines, all traffic counters and rates | Ignore them by name and list the names |
| Genie's own exclude lists miss some fields, such as `chars_in` and `bpdu_sent` | Add a small pattern for traffic counters and timers |
| Error counters look like noise but matter | Always report a rise |
| `platform` has no `.info`. Its data is in plain attributes | Read those, without Genie's internal ones |
| Eight features took 51 to 53 seconds, over one connection | At most eight features per snapshot |

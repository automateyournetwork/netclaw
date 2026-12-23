# Research

Read on 2026-12-23 from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with Genie 26.9.

| Command | Live result | Use |
|---|---|---|
| `show version` | Parsed. Image `flash:packages.conf`, ROMMON 26.1.1r | Release, install mode and ROMMON |
| `show boot` | Parsed. `flash:packages.conf;`, manual boot off | Whether the switch starts the right image by itself |
| `show install summary` | Parsed. One image, state `C`, timer inactive | Uncommitted or inactive packages |
| `show install rollback` | Parsed. Three points, none named | They do not say which release they restore |
| `show file systems` | Parsed. 9.4 GB free on flash | Space on the active switch |
| `show platform` | Parsed | Members, versions and state |
| `show redundancy states`, `show issu state detail` | Parsed. No standby, ISSU not supported | Outage or not |
| `show reload` | `No reload is scheduled.` | Left out. The tools refuse any command that contains `reload` |
| `show upgrade progress`, `show install auto-abort-timer` | Rejected | Left out. The summary has the timer |

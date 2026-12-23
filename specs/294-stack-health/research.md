# Research

Read on 2026-12-23 from a reserved DevNet Catalyst 9300-48T, standalone, IOS XE 26.02.01, with Genie 26.9.

| Command | Live result | Decision |
|---|---|---|
| `show switch detail` | Parsed, including both stack ports as `down` | Use as the main source. Includes everything in `show switch` |
| `show switch stack-ports summary` | Real rows with ports `DOWN`, but **parsed as empty** | Use for cable and link-change detail only. The bundle keeps the text when parsing finds nothing |
| `show switch stack-ring speed` | Parsed. `configuration: Down` | Use |
| `show redundancy states` | Parsed. `Simplex`, peer `DISABLED` | Use |
| `show stack-power budgeting` | Parsed. 350 W total, 243 W allocated, 107 W unused, 71.9 W consumed | Use |
| `show stack-power detail` | Parsed. Mode, topology and power stack ports | Use |
| `show stackwise-virtual` | Heading only, no entries | Use, to recognise StackWise Virtual |
| `show stack-power` | Accepted, but Genie cannot find its parser | Leave out. `budgeting` has the same data |
| `show switch stack-ports detail` | Parser fails when no cable is connected | Leave out. An open Genie PR (#1011) covers it |
| `show switch stack-bandwidth`, `show switch stack-mode`, `show stack-power load-shedding` | Parsed | Leave out to keep the bundle short. The skill can request them |

[genieparser #1019](https://github.com/CiscoTestAutomation/genieparser/pull/1019) fixes the port summary and `show stack-power`. This feature does not depend on it.

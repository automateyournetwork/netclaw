# Research

Tested on 2026-12-23 on a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with Genie 26.9.

| Finding | Decision |
|---|---|
| `show event manager` commands for registered policies, history, statistics, active, pending and environment are all accepted | Use all six in the `eem` bundle |
| Genie parses EEM on IOS XR only | The bundle returns text on IOS XE. Parsers can follow in a Genie PR |
| The switch has six built-in `Mandatory.*` policies and one system client policy | Report system policies separately, and never remove them |
| A syslog applet fired within a second of the event and ran for 0.2 to 0.3 seconds | Suitable for capturing short faults |
| `event manager run` worked for an `event none` applet. It gave no usable result for a syslog applet | Prove an event applet by its real event or a harmless equivalent |
| The configuration tools refuse `reload`, `erase`, `delete` and `format`, even inside applet actions | Keep. The skill also forbids configuration changes, which the tools would allow |
| The configuration tools split lines at `;` | Do not use `;` in an applet |
| `pyats_configure_with_diff` takes over a minute, and the bridge gives up after 30 seconds although the change is made | Set `MCP_CALL_TIMEOUT=180` in the live-device skills added since spec 292, and explain what a timeout means |
| Each `$MCP_CALL` starts a new process, so a rollback point is lost between calls | Remove an applet by name instead of relying on rollback |

## Rollback defect

`pyats_rollback_config` failed on the live switch. It replayed the saved text, including the `Building configuration...` header, and could not have removed added lines. [pyATS_MCP #28](https://github.com/automateyournetwork/pyATS_MCP/pull/28) replaces this with `configure replace` and a comparison.

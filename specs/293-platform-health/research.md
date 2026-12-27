# Research

Read on 2026-12-23 from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with Genie 26.9.

| Command | Live result | Decision |
|---|---|---|
| `show environment all` | Parsed | Use. Sensors, fans and supplies |
| `show environment power all` | Parsed, but **omits the supply in slot 1B** (`No Input Power`, `Bad`) | Use, and compare. Fix in Genie separately |
| `show environment fan` | Parsed. Shows `fan_ps2: NOT PRESENT` | Use |
| `show platform software status control-processor brief` | Parsed | Use. Load, memory and CPU per core |
| `show logging onboard switch active uptime` | Parsed | Use |
| `show logging onboard switch active temperature` | Parsed, 7.7 KB of text | Use |
| `show logging onboard switch active message detail` | Parsed, 19.5 KB of text | Leave out: too large for every check. The skill can request it |
| `show environment temperature` | Accepted, no parser | Leave out. `show environment all` has the readings |
| `show environment status`, `show facility-alarm status`, `show platform hardware chassis ... detail switch 1` | Rejected on this model | Leave out |

## Decisions

- **Add a bundle, not a tool.** The existing tool already has the right states, limits and tests.
- **Do not change the `hardware` bundle.** It is released, and its callers may depend on it.
- **Judge power in the skill.** The server returns evidence. Deciding whether a second supply is expected needs a person or a source of truth.

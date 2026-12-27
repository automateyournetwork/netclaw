# Research

Read on 2026-12-23 from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with Genie 26.9.

| Command | Live result | Decision |
|---|---|---|
| `show clock` | Parsed | Use, to judge deadlines against the device's own time |
| `show ntp status` | `%NTP is not enabled.`, returned as `no_data` with its text | Use. The switch's clock was about 3 hours fast, and Genie drops the `*` that marks an unsynchronized clock in `show clock` |
| `show license summary` | Parsed | Use. Licenses, count, status and account |
| `show license usage` | Parsed. Perpetual or subscription, and enforcement | Use |
| `show license status` | Parsed. Transport, policy and reporting deadlines | Use |
| `show license authorization` | Accepted, no parser. `Status: NOT INSTALLED`. Contains the serial number | Use. The bundle returns the text |
| `show license history message` | Parsed, but leaves out sections that newer releases print | Leave out. The skill can request it |
| `show license udi` | Parsed. Only the model and serial number | Leave out |
| `show license all` | Parsed, but repeats the rest | Leave out |
| `show call-home smart-licensing` | Text, parsed as empty | Leave out |

## Finding on the live switch

Both licenses read `IN USE`, and nothing is enforced. The next acknowledgement deadline was 28 April 2026, no report or acknowledgement has ever been recorded, and the CSLU address is empty. Status alone would hide this.

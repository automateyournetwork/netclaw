---
name: pyats-platform-health
description: "Physical health of Cisco Catalyst IOS XE switches - power supplies, fans, temperature sensors, CPU and memory, plus reset and temperature history from the onboard failure log. Separates failed, absent and unread parts. Use when asked whether a switch's hardware, power, fans or temperature are healthy, or whether it keeps restarting. For a full device check including interfaces, NTP and logs use `pyats-health-check`; for server hardware use `hardware-health-check`."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Catalyst Platform Health

Read-only. Answers "is this switch's hardware healthy?" and "has it been restarting or overheating?".

Static mode uses the command below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Collect

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"platform_health"}'
```

Check `summary` and every `state` before reading values. `failed`, `not_run` and `raw` are evidence
gaps: list them, and never count them as healthy. Older pyATS MCP versions do not have this bundle; if
it is refused as unknown, say the runtime needs an upgrade.

## 2. Judge power from more than one source

Compare supplies slot by slot across these three results:

| Source | What it can miss |
|---|---|
| `show environment all` | Best single source. Its sensors read `FAULTY` for an empty slot as well as a failed supply |
| `show environment power all` | **The parser can leave out a supply that has no input power**, so a missing row is a warning, not good news |
| `show environment fan` | Only shows whether each supply is present, through `fan_ps1` and `fan_ps2` |

Then report one of these for each slot:

- **Working:** status is `ok` and system power is `good`.
- **No input power or absent:** `no input power`, or `NOT PRESENT`. The switch has no power redundancy.
  Do not call the supply failed. Ask whether a second supply is expected, or check the source of truth.
  If one is installed, check its power cord, outlet and feed.
- **Failed:** the supply is present and has input power, but its status is bad.
- **Unclear:** the sources disagree and the rules above do not explain it. Show both values.

## 3. Judge the rest

| Area | Report | Raise it when |
|---|---|---|
| Fans | State and speed of each | A fan is not `OK`, or one runs very differently from the others |
| Temperature | Each `SYSTEM` sensor against its own `range` | The state is not `GREEN`, or the reading is close to the top of the range |
| CPU and memory | Load, used memory and status | Status is not `Healthy`. One reading is not a trend, so collect again before calling it sustained |
| Reset history | `number_of_reset`, `current_reset_reason`, `current_reset_timestamp` | The latest reset was unexpected, or the count has risen since the last recorded check |

The reset count covers the switch's whole life, so a high number alone is not a fault. `PowerOn` means
power was applied. It does not say why power was lost: check the power feed and planned work.

If the restart is unexplained, read the onboard messages. The output is large, so ask for it only then:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_run_show_command '{"device_name":"SW1","command":"show logging onboard switch active message detail"}'
```

## 4. Report

Lead with the answer: healthy, needs attention or incomplete. Then give the problems with their evidence
and next step, the readings that matter, and any evidence gaps. A switch running on one supply where two
are expected needs attention, even with every other reading good.

Record the request, findings and gaps in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, verdict, power by slot, fans, temperatures, reset reason, evidence gaps.","artifacts":[]}'
```

## Limits

- Live-tested on a standalone Catalyst 9300-48T with IOS XE. Stacks and other Catalyst models may reject
  some commands. Onboard logs come from the active switch only.
  For stack members, ports and shared power, use `pyats-stack-health`. Before an upgrade, also use `pyats-upgrade-readiness`.
- This skill never restarts, reseats or configures anything.

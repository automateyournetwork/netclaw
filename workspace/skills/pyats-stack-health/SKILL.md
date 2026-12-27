---
name: pyats-stack-health
description: "Stack health on Cisco Catalyst IOS XE switches - members and roles, stack ports, ring redundancy, standby state, StackPower budget and StackWise Virtual. Tells a standalone switch from a degraded stack. Use when asked whether a switch stack is healthy, a member or stack cable is missing, a stack can survive a failure, or shared stack power is enough. For power supplies, fans and temperature use `pyats-platform-health`."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Catalyst Stack Health

Read-only. **Never run a switchover, renumber, priority, stack-port, stack-power or reload command from
this skill.** Each can interrupt the whole stack and needs its own approved change.

Static mode uses the command below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Collect

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"stack"}'
```

`failed` and `not_run` are evidence gaps. If the bundle is refused as unknown, the runtime needs an
upgrade.

**Read the text of `no_data` results here.** `show switch stack-ports summary` can parse as empty when
ports are down. Take port state from `ports` in `show switch detail`, and never report "no port
problems" because the summary is empty.

## 2. Decide what kind of system it is

| Evidence | It is |
|---|---|
| `show stackwise-virtual` lists a domain or switches | StackWise Virtual. Physical stack ports do not apply. Check its links with `show stackwise-virtual link` |
| Two or more members in `show switch detail` | A physical stack |
| One member, redundancy mode `Simplex` | A standalone switch, **or a stack that has lost its other members** |

For one member, ask how many are expected or check the source of truth. If one is expected, report
"standalone, no stack redundancy". Its stack ports are normally `down`, and that is not a fault.

## 3. Judge a physical stack

- **Members:** every expected member is present and `ready`. Report `removed`, `provisioned` or any
  other state, and any version mismatch, by switch number. A neighbor number in `ports` that is not in
  the member list also points to a missing member.
- **Roles:** one `active` (`master` on older releases) and one `standby`. Without a standby, the stack cannot fail over cleanly.
- **Ports:** both ports on every member are `ok`. Name each one that is not, as switch/port, with the
  neighbor that should be there. One broken link leaves the stack working **without ring redundancy**;
  the next one can split it.
- **Ring:** `configuration` in `show switch stack-ring speed` should be `Full`. `Half` means a link is
  missing.
- **Redundancy:** the operational mode should match the configured one, usually `sso`, with the peer in
  `STANDBY HOT`.
- **Link changes:** a high `#Changes to LinkOK` in the port summary suggests a loose or failing stack
  cable. Compare it with an earlier reading before calling it active flapping.

## 4. Judge StackPower

`Powerstack` data can appear on a standalone switch too. Report total, allocated, unused and consumed
watts, the mode and the topology.

- **Survives losing a supply:** only if total power minus the largest supply still covers the allocated
  power. Show the sum. With one supply, the answer is no.
- `Stndaln` or `Not connected` power stack ports mean that power is not shared with other switches.
- Consumed power is a reading at one moment. Allocated power is what the switch has promised.

## 5. Report

Lead with one of: healthy, working without redundancy, degraded, standalone or incomplete. Then say what
the next failure would do, the evidence for it, and any gaps. Physical checks, such as reseating a stack
cable, are recommendations for a person and can themselves disturb the stack.

Record the request, findings and gaps in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, members and roles, ports down, ring, redundancy, StackPower sum, evidence gaps.","artifacts":[]}'
```

## Limits

Live-tested on a standalone Catalyst 9300-48T only. Multi-member stacks and StackWise Virtual pairs
follow Cisco's documented output and have not been tested live.

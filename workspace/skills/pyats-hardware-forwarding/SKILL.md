---
name: pyats-hardware-forwarding
description: "Hardware forwarding on Cisco Catalyst 9000 switches - whether routes reached the ASIC, stuck or failed programming, full TCAM and hash tables, ASIC drops and CPU queue drops. Use when routing, ARP and interfaces look right but traffic still fails, when some routes or ACL entries do not take effect, or when the control plane is slow under load. Check interfaces, spanning tree and routing first with `pyats-troubleshoot`."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Catalyst Hardware Forwarding

Read-only. Never clear counters, change the table template or run debug commands from this skill.

Static mode uses the command below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Collect twice

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"forwarding"}'
```

Take a second reading about a minute later, during the problem if possible. **One drop counter says nothing
about now:** it may date from the last boot.

Readings cover the **active switch only**. In a stack, a port on another member uses that member's ASIC, so
say that it was not checked. `failed` and `not_run` are evidence gaps. A rejected command usually means that
the switch is not a Catalyst 9000.

The object manager and CPU queue rate results are text. Read them even when the state is `no_data`.

## 2. Judge

| Question | Evidence | Problem if |
|---|---|---|
| Are routes in hardware? | `ip route summary` | Fewer succeeded than total, or entries stay in the retry queue |
| Is programming stuck? | Object manager statistics | Pending, stale or error objects are above zero **in both readings**. Brief pending work during a change is normal |
| Is a table full? | TCAM and resource utilization | Any table is at or near 100%. Above 90%, warn. Name the table and the largest user: IPv4, IPv6 or other |
| Is the ASIC dropping? | `drops exceptions` | The same drop reason rises between readings |
| Is the CPU overloaded? | Queue rates and CPU policer | Drops above zero in the 10-second or 1-minute column, or policer drops that rise |

- **Control Plane TCAM** is often above 50% on a healthy switch. Compare it with an earlier reading.
- A full security ACL or route table means that new entries may be handled in software or not at all.
- In `drops exceptions`, the switch works out the difference since **anyone** last ran the command.
- `NO_EXCEPTION` and `ALLOW_...` counters are not drops. They rise on a healthy switch.
- Policer drops protect the CPU. Find the traffic that causes them before suggesting a higher limit.
- `INVALID_VLAN` drops usually point to tagged frames for a VLAN that is not allowed on the port.

## 3. Report

Lead with one of: hardware matches software, programming problem, table limit, drops rising, or not proven.
Give both readings with their times. If everything matches, say that the hardware evidence is clean **for the
active switch**, and point to the next place to look.

Do not suggest a reload as the first fix. It destroys the evidence and needs its own approval. For a
programming problem, save the output and open a Cisco support case.

Record the request, readings, findings and gaps in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, both reading times, routes in hardware, stuck objects, fullest table, rising drops, evidence gaps.","artifacts":[]}'
```

## Limits

Live-tested on one healthy, standalone Catalyst 9300-48T with IOS XE 26.02.01. Full tables, stuck programming
and rising drops have not been seen live.

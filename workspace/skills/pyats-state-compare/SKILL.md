---
name: pyats-state-compare
description: "Before and after checks for network devices - save learned state (interfaces, VLANs, spanning tree, routing, BGP, OSPF, ARP and more) before a change or maintenance window, then list exactly what is different afterwards. Ignores normal traffic counters and always reports rising error counters. Use when asked to prove what a change, upgrade or outage did, or to check that nothing else changed. For configuration drift against an approved baseline, use configuration baselines instead."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Before and After Checks

Both tools only read from the device. Snapshots are private files on the NetClaw host, so the second call can
run later, also after a restart. They contain addresses and neighbours: do not share the files.

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Before the change

Choose the features that the change can affect, and those that must **not** change. Use at most 8. Each takes
several seconds.

| Change | Features |
|---|---|
| Port or VLAN | `interface`, `vlan`, `stp`, `lldp`, `arp` |
| Routing | `interface`, `routing`, `arp`, and `ospf`, `bgp`, `isis` or `eigrp` if used |
| Upgrade or reload | `platform`, `interface`, `vlan`, `stp`, `lldp`, `routing`, and the routing protocols in use |

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_state_snapshot '{"device_name":"SW1","name":"CHG0012345","features":["interface","vlan","stp"]}'
```

Use the change number as the name. An existing name is refused, so add a suffix for a second try.

- `saved`: ready to compare.
- `empty`: usually not configured. If the device should run it, find out why **before** the change.
- `failed`: not covered. Fix it or say so before the change starts.

## 2. After the change

Wait until protocols have settled. Then:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_state_compare '{"device_name":"SW1","name":"CHG0012345"}'
```

## 3. Judge

- Sort every line in `changes` into **expected** (the change was meant to do it) or **unexpected**.
- An unexpected loss of a neighbour, route or port is a reason to stop. Suggest a rollback and get approval.
- `error_counters_up` is never normal noise. Compare again after a few minutes to see whether it still rises.
- `unknown` is **not** `unchanged`. `incomplete` means that part of the check is missing.
- If `changes_total` is larger than the list, the list was cut. Say so.
- `ignored_fields` lists traffic counters and timers that moved. Mention it if one matters for this change.
- If something is still moving, compare again. The snapshot stays the same.

`unchanged` covers the chosen features only. It does not prove that users can work, so also run the
service tests for the change.

## 4. Report

Lead with the overall result, then unexpected changes, expected changes, rising errors and gaps.
Record the request, both times, the result and the gaps in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, snapshot name and time, features, overall result, unexpected changes, rising errors, evidence gaps.","artifacts":[]}'
```

Snapshots are kept until someone deletes them. Ask before deleting one.

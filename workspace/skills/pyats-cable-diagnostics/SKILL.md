---
name: pyats-cable-diagnostics
description: "Copper cable diagnosis on Cisco IOS and IOS XE switch ports with TDR - finds the port, reads evidence and the stored result first, asks before a disruptive test, explains the bad wire pair and distance, and confirms the link recovered. Use when asked whether a cable is bad, why a copper port is down, flapping, erroring or stuck at a low speed, or how far away a cable fault is. For fibre, routing or wider faults use `pyats-troubleshoot`."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Copper Cable Diagnostics

Answers "is this cable bad?" for one copper port. **A new cable test can drop the link**, so most of
this procedure is reading, and a test runs only after a person approves that exact port.

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that
activated the testbed (`docs/DYNAMIC-TESTBEDS.md`). Never invent a device or port name.

## 1. Find the port

Confirm the device with `pyats_list_devices`, then read the port and its neighbors:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"interface","interface":"Gi1/0/37"}'
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_get_neighbors '{"device_name":"SW1"}'
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"layer2"}'
```

Establish, and tell the user:

- **Copper or not.** The port type should be a BASE-T type such as `10/100/1000BaseTX`. TDR does not
  work on fibre, SFP optics, virtual or management ports. Stop here if it is not copper.
- **What is connected.** Neighbor, description, VLAN or trunk, and any device drawing PoE.
- **Whether it is an uplink.** Look for a switch or router neighbor, a trunk, a port-channel member or a
  spanning-tree root port. No CDP or LLDP neighbor does not prove that nothing is connected.
- **Whether NetClaw reaches the device through this port.** If so, or if you cannot tell, do not test it.

## 2. Read before testing

The `interface` bundle above already has errors, speed, duplex and PoE. Add the stored cable result,
which sends only `show` commands:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_cable_diagnostics '{"device_name":"SW1","interface":"Gi1/0/37"}'
```

- Compare `last_run` with the device clock (`show clock`). A result from before the problem began, or
  before the cable was moved, does not describe the cable that is there now.
- `never_run` means there is no evidence yet. It does not mean the cable is good.
- In a bundle, `no_data` means no entries. `failed` and `not_run` are gaps, not healthy results.

If this already explains the problem (port shut down, err-disabled, wrong speed setting), say so and
stop. A cable test would add nothing.

## 3. Ask before testing

A new test needs a person's approval for this device and port, under the normal change controls. A
general "go ahead and troubleshoot" is not approval. Tell them:

- the exact device and port, and what is connected to it;
- that the link may drop for several seconds (about 8.5 seconds on one Catalyst 9300 uplink; other
  ports and spanning-tree settings may take longer);
- what else could be affected: a PoE device may restart, and an uplink may cause a spanning-tree change
  for everything behind it. For an uplink, suggest a maintenance window.

A port that reads `notconnect` can be tested without `allow_link_disruption`, but still tell the user
before you start.

## 4. Run one test

Send `allow_link_disruption` only for a port that is not `notconnect`, and only after that approval:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_cable_diagnostics '{"device_name":"SW1","interface":"Gi1/0/37","run_test":true,"allow_link_disruption":true}'
```

Allow 60 seconds. Run it **once**. After `incomplete`, `outcome_unknown` or a client timeout, repeat the
step 2 read instead: the test may still be running. Never add `allow_link_disruption` just to get past
`confirmation_required`; go back to step 3.

Explain the result in plain words, then say what to do:

| Verdict | Meaning | Next step |
|---|---|---|
| `normal` | No fault found on any pair | Look elsewhere: errors, speed and duplex, the far-end port, the attached device. TDR can miss intermittent or marginal faults |
| `open_at_port` | Every pair is open at about 0 m | Usually nothing is plugged in. Check the patch cable at the switch |
| `fault` | The pairs in `fault_pairs` are bad | Report each pair's `status`, `length_m` and `tolerance_m`. Near 0 m, reseat or replace the patch cable; near the full length, check the far end; in between, check patch panels and the cable run |
| `incomplete` | The switch has not finished | Read again later. Do not start another test yet |

Always give the distance with its tolerance: "pair C is shorted about 3 m from the switch, give or take
10 m". When the tolerance is larger than the distance, say that the location is uncertain. With
`state: unparsed`, show the raw output and do not guess a verdict.

## 5. Confirm recovery

Run the `interface` and `layer2` bundles again and compare them with step 1. Check:

- the port status, speed and duplex match what they were before;
- on an uplink, the port is forwarding again: `show spanning-tree interface <port>` through
  `pyats_run_show_command`;
- PoE is delivered again and the neighbor is back, if there was one. CDP and LLDP can take a minute.

If the link has not returned, tell the user immediately and give the last known state. Do not run
another test, bounce the port or change its configuration without a new approval.

Then record the request, approval, result and recovery state in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, port, who approved, verdict, pairs, distance and tolerance, link state before and after.","artifacts":[]}'
```

## Limits

- One port per call. For several ports, repeat the whole procedure and get approval for each.
- With collection limits on, the cable tool is refused, including stored reads. Report that. Do not work
  around it with raw commands.
- Do not send `test cable-diagnostics` through any other tool. That skips the safety check and polling.
- Live-tested on a Catalyst 9300-48T with IOS XE. A faulty cable, multigigabit ports and stacks have not
  been tested live.

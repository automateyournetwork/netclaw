---
name: pyats-netconf
description: "Safe NETCONF changes on Cisco IOS XE - preview what a change would do, apply it so the device undoes it by itself unless it is kept, then keep or undo it. Use for risky or remote changes that could cut off access, when someone asks for a commit-confirmed, a self-reverting change or a dry run on the device, or to read YANG data over NETCONF. For one small RESTCONF change use `pyats-restconf`; for Junos use the Junos skills."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# NETCONF Changes That Undo Themselves

Reading and previewing apply nothing. **Applying a change needs explicit approval of the exact preview.**

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Check the device

It needs `netconf-yang`, the candidate datastore, and a `netconf` connection in the testbed with
`class: yang.connector.Netconf`. Without a candidate datastore the tool refuses. An administrator can add
`netconf-yang feature candidate-datastore`, but that restarts NETCONF for a minute or more and drops other
NETCONF users, so it is a separate change.

The connector does not check SSH host keys by default. Recommend `hostkey_verify: true`.

**An undo or timeout restores the whole running configuration** from before the change. Edits that other
people or tools make in the meantime are lost. Ask whether anyone else is working on the device, and wait
if someone is.

## 2. Preview

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_netconf_change '{"device_name":"SW1","config_xml":"<native xmlns=\"http://cisco.com/ns/yang/Cisco-IOS-XE-native\"><interface><GigabitEthernet><name>1/0/37</name><description>Lab bench 4</description></GigabitEthernet></interface></native>"}'
```

| Status | Meaning |
|---|---|
| `preview` | The device accepted the change. `diff` lists each value: `+` added, `-` removed |
| `no_change` | The device already has this configuration |
| `error` about uncommitted edits | Someone else is working in the candidate. Find out who. Never clear it for them |
| `error` with an element name | The device rejected that part |

To remove one item, put `nc:operation="remove"` on it. The tool refuses to replace, or to remove whole
sections. Check that the diff holds only what was asked for.

## 3. Apply after approval

Show the diff, the time limit, how you will check the result, and who else could be affected. Choose a limit
that leaves time for the checks: 120 seconds is a sensible minimum, because each call takes several seconds.

Send exactly the previewed `config_xml`:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_netconf_change '{"device_name":"SW1","preview":false,"undo_after_seconds":300,"config_xml":"<native xmlns=\"http://cisco.com/ns/yang/Cisco-IOS-XE-native\"><interface><GigabitEthernet><name>1/0/37</name><description>Lab bench 4</description></GigabitEthernet></interface></native>"}'
```

`pending` means that **the change is live now**. Note the `change_id`. If the call fails or times out, the
change may be live without an ID that you know. Do not send it again. Wait until the limit has passed, then
read the configuration.

## 4. Check, then keep or undo

Check what the change could have broken: that the device still answers over a new connection, and that the
interfaces, neighbors and routes involved are as they were. Then:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_netconf_finish '{"device_name":"SW1","change_id":"<change_id>","action":"keep"}'
```

Use `"action":"undo"` if any check fails. If you are unsure, do nothing: the device undoes the change. An
error about the persist ID usually means that the time ran out. Read the value again after either action, and
report what the device has, not what was sent.

Kept changes are in the running configuration only. Save it only if asked.

## 5. Read

Name the leaves you need. Never request all of `native`: it holds the whole configuration, including secrets.

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_netconf_get '{"device_name":"SW1","filter_xml":"<native xmlns=\"http://cisco.com/ns/yang/Cisco-IOS-XE-native\"><interface><GigabitEthernet><name>1/0/37</name><description/></GigabitEthernet></interface></native>","source":"running"}'
```

`no_data` can also mean a wrong namespace or path.

Record the request, diff, approval, checks and outcome in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, diff, approval, time limit, checks, kept or undone, value read back.","artifacts":[]}'
```

## Limits

Live-tested on a Catalyst 9300-48T with IOS XE 26.02.01. Other platforms need confirmed commit version 1.1.

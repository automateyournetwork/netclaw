---
name: pyats-eem
description: "Embedded Event Manager (EEM) on Cisco IOS XE - list event policies, check whether they ran or failed, and add an approved applet that captures evidence when a fault happens. Use when asked what EEM applets a switch has, why one did not fire, or how to catch an intermittent problem such as a flapping port while nobody is logged in. Applets here only collect evidence; they never fix or change anything."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Embedded Event Manager

Reading is always safe. **Adding, testing or removing an applet changes the device and needs explicit
approval** under the site's change process.

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. See what is there

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"eem"}'
```

IOS XE results are text. `no_data` for active, pending or environment normally means there are none.

- **System policies** (type `system`, names such as `Mandatory.*`) ship with the software. Never remove them.
- **History** shows each run and its status. A policy with no history has not fired since the history was last cleared, for example by a reload.
- **Pending or active jobs that stay** in repeated reads suggest a stuck policy.
- Treat an unfamiliar user applet as important. Report what it does and ask who owns it. Never remove it.

## 2. Draft an applet

To run a script once, now, use `pyats-guest-shell` instead.

Only collect evidence. **Never use an applet to change configuration, shut or bounce a port, reload,
delete files, or send data off the device.** The tools block some of these, but not all.

- Name it `NETCLAW-<purpose>`. Check that the name is not already used: reusing one edits that applet.
- Match the exact log message, including the interface name. A loose pattern can fire constantly.
- Set `maxrun` (30 seconds suits a few show commands). Add `ratelimit` if the event can repeat.
- Do not trigger on a message that the applet itself writes. That is a loop.
- Do not use `;` anywhere. The configuration tools split lines there.
- Avoid commands that print passwords or keys, such as `show running-config`.
- On devices with AAA command authorization, an applet may need a permitted user. Do not add
  `authorization bypass` unless the approver asks for it.

This example records that a port went down:

```text
event manager applet NETCLAW-LINK-DOWN
 event syslog pattern "Interface GigabitEthernet1/0/37, changed state to down" maxrun 30 ratelimit 60
 action 1.0 cli command "enable"
 action 2.0 cli command "show interfaces GigabitEthernet1/0/37"
 action 3.0 syslog msg "netclaw saw GigabitEthernet1/0/37 go down"
```

Command output is discarded unless the applet stores it. To keep it, add `| append flash:<file>` to the
command, check free space first, and include the file in the removal plan.

## 3. Get approval, then add it

Show the exact lines, the event, how often it could fire, where the evidence goes, and the removal
command and date. After approval:

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_configure_with_diff '{"device_name":"SW1","config_commands":["event manager applet NETCLAW-LINK-DOWN"," event syslog pattern \"Interface GigabitEthernet1/0/37, changed state to down\" maxrun 30 ratelimit 60"," action 1.0 cli command \"enable\""," action 2.0 cli command \"show interfaces GigabitEthernet1/0/37\""," action 3.0 syslog msg \"netclaw saw GigabitEthernet1/0/37 go down\""]}'
```

The difference must contain only the applet. Do not save the configuration unless asked: without a save,
a reload also removes the applet.

The call can take over a minute. The bridge stops waiting after 30 seconds unless `MCP_CALL_TIMEOUT` is
set, **but the change may still have been made**. After a timeout, read the bundle before trying again.

This tool also writes a rollback copy of the running configuration to `flash:pyats-mcp-rollback.cfg`.

## 4. Prove that it works

Run the bundle again. The applet must be listed with the right pattern. Until it has a `success` entry in
the history, report it as **registered, not proven**.

`event manager run` only works for applets with `event none`. To prove an event applet, wait for the real
event or cause a harmless one on an unused port, which needs its own approval.

## 5. Remove it

Remove the applet by name. Do not rely on `pyats_rollback_config`: each command above runs in a new
process, which does not remember the rollback point.

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_configure_with_diff '{"device_name":"SW1","config_commands":["no event manager applet NETCLAW-LINK-DOWN"],"save_rollback_snapshot":false}'
```

Confirm that the difference shows only its lines leaving and that the bundle no longer lists it. Tell the
engineer about any evidence file or rollback copy still on flash. Deleting files is a separate step for a
person, because the tools refuse it.

Record the request, approval, applet, proof, removal and gaps in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, applet, approval, registered, fired or not proven, evidence location, removal date.","artifacts":[]}'
```

## Limits

Live-tested on a Catalyst 9300-48T with IOS XE 26.02.01, using `none` and `syslog` events. Other event
types, Tcl and Python policies, and AAA command authorization have not been tested.

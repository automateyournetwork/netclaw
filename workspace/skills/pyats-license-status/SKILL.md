---
name: pyats-license-status
description: "Smart Licensing status on Cisco Catalyst IOS XE switches - licenses in use, perpetual or subscription, enforcement, transport, and usage reporting deadlines. Finds overdue reporting that an IN USE status hides. Use when asked whether a switch is licensed correctly, which licenses it uses, or whether license reporting is late. Reads the device only; it cannot see contracts or a Smart Account."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Catalyst License Status

Read-only. **Never change a license level, transport, account, token or policy, and never save, sync or
import a usage report from this skill.** Those need their own approved change.

Static mode uses the command below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Collect

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"licensing"}'
```

`failed` and `not_run` are evidence gaps. `show license authorization` may return text instead of parsed
data. It contains the serial number, so leave that out of tickets and chat unless it is needed.

## 2. Check the clock first

Deadlines are only as good as the clock they are compared with. If `show ntp status` says NTP is not
enabled or the clock is unsynchronized, compare `show clock` with a trusted time and say how far off it
is. A few hours rarely matters for a deadline that is months away or months past. If the date itself is
wrong, do not judge the deadlines.

## 3. Judge each part separately

**Licenses in use** (`show license usage`): name, count, perpetual or subscription, and enforcement.
`IN USE` only means that the feature is running. **It does not mean the license was bought or that
reporting is up to date.**

**Reporting** (`usage_reporting` in `show license status`):

| Evidence | Report |
|---|---|
| `next_ack_deadline` is in the past | **Overdue**, with the date and how long ago |
| `next_ack_deadline` is in the future | Current, with the date and days left |
| `last_ack_received` is `<none>` | No acknowledgement has ever been recorded |
| `reporting_ack_required` is `no` | No acknowledgement is needed under this policy |
| The value is missing or unreadable | Unknown. This is a gap, not a pass |

**Enforcement:** `NOT ENFORCED` means the switch keeps working if reporting is late. Say so, to avoid
false alarm, but still report that it is late. Treat an `ENFORCED` or export-controlled license without
an installed authorization as urgent.

**Transport:** say how reports are meant to leave the switch, and whether that is set up:

- `cslu` needs a reachable CSLU or on-prem Smart Software Manager. An empty address means it depends on
  automatic discovery or is not configured.
- `smart` and `callhome` need a path to Cisco.
- `off` means someone must export and upload the reports by hand.

## 4. Report

Lead with one of: reporting current, reporting overdue, action needed on an enforced license, or
incomplete. Then list the licenses, the deadline, the transport and the next step for a person, usually
to connect the switch to CSLU or a Smart Account, or upload a report by hand.

Do not state what the organization owns, what it owes, or whether it is legally compliant. The switch
does not know that. Point to whoever manages the Cisco Smart Account.

Record the request, findings and gaps in GAIT, without serial numbers:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, licenses in use, enforcement, reporting deadline and state, transport, evidence gaps.","artifacts":[]}'
```

## Limits

Live-tested on one Catalyst 9300-48T with Smart Licensing Using Policy. Older Smart Licensing releases
show registration and authorization states instead, which this skill does not judge.

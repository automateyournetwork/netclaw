---
name: pyats-upgrade-readiness
description: "Upgrade readiness for Cisco Catalyst IOS XE switches - boot mode and settings, uncommitted install state, free space on every member, redundancy, ISSU support and rollback points. Lists blockers, risks and what a person must confirm before a software upgrade. Use when asked whether a switch is ready to upgrade, or to prepare an upgrade plan. It never copies, installs, commits or reloads anything."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Catalyst Upgrade Readiness

Read-only. **Never copy an image, change boot settings, save, install, activate, commit, remove inactive
packages or reload from this skill.** The upgrade itself is a separate approved change.

Static mode uses the command below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Get the target

Ask for the target release and the expected number of members. Without a target, report the switch's
condition only, and do not call it ready.

Take the supported upgrade path, image size, minimum ROMMON and member support from **Cisco's release notes
for the target**. Never answer these from memory. If you cannot read them, list them as open questions.

## 2. Collect

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_diagnostic_bundle '{"device_name":"SW1","bundle":"upgrade"}'
```

`failed` and `not_run` are evidence gaps, not passes. For a stack, also run `pyats-stack-health`. For power,
fans and flash wear, run `pyats-platform-health`.

## 3. Judge

| Check | Blocker | Risk |
|---|---|---|
| Install state (`show install summary`) | Any package `U` or `D`, or an active auto-abort timer. An earlier upgrade is unfinished | Packages in state `I` use space |
| Boot mode (`show version`) | None by itself | The image is a `.bin` file. The switch is in bundle mode, and the usual install steps do not apply |
| Boot settings (`show boot`) | The boot variable does not name the running image | Manual boot is on. The switch will wait at the ROMMON prompt |
| Members (`show platform`) | A member is missing or not `Ready` | Members run different versions |
| Free space (`show file systems`) | Less than the release notes ask for | Less than twice the image size. Installing unpacks the image next to it |
| Outage (`show redundancy states`, `show issu state detail`) | None by itself | No hot standby or no ISSU support. **Expect an outage of the whole switch** |
| Way back (`show install rollback`) | None by itself | Unnamed points do not show which release they restore. Confirm that the old image is available |

- `show file systems` lists the active switch. Look for `flash-2:` and similar entries for other members. If
  a member's flash is not listed, its space is unknown.
- With one supply or one uplink, a failure during the upgrade has no backup.

## 4. Ask a person to confirm

The tools cannot show these:

- the configuration is saved and backed up off the switch
- no reload is scheduled (`show reload`, which the tools refuse to run)
- someone has console access, and hands on site if needed
- the image checksum matches Cisco's
- the maintenance window covers a rollback too

Look up known vulnerabilities for the current and target releases with `cisco-psirt-advisories`.

## 5. Report

Lead with one of: blocked, ready with risks, ready, or not enough evidence. Then list blockers, risks, open
questions and evidence gaps. Before the upgrade, save the state of the features that matter with
`pyats-state-compare`, and compare it afterwards.

Record the request, findings and gaps in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, current and target release, blockers, risks, open questions, evidence gaps.","artifacts":[]}'
```

## Limits

Live-tested on one standalone Catalyst 9300-48T in install mode with IOS XE 26.02.01. No upgrade was
performed. Bundle mode, stacks and unfinished installs have not been seen live.

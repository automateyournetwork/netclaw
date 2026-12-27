---
name: pyats-edge-aetest
description: "Read-only AEtest health checks for the Catalyst switch this Edge Border runs on - CPU, memory, temperature, interfaces, NTP sync, crash/core files, SSH/RESTCONF reachability and AAA, each as pass/fail/warn with detail. Use when asked to run the on-box pyATS tests, check the switch's health, or verify the host switch before or after a change. Not for changing the device."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "bins": ["python3"], "env": ["PYATS_VENV"] } } }
---

# Edge pyATS AEtest checks (on-box member)

This is the pyATS member of the on-switch RISK (spec 9000). It drives the host Catalyst 9300 directly through
AEtest and unicon over SSH, using a **lean** pyATS install (core + AEtest + unicon; no Genie). Every check is a plain
`show`/`dir` command read with a small regex. **Nothing here changes the device**: commands are refused unless they are
`show` or `dir`, and the session pushes no configuration at login.

## Run the suite

```bash
python3 deploy/catalyst-edge/pyats_tests/run.py                      # all checks
python3 deploy/catalyst-edge/pyats_tests/run.py --tests cpu,ntp,aaa  # some
python3 deploy/catalyst-edge/pyats_tests/run.py --list               # ids and titles
```

Exit code 0 = no failures (warnings allowed), 1 = at least one failure, 2 = the engine could not run (read `message`).
Output: `{"ok": true, "engine": "pyATS AEtest", "results": {"<id>": {"status": "pass|fail|warn", "detail": "...", "command": "..."}}}`.

| id | Passes when |
|---|---|
| `cpu` | 5-minute CPU under 70% |
| `memory` | processor memory under 85% used |
| `temperature` | every temperature reading is normal/green (yellow = warn, red = fail) |
| `feeds` | Border event feeds healthy (only meaningful from the dashboard card; here it reports "not supplied") |
| `interfaces` | at least one interface is up/up |
| `ntp` | `show ntp status` says the clock is synchronized (not enabled = warn) |
| `crashfiles` | no crash, core or system-report files in `crashinfo:` |
| `reachability` | SSH (22) and RESTCONF/HTTPS (443) accept connections |
| `aaa` | `aaa new-model` and an `aaa authentication login` list are configured (otherwise warn) |

## How to report

- Say which **engine** produced the answer. This skill always uses "pyATS AEtest". The dashboard card falls back to
  "built-in read-only checks" when the pyATS venv is missing; never present a fallback result as AEtest.
- A `warn` is a finding, not a pass. A check that could not read its command reports `warn` with the reason; do not call
  an unreadable check healthy.
- If the run itself fails (`ok: false`), report the message. That means the checks did not run, not that the switch is fine.
- To change anything on the switch, use the Border's approve-and-rollback change workflow; this member cannot and must not.

## Setup

The lean venv is installed on request: `python3 deploy/catalyst-edge/risk_bootstrap.py --with-pyats`
(`deploy/catalyst-edge/requirements-pyats.txt`, about 216 MB). Credentials come from the app's private `edge.env`; the testbed
is generated per run with `%ENV{}` references and is never stored.

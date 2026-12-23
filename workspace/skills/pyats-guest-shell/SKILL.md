---
name: pyats-guest-shell
description: "Run a short, reviewed Python script on a Cisco IOS XE device itself, in Guest Shell - check whether Guest Shell can be used, which apps hold the CPU and memory, run one approved script with a time limit, and return its output, errors and exit status. Use when asked about Guest Shell, on-box Python, or a check that must run faster or closer than a remote session can. For event-driven actions use pyats-eem; for single show commands use pyats-network."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "env": ["PYATS_MCP_SCRIPT"] } } }
---

# Scripts in Guest Shell

**A script can change the device.** Guest Shell's `cli` module has full configuration rights. Every script
needs explicit approval of its exact text, like a configuration change. Reading the app state needs none.

Static mode uses the commands below. In dynamic mode, use the persistent pyATS session that activated
the testbed (`docs/DYNAMIC-TESTBEDS.md`). Confirm the device name with `pyats_list_devices` first.

## 1. Can Guest Shell be used?

```bash
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_run_show_command '{"device_name":"SW1","command":"show app-hosting list"}'
MCP_CALL_TIMEOUT=180 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_run_show_command '{"device_name":"SW1","command":"show app-hosting resource"}'
```

- `guestshell` is `RUNNING`: continue.
- Not running, or an error about IOx: say so and stop. Enabling is a **separate approved change** that this skill
  does not make. It needs `iox`, an interface under `app-hosting appid guestshell`, and `guestshell enable`.
  Turning on `iox` can also start other apps that are already installed.
- Other apps can hold all the CPU or memory. Name them and ask their owner. Never stop, remove or
  reconfigure them.

## 2. Write the script

First ask whether it needs to run on the device at all. A show command or a bundle is simpler.

- Python 3 with the standard library. The version can be old: it was 3.6 on IOS XE 26.02.01.
- Use `from cli import cli` for show commands. Do not change the configuration: use a tool that shows a
  difference and can undo it, such as `pyats-netconf`.
- Do not print passwords or keys, start background work, or send data off the device.
- Leave the files that are already in Guest Shell alone. They belong to someone else.
- Limits: 16 KB of script, 16 KB each of output and errors, 120 seconds.

Scripts that mention `reload`, `erase`, `delete ...` or `format flash:` are refused. That check catches
accidents. It does not make an unknown script safe, so read every line.

## 3. Run it after approval

Show the exact script, the device, the time limit and what it does. Then run that text unchanged. This example
checks the clock three times, one second apart:

```bash
MCP_CALL_TIMEOUT=240 PYATS_TESTBED_PATH=$PYATS_TESTBED_PATH python3 $MCP_CALL "${PYATS_PYTHON:-python3} -u $PYATS_MCP_SCRIPT" pyats_guestshell_run '{"device_name":"SW1","seconds":20,"script":"import time\nfrom cli import cli\nfor i in range(3):\n    print(cli(\"show clock\").strip())\n    time.sleep(1)\n"}'
```

A call takes about 30 seconds longer than the script itself.

| Status | Meaning |
|---|---|
| `completed` | The script ended. Check `exit_status`: anything but 0 usually means that it failed |
| `stopped` | The time limit was reached. What it did until then stays done |
| `not_running` | Guest Shell is off. Nothing was run |
| `outcome_unknown` | Contact was lost. It may have run or may still run. Check the device before you repeat it |
| `error` | It was not run, or the output could not be read. Read the message |

`output_cut` or `errors_cut` means that text is missing. `left_on_device` names a directory that could not be
removed. Report it.

## 4. Report

State the purpose, status, exit status, findings, and anything left on the device. Record it in GAIT:

```bash
python3 $MCP_CALL "python3 -u $GAIT_MCP_SCRIPT" gait_record_turn '{"user_text":"Example only: replace with the actual authorized request.","assistant_text":"Example only: device, script and its purpose, who approved, exit status, findings, anything left behind.","artifacts":[]}'
```

## Limits

Live-tested on a Catalyst 9300-48T with IOS XE 26.02.01. Other platforms are refused, or not tested.

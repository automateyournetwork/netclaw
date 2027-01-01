# Workflow Studio in OpenClaw chat

Use a private administrator webchat to run a saved [Composer workflow](../../../docs/WORKFLOW-COMPOSER.md) now with `/studio-run` or [schedule it](#schedule-a-saved-workflow) with `/studio-schedule`. Both features are off by default. The five report commands read retained results without contacting devices. Chat history contains the replies.

## Run a saved version in one phrase

Open [Workflow Studio in the NetClaw HUD](../../../docs/WORKFLOW-HUD.md) to check the version, last result and source. The browser only reads saved evidence. Use **Chat commands** to copy a request to a private OpenClaw administrator webchat with the main agent.

First check history. If you want a fresh run, send the second line separately.

```text
/studio show history for maple-review v1
/studio run maple-review v1 with native on ops
```

Use `swamp` in place of `native` to run the whole approved workflow on the optional engine. Both `run` and `rerun` start new work. There is no need to send the equivalent `/studio-run` as well. Run requests require `enableRun`. Leaving it off still permits history.

The installed plugin recognizes these exact phrases. Include the slash, a version such as `v1`, and single spaces. The leading verb is case-insensitive. A missing engine, a guess like “latest”, or extra instructions produce a usage hint without execution. The plugin does not intercept ordinary conversation. Confirm that `/studio` is registered on your gateway before using it. An agent handling a normal message may use tokens.

## Try one workflow

Start or resume the normal GAIT session in the active workspace. Use the [Workflow Studio skill](../../../workspace/skills/workflow-studio/SKILL.md) to draft, review and save a workflow first. The examples assume a saved, repeatable `maple-review v1` with reviewed operations. Replace its name, version and source with your own. These commands use versioned compositions. The standalone Daily BGP recipe has a separate runner.

Send one line at a time. A run returns the full [standard report](../../../docs/WORKFLOW-REPORTS.md) with steps in approved order, timing and GAIT evidence.

```text
/studio-run maple-review v1 native ops
```

For an optional second execution of the entire workflow with Swamp, wait for the first report, then send the next line. Each execution may collect fresh data.

```text
/studio-run maple-review v1 swamp ops
```

Inspect the pair without rerunning either engine.

```text
/studio-history maple-review v1 2
/studio-usage maple-review v1 2
/studio-compare maple-review v1 1
```

Copy the **NetClaw run UUID** from history into either lookup. The Swamp run ID identifies a separate engine record.

```text
/studio-report maple-review 00000000-bbbb-4000-8aaa-001122334455
/studio-receipt maple-review 00000000-bbbb-4000-8aaa-001122334455
```

## Schedule a saved workflow

First [enable scheduling](#install-for-a-single-linux-operator) and open a private webchat with the main agent. Check the saved version, device scope and existing schedules. Only repeatable inputs are eligible. Workflows with one-use inputs cannot be scheduled.

The optional [HUD schedule manager](../../../docs/WORKFLOW-SCHEDULES-HUD.md) uses the same Studio schedule IDs and OpenClaw jobs. A schedule created in one interface is visible in the other. The browser has separate opt-ins.

```text
/studio-schedule help
/studio-schedule list
```

**Choose one example.** Each `create` registers a real OpenClaw cron job. Keep the GAIT workspace session active at the scheduled time. Studio checks it again when OpenClaw dispatches the job. Native NetClaw or optional Swamp executes the entire saved workflow without a model turn.

For a daily check at 07:00 Toronto time, use a 24-hour clock and an explicit IANA time zone. Studio targets that exact minute. A local minute lost to daylight saving time can be skipped. If an hour repeats, Studio allows at most one start per schedule per local calendar date.

```text
/studio-schedule create maple-review v1 native ops daily 07:00 America/Toronto
```

For a one-time Swamp test, replace the example with a UTC timestamp several minutes ahead in `YYYY-MM-DDTHH:MM:SSZ` format. At least 60 seconds must remain when Studio registers the job. Use an approved lab workflow if you want device reads.

```text
/studio-schedule create maple-review v1 swamp ops once 2027-03-15T14:30:00Z
```

**Check results in chat.** Jobs allow a ten-minute late start window and a 40-minute execution timeout. Delivery and alerts are off. Copy the **Studio schedule UUID** from the creation reply or list into `show`. This ID identifies the schedule. Each completed workflow has its own **NetClaw run UUID** for reports and receipts.

```text
/studio-schedule show SCHEDULE_UUID
/studio-history maple-review v1 2
/studio-report maple-review RUN_UUID
/studio-receipt maple-review RUN_UUID
```

**If a creation reply is lost**, use `/studio-schedule list` and `show` to check the workflow, version, engine, source and time before submitting another request. An identical request for a retained schedule returns the existing entry. For a future run, confirm `active` and the expected `Next UTC`. A `pending` entry cannot dispatch. Inspect its gateway job before removing or recreating the schedule.

**When schedules overlap**, OpenClaw may queue jobs or start multiple command workers. Studio lets one scheduled workflow at a time collect data and record its GAIT turn for this operator. A waiting worker checks the job, configuration and due time again before claiming the slot. You can still inspect or remove schedules while it waits. Spread out slow jobs so that each can start within ten minutes of its due time. The queue applies to scheduled runs only. Avoid starting a manual run while a schedule is collecting data.

**After a gateway restart**, check `/studio-schedule list` and `show` for the original ID, last slot and next time. OpenClaw decides whether to dispatch a missed trigger. Studio refuses a start ten minutes or more after the slot. For a daily run, keep the GAIT session, provider credentials and device access ready on each day.

**If a result is missing**, check the schedule and workflow history, then verify the GAIT evidence. Studio records a claim before running the workflow. A timeout can leave a claimed slot with an uncertain result. A cron dispatch alone cannot confirm completion. Avoid starting a replacement run while the outcome is uncertain. After restoring a backup, reconcile Studio's saved schedules, the gateway's cron jobs and the GAIT records before re-enabling cron.

**To stop future starts**, send the following with the exact Studio schedule UUID. A one-time schedule stays available for lookup after it fires until you remove it. It counts toward the limit of 20 retained schedules. Removal keeps run history and GAIT evidence. A workflow that already claimed its slot may still finish.

```text
/studio-schedule remove SCHEDULE_UUID
```

Use a separate version for paired benchmarks. Scheduled runs can change which evaluations appear in the latest comparison.

## Command reference

| Command | What to expect |
|---|---|
| `/studio show history for NAME vN` | Up to ten verified runs of that version. |
| `/studio run NAME vN with native\|swamp on SOURCE` | The same opt-in execution, checks and report as `/studio-run`. |
| `/studio-run NAME vN native\|swamp SOURCE` | One execution of an approved version. Specify every argument, including an exact version such as `v1`. |
| `/studio-schedule help` | See how to create, list, inspect and remove daily or one-time schedules. |
| `/studio-history NAME [vN] [LIMIT]` | Verified runs, newest first, with UTC time, source, status and workflow duration. |
| `/studio-usage NAME [vN] [LIMIT]` | Per-run workflow time and token counts, with engine totals for measured runs only. |
| `/studio-compare NAME vN [PAIRS]` | Compare the latest 1–50 adjacent pairs, default 1. Each pair needs one of each engine. The entire selection must share a saved definition and source. |
| `/studio-report NAME RUN_UUID` | Reopen a specific run in the six-section `netclaw.report.v1` format. |
| `/studio-receipt NAME RUN_UUID` | Copy the original report text and GAIT evaluation reference. |

Use single spaces. Omit optional brackets. History and usage default to 10 runs across all versions. Request 1–20 with a limit, for example `/studio-history maple-review 5`.

Use the source saved with your workflow. Choose `ops` for reviewed operations, `mcp` for CML MCP and pyATS MCP over management SSH, or `cml` for the CML console path. Synthetic compositions accept `healthy`, `down`, `busy`, `missing` or `gap`. Review device scope before a live run.

**Token interpretation.** History and usage identify manual runs with “direct command · no model” and scheduled runs with “scheduled · no model”, the UTC slot and the schedule UUID. Both count as direct in engine totals. The trigger remains in history after schedule removal. The standard report uses the shared direct-command label. To compare token use, select retained model-assisted turns with verified counts for both engines. Usage lists cached input, uncached input, output and total in that order. A dash means unavailable or inapplicable. Unknown usage stays separate from direct runs. Comparison includes a pair in each metric only when both values exist. A pair of direct runs cannot establish token savings.

**If a manual run is unconfirmed**, check `/studio-history maple-review v1 2` before retrying. Match the time, engine and source, then retrieve the receipt by UUID. When a matching run exists, check the local GAIT session log separately. The evaluation can succeed even if recording the workspace chat event fails. Sending the command again starts a new execution. The plugin rejects a second simultaneous run in the same instance.

If history is unavailable, check the saved version and GAIT records locally. A version with no completed runs can also give this response. Never assume an unavailable reply means nothing ran.

## Install for a single Linux operator

1. Use the trusted checkout and default `$HOME/.openclaw` state of the account running the gateway. The plugin requires an authorized sender with `operator.admin` on internal webchat. Run commands require the main agent and a main session. External channels, protected roles and named execution are unsupported.
2. Merge the following example into the existing OpenClaw configuration, adapting the absolute paths. Append the plugin directory to `plugins.load.paths`. If you use `plugins.allow`, append `netclaw-studio-receipt` there too. Preserve other entries and settings.

```json
{
  "plugins": {
    "load": {
      "paths": ["/home/operator/netclaw/extensions/openclaw/studio-receipt"]
    },
    "entries": {
      "netclaw-studio-receipt": {
        "enabled": true,
        "config": {
          "checkout": "/home/operator/netclaw",
          "workspace": "/home/operator/.openclaw/workspace",
          "enableRun": false,
          "enableSchedule": false
        }
      }
    }
  }
}
```

3. Validate the configuration with `openclaw config validate` and reload the gateway. Check `openclaw plugins inspect netclaw-studio-receipt --json` and try `/studio-history` with a workflow that has completed runs.
4. To allow manual execution, set `enableRun` to `true` in that entry, validate and reload. For native alone, no Swamp installation is needed. For Swamp, complete [optional setup](../../../docs/WORKFLOW-COMPOSER.md#optional-swamp-setup) as the gateway account. If the CLI is installed privately, add `"swampBinDir": "/home/operator/.local/bin"` to the same `config` object before reloading.
5. For scheduling, use an OpenClaw runtime with cron enabled and command payload support, such as the lab's 2026.7.1-2. Keep `$HOME/.openclaw/openclaw.json` a private regular file. The local CLI must authenticate to the loopback gateway with a token. Scheduling requires an enabled entry, the explicit plugin directory in `plugins.load.paths` and explicit membership of `netclaw-studio-receipt` in `plugins.allow`. Preserve the other trusted plugins. Keep credentials out of chat.
6. Set both `enableRun` and `enableSchedule` to `true`. Set `openclawBinDir` to the absolute directory containing `openclaw` and `node`. The gateway account must own this real directory and its installation prefix. Group and world writes are refused. The two executables may be symlinks to account-owned executables within the same trusted installation prefix. Merge the following values into the same `config` object, keeping the checkout and workspace paths. Adapt the directory, validate, reload and try `/studio-schedule list`. An empty list alone cannot confirm gateway credentials or command support.

```json
{
  "enableRun": true,
  "enableSchedule": true,
  "openclawBinDir": "/home/operator/.local/netclaw-tools/bin"
}
```

The plugin uses the authenticated CLI to manage cron jobs through gateway RPC. Each job uses an isolated command with fixed arguments and `wakeMode` set to `next-heartbeat`. This requires no extra script permission.

The gateway account must own the canonical home, state, workspace, checkout, `scripts` directory and the entry points `workflow-chat.py` and `workflow-schedule.py` for the features in use. The same checks apply to the configured Swamp directory and its executable. These paths reject symlinks and group or world writes. Execution requires the default `$HOME/.openclaw/workspace` directory.

To return to read-only use, remove the Studio schedules you want to stop and verify the list before disabling the commands. Set `enableSchedule` and `enableRun` to `false`, validate and reload. For local verification without the plugin, use the [report commands](../../../docs/WORKFLOW-REPORTS.md#retrieve-a-report-or-compare-runs).

Offline tests run with `node --test extensions/openclaw/studio-receipt/index.test.js` from the checkout. They stub the Python runner. Verify gateway routing separately in the private chat.

# Workflow Studio in OpenClaw chat

Use these six commands in a private administrator webchat to run a saved [Composer workflow](../../../docs/WORKFLOW-COMPOSER.md) and inspect its GAIT evidence. **Only `/studio-run` starts work.** The plugin is optional and execution is disabled by default. The other five commands read retained results without contacting devices. Chat history contains the replies.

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

## Command reference

| Command | What to expect |
|---|---|
| `/studio-run NAME vN native\|swamp SOURCE` | One execution of an approved version. Specify every argument, including an exact version such as `v1`. |
| `/studio-history NAME [vN] [LIMIT]` | Verified runs, newest first, with UTC time, source, status and workflow duration. |
| `/studio-usage NAME [vN] [LIMIT]` | Per-run workflow time and token counts, with engine totals for measured runs only. |
| `/studio-compare NAME vN [PAIRS]` | Compare the latest 1–50 adjacent pairs, default 1. Each pair needs one of each engine. The entire selection must share a saved definition and source. |
| `/studio-report NAME RUN_UUID` | Reopen a specific run in the six-section `netclaw.report.v1` format. |
| `/studio-receipt NAME RUN_UUID` | Copy the original report text and GAIT evaluation reference. |

Use single spaces. Omit optional brackets. History and usage default to 10 runs across all versions. Request 1–20 with a limit, for example `/studio-history maple-review 5`.

Use the source saved with your workflow. Choose `ops` for reviewed operations, `mcp` for CML MCP and pyATS MCP over management SSH, or `cml` for the CML console path. Synthetic compositions accept `healthy`, `down`, `busy`, `missing` or `gap`. Review device scope before a live run.

**Token interpretation.** These slash commands invoke no model. A direct run shows workflow time and “direct command · no model”. To compare token use, select retained model-assisted turns with verified counts for both engines. Usage lists cached input, uncached input, output and total in that order. A dash means unavailable or inapplicable. Unknown usage stays separate from direct runs. Comparison includes a pair in each metric only when both values exist. A pair of direct runs cannot establish token savings.

**If a response is missing or unconfirmed**, check `/studio-history maple-review v1 2` before retrying. Match the time, engine and source, then retrieve the receipt by UUID. When a matching run exists, check the local GAIT session log separately. The evaluation can succeed even if recording the workspace chat event fails. Sending the command again starts a new execution. The plugin rejects a second simultaneous run in the same instance.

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
          "enableRun": false
        }
      }
    }
  }
}
```

3. Validate the configuration with `openclaw config validate` and reload the gateway. Check `openclaw plugins inspect netclaw-studio-receipt --json` and try `/studio-history` with a workflow that has completed runs.
4. To allow execution, set `enableRun` to `true` in that entry, validate and reload. For native alone, no Swamp installation is needed. For Swamp, complete [optional setup](../../../docs/WORKFLOW-COMPOSER.md#optional-swamp-setup) as the gateway account. The child process uses `/usr/bin/python3 -I` with a fixed `/usr/bin:/bin` search path. If the CLI is installed privately, add `"swampBinDir": "/home/operator/.local/bin"` to the same `config` object before reloading. Only Swamp runs append that directory.

The gateway account must own the canonical home, state, workspace, checkout, `scripts` directory and `workflow-chat.py`. The same checks apply to the configured Swamp directory and its executable. Symlinks and group or world writes are refused. Execution requires the default `$HOME/.openclaw/workspace` directory.

To disable execution while retaining all five lookups, set `enableRun` to `false` and reload. For local verification without the plugin, use the [report commands](../../../docs/WORKFLOW-REPORTS.md#retrieve-a-report-or-compare-runs).

Offline tests run with `node --test extensions/openclaw/studio-receipt/index.test.js` from the checkout. They stub the Python runner. Verify gateway routing separately in the private chat.

# Review Workflow Studio runs in the NetClaw HUD

Use **Workflow Studio** to find a saved report, check its GAIT evidence and compare native NetClaw with optional Swamp. The default HUD is read-only. Opening a report, refreshing history or copying a command never runs the workflow, calls a model or contacts a router.

To build, review and run an operations workflow from the browser, see the [optional visual editor](WORKFLOW-EDITOR.md). The editor requires a separate local owner opt-in.

## Open your library

1. On the Linux host running NetClaw, use the local OpenClaw installation and its default private `$HOME/.openclaw` state. Start with a [saved Composer workflow](WORKFLOW-COMPOSER.md). Standalone Daily BGP recipes have a separate history.
2. Start the [HUD](HUD-ACCESS.md) on loopback. Sign in as the local owner with `netclaw hud open`. Keep the [single-use sign-in link](LOCAL-ACCESS-KEYS.md) private.
3. Choose **Workflow Studio** in the navigation or **Operations → Open Workflow Studio**. Select **Saved workflow and version**. Expand **Saved workflow** to inspect step dependencies and the definition digest.

The library lists up to 100 saved versions, ordered by name and then by newest version. A saved definition identifies what was reviewed. A new execution checks current permissions, provider bindings and device scope again.

## Recover a result after a lost reply

1. In **Reports**, match the UTC time, engine, source and trigger in **Run history**. Use **Older** if the result has moved off the first page. Choose 2, 10, 20 or 40 runs per page.
2. Check **Findings** and **Workflow steps** for alerts, gaps or skipped checks. **Measurements** and **Provider calls** show what the workflow actually collected. A matched pair of incomplete reports can still contain skipped reads.
3. In **Evidence**, match the full **NetClaw run** ID and **GAIT commit**. A Swamp run has a separate identifier for its engine history. A scheduled run also records the original schedule ID and UTC slot. The marker survives schedule removal.
4. Open **Chat commands** for that run. Copy the report or receipt lookup into private OpenClaw administrator webchat with the main agent. If the outcome remains uncertain, reconcile history and GAIT before requesting any new execution.

For a scheduled run, compare the slot against the intended occurrence. The timestamp in history describes the run. Check the [HUD schedule manager](WORKFLOW-SCHEDULES-HUD.md) or [current schedule in chat](../extensions/openclaw/studio-receipt/README.md#schedule-a-saved-workflow) to see whether another occurrence is queued. A link to the previous slot can remain visible while the new one waits.

## Compare the engines

**Compare engines** starts from the newest runs on the displayed page. Choose 1, 5, 10 or 20 adjacent pairs when available. Each pair needs one run per engine. All selected runs must share a definition, version, source and trigger. For a 20-pair review, select 40 runs per page. A page with two direct runs above eight scheduled runs can compare the first pair only. The reader never skips a row to make a match.

Inspect pair identities before interpreting the numbers. Pairs are listed oldest first within the comparison. A positive **Swamp − native** mean means Swamp used more of that measure. The **Pairs** column counts pairs with both measurements available. Workflow time, gateway time and model-turn time can overlap. Do not add them.

**Token usage** totals measured turns on this page separately for each engine. Check the number of measurements before comparing totals.

| What you see | How to interpret it |
|---|---|
| Measured | Total tokens equal cached input plus uncached input plus output. Reasoning is included in output. |
| No model turn | Direct commands, visual editor runs and scheduled runs use deterministic execution. Model counters and reply scores do not apply. |
| Usage unknown | The retained evidence lacks a verified measurement. A missing count cannot establish savings. |

For assisted runs, compare **Model calls** as well as cached and uncached input. Both engines run a saved graph. An agent may spend tokens looking up instructions, launching the workflow, waiting and replying. More cached input can coincide with more tokens overall. Actual billing depends on the applicable rates. The HUD's chat context and account limits describe a different scope.

## Start a new run deliberately

The [visual editor](WORKFLOW-EDITOR.md) can run a saved operations version directly when enabled. The following chat path uses separate permissions.

Install and enable the [Studio chat plugin](../extensions/openclaw/studio-receipt/README.md#install-for-a-single-linux-operator) first. **Copy** puts one command on your clipboard. Send it separately in authenticated OpenClaw main webchat. The HUD's regular Chat uses a different connection.

For a saved `birch-fabric v1`, this message only reads history.

```text
/studio show history for birch-fabric v1
```

For a fresh, authorized run, choose **one** command below. Each message starts a separate execution when enabled and can collect live device data. Use the version and source from your own workflow. Swamp requires [optional setup](WORKFLOW-COMPOSER.md#optional-swamp-setup).

```text
/studio run birch-fabric v1 with native on ops
/studio run birch-fabric v1 with swamp on ops
```

The existing `/studio-run` form is equivalent. Sending both forms requests two runs.

## Troubleshooting

- **Studio is absent.** Check the local owner sign-in, private installation, main agent and saved library. The view is limited to a single-operator Linux OpenClaw installation on loopback. Remote and named workspaces, protected profiles, delegated sign-in, preview and Hermes are outside this scope.
- **HUD chat is unavailable.** The live chat status check is separate from the verified local library. You can still inspect retained reports when the library is available. A saved report cannot establish current device health.
- **A page cannot be verified.** Refresh the selected version and check the local library and GAIT records. The reader withholds the page when verification fails. It never repairs the trail or repeats an execution.
- **No comparison appears.** Check engine order and trigger, then try a smaller pair count or another page. Navigation advances up to 200 positions from the newest entry. Each request reads a fresh window. Use the full run ID for [exact lookups](WORKFLOW-REPORTS.md) after newer runs arrive.

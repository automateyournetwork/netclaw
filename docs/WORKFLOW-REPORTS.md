# Keep approvals and compare workflow reports

Use the same reviewed Composer version with native NetClaw or optional Swamp. The two engines can finish independent steps in different orders. **A report always lists steps in the order you approved.** Reading reports never starts a workflow or opens a device connection.

On a private Linux OpenClaw installation, open [Workflow Studio in the HUD](WORKFLOW-HUD.md) to inspect the saved graph, recover a report by run ID, compare adjacent engine pairs and inspect verified token usage. The browser can also copy an explicit request for private administrator webchat.

[Native report](../specs/323-workflow-contracts/examples/six-router-native.md) · [Swamp report](../specs/323-workflow-contracts/examples/six-router-swamp.md) · [JSON example](../specs/323-workflow-contracts/examples/six-router-native.json) · [20-pair comparison](../specs/323-workflow-contracts/examples/six-router-comparison.md)

These examples use real retained measurements. Workflow names are aliases and evidence identifiers are redacted. The private originals remain on the operator host.

## Ask in chat

Use the [Workflow Studio skill](../workspace/skills/workflow-studio/SKILL.md) from this checkout in a private, single-operator workspace. Start or resume a GAIT session first. Try one request at a time.

- “Check whether my saved workflows still work after this upgrade. Don't run them.”
- “Use Workflow Reports. Show the latest saved report for morning v1 in standard Markdown. Do not rerun the workflow.”
- “Show the last two reports for morning v1 in the standard format. Keep skipped steps visible.”
- “Compare the last 20 adjacent native and Swamp pairs for morning v1. Show cached and uncached input, output, time and chat accuracy.”

Substitute a saved composition name and its version. For a specific run, ask for its history, then use the run UUID. A model's retelling can differ from the verified report.

## Compare one pair directly in chat

Use the [optional OpenClaw plugin](../extensions/openclaw/studio-receipt/README.md) in private administrator webchat. The example assumes an approved, repeatable `maple-review v1` using reviewed operations (`ops`). Substitute your saved name, version and source. Send one line per message.

**If you already have results, skip these two runs.** Execution requires `enableRun` on the gateway. Each command below runs the entire workflow once and may collect fresh data. Use a separate version if you need to keep an earlier model-assisted pair as the latest pair. Wait for the native report before requesting the optional Swamp run. If a reply is missing, check history before retrying.

```text
/studio-run maple-review v1 native ops
/studio-run maple-review v1 swamp ops
```

**Read the results.** The first two commands select the latest two runs of this version, newest first. The third compares one adjacent pair. All three read existing evidence.

```text
/studio-history maple-review v1 2
/studio-usage maple-review v1 2
/studio-compare maple-review v1 1
```

1. Check that history shows one native and one Swamp run with the same source. Each command selects its own window. If another run could have finished during comparison, reopen history and confirm the same two IDs. If comparison is unavailable, check the count, version, source and engine order. Two consecutive native runs cannot form a pair. Studio never skips records to find a better match. If the selection looks correct, verify the retained GAIT records locally.
2. Compare status and result digest before comparing workflow time. Two matching `INCOMPLETE` reports can both have skipped device reads. To investigate, copy the NetClaw run UUID from history into `/studio-report maple-review RUN_UUID` for the full Markdown or `/studio-receipt maple-review RUN_UUID` for the original evaluation text and GAIT reference. The Swamp run ID belongs to the engine's own history.
3. Read the usage labels before drawing a cost conclusion. **Measured** runs have verified model counts, including any measured zeros. **Direct** commands bypass the model, so a fresh slash-command pair measures workflow time but cannot establish token savings or model reply accuracy. **Unknown** means no verified usage is available. Engine totals sum measured runs only. For a token comparison, select a version with paired model-assisted runs and check the pair count on each metric.

**Check the units.** `/studio-usage maple-review v1 20` selects 20 individual runs. `/studio-compare maple-review v1 20` needs 40 runs for 20 pairs. To audit all 40, use the [local batch command](#retrieve-a-report-or-compare-runs) with `--limit 40 --json` on the same version.

## Schedule a report and retrieve it

The [OpenClaw plugin setup](../extensions/openclaw/studio-receipt/README.md) enables scheduling separately from manual runs. OpenClaw cron decides when to start the saved workflow. Native NetClaw or optional Swamp runs the entire approved graph. The job does not ask a model to read a prompt or send the report to an external channel.

For a daily private report at 07:00 in Toronto, first check existing schedules. If you want a new job, send the second line separately. Replace `morning v1` with an approved, repeatable composition. To use Swamp, replace `native` with `swamp` when creating the job.

```text
/studio-schedule list
/studio-schedule create morning v1 native ops daily 07:00 America/Toronto
```

Save the **Studio schedule ID**. If the creation reply is lost, list the schedules before submitting anything else. After the scheduled time, inspect the schedule and completed runs. Substitute the actual IDs below.

```text
/studio-schedule show SCHEDULE_ID
/studio-history morning v1 5
/studio-report morning RUN_UUID
/studio-receipt morning RUN_UUID
```

Match the UTC slot in `show` to the occurrence you want before using its **NetClaw run UUID**. A `queued` daily job may still show yesterday's report and receipt. A `running` job shows the current claim. The next time may be absent until the gateway updates. Check again after completion.

History and usage include the schedule UUID and UTC slot for scheduled runs. Both manual and scheduled commands count as direct in engine totals. When a slot is unconfirmed, reconcile its schedule ID and UTC time against local GAIT records before initiating another execution. The verified evaluation records the actual outcome, including any skipped reads. Scheduled runs can change the latest comparison window. Their model usage is inapplicable.

To stop future starts, send `/studio-schedule remove SCHEDULE_ID`. A completed one-time schedule remains available for inspection until removed. Removing a schedule preserves its run history and GAIT evidence.

## What needs a new review?

Run these commands from the active workspace on the Linux host with `NETCLAW_DIR` set to the checkout. The first checks all saved compositions. The second checks just one.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose impact
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose impact morning v1
```

| Result | Operator action |
|---|---|
| `exact` | Keep using the saved version. The recompiled plan matches. |
| `compatible` | Keep using the original review. An audited older release has equivalent selected contracts. |
| `compatible · CML ERROR requires review` | Keep using the version in compatible states. If CML reports `ERROR`, the old run stops before guarded device reads. Inspect the refusal. Retry only after recovery or review a successor to use the newer alert policy. |
| `blocked` | Inspect the reason. Restore a missing dependency or correct a local installation issue first. For an intended change to a selected contract, draft the next version, inspect the diff and approve it. |

This checks local definitions, pins and bindings. Live readiness, availability of the selected engine, and one-use snapshot references are checked at execution. A library check records its own GAIT audit event. It never rewrites approvals. A newly added operation does not enter an existing graph automatically. The [legacy policy](../specs/323-workflow-contracts/legacy-review.md) explains the CML case.

## Retrieve a report or compare runs

Choose an explicit run from `compose history morning`. Replace `RUN_UUID` with its exact value. The following are independent, read-only lookups. They work without the optional plugin.

```sh
chat="$NETCLAW_DIR/scripts/workflow-chat.py"
python3 -I "$chat" receipt morning RUN_UUID
python3 -I "$chat" report morning RUN_UUID --markdown
python3 -I "$chat" report morning RUN_UUID --json
python3 -I "$chat" reports morning v1 --limit 40 --workers 4 --json
python3 -I "$chat" compare morning v1 --pairs 20 --workers 2 --markdown
```

With OpenClaw selected, the same script also supports `history morning v1 2` and `usage morning v1 2`. Both return the newest runs first. Omit the version for all versions and the limit for the default of 10 runs. The limit accepts 1–20.

`report` returns one object. `reports` returns the latest 1–100 completed runs of a version, oldest first within the selected window. The default is 20. Workers range from 1 to 4 with a default of 2. Each worker uses private, read-only SQLite connections. Selection fixes the run IDs and evaluation, usage and chat receipt references before parallel processing. Later arrivals cannot shift the window. If a selected reference changes during verification, request the report again. A failed check produces no partial batch. Workflow execution, SSH budgets, GAIT writers and scheduling stay unchanged.

`compare` requires 1–50 adjacent pairs and uses the latest twice that many evaluations. Each pair must contain one native and one Swamp evaluation of the same source, definition and version. Either order is valid. Use a dedicated campaign version to avoid mixing unrelated runs. The tool cannot establish that adjacent runs were intentionally matched. It cannot count failed attempts that produced no report. Check the campaign ledger for exclusions. Differences are Swamp minus native. Every metric lists its own number of complete pairs.

## What stays the same on every run?

The [`netclaw.report.v1` JSON Schema](workflow-report-v1.schema.json) covers versioned Composer v2 and v3 runs. Validate one private JSON object at a time. Redacted copies replace identifiers and cannot pass identity validation. The earlier standalone Daily BGP recipe keeps its own report. Model-assisted Composer responses use a fixed summary. Retrieve the full report after the turn to see reconciled usage and chat checks. A direct `/studio-run` returns the full report immediately after verification.

| Section | Contents |
|---|---|
| Findings | Status, alerts, coverage gaps, advice, scope notes and any assessment threshold |
| Workflow steps | IDs, operations, dependencies, results in plan order, skip reasons and milliseconds |
| Measurements | Reviewed aggregates keyed to the same steps, plus capacity samples where recorded |
| Provider calls | Stable grouping by provider, tool and reviewed command, with counts and total milliseconds |
| Chat usage | Calls, cached and uncached input, output, reasoning within output, total tokens, turn and gateway time, and reply checks |
| Evidence | Run UUID, optional Swamp run, baseline, saved definition and result digests, GAIT evaluation and format version |

A dash in Markdown or `null` in JSON means unavailable or inapplicable. A measured zero remains zero. Use `steps[].value.kind` to interpret the aggregate specific to each operation. The normalized result digest excludes provider time, engine history and capacity samples. Identical structure does not imply identical readings. Keep private output on the operator host.

**GAIT.** The immutable evaluation covers the original result and actual execution trace. Newly evaluated runs also record the approved display order. A reconciled model turn has a separate usage receipt. The controlled OpenClaw relay can record another receipt for the exact reply check, expected ID presence, key line presence and gateway time. Only the flags and duration are stored with that receipt, without prompts or model text. ID and line presence checks are weaker than an exact reply. Old runs without those checks show unknown. A missing secondary measurement never reruns an evaluated workflow. Report lookups verify existing receipts without creating new ones.

## Add a pre-change report

Ask “Draft a private pre-change report for R1 and R2. Check current BGP and management state using pyats-config-mgmt. Use native by default. Show me the draft.” Use approved aliases from the [CML and pyATS setup](WORKFLOW-MCP.md). Review the scope, commands and budget before saving. These operations perform no configuration changes or backups.

```sh
studio="$NETCLAW_DIR/scripts/workflow-studio.py"
python3 -I "$studio" --chat compose draft-ops before new native R1,R2 power:cml-lab-lifecycle.status bgp:pyats-config-mgmt.prechange-bgp:power port:pyats-config-mgmt.prechange-management:power r:studio.report:power,bgp,port
python3 -I "$studio" --chat compose save before REVIEW
python3 -I "$studio" --chat compose run before v1 native ops
python3 -I "$studio" --chat compose rerun before v1 swamp ops
```

Use the draft's 16-character review code for `REVIEW`. The last two commands are separate executions. Swamp requires the [optional setup](WORKFLOW-COMPOSER.md#optional-swamp-setup). After readiness, each check inventories the devices and issues one fixed command per selected router. The two commands are `show ip bgp summary` and `show ip interface brief`. The latter compares the approved management mapping, IP and link state. A stopped or partially booted lab skips both reads and yields `INCOMPLETE`. The peer count alone cannot detect a neighbor that disappeared between runs.

## Scale the remaining skills

Start from the [provider queue](WORKFLOW-ONBOARDING.md#scale-by-provider). This release adds two operations from one skill. It leaves **260 of 277 skills** in draft-only status. Group by provider, then review narrowly scoped operations independently. The queue includes 179 single-server skills, 25 multi-server skills, 29 component procedures, 24 external skills and 3 local procedures. A provider can occur in more than one group.

1. For an existing approved read, add one source-reviewed [manifest](../scripts/workflow_studio/operations/pyats-config-mgmt.prechange-bgp.json) per operation. Select an explicit handler from a [versioned adapter](../scripts/workflow_studio/adapters/pyats_show_v1.py). A manifest cannot supply Python, tool arguments, a command or an arbitrary module path. Discovery and proposals alone grant no execution rights.
2. For a new provider, implement its own bounded adapter and register an explicit import in the [adapter index](../scripts/workflow_studio/adapters/__init__.py). Bind the provider identity, schema, runtime, scope, dependencies, tools and allowed effects. Include all behavioral dependencies in the selected pins. The current manifest interface supports no-argument reads with a readiness guard or a local scope. New input types, result kinds, writes and cross-provider transfers require separate engineering and review, including aggregate validation and Swamp evidence support.
3. Exercise malformed input, missing dependencies, changed scope, skipped steps, failed calls and engine parity. Stage a fresh [Swamp discovery snapshot](../extensions/swamp/netclaw/CATALOG.md). Run `python3 -I scripts/workflow-onboard.py contracts`, the Studio tests and `compose impact` before rollout. The same selected manifest and adapter serve both engines. An unrelated manifest never enters the saved definition.
4. Keep the shared compiler stable. A change to a selected manifest, handler, skill file, source, binding or shared execution policy can require review. Keep the old adapter alongside its successor if both are supported. Do not update the compatibility allowlist without reviewing the historical code differences.

[Validation and limitations](../specs/323-workflow-contracts/verification.md)

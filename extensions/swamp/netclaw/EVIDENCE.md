# Review verified Workflow Studio runs in Swamp

Use `@calcuttin/netclaw-evidence` to inspect completed native and Swamp runs for one published Composer version. The optional operator export works with retained evidence, even when the CML lab is stopped. None of the three review methods connects to the network, dispatches operations or asks a model to interpret the results.

## Stage a private snapshot

Run the following on the Linux operator host from the reviewed NetClaw checkout. Select the existing runtime as usual. Replace `morning-fabric` and the version with the saved composition to inspect. For full-turn token counters, first run the existing [usage import](../../../docs/WORKFLOW-STUDIO.md#usage-evidence-and-engine-checks) for each execution turn. A run without imported usage stays visible.

```sh
umask 077
repo=$(mktemp -d)
(cd "$repo" && swamp repo init . --tool none)
python3 -I scripts/workflow_studio/swamp_evidence.py \
  --stage "$repo" --name morning-fabric --version 1 --limit 40
cd "$repo"
swamp behavior create @calcuttin/netclaw-evidence review
```

The helper uses runtime selection, opens the private workflow library in read-only mode and checks the selected saved definition. For each selected run it verifies the retained GAIT evaluation and normalized report. If usage exists it checks linked counter totals and the usage event against the evaluation, including commits retained in earlier GAIT segments. A changed receipt, unreadable segment or conflicting usage record stops the export. Missing usage produces `null`.

The default limit is 40 completed runs. Choose 1 through 100. The selection takes the latest runs for that version, then numbers them from the oldest selected run, starting at 1. These indexes belong to this snapshot. They can change in a fresh export. Refusals before an evaluated report are outside the selection. Use the private GAIT trail to investigate them separately.

## Inspect the run history

```sh
swamp behavior run review history
swamp data query 'behaviorName == "review" && name == "history" && isLatest' --single --select content --json
```

The history shows up to ten runs per page. To see the next page, add `--input page=2` to the behavior command and run the query again. Pick an index for inspection. The example uses the first run.

```sh
swamp behavior run review result --input index=1
swamp data query 'behaviorName == "review" && name == "result" && isLatest' --single --select content --json
```

Look for the following fields.

| Field | Interpretation |
| --- | --- |
| `metrics` | Available aggregate observations, including node readiness, established peers, unknown or missing observations and verified management interfaces |
| `providers` | Counts of CML MCP node listings, pyATS inventory calls and pyATS show calls recorded by the dispatcher. The direct CML and fixture paths have no MCP calls. |
| `guard` | The optional advice step succeeded, was skipped for lack of alerts, or was absent from the graph. Gaps alone do not trigger advice. |
| `steps` | Ordered step roles and durations. A skipped step has no duration. Custom labels remain private. |
| `hasBaseline` | A prior complete snapshot was selected. Without a baseline, live missing peers cannot be inferred from the first read. |
| `workflowMs` | Wall time inside the workflow, including orchestration. Step times exclude part of that overhead. |
| `usage` | Reconciled Codex calls, cached and uncached inputs, output and total. Reasoning is a subset of output. `turnMs` is the Codex turn duration when available, distinct from gateway duration and workflow time. |

## Compare one pair

Choose one native run and one Swamp run from the same selection. Confirm the scenario, baseline availability and evidence completeness in history. Input order does not matter.

```sh
swamp behavior run review compare --input left=1 --input right=2
swamp data query 'behaviorName == "review" && name == "compare" && isLatest' --single --select content --json
```

The comparison includes both summaries and checks definition and version, scenario, normalized result digest and guard outcome. If any check differs or either result has gaps, `swampMinusNative` is `null`. Otherwise each signed difference is Swamp minus native. A positive time means the Swamp run took longer. Missing usage on either side suppresses token differences. The method never estimates cost or declares a winner. Equal aggregate reports do not prove identical live network inputs, cache conditions or baselines.

Read the matching resource only after its method succeeds. A failed invocation can leave a previous result visible.

## Retention and trust

Keep the generated `extensions/behaviors/evidence.ts` and its repository private. **Never publish a staged evidence file.** The static snapshot omits workflow and device names, addresses, user-defined step labels, lab and run identifiers, CLI output, audit IDs, traces and credentials. Metrics and digests can still be sensitive. Verification occurs during export. Anyone able to modify the local repository could change what Swamp displays. For a new review, stage again from trusted source into a fresh directory.

The repository's [behavior template](evidence.ts) contains no run data. To check the implementation, run `python3 -I tests/workflow-studio/test_swamp_evidence.py` from the NetClaw checkout. Add `--swamp` for a separate opt-in CLI check using four fixture runs and synthetic usage records. Keep these test counters out of any live benchmark.

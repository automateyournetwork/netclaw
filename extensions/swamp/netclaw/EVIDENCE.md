# Review verified Workflow Studio runs in Swamp

Use `@calcuttin/netclaw-evidence` to inspect completed native and Swamp runs for one published Composer version. The optional operator export works with retained evidence, even when the CML lab is stopped. All four review methods run locally without network calls, workflow dispatch or model requests.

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
| `providers` | Counts of CML MCP node listings, pyATS inventory calls and pyATS show calls recorded by the dispatcher, plus operation-specific counts on `ops`. The direct CML and fixture paths have no MCP calls. |
| `guard` | On `ops`, readiness controls device steps. Other scenarios track the optional advice step, which only runs for alerts. |
| `steps` | Ordered step roles and durations. A skipped step has no duration. Custom labels remain private. |
| `hasBaseline` | On `ops`, the definition pins a private state comparison. On `mcp` and `cml`, a prior complete BGP report was selected. |
| `observedDigest` | Digest of the normalized BGP observations, including peer states and prefix counts. A fixture or an empty observation set yields `null`. The export omits the underlying names and addresses. |
| `workflowMs` | Wall time inside the workflow, including orchestration. Step times exclude part of that overhead. |
| `usage` | Reconciled Codex calls, cached and uncached inputs, output and total. Reasoning is a subset of output. `turnMs` is the Codex turn duration when available, distinct from gateway duration and workflow time. |

### Interpret the optional MCP metrics

Each requested [metric operation](README.md#choose-router-checks-in-chat) adds a step role and one or more entries to `metrics`. An omitted metric carries no observation. Treat a missing entry or a `null` value as unavailable.

| Step role | Metric key | Meaning |
| --- | --- | --- |
| `cpu` | `cpu.maximum` | Highest five-minute device CPU percentage across the selected routers |
| `memory` | `memory.maximum` | Highest percentage of the processor pool in use, rounded up to a whole percent |
| `version` | `version.distinct_versions` | Number of distinct IOS XE releases. The export omits individual version strings. |
| `cdp` | `cdp.entries` | Directed CDP entries. A link counts twice when both routers report it. |
| `cdp` | `cdp.devices_without_neighbors` | Routers reporting a valid CDP table with zero entries |

Check `scenario` before interpreting CPU and memory. These keys also appear in synthetic fixtures. On `mcp`, the saved assessment compares each maximum with the shared threshold. Equality does not trigger an alert. CDP counts and version diversity are informational. When comparing two live runs, a change in any of these aggregates can change the normalized result digest even if both verdicts are healthy.

### Review an operations workflow

For a saved operations workflow, use the same export command with its name and version. Look for `scenario=ops` in history. The exporter checks the step roles against the saved operation contracts, checks the recorded provider calls against the selected operations and router count, and displays aggregate metrics by role. The detached snapshot omits custom labels, subnet addresses, CSV aliases and snapshot references.

| Step role | What the evidence shows |
| --- | --- |
| `subnet` | One `ipv4Calculations` or `ipv6Calculations` call per calculation. Exact address counts, including large IPv6 ranges, remain in the private result covered by `resultDigest`. |
| `dataset` | `dataset.rows` counts data records excluding the header. `dataset.columns` counts fields per record. Expect one `analysisStatus` and one `analysisDatasets` call. The evidence omits filenames, headers and cell values. |
| `limits` | `limits.inline` is the inline character budget. `limits.page` and `limits.scan` are record limits per page and scan. Expect one `resultStatus` call. These limits describe the isolated result service. No saved result contents are read. |
| `capacity` | One `healthReads` and one `statisticsReads` call. The health and eligibility verdicts affect result matching. Free memory, CPU and load samples stay in the original evaluated report and can vary between matched runs. |
| `status` and `links` | The selected and booted router counts, plus fabric, management and total link counts when requested. Each role uses one node listing and one lab or link listing. |
| `snapshot` and `comparison` | Device counts, plus changed and unknown devices, change counts and error counts for comparisons. Each operation uses one inventory call and one state call per device. A capture creates a private baseline. Only a comparison consumes it. |
| `fleetbgp` | Devices, established and down sessions, zero-prefix sessions, unknown observations and devices without peers. Unknown observations or an empty peer set create a gap. Down or zero-prefix sessions trigger an alert. |
| `images` | Devices, distinct releases and counts by image class (`bundle`, `packages`, `virtual`, `other`). IOL images count as virtual. Unclassified images create a gap and mixed releases trigger an alert. The export omits image filenames. |
| `resources` | Devices and the maximum CPU and memory percentages observed across the selected scope. Either maximum above 75 percent triggers an alert. |

The readiness guard succeeds when the lab is started and every selected router is booted. If a device step is skipped, the report records a gap and cannot contribute to a benchmark. A workflow without guarded steps shows `guard=absent`. Local workflows can produce complete matched pairs with no lab, baseline or BGP observations.

For the [fleet plan](CATALOG.md#plan-pyats-fleet-reads), each command accounts for one `inventories` call and one `fleetReads` call to `pyats_run_show_command_multi`. BGP and image inventory each use one command. Resource collection uses two. Across six routers, the three fleet operations together account for four inventory calls, four batch calls and 24 underlying device reads. The controller status check adds two CML MCP calls. Per-device `showReads` is a separate counter for serial operations. The exporter checks the expected commands and parsed flags privately before removing the commands from the staged snapshot.

The fleet BGP result contains aggregate counts. It has no per-neighbor baseline and does not add an `observedDigest`. A matching digest of the aggregate result cannot establish that each individual peer or prefix count was unchanged. CPU and memory values can vary between two successful runs. Different measurements change `resultDigest` and prevent a matched benchmark. Choose the workload before collecting pairs, qualify volatile measurements separately when appropriate and record every mismatch.

For the [staged CSV example](CATALOG.md#inspect-a-staged-csv-without-starting-the-lab), stage the evidence with `--name export-check --version 1` after completing both runs. Confirm the same definition, the two aggregate counts, all three limits and each expected provider call. The definition pins the reviewed input. Matching row and column counts alone cannot establish equal file contents. Record this as a local analysis comparison even if the CSV originated in CML. It measures no live router collection.

For repeated state checks, capture once and save a separate comparison workflow referencing that snapshot. Run the **same comparison version** with each engine. The saved definition binds the baseline digest and the export verifies that pin on each run. Only an explicit BGP peer check requires a populated `observedDigest`. The comparison verdict and evidence digest are already part of the normalized result.

## Compare one pair

Choose one native run and one Swamp run from the same selection. Confirm the scenario, baseline availability and evidence completeness in history. Input order does not matter.

```sh
swamp behavior run review compare --input left=1 --input right=2
swamp data query 'behaviorName == "review" && name == "compare" && isLatest' --single --select content --json
```

The comparison includes both summaries and checks definition and version, scenario, normalized result digest and guard outcome. On `ops`, provider counts and BGP observation digests must also match. If any check differs or either result has gaps, `swampMinusNative` is `null`. Otherwise each signed difference is Swamp minus native. A positive time means the Swamp run took longer. Missing usage on either side suppresses token differences. The method never estimates cost or declares a winner. Equal aggregate reports do not prove identical live network inputs, cache conditions or baselines.

Read the matching resource only after its method succeeds. A failed invocation can leave a previous result visible.

## Benchmark a set of matched pairs

Use `benchmark` when you have checked the trial ledger and know exactly which two indexes correspond to each planned pair. Include warmups and retries in the snapshot window if you need to identify them. For twenty pairs plus a baseline, a limit of 40 would omit at least one run. Stage a larger window, inspect `history` and select the indexes from that export.

For example, suppose index 1 established a baseline. Indexes 2 and 3 ran native then Swamp. Indexes 4 and 5 ran Swamp then native. Review these two pairs together.

```sh
swamp behavior run review benchmark --input 'pairs:json=[[2,3],[4,5]]' &&
  swamp data query 'behaviorName == "review" && name == "benchmark" && isLatest' --single --select content --json
```

- Select 1 to 50 pairs of distinct indexes, in strictly increasing chronological order. Either engine may run first. You can leave out a warmup or a failed attempt, but record every exclusion and its reason in the trial ledger. The behavior never infers pairs from adjacency.
- The full selection must use one definition, version, scenario and provider call mix. Each pair must contain one run per engine with matching report and BGP digests, verdict, guard and step outcomes. The step check compares roles and states independently of read order or timing.
- Both runs need reconciled usage and complete evidence. The `cml` and `mcp` scenarios also need prior baselines and nonempty BGP observations. Different baseline IDs are normal for successive live reads. Equality of the current observations does not establish equality of the baseline contents. For `ops`, apply the operation-specific baseline and BGP checks above.
- A missing counter, unknown index or any other failed check rejects the **entire selection** before writing a new benchmark resource. An older resource may still be visible. Inspect individual runs with `result` or `compare` before submitting another selection.

The `benchmark` resource echoes `pairs`, `pairCount`, `scenario`, `version`, `nativeFirst` and `swampFirst`. The `native` and `swamp` objects sum `calls`, `cached`, `uncached`, `output`, `total` and `workflowMs`. The `swampMinusNative` object gives signed differences of these totals. A negative value means the selected Swamp runs consumed fewer units. Cached input counts once, and reasoning is already part of output. Only the workflow timer is summed. No chat duration or price is estimated. Review execution order, cache conditions and the complete ledger before interpreting a difference.

## Retention and trust

Keep the generated `extensions/behaviors/evidence.ts` and its repository private. **Never publish a staged evidence file.** The static snapshot omits workflow and device names, addresses, user-defined step labels, lab and run identifiers, CLI output, audit IDs, traces and credentials. Metrics and digests can still be sensitive. Verification occurs during export. Anyone able to modify the local repository could change what Swamp displays. For a new review, stage again from trusted source into a fresh directory.

The repository's [behavior template](evidence.ts) contains no run data. To check the implementation, run `python3 -I tests/workflow-studio/test_swamp_evidence.py` from the NetClaw checkout. Add `--swamp` for a separate opt-in CLI check with eight fixture runs, synthetic usage records and isolated control snapshots. It exercises both engine orders, the 50-pair limit and all-or-nothing rejection of inconsistent selections. Keep these test counters out of any live benchmark.

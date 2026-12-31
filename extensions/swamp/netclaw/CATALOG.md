# Explore NetClaw skills in Swamp

Use the read-only `@calcuttin/netclaw-catalog` behavior to see what an operator can draft and which operations Studio implements. It works from a local snapshot, without connecting to any device or starting a workflow. Use the companion [execution behavior](README.md) through [Workflow Studio](../../../docs/WORKFLOW-COMPOSER.md) for approved runs.

## Stage a snapshot

Run these commands from a trusted Linux NetClaw checkout with Swamp available. The staging helper checks each skill's path and SHA-256 digest against the checkout's catalog. It writes a single TypeScript file containing only the public skill metadata and reviewed binding descriptions. It excludes skill instructions, device mappings, settings, credentials and run histories.

```sh
repo=$(mktemp -d)
(cd "$repo" && swamp repo init . --tool none)
python3 -I scripts/workflow_studio/swamp_catalog.py --stage "$repo"
python3 -I scripts/workflow_studio/swamp_catalog.py --check "$repo"
cd "$repo"
swamp behavior create @calcuttin/netclaw-catalog netclaw-catalog
```

The checkout's `catalog.ts` is a template. Running it before staging produces an error. To refresh a snapshot, repeat the steps with a new private directory. Staging never replaces existing files. Use `--check` again from the checkout before trusting a retained snapshot. This is a byte comparison against that checkout. It does not authenticate the checkout itself.

## Find a workflow operation

```sh
swamp behavior run netclaw-catalog coverage
swamp data query 'behaviorName == "netclaw-catalog" && name == "coverage" && isLatest' --single --select content --json

swamp behavior run netclaw-catalog search --input source=mcp
swamp data query 'behaviorName == "netclaw-catalog" && name == "search" && isLatest' --single --select content --json

swamp behavior run netclaw-catalog describe --input skill=pyats-routing
swamp data query 'behaviorName == "netclaw-catalog" && name == "describe" && isLatest' --single --select content --json
```

Each successful method saves a resource with the method name. Read the result immediately after success. A failed request can leave an older result visible. The same rules apply to the other filters.

In this checkout, 17 of 277 skills have at least one reviewed binding. The other 260 are available for drafting only. The coverage counts below describe declared bindings. Use `coverage` to inspect your staged snapshot. Its `unboundReasons` list groups the draft-only skills by the reason each needs review.

| Source | Bound skills | Skill operations | Scope |
| --- | ---: | ---: | --- |
| `fixture` | 3 | 4 | Synthetic BGP, CPU, memory and optional advice |
| `cml` | 3 | 3 | CML readiness, console BGP and optional advice |
| `mcp` | 6 | 8 | CML readiness, six pyATS reads and optional advice |
| `ops` | 16 | 20 | Three local operations, three CML controller checks, seven readiness or device reads, three fleet operations, two private BGP state operations and two [pre-change reads](../../../docs/WORKFLOW-REPORTS.md) |

The counts include the local advice operation and exclude Studio's assessment and private report. Sources share some skills. For example, `pyats-health-check` provides CPU and memory for fixtures and adds software version diversity on the MCP source.

| Search example | What it selects |
| --- | --- |
| `--input term=bgp` | Case-insensitive substring in the ID, description, component, server, operation, provider, tool, group, reason or prerequisites |
| `--input term=pyats_run_show_command --input source=mcp` | Skills with approved pyATS reads for BGP, management, CPU, memory, version and CDP |
| `--input term=pyats-health-check.version --input source=mcp` | The skill with the software version operation |
| `--input term=pyats-topology.cdp --input source=mcp` | The skill with the CDP neighbor operation |
| `--input source=ops --input term=get_all_links_for_lab` | The registered CML topology check |
| `--input source=ops --input term=pyats_state_compare` | The skill with reviewed snapshot and comparison operations |
| `--input source=ops --input term=pyats_run_show_command_multi` | The fleet BGP, image inventory and resource operations |
| `--input source=ops --input term=analysis_datasets` | The local CSV row and column count operation |
| `--input source=ops --input term=result_status` | The local result service limits operation |
| `--input server=cml-mcp` | A declared dependency on the CML MCP server |
| `--input component=pyats --input source=mcp` | A pyATS component with an operation bound for the MCP workflow source |
| `--input status=draft-only --input page=2` | Second page of skills without a reviewed operation |
| `--input status=external` | Skills classified as external by the catalog |

Combine filters to narrow results. Search pages contain at most ten skills in ID order. `source` accepts `fixture`, `cml`, `mcp` or `ops`. `status` accepts `bound`, `draft-only` or `external`. Use operator-reviewed values. Swamp evaluates expressions in ordinary command inputs. Follow the [Swamp behavior input guidance](https://swamp-club.com/manual/reference/behavior-definitions) for literal inputs and avoid shell interpolation of chat text.

## Choose a source for a set of skills

Use `compare` with one to sixteen distinct skill IDs. To check which source supports node readiness, IPv4 BGP, management interface status and the [four optional metrics](README.md#choose-router-checks-in-chat), run these commands.

```sh
swamp behavior run netclaw-catalog compare --input 'skills:json=["cml-node-operations","pyats-routing","pyats-network","pyats-health-check","pyats-topology"]'
swamp data query 'behaviorName == "netclaw-catalog" && name == "compare" && isLatest' --single --select content --json
```

| Source | Compatible | Why |
| --- | --- | --- |
| `fixture` | No | Node readiness, management and CDP have no fixture binding. The health skill offers only CPU and memory here. |
| `cml` | No | The direct CML path provides only node readiness and BGP among the requested checks. |
| `mcp` | Yes | CML provides node readiness and pyATS provides all six device reads. |
| `ops` | No | Device reads require the explicit `cml-lab-lifecycle.status` operation. Add the lifecycle skill to the comparison. |

`unboundSkills` names the selected skills without a binding for that source. `missingReads` identifies required input kinds absent from the selection. Selecting only `pyats-routing` leaves `cml` and `mcp` missing node readiness, and `ops` missing lab status. Fixture graphs need at least one fixture read. The `cml` and `mcp` sources require the node and BGP reads. Advice alone cannot supply evidence.

Compatibility requires both lists to be empty. A skill matches if it has **at least one** binding on the source. Check `operations` for the exact method you need. For example, `pyats-health-check` matches fixtures even though `pyats-health-check.version` requires MCP. Studio still validates the exact operations, dependencies, assessment, report, scope, provider health and access on the corresponding workflow path. No comparison runs a device command.

## Draft an ordered plan offline

Use `plan` to turn exact operation choices into Studio step tokens. This example requests node readiness, IPv4 BGP, CPU and conditional advice on the MCP source. The method uses only the staged catalog. It does not select devices, save a revision, authorize a run or invoke a provider.

```sh
swamp behavior run netclaw-catalog plan --input source=mcp \
  --input 'operations:json=["cml-node-operations.booted","pyats-routing.bgp","pyats-health-check.cpu","pyats-troubleshoot.explain"]' \
  --input threshold=80
swamp data query 'behaviorName == "netclaw-catalog" && name == "plan" && isLatest' --single --select content --json
```

Review `compatible`, `blockers`, `source` and `tokens` together. The example's step list should read as follows.

```json
[
  "nodes:cml-node-operations.booted",
  "peers:pyats-routing.bgp",
  "cpu:pyats-health-check.cpu",
  "assess:studio.assess:nodes,peers,cpu:80",
  "report:studio.report:assess",
  "advice:pyats-troubleshoot.explain:report"
]
```

- For `fixture`, `cml` or `mcp`, select 1 to 14 operation IDs in order. Two slots in Studio's 16-step limit are reserved for the shared assessment and private report. The method preserves read order and never adds other reads. Include `pyats-troubleshoot.explain` as the final selection only when you want advice on alerts.
- For `cml` and `mcp`, explicitly request both `cml-node-operations.booted` and `pyats-routing.bgp`. Fixtures need at least one fixture read. Each read kind can appear once.
- With CPU or memory, choose one integer threshold from 0 to 100. The default is 75. Only a percentage strictly above the threshold triggers a utilization alert. Without either read, omit the threshold. The result then shows `threshold: null` and reserves `75` in Studio's assessment syntax.
- You can include an exact unbound skill ID such as `slack-report-delivery` to see its blocker. A bare skill with several bindings also needs an exact operation choice. Missing required reads, an unsupported source binding, an unknown operation or a duplicate read produces `compatible: false` and an empty `tokens` list. The method never drops a blocked selection to create a partial plan.
- Malformed IDs, out-of-range thresholds and oversized requests fail before a new resource is written. Ignore prior results after a failed command.

For a compatible selection, review the step tokens as data with [Workflow Studio](../../../docs/WORKFLOW-COMPOSER.md). Choose the workflow name, version, engine and any approved lab aliases there. Studio independently checks the resulting draft. The snapshot digest identifies the catalog and cannot replace Studio's draft review value.

## Plan registered operations with explicit parameters

Use `source=ops` for the [operation registry](../../../scripts/workflow_studio/registry.py). This source accepts one to fifteen operations and adds a private report that references each requested step. No threshold, assessment, advice, lab startup or implicit device read is added. An offline proposal checks structure only. Runtime access, provider installations, CSV exports and private baseline files remain unchecked.

Suppose a user wants a subnet summary and a comparison against an existing BGP snapshot on the managed lab. Include the lab status check **before** the comparison. Each `params` entry identifies the one-based position in `operations` that needs the value.

```sh
swamp behavior run netclaw-catalog plan --input source=ops \
  --input 'operations:json=["subnet-calculator.summary","cml-lab-lifecycle.status","pyats-state-compare.compare"]' \
  --input 'params:json=[{"at":1,"cidr":"192.0.2.0/24"},{"at":3,"reference":"bref"}]' &&
  swamp data query 'behaviorName == "netclaw-catalog" && name == "plan" && isLatest' --single --select content --json
```

The plan returns these tokens.

```json
[
  "net:subnet-calculator.summary=192.0.2.0/24",
  "power:cml-lab-lifecycle.status",
  "delta:pyats-state-compare.compare=bref:power",
  "r:studio.report:net,power,delta"
]
```

| Selected operation | Parameter and prerequisite |
| --- | --- |
| `subnet-calculator.summary` | Supply `cidr` for each occurrence. Use IPv4 or IPv6 network prefixes with no host bits, zones or mapped IPv6 addresses. Multiple subnets use labels `net`, `net2` and so on. |
| `network-data-analysis.rows` | Supply `export`, the alias of one CSV staged by the operator. The report shows the number of rows and columns. |
| `result-analysis.limits` | Omit parameters. Read the result service's inline character budget and its page and scan limits. |
| `cml-admin.capacity`, `cml-lab-lifecycle.status`, `cml-topology-builder.links` | Omit parameters. These controller checks also work when the lab is stopped. |
| `pyats-state-compare.snapshot` | Supply a new private `reference`. Include lab status earlier. Executing this operation creates a private snapshot. |
| `pyats-state-compare.compare` | Supply an existing private `reference`. Include lab status earlier. A comparison requires a separately reviewed snapshot. |
| `pyats-parallel-ops.bgp` | Include lab status earlier. Omit parameters. Count IPv4 BGP observations across the selected routers. |
| `pyats-upgrade-readiness.images` | Include lab status earlier. Omit parameters. Count distinct releases and reported image types. A complete upgrade decision requires separate checks. |
| `pyats-platform-health.resources` | Include lab status earlier. Omit parameters. Report CPU and memory maxima. Physical sensor checks remain outside this operation. |
| CML readiness and pyATS device reads | Include lab status earlier and omit parameters. The planner preserves the requested order and adds a dependency on that explicit status step. |

Snapshot names and export aliases start with a lowercase letter and allow lowercase letters, digits and hyphens, up to 32 characters. Each parameter record needs exactly one value matching its selected operation. Use separate workflows for capture and comparison. Only subnet summaries may repeat. Invalid values, duplicate parameter positions, missing status dependencies or requesting an unsupported operation block the entire proposal. A malformed input can fail before writing a resource. Always check the command result before reading the latest plan.

Choose `local` in Studio for any combination of subnet summaries, CSV counts and service limits alone. For a plan that also contains lab operations, select the approved lab aliases. Studio checks actual bindings at review and execution. Device steps require a started lab with every selected router booted. When the guard skips a device step, the private report identifies the resulting evidence gap. Swamp retains plan inputs and tokens locally. Keep its repository private and use only reviewed values.

### Plan pyATS fleet reads

For a private fleet check, select one to six approved router aliases when reviewing the draft in Studio. The example below builds a plan offline. It accepts no device names or CLI arguments in Swamp.

```sh
swamp behavior run netclaw-catalog plan --input source=ops \
  --input 'operations:json=["cml-lab-lifecycle.status","pyats-parallel-ops.bgp","pyats-upgrade-readiness.images","pyats-platform-health.resources"]' &&
  swamp data query 'behaviorName == "netclaw-catalog" && name == "plan" && isLatest' --single --select content --json
```

Check that all three device steps depend on the same status step. The generated plan should contain these tokens.

```json
[
  "power:cml-lab-lifecycle.status",
  "fleetbgp:pyats-parallel-ops.bgp:power",
  "images:pyats-upgrade-readiness.images:power",
  "resources:pyats-platform-health.resources:power",
  "r:studio.report:power,fleetbgp,images,resources"
]
```

To draft through chat, replace R1 and R2 with approved aliases and ask “Draft a private ops workflow called fleet-review on R1 and R2. Check lab status first. When both routers are ready, use pyATS fleet reads for BGP, the image inventory and resource maxima. Use Swamp for the entire workflow. Show me the draft.”

Review the selected operations and scope, then approve the specific review code to save. To compare engines, run the same saved version once using native and once using Swamp on the ops source. Each engine uses the same scoped dispatcher. The [evidence guide](EVIDENCE.md#review-an-operations-workflow) explains how a fleet command counts and how changing resource samples affect matching.

### Inspect a staged CSV without starting the lab

The operator prepares the [private analysis runtime](../../../scripts/workflow-onboarding-setup.sh) on the Linux host and stages a reviewed file such as `studio-exports/cml-run.csv` under the private Workflow Studio directory. Use owner-only permissions on the directory and file. For this example the alias is `cml-run`. Leave out the directory, file extension and CSV contents. The offline planner can produce the following proposal even before the runtime or export exists.

```sh
swamp behavior run netclaw-catalog plan --input source=ops \
  --input 'operations:json=["network-data-analysis.rows","result-analysis.limits"]' \
  --input 'params:json=[{"at":1,"export":"cml-run"}]' &&
  swamp data query 'behaviorName == "netclaw-catalog" && name == "plan" && isLatest' --single --select content --json
```

Review these three tokens in Studio with the engine of your choice.

```json
[
  "dataset:network-data-analysis.rows=cml-run",
  "limits:result-analysis.limits",
  "r:studio.report:dataset,limits"
]
```

At execution, `analysis-mcp` checks the isolated dataset with `analysis_status` and counts it with `analysis_datasets`. The `result-analysis-mcp` provider calls `result_status` to read limits. No SQL query, stored result lookup or new lab collection runs. A changed export requires review of a new version. See the [evidence guide](EVIDENCE.md#review-an-operations-workflow) for the counters and metrics.

To try this in private chat, send one request at a time after the operator stages the file.

1. “Draft a local Workflow Studio ops workflow called export-check. Use native by default. Count the rows and columns of export cml-run and read result service limits. Show the private report step and the input bindings.”
2. Check the draft against the selected operations. “Save the reviewed export-check draft.”
3. “Run export-check v1 using native with the ops source.”
4. “Rerun that same version using Swamp for the entire workflow with the ops source.”

To reproduce directly from the Linux checkout, use the following commands one at a time. Replace `REVIEW` with the value from the reviewed draft.

```sh
python3 -I scripts/workflow-studio.py compose draft-ops export-check new native local dataset:network-data-analysis.rows=cml-run limits:result-analysis.limits r:studio.report:dataset,limits
python3 -I scripts/workflow-studio.py compose save export-check REVIEW
python3 -I scripts/workflow-studio.py compose run export-check v1 native ops
python3 -I scripts/workflow-studio.py compose rerun export-check v1 swamp ops
```

## Read the results

- `stats.matched` counts all matches before pagination. `bound` and `draftOnly` partition that count. Per-source and external counts can overlap. A skill can have bindings for more than one source.
- `servers` and `components` list prerequisites from NetClaw's catalog. `operations` identifies exactly which workflow operations are bound, their output kinds and their providers. On the MCP source, `pyats-routing.bgp`, `pyats-network.management` and the four optional metrics all use `pyats_list_devices` and `pyats_run_show_command`. Node readiness uses `get_nodes_for_cml_lab`. The conditional advice step runs locally in Studio.
- For `ops`, inspect `version`, `argument`, `dependency` and `effect` on each binding. The `tools` list shows approved provider methods. Subnet summaries use the IPv4 or IPv6 tool according to the selected network.
- `unboundReasons` contains one `group`, `reason` and `count` per review category across all matches before pagination. The counts sum to `stats.draftOnly`. Use `describe` with the skill ID to see its `state`, `group`, `reason` and `prerequisites`. These fields use Studio's shared coverage rules.
- A `candidate` has no reviewed binding. Its `blocker` and the corresponding plan error explain the same reason. A `bound` skill has an empty blocker and at least one binding. Studio still checks workflow scope, runtime access and provider availability when the operator runs a reviewed version.
- `digest` identifies the full projection shared by all pages. Each skill's `sha256` identifies its source document. No discovery resource acts as an execution grant.

For the offline snapshot checks run `python3 -I tests/workflow-studio/test_swamp_catalog.py` from the checkout. Add `--swamp` to exercise all five methods in a temporary Swamp repository. The checks pass generated step lists through Studio's compiler for each source and verify that blocked selections yield no usable steps. They make no device calls.

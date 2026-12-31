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

In this checkout, six of 277 skills have reviewed bindings. The other 271 are available for drafting only. The coverage counts below describe the declared bindings. Use `coverage` to inspect your staged snapshot.

| Source | Bound skills | Skill operations | Scope |
| --- | ---: | ---: | --- |
| `fixture` | 3 | 4 | Synthetic BGP, CPU, memory and optional advice |
| `cml` | 3 | 3 | CML readiness, console BGP and optional advice |
| `mcp` | 6 | 8 | CML readiness, six pyATS reads and optional advice |

The counts include the local advice operation and exclude Studio's assessment and private report. Sources share some skills. For example, `pyats-health-check` provides CPU and memory for fixtures and adds software version diversity on the MCP source.

| Search example | What it selects |
| --- | --- |
| `--input term=bgp` | Case-insensitive substring in the ID, description, component, server, operation, provider or tool |
| `--input term=pyats_run_show_command --input source=mcp` | Skills with approved pyATS reads for BGP, management, CPU, memory, version and CDP |
| `--input term=pyats-health-check.version --input source=mcp` | The skill with the software version operation |
| `--input term=pyats-topology.cdp --input source=mcp` | The skill with the CDP neighbor operation |
| `--input server=cml-mcp` | A declared dependency on the CML MCP server |
| `--input component=pyats --input source=mcp` | A pyATS component with an operation bound for the MCP workflow source |
| `--input status=draft-only --input page=2` | Second page of skills without a reviewed operation |
| `--input status=external` | Skills classified as external by the catalog |

Combine filters to narrow results. Search pages contain at most ten skills in ID order. `source` accepts `fixture`, `cml` or `mcp`. `status` accepts `bound`, `draft-only` or `external`. Use operator-reviewed values. Swamp evaluates expressions in ordinary command inputs. Follow the [Swamp behavior input guidance](https://swamp-club.com/manual/reference/behavior-definitions) for literal inputs and avoid shell interpolation of chat text.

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

`unboundSkills` names the selected skills without a binding for that source. `missingReads` identifies required input kinds absent from the selection. For example, selecting only `pyats-routing` leaves both live sources missing the node readiness read. Fixture graphs need at least one fixture read. Both live sources require the node and BGP reads. Advice alone cannot supply evidence.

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

- Select one source and 1–14 operation IDs in order. Two slots in Studio's 16-step limit are reserved for the shared assessment and private report. The method preserves read order and never adds other reads. Include `pyats-troubleshoot.explain` as the final selection only when you want advice on alerts.
- For `cml` and `mcp`, explicitly request both `cml-node-operations.booted` and `pyats-routing.bgp`. Fixtures need at least one fixture read. Each read kind can appear once.
- With CPU or memory, choose one integer threshold from 0 to 100. The default is 75. Only a percentage strictly above the threshold triggers a utilization alert. Without either read, omit the threshold. The result then shows `threshold: null` and reserves `75` in Studio's assessment syntax.
- You can include an exact unbound skill ID such as `slack-report-delivery` to see its blocker. A bare skill with several bindings also needs an exact operation choice. Missing required reads, an unsupported source binding, an unknown operation or a duplicate read produces `compatible: false` and an empty `tokens` list. The method never drops a blocked selection to create a partial plan.
- Malformed IDs, out-of-range thresholds and oversized requests fail before a new resource is written. Ignore prior results after a failed command.

For a compatible selection, review the step tokens as data with [Workflow Studio](../../../docs/WORKFLOW-COMPOSER.md). Choose the workflow name, version, engine and any approved lab aliases there. Studio independently checks the resulting draft. The snapshot digest identifies the catalog and cannot replace Studio's draft review value.

## Read the results

- `stats.matched` counts all matches before pagination. `bound` and `draftOnly` partition that count. Per-source and external counts can overlap. A skill can have bindings for more than one source.
- `servers` and `components` list prerequisites from NetClaw's catalog. `operations` identifies exactly which workflow operations are bound, their output kinds and their providers. On the MCP source, `pyats-routing.bgp`, `pyats-network.management` and the four optional metrics all use `pyats_list_devices` and `pyats_run_show_command`. Node readiness uses `get_nodes_for_cml_lab`. The conditional advice step runs locally in Studio.
- `blocker` explains a draft-only result. An empty blocker means at least one binding exists. Studio still checks workflow scope, runtime access and provider availability when the operator runs a reviewed version.
- `digest` identifies the full projection shared by all pages. Each skill's `sha256` identifies its source document. No discovery resource acts as an execution grant.

For the offline snapshot checks run `python3 -I tests/workflow-studio/test_swamp_catalog.py` from the checkout. Add `--swamp` to exercise all five methods in a temporary Swamp repository. The checks pass generated step lists through Studio's compiler for each source and verify that blocked selections yield no usable steps. They make no device calls.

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

| Search example | What it selects |
| --- | --- |
| `--input term=bgp` | Case-insensitive substring in the ID, description, component, server, operation, provider or tool |
| `--input term=pyats_run_show_command --input source=mcp` | Both reviewed pyATS reads, BGP and management interface status |
| `--input server=cml-mcp` | A declared dependency on the CML MCP server |
| `--input component=pyats --input source=mcp` | A pyATS component with an operation bound for the MCP workflow source |
| `--input status=draft-only --input page=2` | Second page of skills without a reviewed operation |
| `--input status=external` | Skills classified as external by the catalog |

Combine filters to narrow results. Search pages contain at most ten skills in ID order. `source` accepts `fixture`, `cml` or `mcp`. `status` accepts `bound`, `draft-only` or `external`. Use operator-reviewed values. Swamp evaluates expressions in ordinary command inputs. Follow the [Swamp behavior input guidance](https://swamp-club.com/manual/reference/behavior-definitions) for literal inputs and avoid shell interpolation of chat text.

## Choose a source for a set of skills

Use `compare` with one to sixteen distinct skill IDs. For a live workflow combining node readiness, IPv4 BGP and management interface status, run these commands.

```sh
swamp behavior run netclaw-catalog compare --input 'skills:json=["cml-node-operations","pyats-routing","pyats-network"]'
swamp data query 'behaviorName == "netclaw-catalog" && name == "compare" && isLatest' --single --select content --json
```

| Source | Compatible | Why |
| --- | --- | --- |
| `fixture` | No | The readiness and management bindings are unavailable. |
| `cml` | No | The direct CML path lacks the management binding. |
| `mcp` | Yes | CML provides node readiness and pyATS provides both device reads. |

`unboundSkills` names the selected skills without a binding for that source. `missingReads` identifies required input kinds absent from the selection. For example, selecting only `pyats-routing` leaves both live sources missing the node readiness read. Fixture graphs need at least one fixture read. Both live sources require the node and BGP reads. Advice alone cannot supply evidence.

Compatibility requires both lists to be empty. The resulting operations are choices for drafting. Studio still validates the exact operations, dependencies, assessment, report, scope, provider health and access on the corresponding workflow path. No comparison runs a device command.

## Read the results

- `stats.matched` counts all matches before pagination. `bound` and `draftOnly` partition that count. Per-source and external counts can overlap. A skill can have bindings for more than one source.
- `servers` and `components` list prerequisites from NetClaw's catalog. `operations` identifies exactly which workflow operations are bound, their output kinds and their providers. The MCP bindings `pyats-routing.bgp` and `pyats-network.management` both use `pyats_list_devices` and `pyats_run_show_command`. Node readiness uses `get_nodes_for_cml_lab`. The conditional advice step runs locally in Studio.
- `blocker` explains a draft-only result. An empty blocker means at least one binding exists. Studio still checks workflow scope, runtime access and provider availability when the operator runs a reviewed version.
- `digest` identifies the full projection shared by all pages. Each skill's `sha256` identifies its source document. No discovery resource acts as an execution grant.

For the offline snapshot checks run `python3 -I tests/workflow-studio/test_swamp_catalog.py` from the checkout. Add `--swamp` to exercise all four discovery methods and invalid requests in a temporary Swamp repository.

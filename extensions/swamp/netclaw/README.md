# @calcuttin/netclaw

The package contains three behaviors. [Skill discovery](CATALOG.md) searches and compares the entire local catalog. The dispatch method below runs individual approved operations. [Evidence review](EVIDENCE.md) compares verified native and Swamp results including cache-aware usage. Catalog and evidence use separate generated snapshots. Never publish a staged private evidence file. The checked-in files are templates.

Local Swamp behavior for [Workflow Studio Composer](../../../docs/WORKFLOW-COMPOSER.md). This development version ships in the checkout. Nothing needs to be published to the Swamp registry. It requires the behavior-capable Swamp CLI and a Linux host with Unix sockets. Native users need neither Swamp nor this extension.

The runner initializes a fresh private repository, checks the SHA-256 pin in `scripts/workflow_studio/swamp_graph.py`, copies the TypeScript source under `extensions/behaviors/`, creates the definition `netclaw-step`, compiles one job per node, validates the workflow and launches it once. The JSON document stored in the workflow YAML file uses the YAML-compatible JSON subset. Run history stays under the Studio runtime directory.

The dispatch behavior's `execute` method accepts a v4 UUID in `runRef` and a validated step label. It contacts a temporary socket inside an owner-only directory specific to that run. The broker checks the run, step, dependencies, guard and single-use claim. The same dispatcher runs each authorized operation for both engines. The returned resource contains a run reference, step name and exception flag. Swamp uses the report flag for the final guard. A guarded skip must be confirmed in history. The workflow cannot be rerun from stored YAML alone after the broker closes. Use a fresh Studio run.

For [reviewed operations](../../../docs/WORKFLOW-OPERATIONS.md), the status response adds a boolean `ready`. Swamp evaluates the guard before every dependent device job. The dispatcher independently enforces the same check. A skipped read produces a visible gap in the private Studio report. Raw CIDRs, baseline paths and router credentials stay out of the dispatch payload. Use non-sensitive step IDs since they appear in Swamp history.

## Choose router checks in chat

For the `ops` source, [pyATS fleet reads](../../../docs/WORKFLOW-PYATS-FLEET.md)
use the shared dispatcher and one multi-device call per command. The pilot
caps concurrent reads at two. The [catalog](CATALOG.md#plan-pyats-fleet-reads)
can generate a plan for BGP, image inventory and CPU and memory.
The following example uses the separate `mcp` source.

> Draft a read-only MCP workflow for my approved routers. Check CML readiness, IPv4 BGP, the management interface, CPU, memory, software versions and CDP neighbors. Flag CPU or memory above 80%. Keep the report private, explain alerts only and use Swamp. Show me the draft before saving.

Provide the approved router aliases when drafting. The `mcp` profile requires CML node readiness and IPv4 BGP. Management interface status and each of the following four pyATS checks are optional. Review the fixed commands, scope and threshold before saving. Each selected read runs as a separate step and contributes to the same assessment.

| Approved operation | Fixed IOS XE command | Summary across selected routers |
| --- | --- | --- |
| `pyats-health-check.cpu` | `show processes cpu` | Highest five-minute device CPU percentage |
| `pyats-health-check.memory` | `show processes memory` | Highest processor pool usage percentage, rounded up |
| `pyats-health-check.version` | `show version` | Number of distinct IOS XE releases |
| `pyats-topology.cdp` | `show cdp neighbors` | Total directed neighbor entries and count of routers reporting no neighbors |

CPU and memory share one threshold, default 75%. An alert requires a value strictly above the threshold. CDP and release diversity are informational. Neither triggers advice on its own. Each additional pyATS read checks the inventory and issues one fixed show call per selected router, so choose only the checks needed. Invalid or incomplete metric responses stop the workflow.

## Operator boundaries

This prototype trusts the checkout, installed Swamp binary, local OS account and its Swamp configuration. A fresh repository and filtered environment are not an OS sandbox. The dispatcher supports synthetic evidence, direct read-only CML console collection and a separate [CML and pyATS MCP profile](../../../docs/WORKFLOW-MCP.md) for SSH management. The extension receives no device targets or credentials through the protocol. Do not grant this worker production access. Do not pass device tokens, prompts, credentials, arbitrary files, subprocess names or endpoint URLs. Production deployment requires separate worker isolation and stronger caller authorization.

To run the formatter check, copy this directory's manifest and all three TypeScript files into `extensions/behaviors/` in an empty initialized Swamp development repository. Run `swamp extension fmt extensions/behaviors/manifest.yaml --check`. A reviewed change to the dispatch behavior needs a new pin and a repeat of the graph parity tests. See [Swamp behavior reference](https://swamp-club.com/manual/reference/extensions/behavior).

# Build a workflow in chat

Workflow Studio has two modes. The [fixed Daily BGP Health recipe](WORKFLOW-STUDIO.md) supports approved lab reads and optional Swamp assertions. The composer defaults to **synthetic evidence**. Select a CML console, the [MCP profile](WORKFLOW-MCP.md) or [reviewed operations](WORKFLOW-OPERATIONS.md) explicitly. Choose native NetClaw or Swamp for the whole graph. Both use the same read-only operations. Saving a version leaves it unscheduled. A private OpenClaw administrator can [schedule a repeatable saved version](../extensions/openclaw/studio-receipt/README.md#schedule-a-saved-workflow) separately.

Use a single-operator Linux installation with Git, Python 3.10+, the matching checkout and deployed [workflow-studio skill](../workspace/skills/workflow-studio/SKILL.md). Chat requires the normal GAIT workspace and session. The agent needs the checkout path and permission to call the runner. A direct command records Git workflow events but does not replace chat session logging.

Once you save a version, the [optional private OpenClaw commands](../extensions/openclaw/studio-receipt/README.md) can run it directly and [compare two engines](WORKFLOW-REPORTS.md#compare-one-pair-directly-in-chat). The plugin records the evaluation and a separate GAIT workspace turn. These commands bypass the model, so their reports have no model usage or reply score.

## Try this conversation

Send these requests separately in a private conversation.

1. “In Workflow Studio Composer, build a synthetic workflow called edge-dawn. Check BGP and five-minute CPU. Flag CPU above 75%. Join the results and keep a private report. Explain exceptions only. Use native by default. Show me the draft.”
2. Review the selected operations, threshold and output. “Save the reviewed edge-dawn draft.”
3. “Run edge-dawn v1 with native using the down fixture.”
4. “Rerun edge-dawn v1 using Swamp for the whole workflow, on the same down fixture.”
5. “Run it with the healthy fixture. Which steps were skipped?”
6. “Draft v2 with a memory check too. Show the diff from v1.” Review before saving. “Show the history and verified receipt for edge-dawn.”

Down produces CRITICAL and a deterministic troubleshooting suggestion. Healthy skips that step. Busy supplies 82% CPU, gap omits CPU and missing removes an expected BGP peer. The fixed synthetic reference represents six routers. No current or historical real device state enters these checks. A memory-only workflow sees 63% usage. These examples run reviewed portions of the skills, not every procedure in their instructions.

## Optional Swamp setup

Install and authenticate the [Swamp CLI](https://swamp-club.com/manual/how-to/install-swamp) under the lab operator and ensure it is on the gateway PATH. Run `swamp auth whoami --json --no-telemetry` privately. The [local extension](../extensions/swamp/netclaw/README.md) is included. No registry install or publication is needed. Native execution works without Swamp.

For each Swamp run Studio creates a new private repository in `<runtime-home>/workflow-studio/compose-swamp/<NetClaw run UUID>`. Inspect the compiled graph in `workflows/workflow-<NetClaw run UUID>.yaml`. In that repository run `swamp workflow history get SWAMP_RUN_UUID --json --no-telemetry`, using the separate Swamp run ID. Confirm the job names, dependencies, guarded skip and input run reference. Review retained repositories for disk usage. No automatic pruning.

## Test a real CML fabric

The example below uses CML's console. For management-interface validation and direct pyATS SSH use the [separate MCP profile](WORKFLOW-MCP.md), which explicitly selects `draft-mcp` and `mcp`. Saved definitions keep their own source.

Use the [CML 2.11 operator setup](WORKFLOW-STUDIO.md#cisco-modeling-labs-211--optional-read-only-source) for the pinned certificate, one to six approved IOL XE aliases and a private operator session. Boot and converge the lab outside Studio. Do not paste credentials into chat.

1. “Draft a read-only CML composition called fabric-review for R1 and R2. Check node readiness and IPv4 BGP, join those results, save a private report and explain exceptions only. Show the draft.”
2. Review the aliases, engine and steps. “Save the reviewed draft.” Saving rechecks local bindings without contacting devices.
3. “Run fabric-review v1 using native with the cml source.” Then “Run that same version on CML with Swamp.” These are distinct live reads. The first complete report establishes a baseline for this revision. Unknown or missing observations never replace that baseline. Verify a stored receipt before relying on chat IDs.

The explicit runner form is shown below. Replace the aliases and review value before use.

```sh
python3 -I scripts/workflow-studio.py compose draft-cml fabric-review new native R1,R2 ready:cml-node-operations.booted peers:pyats-routing.bgp check:studio.assess:ready,peers:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief
python3 -I scripts/workflow-studio.py compose save fabric-review REVIEW
python3 -I scripts/workflow-studio.py compose run fabric-review v1 native cml
python3 -I scripts/workflow-studio.py compose run fabric-review v1 swamp cml
```

The node and BGP reads independently feed the assessment. The shared syntax reserves a threshold field, ignored for CML. Node state comes from CML. The only device command is `show ip bgp summary` over the existing server-side pyATS console path with configuration disabled. It runs serially. No external CML extension or separate CML MCP is required. Real device CPU and memory are outside this source. Only a single compute with valid healthy status, more than 6 GiB free memory, less than 60% sampled CPU and one-minute load below 3.5 is eligible. These conservative lab limits are checked before each read operation. Do not treat the OS account as an isolation boundary between different operators.

## Reproduce without an agent

From the checkout on the Linux host, with the intended runtime selected, send one command at a time. Replace REVIEW with the 16-character digest prefix printed by draft. Do not insert arbitrary chat text in a shell.

```sh
python3 -I scripts/workflow-studio.py compose coverage
python3 -I scripts/workflow-studio.py compose skills pyats
python3 -I scripts/workflow-studio.py compose draft edge-dawn new native peers:pyats-routing.bgp load:pyats-health-check.cpu check:studio.assess:peers,load:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief
python3 -I scripts/workflow-studio.py compose show edge-dawn draft
python3 -I scripts/workflow-studio.py compose save edge-dawn REVIEW
python3 -I scripts/workflow-studio.py compose run edge-dawn v1 native down
python3 -I scripts/workflow-studio.py compose rerun edge-dawn v1 swamp down
python3 -I scripts/workflow-studio.py compose receipt edge-dawn
python3 -I scripts/workflow-studio.py compose draft edge-dawn v1 native ram:pyats-health-check.memory check:studio.assess:ram:60 brief:studio.report:check
python3 -I scripts/workflow-studio.py compose diff edge-dawn v1 draft
```

- Start a draft with `new`, use the most recent saved version such as `v1` for a new revision, or supply the current draft's Review value to replace it. Resubmit the full ordered step list. Save checks the current review. Saving never runs. A published version stays immutable. Use `compose list`, `compose show NAME v1`, `compose history NAME` or `compose receipt NAME RUN_UUID`. Composer and the fixed recipe have separate names even if the displayed names coincide.
- Steps use `id:operation[:earlier,steps[:threshold]]`. Use distinct lowercase IDs. Combine one to three distinct fixture read types into one assessment. Include one report and optionally one guarded explanation. Thresholds use integer percentages and strict greater-than. BGP down or missing takes priority over gaps, then gaps take priority over utilization warnings. Engine choice applies to the entire graph. Override per run without changing the default. A missing or failing engine stops the request.
- Search the complete catalog with `compose skills all 2` for page two, or supply a search term. Bare skill IDs such as `notify:slack-report-delivery` remain draft-only. Execution requires a reviewed operation. Catalog availability does not imply permission. No generic agent, shell or external delivery operation is exposed here.
- A chat reply can shorten an ID. Retrieve the authoritative report directly with `compose receipt NAME` and check the original evaluation line. The lookup itself produces a different audit record. Execution time includes per-step audit work and, for Swamp, repository setup and history verification. The stored time excludes outer chat and final receipt processing. No policy step uses a model. The [operator usage import](WORKFLOW-STUDIO.md#usage-evidence-and-engine-checks) supports one completed Codex run per turn. Query with `compose usage NAME`. Other usage remains unknown.

## Verification

Run `bash tests/workflow-studio/run-tests.sh` for offline checks. Run `python3 -I tests/workflow-studio/compare-composer.py NEW_PRIVATE_DIRECTORY` on a configured Linux Swamp host for six real Swamp runs plus native controls. It requires a new directory and leaves private repositories and a comparison file. See [test results and limits](../specs/318-workflow-composer/verification.md).

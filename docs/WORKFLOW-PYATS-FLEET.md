# Run a pyATS fleet check through chat

Use **Workflow Studio** on an approved Linux lab installation. The `ops` source accepts one to six IOS XE aliases from a single managed CML lab. Choose native NetClaw or optional Swamp for the whole saved graph. The CML check runs first. Each router check waits for all selected routers to boot.

## Try a saved workflow

Use the actual approved aliases. Send each request as a separate turn.

1. “Draft a private ops workflow called branch-review for R1 and R2 with native as the default engine. Check lab status. Once both routers are ready, use parallel pyATS for IPv4 BGP and image inventory. Show the draft without running it.”
2. Check the aliases, commands, read counts, steps and review code. “Save branch-review with the approved review code REVIEW.” Replace REVIEW with the 16 characters displayed on that draft.
3. “Run branch-review v1 once on ops with native. Wait for the complete private report.”
4. “Rerun branch-review v1 once on ops using Swamp for the full workflow.”
5. “Show the composition history and usage for branch-review.”

For changing resource samples, ask separately. “Draft load-check on ops for R1 and R2. Check lab status first, then collect the fleet CPU and memory maxima. Report privately. Use Swamp.” Review and save the version before running it. All three operations can also share one workflow.

The lab pilot has a separate **Workflow Fleet** alias to select this checkout. On a normal installation use the [Workflow Studio skill](../workspace/skills/workflow-studio/SKILL.md).

## What gets measured

| Operation | Fixed IOS XE reads | Interpretation |
| --- | --- | --- |
| `pyats-parallel-ops.bgp` | `show ip bgp summary` | Counts established and down IPv4 neighbor observations, zero-prefix sessions and routers with empty or unknown observations. Both ends of a link can contribute. |
| `pyats-upgrade-readiness.images` | `show version` | Counts distinct releases, bundle images, packages.conf, virtual IOL images and other image references. This is inventory. Upgrade approval still requires target-specific checks. |
| `pyats-platform-health.resources` | `show processes cpu`, then `show processes memory` | Reports maximum five-minute CPU and processor pool utilization across the selected routers. Memory rounds upward. The two maxima can come from different devices. |

**Interpret the verdict within the selected checks.** A down or zero-prefix peer, multiple releases, or either utilization above 75% triggers a warning. A skipped step, unknown or empty peer set, or unclassified image leaves a gap. Missing, truncated, over-budget or unparsed MCP responses can stop execution before a report is issued. Review GAIT before another attempt.

The fleet BGP operation has no previous-run baseline. A neighbor disappearing from an otherwise nonempty table can go undetected. Use [a pinned BGP comparison](WORKFLOW-OPERATIONS.md#review-a-fabric) for drift. A healthy inventory says nothing about licensing, image compatibility, available flash, power supplies or fans. The current lab profile only admits IOL XE nodes. License status and physical checks remain unbound.

## Operator setup

Use the [CML MCP and pyATS MCP installation instructions](WORKFLOW-MCP.md#install-the-optional-mcp-profile) for pinned provider sources, dedicated read-only SSH access and a private static testbed. Verify the controller certificate, node IDs, management leases, host keys and access controls. An active GAIT session must exist at the OpenClaw workspace root. The pilot supports a trusted single local operator. Optional Swamp needs [the local behavior runtime](WORKFLOW-COMPOSER.md#optional-swamp-setup). No registry publication, startup hook or scheduler is needed.

This checkout changes the registry implementation pin. Keep older receipts. To migrate a saved ops graph, start with `compose show NAME v1`, draft against v1, inspect `compose diff NAME v1 draft` and approve the new version. Adjust the version numbers for your library. A saved definition with a different pin is refused.

The chat skill executes these forms individually from the active workspace. Set `NETCLAW_DIR` to the trusted checkout path. For a fresh example, choose an unused workflow name. Bare `save` is reserved for the older daily BGP recipe.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose coverage pyats-parallel-ops
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops branch-review new native R1,R2 power:cml-lab-lifecycle.status peers:pyats-parallel-ops.bgp:power images:pyats-upgrade-readiness.images:power r:studio.report:power,peers,images
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose show branch-review draft
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save branch-review REVIEW
```

For exact receipts the operator can initiate OpenClaw turns from the Linux terminal. Use the next two commands in place of steps 3 and 4. Each triggers one live workflow. Never start this relay inside a model turn.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" run branch-review v1 native ops
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" rerun branch-review v1 swamp ops
```

The relay prints the verified full receipt and sends diagnostic counters to stderr. Check `model_reply_exact` before copying model text. `ids_exact` checks the run and evaluation identifiers, plus Swamp's run identifier when applicable. `values_exact` checks the value, alert and step lines. Only a verified receipt is authoritative. Usage remains unknown without a complete valid Codex turn. If a request times out, first check the original operation. A completed run can survive a lost reply.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" compose history branch-review
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" receipt branch-review RUN_UUID
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" compose usage branch-review
```

See [exact delivery and usage](WORKFLOW-ONBOARDING.md#get-an-exact-answer) for the optional private webchat lookup.

## Where the commands run

1. Studio recompiles the reviewed version, including skill and adapter pins. CML MCP checks node status and lab state. A stopped or partly booted topology skips guarded reads.
2. For every fixed command, the adapter verifies CML identity and capacity. It requires a single healthy compute with more than 6 GiB free, CPU below 60% and one-minute load below 3.5. It creates an owner-only temporary subprocess workspace.
3. The private MCP interface exposes only `pyats_list_devices` and `pyats_run_show_command_multi`. The latter calls the pinned upstream pyATS implementation. Each command reserves one read per alias, uses at most two parallel workers and has a 60-second provider budget. There is no serial or raw CLI fallback. All selected devices must match the approved aliases and return parsed evidence.
4. Native dispatches approved steps directly. Swamp compiles jobs with readiness guards and calls the same dispatcher through a private socket. Independent sibling reads may run in either order. Step IDs and a run reference cross the socket. Raw CLI, credentials and management mappings remain outside the Swamp workflow.
5. The report records aggregate values, provider timing and a GAIT evaluation. Swamp also retains independent workflow history. [The evidence behavior](../extensions/swamp/netclaw/EVIDENCE.md) can check matched results and compare complete usage. Multiple command batches mean multiple inventories. Each BGP plus image run on six routers has two CML MCP calls, four pyATS MCP calls and twelve underlying device reads.

See the [Phase 2D.4 validation record](../specs/322-workflow-pyats/verification.md) for the live experiment and limitations.

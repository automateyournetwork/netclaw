# Build a workflow in the NetClaw HUD

Use the visual editor to create a private report from reviewed operations, save an immutable version and run it with native NetClaw or optional Swamp. **Saving and running are separate approvals.** Viewing a graph or editing its steps never starts a device check. Neither engine needs a model to run a saved graph.

## Enable the editor

Use the [private Studio HUD](WORKFLOW-HUD.md) on Linux with the default local OpenClaw installation, its main agent and an active [GAIT session](../workspace/skills/gait-session-tracking/SKILL.md) in `$HOME/.openclaw/workspace`. Keep the HUD on loopback. Set `NETCLAW_STUDIO_EDITOR=1` in the HUD server environment before starting it. For example, from a prepared checkout with the [HUD dependencies](HUD-ACCESS.md) installed, run the following on the Linux host.

```sh
cd ui/netclaw-visual
NETCLAW_STUDIO_EDITOR=1 npm run dev
```

Open the HUD as the local owner with `netclaw hud open`. Manual editing and execution have separate permission from the OpenClaw chat plugin. To return to read-only operation, restart the HUD server without the editor setting and reload the page.

To [schedule a saved version](WORKFLOW-SCHEDULES-HUD.md), enable the separate HUD scheduling switch and the Studio scheduling plugin. Saving and running a version never creates a timer. Turning off the HUD editor leaves existing schedules registered.

## Start with a local report

1. Complete the [subnet calculator setup](WORKFLOW-OPERATIONS.md#setup-on-the-linux-host) once. The operation uses a local MCP provider and needs no router or CML session.
2. In **Workflow Studio**, select **Open visual editor → Local subnet**. Set **Workflow name** to an unused name such as `prefix-check`. Choose **Native** as the **Default engine**. Use the network prefix `192.0.2.0/24`.
3. Choose **Review version**. Check the name, engine, calculator input and final private report, then select **Approve and save v1**. This creates version 1 without running it.
4. Choose **Native** under **Execution engine**. Select **Review run**, check the version and definition digest, then select **Approve and run once**. The resulting report should cover 256 addresses.
5. Use **Back to library** to inspect the run. Under **Evidence**, match the full NetClaw run ID and GAIT commit to the result you just received.

## Build a six-router BGP and image report

Complete [CML and pyATS setup](WORKFLOW-PYATS-FLEET.md#operator-setup) first. Choose **Six-router BGP**. Set **Router aliases** to the approved targets in your private inventory. An example uses `SPINE1`, `SPINE2`, `LEAF1`, `LEAF2`, `LEAF3` and `LEAF4`. Keep credentials, private keys, addresses and filesystem paths out of step labels.

| Step | Reviewed operation | Dependency |
|---|---|---|
| Lab readiness | `cml-lab-lifecycle.status` | None |
| BGP peers | `pyats-parallel-ops.bgp` | Lab readiness |
| Software images | `pyats-upgrade-readiness.images` | Lab readiness |
| Private report | `studio.report` | Every selected operation |

The readiness step reads lab state. It never starts the topology. If the lab is unready, inspect the skipped steps before interpreting the result. A capacity check can refuse the run entirely. Check history and GAIT before retrying if no report appears. The peer summary counts observations from each router. It has no previous-run baseline. The image inventory alone does not establish upgrade readiness.

## Review changes safely

Choose **Blank workflow** to start from scratch. Pick a **Reviewed operation** and select **Add step**. Select a node to edit its **Step ID**, input or **Run after lab readiness** dependency. Use **Move up**, **Move down** or **Remove step** to change the graph.

Choose one to fifteen operations. Put each dependency before the step that needs it. Device reads need exactly one earlier status step. The final report includes all selected operations. Changing steps, dependencies, inputs, default engine or scope requires another preview. The editor lists reviewed operations. Each provider still needs its local setup. A skill appearing in the wider NetClaw catalog alone does not make it executable here.

To revise a saved workflow, choose its latest operations version under **Saved version**, select **Load version**, then **Edit as new version**. The workflow name stays fixed. Existing versions retain their old definitions. Older Composer formats remain available for [report lookup](WORKFLOW-HUD.md). Finish or reconcile a pending chat draft before saving changes with the same name.

Use **Back to library** to refresh the list after saving. The index shows up to 100 saved versions. When it is full, enter the **Exact workflow name** and **Version number** in the editor, then choose **Load exact version**. Enter `1` for version 1. Confirm the definition digest before continuing.

**One-use snapshots.** A successful BGP snapshot writes private state and reserves its alias. Use another name for a new capture. Compare against the saved reference in a separate workflow. Check [the snapshot rules](WORKFLOW-OPERATIONS.md#review-a-fabric) before approving.

## Compare and recover

Complete [optional Swamp setup](WORKFLOW-COMPOSER.md#optional-swamp-setup) under the same Linux account first. The editor uses the [plugin's configured `swampBinDir`](../extensions/openclaw/studio-receipt/README.md#install-for-a-single-linux-operator) if set. Otherwise it looks in `$HOME/.local/bin` and the system directories `/usr/bin` and `/bin`. For a private installation, use an owner-controlled directory and executable without symlinks or group or world write access.

Try a second execution of the saved subnet version. Select **Swamp** under **Execution engine**. Recheck the scope and approve the run separately. This choice leaves the saved default unchanged. Each execution can collect fresh data. Compare the adjacent runs under **Compare engines**. Both direct runs bypass model inference, so their token counts are inapplicable.

A review is valid once for five minutes. Reviewing a different action in another tab of the same browser session replaces it. If your base version has changed, load the latest version and reapply your edits. If the outcome of a save or run is uncertain, refresh the library and [inspect history and evidence](WORKFLOW-HUD.md#recover-a-result-after-a-lost-reply) before attempting another action. A lost reply can follow a successful commit.

Keep the editor open while an approved action is in progress. A page reload or closed tab cannot cancel an execution already sent. A warning about an unconfirmed action stays visible when you move between HUD views. Check the library for a save or match the approximate UTC time and engine in run history before selecting **Dismiss after checking history**. A full reload can clear the warning.

To recover the subnet example through the [chat plugin](../extensions/openclaw/studio-receipt/README.md), send `/studio-history prefix-check v1 2` in private administrator webchat. Match the time and engine before requesting a receipt by run ID.

The definition digest identifies a saved plan. The GAIT commit in **Evidence** identifies one evaluated run. To audit the save itself, check the separate `save` record in the active [GAIT session](../workspace/skills/gait-session-tracking/SKILL.md) and its workflow event. Saving alone produces no run history.

**Planning around timers.** The editor and scheduled runs share one lock. The editor refuses a save or run while another worker holds it. A scheduled run can wait for the editor, but a slot that is ten minutes late expires. Use [schedule management](WORKFLOW-SCHEDULES-HUD.md#inspect-a-result) to check upcoming slots before a long execution.

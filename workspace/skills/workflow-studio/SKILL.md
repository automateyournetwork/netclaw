---
name: workflow-studio
description: "Compose and run private subnet, CML, pyATS BGP and export analysis workflows in chat using native or Swamp. Check skill coverage, review drafts and retrieve receipts. Includes synthetic workflows and Daily BGP Health."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "bins": ["python3", "git"] } } }
---

# Workflow Studio

Use for saved reports, including “make this my daily BGP check”, “save that workflow” and “rerun my morning report”. Single local operator only. Start or resume the normal GAIT session first. Use the workspace root as the working directory. Never use this pilot to fulfill named, delegated, protected or production requests.

## Composer · synthetic by default

### Standard reports and approval checks

For “does my approval still work?” use `--chat compose impact` or `--chat compose impact NAME v1`. Preserve the original version on exact and compatible results. If an older version refuses CML ERROR, explain that it can be rerun after recovery or a successor can be reviewed for the new alert. Never auto-save or retry.

For Workflow Reports requests, use the explicit UUID from history or a saved Composer version. For “latest report for NAME v1” use `reports NAME v1 --limit 1 --markdown`. Never fall back to the unversioned Daily BGP recipe. For several reports, choose the explicit version and count. Concurrency applies only to reading verified reports. Preserve the exact section order, gaps, unavailable values and GAIT references. Use one command per request. Comparisons require adjacent pairs of the same version and source. These lookups cannot run a workflow.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" report NAME RUN_UUID --markdown
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" reports NAME v1 --limit 2 --workers 2 --markdown
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" compare NAME v1 --pairs 20 --workers 2 --markdown
```

Use `--json` instead of `--markdown` for machine-readable output. In private administrator webchat with the optional Studio plugin, the operator can type `/studio-history NAME v1 2`, `/studio-report NAME RUN_UUID`, `/studio-compare NAME v1 1` or `/studio-usage NAME v1 2`. With execution enabled, `/studio-run NAME v1 native ops` or `/studio-run NAME v1 swamp ops` runs a saved ops workflow directly. These are operator commands. Never invoke the internal runner, automatically retry or infer model usage for direct runs. Live tool output precedes usage reconciliation. Never invent token totals, model accuracy or timing.

### Read-only IOS XE fleet

For a scoped parallel fleet check, use `draft-ops` with the approved aliases, one `cml-lab-lifecycle.status` step, then each requested read depending on that step. Use `pyats-parallel-ops.bgp` for the current IPv4 BGP session counts, `pyats-upgrade-readiness.images` for IOS version diversity and boot image inventory, and `pyats-platform-health.resources` for peak five-minute CPU and processor pool memory across the routers. CPU or memory above 75 percent raises a warning. Never infer upgrade readiness, physical sensor health or disappeared peers from these measurements. License status requires a separate review.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops fleet-check new native R1,R2 power:cml-lab-lifecycle.status peers:pyats-parallel-ops.bgp:power images:pyats-upgrade-readiness.images:power r:studio.report:power,peers,images
```

Show the planned scope, command budget and review code. Each command uses an inventory check and one bounded multi-device read. No raw commands or configuration changes. Refuse incomplete provider results and never retry an uncertain run. Use the composition save, run and rerun rules below.

### Reviewed operations

For a read-only pre-change check use `pyats-config-mgmt.prechange-bgp` and/or `pyats-config-mgmt.prechange-management` on ops with a status dependency, e.g. `power:cml-lab-lifecycle.status bgp:pyats-config-mgmt.prechange-bgp:power port:pyats-config-mgmt.prechange-management:power r:studio.report:power,bgp,port`. These review current peers and management interfaces only. No configuration, backup or rollback.

Use `compose coverage` to count reviewed and pending skills. Use `compose coverage SKILL` to explain prerequisites. A discovered tool or candidate never grants execution. Report the blocker for any unbound step. Never silently omit it.

For any draft with a Review code, use only the Composer commands in this checkout, including on later turns. Inspect with `--chat compose show NAME draft`. Save only after approval using `--chat compose save NAME REVIEW`. Bare `save NAME` addresses the separate fixed BGP recipe.

For an approved CSV export use its short alias with `network-data-analysis.rows` to get row and column counts. Use `result-analysis.limits` to read the isolated service defaults. Neither operation accepts SQL, paths or result handles. Use `local` without lab steps. For example, draft this private workflow.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops batch-check new native local rows:network-data-analysis.rows=fabric-measures caps:result-analysis.limits r:studio.report:rows,caps
```

On an ops run return the compact tool output in one code block. Never reconstruct baseline or report hashes. For exact evidence the operator can use `/studio-receipt NAME RUN_UUID` when the local command is enabled, or `python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" receipt NAME RUN_UUID` on the operator host. Never start the gateway relay inside another agent turn.

Use `draft-ops` for an explicit subnet, CML capacity, lab status, link count or pyATS BGP state request. Use the user's canonical IPv4 or IPv6 network and prefix. Use `local` for calculator-only reports. For lab work require the approved aliases in order, a read-only MCP scope and explicit intent. Only registered operations in `compose coverage` may execute. Never pass arbitrary commands, skill text, credentials, paths or controller IDs.

Start with one draft. Show the effect of every step, the graph hash and the Review value. Wait for the operator to approve saving. Substitute the exact Review value for REVIEW. A run needs explicit authorization and the literal source `ops`. Use the requested engine for the whole version. Collect output from the original process until it exits. On an uncertain result inspect history and receipts before doing anything else.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops prefix new native local net:subnet-calculator.summary=192.0.2.0/24 r:studio.report:net
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops baseline new native R1,R2 power:cml-lab-lifecycle.status before:pyats-state-compare.snapshot=morning:power r:studio.report:power,before
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save baseline REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run baseline v1 native ops
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops morning-check new native R1,R2 net:subnet-calculator.summary=192.0.2.0/24 room:cml-admin.capacity power:cml-lab-lifecycle.status links:cml-topology-builder.links delta:pyats-state-compare.compare=morning:power r:studio.report:net,room,power,links,delta
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save morning-check REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run morning-check v1 native ops
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose rerun morning-check v1 swamp ops
```

Each router read requires one preceding status dependency. Include every selected step in the final private report. A stopped lab skips guarded reads and leaves gaps. Never start, stop, reconfigure or deliver from this skill. Snapshots write private, immutable BGP state on the operator host. Use a fresh reference for each capture. Compare only against an existing reference for the identical scope. Report any gaps, changes and truncation explicitly. Copy run and GAIT identifiers exactly.

### CML MCP with direct pyATS SSH

When the user explicitly requests MCP-based CML inventory and direct SSH, use `draft-mcp` and the literal source `mcp`. Require an approved private management inventory. Never substitute direct CML console reads or fixtures. Include node readiness and BGP. Add the management check on request. All reads independently feed one assessment. Copy the Review value before saving. Never collect credentials in chat. Use one invocation per action.

Optional reads are `pyats-health-check.cpu`, `pyats-health-check.memory`, `pyats-health-check.version` and `pyats-topology.cdp`. State the threshold for five-minute CPU and processor pool memory, default 75 percent. Version diversity and CDP counts are informational. Use only checks the operator requests. Always collect the remaining output if the shell returns an in-progress session. Wait on that process until completion. Never launch the workflow again to recover missing output.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-mcp managed-edge new native R1,R2 ready:cml-node-operations.booted mgmt:pyats-network.management peers:pyats-routing.bgp check:studio.assess:ready,mgmt,peers:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save managed-edge REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run managed-edge v1 native mcp
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose rerun managed-edge v1 swamp mcp
```

### Direct CML console

For an explicitly requested **read-only CML composition**, use the following separate forms with the operator's exact approved aliases. Never create, start, stop or configure a lab. CML only reads node state and `show ip bgp summary`. No fixture CPU or memory steps. Include both reads, assess, report and optional conditional explanation. The threshold field is unused here. Show aliases before saving. A live run always needs the final literal `cml`. Never substitute the fixed recipe.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-cml fabric new native R1,R2 ready:cml-node-operations.booted peers:pyats-routing.bgp check:studio.assess:ready,peers:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run fabric v1 swamp cml
```

Use the same composer save, show, history, receipt and usage commands below. Show the two reads as independent inputs to one assessment. Preserve READ-ONLY CML, the first-baseline caveat and any gaps. Copy the receipt verbatim. Use compose receipt to verify IDs.

### Synthetic examples

For a versioned run always include the literal word `compose` between `--chat` and `run`. Example for a healthy fixture with Swamp

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run edge v1 swamp healthy
```

For a custom multi-skill workflow use compose. Unless explicitly using the CML path above, compose synthetic evidence only. Resolve the matching checkout, start the normal GAIT session in the workspace root, invoke the same runner with `--chat compose` and let it record and verify each operation. Never invoke the individual skills or Swamp yourself. Changes and delivery are blocked. The separate original recipe remains available.

```text
compose skills [term [page]]
compose coverage
compose list
compose draft edge new native peers:pyats-routing.bgp load:pyats-health-check.cpu check:studio.assess:peers,load:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief
compose show edge draft
compose save edge REVIEW
compose run edge v1 native down
compose rerun edge v1 swamp healthy
compose show edge v1
compose diff edge v1 draft
compose history edge
compose receipt edge
compose usage edge
```

- These are arguments following `python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat`. Use separate invocations. Names and step IDs start with a lowercase ASCII letter, followed by lowercase letters, digits or hyphens, at most 32 characters. No user-supplied commands or expressions.
- Translate the user's choices into ordered steps. Read operations are `pyats-routing.bgp`, `pyats-health-check.cpu` and `pyats-health-check.memory`. Use only requested reads. Join their IDs with commas in one `studio.assess` step and apply an integer threshold 0–100, default 75%. Append `studio.report`. Add `pyats-troubleshoot.explain` only on request. It gives deterministic advice on exceptions. Use an exact bare catalog skill ID after the colon to preserve an unsupported step as a blocked draft.
- Draft arguments are name, base, default engine and all steps. Use `new` initially. For edits show the existing version first and replace the full step list using `v1` etc. as base. For an existing draft use the exact 16-character Review value as base. Explain the diff. Save only on explicit request, copying that draft's Review value. Saving never runs it.
- Synthetic run arguments are name, `latest` or `v1` etc., `default` or `native` or `swamp`, and one fixture from `healthy down busy missing gap`. Preserve SYNTHETIC, engine, version, workflow time, skipped steps, report digest, Swamp run ID if present and final GAIT line verbatim. Report a refusal without retry. Never fall back or treat unknown usage as zero.

## Fixed recipe procedure

Use Hermes `terminal` or OpenClaw `exec` with the selected NetClaw installation. Resolve the installed source from `NETCLAW_DIR` or the parent of the scripts directory containing `MCP_CALL`. If neither is configured, report that setup is incomplete. Never guess the runtime home or change environment variables for a request.

Translate the intent into exactly one of these forms. Invoke Python with arguments. When using a shell, first validate every token against the rules below and use only the fixed command template. Never pass the user's message as shell text.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat create daily-bgp demo
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat create morning on R1,R2 using swamp
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat create cml-check cml on NC-R1,NC-R2 using native
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat list
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat show morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat save morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat run morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat rerun morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat history morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat report morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat receipt morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat usage morning
```

- Names match `[a-z][a-z0-9-]{0,47}`. Offer `daily-bgp` when unnamed. Use `list` to resolve ambiguity across sessions. Each device must match `[A-Za-z0-9][A-Za-z0-9_.-]{0,62}`. Join 1–16 exact aliases with commas. No wildcards, paths, commands, expressions or flags.
- Ask whether to use synthetic data or which approved lab aliases to use if unclear. The engine defaults to native. Append `using swamp` only on explicit request. A draft performs no collection. Show the source, name, scope and engine. Save only at the operator's request. Choose a new name to revise a saved workflow.
- “Run it again” means `rerun` on the confirmed saved name. “Show the last report” means `report`, with no new collection. Use only the runner for device access. Static lab reads use managed pyATS. Explicit CML workflows use server-side pyATS with fixed IOL XE node IDs and an operator-managed CML session. Preserve READ-ONLY CML on those reports. Never start or stop nodes, read session tokens or change mappings through this skill. Never edit the lab allowlist, authorize devices, substitute an engine or install Swamp on a user's behalf.
- Use `--chat` on every invocation. It checks the active workspace session, records the sanitized operation through GAIT MCP and reads back the log. Do not record the same operation twice. Complete the usual session closeout. If logging fails after commit, report the partial outcome and check history. Never retry automatically or bypass the flag.
- Preserve the source label, verdict, counts, changes and any evidence gaps. Copy the run, baseline, optional Swamp run and final GAIT line verbatim as a single fenced block. Never substitute a session ID or lookup commit. For exact IDs use `receipt NAME` or `receipt NAME RUN_UUID` with a canonical lowercase UUID from history. This verifies the original evaluation against Git without router reads. The line beginning `Lookup` is a separate audit event.
- “Daily” names the report. This pilot creates no schedule. Explain that the operator can separately configure one runtime timer to invoke the saved name. Ask for time, time zone and delivery preferences only if they request a schedule.

See `docs/WORKFLOW-STUDIO.md` for operator setup, engine limits and the GAIT model.

For workflow token use, run `usage NAME`. This reads operator-reconciled Codex turn totals, including chat. Report unknown entries as unknown. Never read private traces or infer a winner from a single trial.

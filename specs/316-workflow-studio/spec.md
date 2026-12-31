# Spec 316 · NetClaw Workflow Studio

**Draft for maintainer review.** This change covers the single-operator Daily BGP Health pilot, operator-reconciled OpenClaw usage and optional Swamp assertions. General skill composition, full Swamp orchestration and automatic usage tracking remain future work.

[Operator guide](../../docs/WORKFLOW-STUDIO.md) · [Test evidence and limitations](verification.md) · [Rollout plan](plan.md)

- **Branch** — `316-workflow-studio` · based on upstream `5585f002` (2.2.8)
- **Recipe** — `daily-bgp-health-v1` · single local operator · on demand

## 1. Product decision

An operator can describe a BGP health report in chat, review the proposed scope, save it under a name and run it again in a later conversation. NetClaw persists the definition and compares fresh evidence with a previous report. The operator can select Swamp for four health checks. Native evaluation is the default and requires no Swamp account.

The pilot supports **one configurable report template**. The operator chooses the name, evidence source, routers and evaluation engine. “Daily” describes the intended use. Saving a report creates no timer, background service or external delivery.

**Out of scope** — arbitrary workflow steps, imported YAML from chat, a visual editor, automatic remediation, configuration changes, shared or delegated access, production qualification, IPv6 and non-default VRFs.

## 2. Operator experience

The following conversation illustrates the contract. The skill can translate natural language into multiple commands only when the operator requested those actions.

| Operator request | Runner command | Observable result |
|---|---|---|
| Create a demo daily BGP health report called morning-bgp using Swamp. | `create morning-bgp demo using swamp` | Persist a draft and show the engine, source, routers, checks and definition fingerprint. Zero runs. |
| Show me the draft. | `show morning-bgp` | Display the same definition and its saved state. |
| Save it. | `save morning-bgp` | Mark the reviewed definition as saved. Zero device reads. |
| Run morning-bgp. | `run morning-bgp` | Collect evidence, evaluate it and return the report and audit receipt. |
| Run it again. | `rerun morning-bgp` | Create a new run ID and show changes against the latest eligible baseline. |
| Show the last report. | `report morning-bgp` | Read the latest stored report, including its original GAIT receipt. |
| Show its verified receipt. | `receipt morning-bgp` | Verify the latest run against retained Git history without collecting again. |
| Show its usage. | `usage morning-bgp` | Show imported per-turn counters or unknown usage. |
| Show its history. | `history morning-bgp` | Show up to 20 runs, newest first, with UTC times, verdicts, IDs and receipts. |
| List my workflows. | `list` | List drafts and saved definitions for this runtime home. |

The skill must resolve ambiguous names or sources with the operator. If scope is unclear, ask whether the operator wants a demo or which approved aliases to use. Select Swamp only on explicit request. Preserve the source label, evidence gaps, run IDs and full GAIT receipt when summarizing a report.

### Definition lifecycle

- **Draft.** Creating a workflow reserves a unique name. The operator can inspect it before saving. A draft cannot run or return history.
- **Saved.** Saving sets the saved flag. The definition stays fixed. To change the source, scope or engine, the operator chooses another name. The pilot exposes no edit, delete or overwrite command.
- **Execution.** Both run verbs perform fresh collection against a saved definition. Either can be the first run. Each successful evaluation appends a report. Reading a report or history generates its own audit event and leaves the run count unchanged.

## 3. Component boundaries

| Component | Responsibility |
|---|---|
| OpenClaw or Hermes | Host the conversation, discover the skill and invoke the runner in the selected runtime home. |
| NetClaw Workflow Studio | Validate requests, persist definitions, collect and normalize evidence, select a baseline, assign the final verdict, render reports and write receipts. |
| Cisco Modeling Labs | Check a pinned 2.11 controller and bound node identities before read-only IOL XE console queries. |
| Managed pyATS | List the static inventory and execute the single approved IOS XE show command for lab runs. |
| Native engine or Swamp | Evaluate the same four conditions on aggregate counts. The runner verifies Swamp results. |
| GAIT | Keep a session history through the GAIT skill and a separate Git receipt for each Studio operation. |
| Runtime scheduler | Optionally invoke a saved name on a timetable under separate operator configuration. |

```text
Chat → workflow-studio skill → constrained Python runner → GAIT request
                                      │
                               saved definition
                                      │
                      fixture, managed pyATS or CML
                                      │
                         normalize and compare baseline
                                      │
                          four counts → native or Swamp
                                      │
                       verdict → GAIT evaluation receipt
                                      │
                         SQLite commit → chat log readback → report
```

The diagram follows a successful run. Creation, saving and lookups skip collection and evaluation.

## 4. Request and storage contracts

The skill invokes `python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat` with validated arguments. The Python runner handles a closed grammar. Chat text must never be interpolated as shell code.

```text
create NAME demo [using native|swamp]
create NAME [cml] on ALIAS[,ALIAS...] [using native|swamp]
list
show NAME
save NAME
run NAME
rerun NAME
report NAME
history NAME
receipt NAME [RUN_UUID]
usage NAME
```

Names match `[a-z][a-z0-9-]{0,47}`. Lab scope contains 1–16 unique aliases, each matching `[A-Za-z0-9][A-Za-z0-9_.-]{0,62}`. Reject wildcards, duplicate aliases, paths, arbitrary commands, flags and unknown engines.

The saved demo definition has this shape.

```json
{
  "name": "morning-bgp",
  "recipe": "daily-bgp-health-v1",
  "engine": "swamp",
  "source": "demo",
  "routers": ["demo-edge-1", "demo-edge-2"]
}
```

The runtime selector resolves the state home. The library lives at `<runtime-home>/workflow-studio/library.sqlite`. The runner checks local ownership, rejects symlinks and rejects group or other access to the directory or database. Recognized protected installations are refused. The local OS account is the trust boundary.

| Table | Fields and invariants |
|---|---|
| `workflows` | `name` primary key, `spec` JSON, `sha` SHA-256 of compact key-sorted JSON, `saved` integer flag. Named operations check the definition hash and recipe. |
| `runs` | `id` primary key equal to the operation UUID, `name`, `at` in UTC, `report` JSON, `receipt` Git commit. Indexed by workflow name. |
| `turn_usage` | Unique run and turn hash, validated counters and a separate usage commit. Shared turns are excluded. |

The report contains `run`, `at`, `baseline`, `status`, `counts`, `observed`, `unknown`, `rows` and `swamp_run`. The first run has a null baseline. Native runs have a null Swamp ID. SQLite serializes commands with `BEGIN IMMEDIATE` and a one-second lock timeout. The lock covers collection and evaluation. A second submission can fail while the first is running. Sequential submissions each produce a run. There is no automatic pruning.

## 5. Evidence collection

**Demo.** Use the built-in two-router fixture and label the result **SYNTHETIC DEMO**. This path makes no device calls.

**CML.** The operator supplies an owner-only mapping and signs in from a terminal. Bind the controller address, TLS certificate digest, lab and node UUIDs before saving. Every read must match the original binding and booted IOL XE node identities. Use the CML 2.11 node CLI endpoint in exec mode for the same fixed summary command as the static path. No direct SSH fallback or node lifecycle actions.

**Lab.** Label the result **READ-ONLY LAB**. The operator prepares a static managed pyATS testbed and an owner-only `workflow-studio/lab-devices.json` containing an array of exact approved aliases. The skill cannot authorize devices or edit the allowlist.

1. On every run, check the allowlist and static testbed mode. Require all requested aliases to appear as IOS XE in `pyats_list_devices`. Refuse the entire request before device reads if scope or inventory validation fails.
2. Query routers serially through `pyats_run_show_command`. The only device command is `show ip bgp summary`, with `timeout=30` and `retries=1`. There is no direct SSH fallback.
3. Check the returned device and command. Accept supported structured Genie output or a recognized raw IPv4 summary. Reject truncated, empty, mismatched or unparseable evidence for that router. Accept 1–4,096 neighbors per router.
4. Interpret a numeric State/PfxRcd as Established with that prefix count. Recognized non-established states include Idle, Active, Connect, OpenSent and OpenConfirm. Record unsupported evidence as an unknown router and retain valid observations from the remaining routers.

Alias validation cannot establish physical device identity. The operator must verify alias mappings after inventory changes. The report covers observed IPv4 sessions in the default routing context. It cannot prove reachability or detect a never-observed expected peer without a baseline.

## 6. Comparison and verdicts

Select the most recent prior run of the same workflow with **zero unknown routers and zero missing peers**. A complete run containing a down peer can serve as the baseline. A missing peer must remain visible on later runs until it returns or the operator starts a new workflow.

Compare by router alias and IPv4 neighbor address. Mark each row as first observation, new, unchanged, missing, a state transition or a signed prefix delta. Only a successfully observed router can contribute missing peers. A failed router read contributes one unknown router.

Apply the first matching row in this table.

| Priority | Condition | Verdict | Interpretation |
|---|---|---|---|
| 1 | `down > 0` or `missing > 0` | **CRITICAL** | At least one session is down or a previously observed peer is missing. Retain any evidence gaps. |
| 2 | `unknown > 0` | **INCOMPLETE** | At least one router could not be assessed. |
| 3 | `zero > 0` | **WARNING** | An established peer receives zero prefixes. This may be intentional. |
| 4 | All four counts are zero | **HEALTHY** | Every observed session is established with a positive prefix count and coverage is complete. |

Show the timestamp, definition fingerprint, source, engine, status, counts, baseline, run ID, Swamp ID when applicable, evidence gaps, peer changes and GAIT reference. Show at most 100 rows, prioritizing problems. Counts cover all rows. Retain full normalized evidence in the library.

A completed **CRITICAL** evaluation exits successfully. An execution error exits nonzero. A scheduler must inspect the report verdict to decide whether a health alert is warranted.

## 7. Optional Swamp contract

The default native path evaluates four zero-count comparisons in Python. For a Swamp definition the runner first checks the executable, dedicated repository and reviewed template. The workflow file must match the shipped YAML byte for byte. An unavailable engine or changed template blocks the run before collection.

| Property | Contract |
|---|---|
| Repository | `<runtime-home>/workflow-studio/swamp` with `.swamp.yaml` and the reviewed file under `workflows/` |
| Workflow | `netclaw-bgp-health-v1` · `86c277d9-819b-46ca-a3f6-96a21d7def09` |
| Invocation | `swamp workflow run 86c277d9-819b-46ca-a3f6-96a21d7def09 --stdin --json` with a 60-second timeout |
| Example stdin | `{"down":1,"missing":0,"unknown":0,"zero":1}` |
| Assertions | Each `inputs.<key> == 0` must return its expected `netclaw-<key>` message and matching Boolean. |
| Output | A formatted run document or JSON event stream. Require all four results and one distinct run UUID. For a run document, verify workflow ID, echoed inputs and successful execution. |

The YAML uses `allowFailure` so a failed health assertion can produce a valid report. A timeout, CLI failure, missing assertion, inconsistent answer or ambiguous run ID fails the operation. Never substitute another engine or claim a healthy outcome.

Swamp receives aggregate counts as workflow input. Router names, peer addresses, raw summaries, credentials and chat text are excluded from that payload. The CLI runs with the operator's OS permissions and may contact its account provider. The dedicated repository must remain under operator control. Environment filtering alone provides no process isolation.

## 8. GAIT and recovery

The GAIT skill opens a session. The chat runner checks the active workspace, records a sanitized operation and verifies the returned turn against the most recent log entry on the same branch. A post-commit failure warns the operator to reconcile before retrying. Direct runs have no chat session requirement. Studio separately emits `workflow_studio` events using the existing Git writer at `N2N_GAIT_DIR` or `<runtime-home>/n2n/gait`.

| Identifier | Purpose |
|---|---|
| Operation UUID | Correlate a request and its outcome. For a run, this is also the Studio run ID. |
| GAIT commit | Locate the Git event for that operation. A lookup has its own receipt distinct from the original run receipt. |
| Swamp run UUID | Retrieve the external evaluation from Swamp history. |
| Session turn ID | Locate the conversational record in session GAIT. |

For a valid command, write `requested` before any device access. Use `accepted` for successful non-run commands and `evaluated` for a completed report. Record `refused` or `failed` when the audit store is available. Early storage or lock failures may prevent an event.

The event records the local UID, action, operation UUID and hashed workflow name when applicable. Evaluations add definition and report hashes, engine, source, counts, status, baseline and Swamp ID. Exclude raw device output, peer addresses, router names, credentials and chat text from Studio events.

If the initial receipt fails, block execution. If the outcome receipt fails, withhold success and roll back the library change. Git and SQLite commit separately. An interruption after a Git receipt can leave an evaluation without a matching library row. Reconcile by operation ID against Studio history, Git and Swamp before retrying.

The receipt lookup accepts an optional exact run UUID. Check the retained Git event, run ID, workflow name hash, full report hash, baseline and Swamp ID before returning a verified copy. Identify the separate lookup commit explicitly.

For an operator-requested OpenClaw import, require one completed Codex turn with the original report and evaluation line in tool output. Reconcile per-call usage with differences in provider cumulative counters. Refuse missing, duplicate or inconsistent evidence. Never use a generated reply as the source of the evaluation identity. Persist counters, a turn hash and a separate receipt. Do not persist trace content. Reasoning is part of output and cached input is part of input.

## 9. Scheduling decision

OpenClaw or Hermes can own a future schedule. Keep one scheduler per saved workflow and run it under the same operator and runtime home. The scheduler controls time, time zone, retries and delivery. Studio controls the saved definition and comparison. GAIT records commands that reached Studio. A missed dispatch requires scheduler-side evidence.

A future direct invocation could use `python3 -I /absolute/path/to/scripts/workflow-studio.py run morning-bgp`. The runner needs no model turn for this command. A scheduled chat request would involve a model. The pilot creates neither job. No timer, delivery target or retry policy was configured or tested.

## 10. Acceptance and verification

The original Linux lab used NetClaw 2.2.7, OpenClaw 2026.7.1-2 in local mode, the Codex 2026.7.1 plugin, GAIT MCP and Swamp 20261230.033656.0-sha.fdde27b1. See [verification](verification.md) for subsequent live and offline qualification, including earlier failures.

| ID | Acceptance criterion | Evidence |
|---|---|---|
| AC-01 | Create and inspect a draft without running it. Refuse execution before saving and reject duplicate names. | OpenClaw draft and offline tests passed. |
| AC-02 | Save, run, rerun and retrieve history in chat. Preserve the definition, issue distinct run IDs and compare against the first run. | Four OpenClaw turns passed. History left the run count at two. |
| AC-03 | Native and Swamp produce equivalent normalized observations, counts, statuses and changes. | Two native and two Swamp synthetic runs matched. |
| AC-04 | Confirm GAIT hashes, operation IDs and external evaluation IDs. Block success when audit fails. | Git and Swamp histories verified. Audit failure tests passed. |
| AC-05 | Reject unauthorized scope, mismatched responses, unsupported evidence and silent engine substitution. | Fixture and failure-path tests passed. CML IOL XE was exercised live. Static pyATS uses fixtures. |
| AC-06 | Keep missing peers visible across repeats and prevent unknown coverage from producing HEALTHY. | Offline comparison and policy tests passed. |
| AC-07 | Resolve state independently under OpenClaw and Hermes homes. | Separate-process tests passed. Only OpenClaw chat was exercised. |
| AC-08 | Refuse chat execution without a GAIT session and signal failed readback after a committed operation. | Session failures and mismatches covered offline. |
| AC-09 | Return exact retained evaluation receipts without new device access. | Older runs, malformed IDs and modified reports covered offline. |
| AC-10 | Check full-turn counters against a verified tool result and reject reply-only evidence. | Offline counters and replay of 40 historical turns. |

## 11. Implementation references

| Repository path | Purpose |
|---|---|
| `workspace/skills/workflow-studio/SKILL.md` | Chat behavior, scope and argument rules |
| `scripts/workflow-studio.py` | CLI entry point and runtime selection |
| `scripts/workflow_studio/studio.py` | Lifecycle, persistence, comparison selection, rendering and GAIT |
| `scripts/workflow_studio/session.py` | GAIT chat session checks and readback |
| `scripts/workflow_studio/cml.py` and `scripts/workflow-cml-login.py` | Pinned CML access and operator login |
| `scripts/workflow_studio/usage.py` and `scripts/workflow-usage.py` | Operator-only trace reconciliation |
| `scripts/workflow_studio/bgp.py` | Fixture, managed pyATS collection, normalization and peer changes |
| `scripts/workflow_studio/engine.py` and adjacent workflow YAML | Native evaluation, Swamp adapter and assertions |
| `mcp-servers/protocol-mcp/bgp/federation/gait.py` | Git-backed event writer |
| `tests/workflow-studio/test_studio.py` | Offline acceptance and failure tests |
| `docs/WORKFLOW-STUDIO.md` | Operator setup, sample commands and lab guidance |
| `specs/316-workflow-studio/` | Specification, decisions, plan, tasks and qualification notes |

# Workflow Studio · Daily BGP Health

Single-operator proof of concept for the Linux lab. Ask for a daily BGP report in a private NetClaw conversation. Saving it gives you a stable name and a fixed definition. Runs are on demand. No automatic timer, credential change or external delivery happens during setup.

## Try it in chat

Use a single-operator Linux installation with the [Workflow Studio skill](../workspace/skills/workflow-studio/SKILL.md) deployed alongside the matching scripts. Open the NetClaw menu, select **Launch NetClaw TUI** and use a private conversation. The agent needs the installed source path in `NETCLAW_DIR` or a matching `MCP_CALL`, permission to invoke the runner, Python 3.10+, Git and an active [GAIT session](../workspace/skills/gait-session-tracking/SKILL.md) in the workspace root. The native demo requires no device access, Swamp account or model call inside the runner.

| Say this | Expected result |
|---|---|
| “Create a demo daily BGP health report called morning.” | A private draft shows two synthetic routers, the native engine and the checks. |
| “Save morning.” | A saved definition and a GAIT receipt. Nothing runs yet. |
| “Run morning.” | Four synthetic IPv4 peers. Three are established, one is Active and one of the established peers has zero prefixes. |
| “Rerun morning.” | A fresh run ID, the same definition fingerprint and changes against the last complete report. |
| “Show my last morning report.” | Stored results with no new device queries. |
| “Show morning's history.” | The last 20 runs with audit references. |
| “Show the verified receipt for morning.” | The last saved report verified against its GAIT evaluation, plus a separate lookup receipt. |
| “Show token usage for morning.” | Imported full-turn counters or unknown usage until an operator reconciles the turn. |
| “List my workflows.” | Drafts and saved reports for this installation. |

Use another name to change the scope or engine. This version has one report template. It does not accept code, arbitrary CLI strings, imported workflows or custom prompts as steps.

### What a demo rerun looks like

This shortened example uses placeholders for identifiers. The demo deliberately includes faults.

```text
Daily BGP health · morning · SYNTHETIC DEMO · native · saved
CRITICAL · <UTC timestamp> · run <new run UUID>
3 established · 1 down · 0 missing · 1 zero-prefix · 0 routers unverified
Compared with <previous complete run UUID>
GAIT commit <evaluation Git hash> · operation <new run UUID>
```

Use `receipt morning` in the Studio command prompt for the latest verified result. To verify an earlier run, append its full UUID from `history morning`. The evaluation hash identifies the saved report. The lookup and the chat session have their own audit records. Copy IDs from the verified output before using them in another system.

### Isolated smoke test

From the pilot checkout on the lab host, these commands exercise the direct runner in a temporary library. They bypass the chat layer and its separate session log. They still use the Git-backed workflow trail.

```sh
(
  umask 077
  export NETCLAW_RUNTIME=openclaw
  export OPENCLAW_STATE_DIR="$(mktemp -d)"
  export N2N_GAIT_DIR="$OPENCLAW_STATE_DIR/n2n/gait"
  python3 -I scripts/workflow-studio.py create morning demo
  python3 -I scripts/workflow-studio.py save morning
  python3 -I scripts/workflow-studio.py run morning
  python3 -I scripts/workflow-studio.py rerun morning
  python3 -I scripts/workflow-studio.py receipt morning
  python3 -I scripts/workflow-studio.py history morning
)
```

For an interactive command prompt in an already selected runtime, run `python3 -I scripts/workflow-studio.py` without arguments. Type `quit` to exit. The skill translates natural-language chat into these constrained commands.

## Prepare approved lab reads

1. Use a single-operator installation with a static managed pyATS testbed and IOS XE routers. Check the active installation using `python3 scripts/runtime-selection.py`. Protected, named and delegated use is out of scope. The pilot refuses recognized protected installations. A local operating system account is the trust boundary. This is unsuitable for a shared shell.
2. The lab owner maintains `<runtime-home>/workflow-studio/lab-devices.json` as an owner-only regular file (0600) in an owner-only directory (0700). Its content is a JSON array of exact approved aliases, for example `["R1","R2"]`. Use a separate installation per lab. Remove an alias to block the next run containing it. Verify that each alias still points to the approved device before a run, especially after inventory edits. The pilot checks aliases and OS, not physical serial numbers.
3. Ask “Create daily BGP health on R1 and R2 called lab-edge”, inspect the draft, then request “Save lab-edge” and “Run lab-edge”. The engine defaults to native. Scope is fixed to 1–16 selected aliases. All aliases must pass the allowlist and `pyats_list_devices` checks before collection. The sole device command is `show ip bgp summary` through the managed `pyats_run_show_command` component. Reads are serial and bounded. No raw SSH fallback.
4. Check the timestamp, exact scope and any evidence gaps. Healthy describes only the IPv4 peers visible in this summary. Without an earlier complete baseline the runner cannot identify an absent expected neighbor. No VRFs, IPv6, policy checks or reachability proof are implied.

## Interpret the report

- **CRITICAL** means a known non-established peer or a peer missing from a successfully read router compared with the previous complete baseline. Missing peers remain flagged on subsequent runs. A deliberate peer removal needs a fresh workflow name for a new baseline.
- **INCOMPLETE** means a failed read, empty summary or unsupported format. When a confirmed critical issue also exists, the critical verdict retains the incomplete router list.
- **WARNING** means an established peer reported zero received prefixes. That can be intentional.
- **HEALTHY** means all observed peers were established with positive prefix counts and the scope had no missing or unknown observations.

The comparison uses the latest run with complete evidence and no missing peers. The baseline can include down sessions. The report prioritizes problems and displays at most 100 peers. Full normalized evidence stays in the private library. A successfully evaluated critical report exits zero. An execution or audit failure exits nonzero. Review uncertain outcomes before a retry.

## Optional Swamp checks

Skip this section for native evaluation. Choose the engine when you create the draft. Saving a second name lets you keep both versions and separate baselines.

| Stage | Native | Swamp |
|---|---|---|
| Collect IPv4 BGP peers and compare with the last complete run | NetClaw | NetClaw |
| Check down, missing, unknown and zero-prefix counts | Python comparisons | Four assertions in the local Swamp workflow |
| Assign severity, format the report and store evidence | NetClaw | NetClaw plus a Swamp history ID |

### One-time setup

1. [Install Swamp](https://swamp-club.com/manual/how-to/install-swamp) for the same OS user as NetClaw. Make sure the CLI is on the gateway process's PATH. Run `swamp auth login` in a terminal if needed. Never paste account keys into chat.
2. From the NetClaw checkout, verify the selected runtime with `python3 scripts/runtime-selection.py`. Review the [pinned YAML](../scripts/workflow_studio/workflow-86c277d9-819b-46ca-a3f6-96a21d7def09.yaml). The following Linux example creates a **new** private repository. It stops if a repository already exists. The tested CLI accepts `--tool none` to skip agent scaffolding.

```sh
(
  set -eu
  umask 077
  swamp --version
  swamp auth whoami --json --no-telemetry >/dev/null
  runtime_home="$(python3 scripts/runtime-selection.py --field home)"
  repo="$runtime_home/workflow-studio/swamp"
  file=workflow-86c277d9-819b-46ca-a3f6-96a21d7def09.yaml
  test -f "scripts/workflow_studio/$file"
  mkdir -p "$runtime_home/workflow-studio"
  mkdir "$repo"
  swamp repo init "$repo" --tool none --no-telemetry
  test -f "$repo/.swamp.yaml"
  mkdir -p "$repo/workflows"
  install -m 600 "scripts/workflow_studio/$file" "$repo/workflows/$file"
  cmp "scripts/workflow_studio/$file" "$repo/workflows/$file"
)
```

### Verify the integration

Send these messages separately in a private session.

```text
Create a demo daily BGP health report called morning-swamp using Swamp.
Save morning-swamp.
Run morning-swamp.
Show the verified receipt for morning-swamp.
```

The demo should show CRITICAL and a distinct Swamp run ID. A successful Swamp execution can report a failed network check. To inspect its history, replace `SWAMP_RUN_UUID` below with the **Swamp run** value from the verified receipt. Use the same runtime as the chat.

```sh
runtime_home="$(python3 scripts/runtime-selection.py --field home)"
python3 -I scripts/workflow-studio.py receipt morning-swamp
(cd "$runtime_home/workflow-studio/swamp" && swamp workflow history get SWAMP_RUN_UUID --json --no-telemetry)
```

Check the history ID, workflow ID and inputs. For the demo, expect one down peer, one zero-prefix peer and no missing or unknown observations. To compare live sources, use the same approved aliases in both drafts. Each name needs its own initial run before you compare changes. The CML path uses the controller's node CLI API. It does not need an external CML or IOS extension.

### What Swamp receives

Swamp evaluates four assertions over the aggregate down, missing, zero-prefix and unknown counts. NetClaw performs collection, normalization, baseline comparison and report formatting. The runner requires one Swamp run ID and verifies all four checks. A failure never switches engines. The [lab verification](../specs/316-workflow-studio/verification.md) covers formatted JSON output and Swamp history. Repeat the synthetic test after upgrading the CLI.

Keep the dedicated repository free of third-party extensions, shell steps and triggers. Use an isolated lab account with least privilege. The CLI can access files available to its OS user. Review the [account guide](https://swamp-club.com/manual/reference/swamp-account-requirement) and [security model](https://swamp-club.com/manual/explanation/security-model).

Only aggregate counts go to Swamp on stdin. The runner disables optional telemetry. Account verification can still contact the provider. No binary or license is bundled.

## GAIT and scheduling

The chat skill uses `--chat` from the active GAIT workspace root. Studio checks session status before running, writes a sanitized turn through `gait_record_turn` and verifies it with `gait_log`. It never switches branches. Opening and closing the conversation remain the session skill’s responsibility. Direct CLI runs use the workflow trail alone.

| If you see | What to do |
|---|---|
| Session unavailable or wrong workspace | Ask the session skill to check both the branch and the repository root with `gait_status`. Opening another GAIT repository under the same OS account can change the selected root. Restore the intended workspace, verify its branch and check history before making a new request. |
| Operation committed, chat logging unconfirmed | Inspect history and the original receipt. Reconcile the session separately. Repeating the request would create another operation. |
| Incorrect or shortened ID in chat | Run `python3 -I scripts/workflow-studio.py receipt morning` from the checkout. Use a specific UUID from history for an older run. This makes no device reads. |
| Cannot verify a retained evaluation | Inspect the Git trail, retention and library integrity. Studio refuses to certify a missing or mismatched commit. |
| Swamp unavailable | Verify login, PATH and the pinned YAML. Studio never silently changes engines. |
| Unknown usage | Confirm one completed Codex turn with the complete tool result and consistent counters. Do not use the context gauge as a substitute. |

Studio uses NetClaw's existing Git-backed GAIT writer. Each accepted command records the operation ID, local UID, action and a workflow name hash. A run records intent before device access and an evaluation receipt with definition and report hashes, engine, source, counts, baseline and any recognized external run ID. The history entry links to that receipt. Rejected commands in an accessible store record a refusal. Raw summaries, conversation text, credentials and device identifiers stay out of these events. A GAIT failure blocks the action or withholds the result. The ordinary chat skill still logs the session through GAIT MCP.

The library uses `<runtime-home>/workflow-studio/library.sqlite`. GAIT uses `N2N_GAIT_DIR` or `<runtime-home>/n2n/gait`. The Git receipt records evaluation before the SQLite transaction commits. These stores do not share a transaction. If interrupted, reconcile the operation ID with history before rerunning. Library data persists until the operator removes or archives it. Limit the pilot to nonsensitive lab data. There is no automatic pruning of reports.

[Hermes cron](https://hermesagent.com/docs/user-guide/features/cron) and [OpenClaw automations](https://docs.openclaw.ai/automation/cron-jobs/payloads) can both schedule a deterministic script. A scheduled prompt can also ask an agent to reason about the report, which adds model usage. To automate a saved report later, use exactly one scheduler, the same runtime home, and an operator-reviewed invocation of `python3 -I /absolute/path/to/scripts/workflow-studio.py run morning`. Confirm the timezone, delivery policy and runtime's script restrictions. Keep reports private by default. The scheduler records dispatch and delivery, while GAIT records the workflow operation. A timer that never fires produces no Studio receipt. Serial execution limits overlap but does not deduplicate two distinct submissions.

## Cisco Modeling Labs 2.11 · optional read-only source

The separate `cml` source supports Cisco IOL XE nodes in a private, operator-managed lab. It uses CML's server-side pyATS console operation. It does not require a direct management connection to the routers. Set up the lab and boot the nodes outside Studio.

The operator supplies an owner-only `<runtime-home>/workflow-studio/cml-devices.json` in the private Studio folder. Its keys are `host` (controller IPv4 address), `certificate_sha256` (64 lowercase hex characters obtained through an independently verified channel), `lab` (lab UUID) and `nodes` (map of exact router names to node UUIDs). Do not put passwords in this file. The workflow binds those identifiers and verifies the certificate before sending credentials. An alias, ID or certificate change requires fresh review and a new definition. Use a CML account restricted to the intended lab.

Sign in from a terminal in the NetClaw checkout with `python3 -I scripts/workflow-cml-login.py`. The session file is private and persists across runs until expiry or removal. The reader invokes only `show ip bgp summary` with configuration mode disabled. It checks all mapped nodes for the correct identity and booted state before any router command. It never starts nodes or attempts to change their configuration.

```sh
python3 -I scripts/workflow-studio.py create cml-test cml on NC-R1,NC-R2 using native
python3 -I scripts/workflow-studio.py save cml-test
python3 -I scripts/workflow-studio.py run cml-test
```

For a second definition, use a different name and append `using swamp` instead of `using native`. Always check convergence before interpreting zero prefixes. The two peer observations of a single adjacency are two views of the same link.

## Usage evidence and engine checks

For a finished single-run OpenClaw Codex turn, an operator can explicitly reconcile the trace on the VM. Use the actual run UUID and its exact rollout file under the selected runtime's `agents/main/agent/codex-home/sessions/`. The importer checks the stored report against its retained Git evaluation and requires that exact report and receipt in a single tool result during the turn. It ignores the assistant’s wording. A missing or truncated result, multiple reports or inconsistent counter deltas leave usage unassigned. Keep shared multi-run turns separate.

```sh
python3 -I scripts/workflow-usage.py RUN_UUID /absolute/path/to/rollout-….jsonl
python3 -I scripts/workflow-studio.py usage WORKFLOW_NAME
```

The query displays up to 20 entries. Totals include cached input and reasoning output once. Unknown usage stays unknown. Counts cover the whole Codex turn. They are not billed cost or a decomposition of engine-only use. The importer writes a separate usage receipt, leaves the evaluation receipt intact and persists no chat text. Executing a report does not automatically import its trace.

Run `bash tests/workflow-studio/run-tests.sh` for offline tests. The opt-in `python3 -I tests/workflow-studio/compare-engines.py --runtime-home "$HOME/.openclaw" --out NEW_FILE.json` issues 16 real Swamp runs and verifies each against history. It requires the dedicated Swamp repository and a signed-in CLI. All policy inputs are synthetic counts.

For multiple CML labs on the same pinned controller, keep the primary `lab` and `nodes` unchanged. Add an optional `additional_labs` array of objects with their own `lab` UUID and `nodes` mapping. An entire request must resolve to exactly one lab. Existing definitions retain their original binding. The operator is responsible for checking capacity and booting the correct lab before a read.

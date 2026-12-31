# Build a private workflow from reviewed operations

Use one saved version to run several checks from a private NetClaw chat. Native NetClaw runs each step in Python. With Swamp, the local `@calcuttin/netclaw` behavior runs a job per step and evaluates readiness guards. Both use the same Studio dispatcher, provider bindings, private report and GAIT receipts. Runs are on demand.

## Start with a subnet

For skill coverage, private CSV analysis and exact GAIT receipts, see
[Workflow onboarding](WORKFLOW-ONBOARDING.md). This checkout changes the
operations registry. Previously saved ops graphs need a fresh draft and
review before execution here. Preserve the previous versions for audit.

After [setup](#setup-on-the-linux-host), ask the following in separate chat turns. Use the Workflow Studio skill from this checkout.

1. “Draft a private workflow called prefix-check with the ops source. Calculate 2001:db8::/64 locally and use native by default. Show the draft.”
2. Check the prefix, provider, steps and review code. “Save the reviewed prefix-check draft.”
3. “Run prefix-check v1 once with native on ops. Wait for the report and receipt.”
4. “Rerun the same version with Swamp on ops. Keep the full receipt.”

The result should cover 18,446,744,073,709,551,616 addresses. A local workflow uses no CML credentials or routers. The calculator accepts network prefixes, including host routes. A host address with nonzero host bits is refused. Arithmetic is checked independently of the MCP response.

## Review a fabric

Use the approved aliases in the same order for both workflows. Replace R1 and R2 with your inventory. Review and approve each draft before saving it.

> Draft a workflow named first-look for R1 and R2 on ops. Check CML lab status and, only when both routers are ready, take a private pyATS BGP snapshot called monday. Use native. Show me the plan.

Save the reviewed draft. Ask to run first-look v1 once using native on ops. Check the snapshot receipt. A successful capture reserves the name permanently in this library. To take a new snapshot use a new name and review a new draft.

> Draft fabric-review on ops for R1 and R2. Calculate 192.0.2.0/30, report CML capacity, status and link counts, and compare their live BGP state with monday when ready. Use native by default and keep the report private.

Save it, then ask to run fabric-review v1 using native. For the same graph under Swamp, ask to rerun fabric-review v1 on ops using Swamp. Ask for history, receipt and usage separately. The [usage importer](../scripts/workflow-usage.py) requires the original completed OpenClaw Codex trace. Missing usage stays unknown.

### Exact command forms

The agent calls the following commands individually from an active GAIT workspace. Set `NETCLAW_DIR` to the matching trusted checkout. Replace each REVIEW with the specific 16-character value from that draft. Do not paste this block as an unattended script.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose coverage
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops prefix-check new native local net:subnet-calculator.summary=2001:db8::/64 out:studio.report:net
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save prefix-check REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run prefix-check v1 native ops
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose rerun prefix-check v1 swamp ops

python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops first-look new native R1,R2 power:cml-lab-lifecycle.status before:pyats-state-compare.snapshot=monday:power out:studio.report:power,before
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save first-look REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run first-look v1 native ops

python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops fabric-review new native R1,R2 net:subnet-calculator.summary=192.0.2.0/30 room:cml-admin.capacity power:cml-lab-lifecycle.status links:cml-topology-builder.links delta:pyats-state-compare.compare=monday:power out:studio.report:net,room,power,links,delta
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose show fabric-review draft
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save fabric-review REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose run fabric-review v1 native ops
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose rerun fabric-review v1 swamp ops
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose receipt fabric-review
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose usage fabric-review
```

For a revision replace `new` with the latest version, for example `v1`, or the current draft review code. Use `compose diff fabric-review v1 draft` to compare before saving. A saved version keeps its original default engine, step arguments and pins. Any required change to the scope, provider, skill or baseline means a fresh review.

## Five skills and six operations

| Skill | Operation | Evidence and limits |
| --- | --- | --- |
| `subnet-calculator` | `summary` | One bounded IPv4 or IPv6 MCP calculation per CIDR. No device connection. |
| `cml-admin` | `capacity` | Health, free MiB, CPU and one-minute load on one compute. The exact samples stay in the report. The eligibility verdict participates in result parity. |
| `cml-lab-lifecycle` | `status` | Selected lab state and scoped booted count. The workflow never starts or stops a lab. |
| `cml-topology-builder` | `links` | Count links between selected routers and management links through the switch and connector. No edits. |
| `pyats-state-compare` | `snapshot`, `compare` | One pyATS inventory plus one BGP state tool call per selected router, over pinned management SSH. A capture writes a local private file. Comparisons use disposable copies. |

Choose at most fifteen operations and finish with one `studio.report` listing each earlier step exactly once. Use unique step IDs starting with a lowercase letter, followed by lowercase letters, digits or hyphens, up to 32 characters. The same syntax applies to snapshot names. Multiple CIDRs are allowed. Use each other operation at most once. Every device operation has a single status dependency. Capture and comparison belong in separate workflows. For example, add `peers:pyats-routing.bgp:power` and include `peers` in the final report for a live peer summary. A standalone peer summary has no missing-peer baseline. For threshold-based CPU or memory assessment or previous-run BGP comparisons use the [MCP profile](WORKFLOW-MCP.md).

A running lab requires STARTED and all selected routers BOOTED. Studio independently checks scope, health, more than 6 GiB free memory, CPU below 60% and load below 3.5 before device reads. Stopped labs still support controller inspection. A guarded skip or unknown or truncated comparison yields INCOMPLETE. Changes, rising error counters or insufficient capacity produce a warning when evidence is complete. A status-only result reports the observed state. A successful read alone does not establish router health. An unchanged comparison means equality of the BGP fields retained by the upstream Genie comparison. Check expected neighbors and prefixes independently when approving a baseline.

## Setup on the Linux host

- Use one trusted local operator, the matching [Studio chat skill](../workspace/skills/workflow-studio/SKILL.md), a private runtime home and an active GAIT session. The setup examples assume the default OpenClaw home. Run setup from the checkout on Linux.
- For subnet operations install uv and run `bash scripts/workflow-subnet-setup.sh "$HOME/.openclaw/workflow-studio"` once. This creates a new private environment, validates the bounded source, and records the installed interpreter, dependencies and MCP schemas. An existing installation is never replaced. Validate with `python3.12 -I tests/workflow-studio/test_subnet_provider.py --subnet "$HOME/.openclaw/workflow-studio"`.
- For any lab operations follow [MCP installation and inventory](WORKFLOW-MCP.md#install-the-optional-mcp-profile). Controller reads use the same private alias and host-key bindings even while the devices are stopped. Supply one to six unique IOL XE aliases. Router reads use the approved low-privilege login. Keep credentials and testbeds off chat and out of version control.
- Swamp is optional. Follow [local setup](WORKFLOW-COMPOSER.md#optional-swamp-setup), then explore the [offline planner](../extensions/swamp/netclaw/CATALOG.md) and [verified evidence](../extensions/swamp/netclaw/EVIDENCE.md). The checked-in package is loaded locally. Native has no Swamp dependency.

Keep the library, GAIT history and `workflow-studio/bgp-snapshots` private. The snapshot contains learned device data. The report exposes aggregate comparison counts and digests. If a process stops after writing a snapshot, check history and its original receipt. Comparison requires a verified capture with the exact digest. A file without a committed receipt cannot be reused. Preserve it for investigation and capture with a new reference. Do not relaunch a command to recover missing chat output. Collect the existing session or inspect its receipt.

For exact identifiers, retrieve the original verified receipt directly from the trusted checkout. Long digests were often transcribed incorrectly in chat during the [six-router validation](../specs/320-workflow-operations/verification.md).

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" compose receipt fabric-review
```

Append the original run UUID to select a specific earlier receipt. Check the evaluation line against the workspace GAIT record. Keep device and snapshot data in the private runtime.

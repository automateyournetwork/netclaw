# From a chat request to a verified workflow

A skill can describe dozens of actions. Workflow Studio runs individual reviewed operations. Ask “Which Workflow Studio operations can I use for network-data-analysis?” or “Why can’t I run pyats-platform-health yet?” The chat skill uses `compose coverage SKILL` to show the available operations, prerequisites or blocker. `compose coverage` lists the overall counts. Installation and data access are checked separately.

**This checkout has 277 skills.** Thirteen have at least one workflow operation across all sources. The `ops` source supports 15 operations from 12 skills. The other 264 skills are available for discovery and draft planning. A blocked draft cannot be saved for execution. See [the validation record](../specs/321-workflow-onboarding/verification.md).

## Try both engines from chat

After setup, ask the following in separate turns. The lab pilot uses the skill name **Workflow Onboarding** to distinguish it from older checkouts. The repository ships these instructions under **Workflow Studio**.

1. “Use Workflow Studio to draft pine-review on ops, native by default. Count the rows and columns in my approved CSV alias fabric-measures. Include the isolated result-analysis service limits in the same private report. Draft only.”
2. Check the alias, provider, steps, effects and review code. “Save the reviewed pine-review composition with review code REVIEW. Do not run it.” Substitute the 16 characters from the draft. The code selects a specific draft.
3. “Run pine-review v1 once on ops with native. Wait for the result.”
4. “Rerun pine-review v1 on ops with Swamp. Return the private report.”
5. “Show the history and usage of the pine-review composition.”

Choose an unused name for a new draft. For an existing composition, use a new version based on its latest saved version. The engine choice applies to the full graph. Native runs the reviewed steps directly. Swamp schedules them through the local [@calcuttin/netclaw behavior](../extensions/swamp/netclaw/README.md). Both delegate the same bounded calls to Studio. Neither receives arbitrary SQL or a caller-selected file path. No scheduling, outbound delivery or CML startup is involved.

## Set up a Linux operator installation

Use a trusted, single-operator OpenClaw installation, the [matching chat skill](../workspace/skills/workflow-studio/SKILL.md), a private runtime home, Git, uv and an active GAIT session. The examples assume the default home. Set `NETCLAW_DIR` to the absolute checkout path. Follow [optional Swamp setup](WORKFLOW-COMPOSER.md#optional-swamp-setup) only for Swamp. The two analysis providers are optional and separate from [router and subnet setup](WORKFLOW-OPERATIONS.md#setup-on-the-linux-host).

Run the following once for a new provider installation. Choose a reviewed, non-sensitive UTF-8 CSV at `$HOME/approved.csv` or substitute a trusted local source. The exclusive create prevents overwriting an existing export. Keep all data outside the repository.

```sh
cd "$NETCLAW_DIR"
studio="$HOME/.openclaw/workflow-studio"
bash scripts/workflow-onboarding-setup.sh "$studio"
mkdir -p -m 700 "$studio/studio-exports"
(umask 077 && set -C && cat "$HOME/approved.csv" > "$studio/studio-exports/fabric-measures.csv")
python3.12 -I tests/workflow-studio/test_export_provider.py --live "$studio" fabric-measures
```

The installer creates a dedicated Python 3.12 environment and records its dependency and provider identities. An existing installation is refused. Use a short alias beginning with a lowercase letter, followed by lowercase letters, digits or hyphens, up to 32 characters total. The file must be a private, regular, single-link file. Use a header with unique names, 1–64 columns, 1–50,000 data rows and at most 4 MiB. The CSV must parse consistently in both readers. Editing the file changes the pin and requires fresh review.

| Step | What runs | What appears in the report |
| --- | --- | --- |
| `network-data-analysis.rows=fabric-measures` | `analysis_status` and `analysis_datasets` in a temporary home containing just the approved export and provider files | Row and column counts verified against a separate CSV reader |
| `result-analysis.limits` | `result_status` in a clean home without the operator's retained results | Default inline characters, page records and scan records for that isolated process |

## Get an exact answer

A model may drop a character from a commit ID. Use the original evaluation when comparing evidence. In a private administrator webchat with the [optional lookup plugin](../extensions/openclaw/studio-receipt/README.md) enabled, enter `/studio-receipt pine-review RUN_UUID`. This read-only command bypasses the model. Without the plugin use `python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" receipt pine-review RUN_UUID` on the operator host. Use an explicit run UUID from the local history.

For a controlled chat run with an exact response, **replace steps 3 and 4** with the following operator commands, one at a time. They initiate real OpenClaw turns. Never start the relay inside a model turn.

```sh
cd "$HOME/.openclaw/workspace"
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" run pine-review v1 native ops
python3 -I "$NETCLAW_DIR/scripts/workflow-chat.py" rerun pine-review v1 swamp ops
```

The relay creates a private single-use request with a five-minute expiry. The workspace checks GAIT before execution. Studio binds the request digest to the evaluated report. The relay checks that digest, the definition, version, engine, source, run UUID and GAIT evaluation before printing the full receipt. On stderr, `model_reply_exact` compares the model reply to the compact tool output. `tokens` counts the completed Codex turn when the trace reconciles. Unknown counts stay null. The raw chat text is still model-generated. The verified output comes from the relay or the lookup command.

If a turn times out or a result is uncertain, inspect `compose history NAME` and the specific receipt before considering another run. There is no automatic retry. A saved evaluation can outlive a failed chat response. Use `compose usage NAME` to view cached input, uncached input and output. Ordinary chat runs require [separate usage reconciliation](../scripts/workflow-usage.py).

### Commands used by the chat skill

Run these separately from the active workspace. Replace REVIEW only after reading the draft. Bare `save NAME` addresses the earlier fixed BGP recipe.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose coverage network-data-analysis
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose draft-ops pine-review new native local rows:network-data-analysis.rows=fabric-measures caps:result-analysis.limits r:studio.report:rows,caps
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose show pine-review draft
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose save pine-review REVIEW
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose history pine-review
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat compose usage pine-review
```

**Upgrade note.** This registry revision changes the implementation pins of earlier `ops` graphs. Their original receipts remain readable. Review the old version with `compose show NAME v1`, draft using `draft-ops NAME v1` and the original arguments, compare with `compose diff NAME v1 draft`, then approve and save v2. Adjust numbers for later versions. Preserve the original library and GAIT trail. Reuse of a snapshot name for a new capture is refused.

## Scale by provider

Generate a review queue from the checkout. The first five commands work offline and do not open provider credentials.

```sh
python3 -I scripts/workflow-onboard.py coverage --pending --csv > pending.csv
python3 -I scripts/workflow-onboard.py providers --csv > providers.csv
python3 -I scripts/workflow-onboard.py batch > proposals.jsonl
python3 -I scripts/workflow-onboard.py batch --provider pyats-mcp > pyats.jsonl
python3 -I scripts/workflow-onboard.py contracts
python3 -I scripts/workflow-onboard.py candidate network-data-analysis --discover > proposal.json
python3 -I scripts/workflow-onboard.py review proposal.json --discover
```

`--discover` launches only the two reviewed local analysis providers to list tools. The CLI retains schema fingerprints and counts. For another declared provider, pass `--provider ID --schema FILE` to candidate and the same `--schema FILE` to review. The local JSON inventory must contain exactly `name` (catalog provider ID), `version` and `tools` (complete MCP tool list with object inputs). The file limit is 1 MiB and the list limit is 64 tools. A provider using a display name or a larger catalog needs an explicit identity mapping or a reviewed inventory change. Do not truncate a listing to pass. Review checks reproducibility. Proposals always remain disabled, even when verification succeeds.

| Queue | Skills | Engineering work |
| --- | ---: | --- |
| Single declared server | 183 | Reuse one reviewed launcher, identity, scope and output validation across narrow operations for that provider. |
| Multiple servers | 25 | Specify each dependency, data allowed across providers and behavior on partial failure. |
| Component only | 29 | Identify a bounded entry point and verify the component before selecting a tool. |
| External | 24 | Obtain an installed provider, compatible test target and reviewed access scope. |
| Local procedure | 3 | Model inputs, local effects and outputs explicitly. |

Start with pyATS. It appears in 26 pending skills, 25 as the only server. Assess read-only platform health, license status and upgrade prerequisites against supported lab images first. Record unsupported features as gaps. The six virtual routers cannot establish physical platform, stack or multi-vendor behavior. Keep configuration, capture, arbitrary command and shell access outside this read-only rollout.

The provider export sorts by single-server coverage first. Its 133 declared servers overlap because one skill can depend on several. The 183 single-server skills use 92 distinct servers. Keep the chat prompt small by looking up only the requested skill and its operations. The shipped skill index already uses 117,551 of 122,000 configured prompt characters. Before adding many more provider families, separate shared registry validation from per-provider pins so an unrelated adapter addition need not invalidate every reviewed graph.

For each supported provider family, implement one adapter and review each operation separately.

1. Identify the exact tool, pinned provider code, schema, runtime and skill. Define an argument grammar, scope, effect, timeout, call budget, typed output and incomplete-data behavior.
2. Add the operation to [the registry](../scripts/workflow_studio/registry.py), its source pins, input validation and dispatcher. Reject unknown operations before inventory or provider access. Share the contract through [onboarding](../scripts/workflow_studio/onboarding.py).
3. Extend [Swamp planning](../extensions/swamp/netclaw/CATALOG.md) and [evidence](../extensions/swamp/netclaw/EVIDENCE.md) for new output types. Keep device access in the shared dispatcher. The two engines should never maintain separate device implementations.
4. Test malformed input, denied scope, drift, absent providers, partial results, interrupted turns and both engine orders. Qualify a real supported target. Compare normalized results, call counts, GAIT and independent Swamp history. Measure separate chat turns with complete counters before making efficiency claims.
5. Document the exact enabled subset and verify draft, save, run, rerun, usage and receipt through chat. Treat broader effects as a separate review.

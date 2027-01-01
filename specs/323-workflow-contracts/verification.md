# Phase 2D.5 validation

See the [operator guide](../../docs/WORKFLOW-REPORTS.md), the [legacy compatibility audit](legacy-review.md) and the [redacted examples](examples/).

## Scope and results

**All 12 saved Composer definitions kept their original approval digests.** Four matched exactly, five used a reviewed compatibility path and three older CML versions have a conditional guard. No workflow was edited, re-saved or auto-approved. The Linux lab VM was the execution host. The six-router CML topology stayed stopped. No Proxmox or router settings changed.

| Check | Evidence |
|---|---|
| Historical reports | 147 retained evaluations across 11 populated versions were identical within each format using one and four workers. All 147 unredacted objects passed the [JSON Schema](../../docs/workflow-report-v1.schema.json) including format checks. One additional version had no runs. Counts were 93 operations, 47 management MCP, three direct CML and four fixture evaluations. |
| Detailed repeatability | For 40 retained six-router evaluations and two new CSV evaluations, one, two and four workers produced byte-identical Markdown and JSON batches and paired summaries. Each individual Markdown report matched its batch entry. Each individual JSON object equaled the corresponding batch object. |
| Arrival order | Native completed peers before images 20 times. Swamp completed images before peers 20 times. Every rendered report used the reviewed power, peers, images and report order. The original trace was left intact. The export pair also had opposite sibling completion order. |
| Prior CML comparison | All 20 pairs had matching health and normalized result digests. Workflow times, calls and reconciled cached input, uncached input, output, total and turn time were checked against the [earlier ledger](../322-workflow-pyats/measurements.csv). These are historical measurements. No new 20-pair campaign was performed. |
| Fresh chat | The same approved private CSV workflow ran through OpenClaw once per engine. Both reported 43 rows and 31 columns with matching result digests and exact compact replies, IDs and key lines. The original definition was unchanged. |
| CML controller | Native and the real Swamp CLI saw six routers and zero booted through CML MCP. Both new checks skipped as designed. An older six-step version also returned the same incomplete findings on both engines and skipped the comparison. No router SSH was attempted. |
| CML fault | A separately injected status of ERROR refused the old version on both engines before any device call. The first injection also replaced the capacity response and failed in the test harness. Only the status call was replaced for the corrected check. The live controller was never faulted. |
| Optional webchat handler | The JavaScript handler ran with a local administrator context and real Python and GAIT lookups for all 147 retained runs. No live gateway plugin configuration or browser routing was changed or tested. |

### Chat routing and fidelity

The two execution turns above used the controlled relay during implementation. A separate free-form request to look up the latest saved CSV report initially went to the older unversioned Daily BGP procedure and failed. The lab agent's explicit skill list excluded the new pilot entry. The active Workflow Studio skill was backed up and extended with a read-only lookup procedure. The agent allowlist was unchanged.

The same request in a new session then returned all six sections, all data lines and all seven evidence fields. One Markdown alignment marker in the usage table differed. The model reply was **not byte-identical**. Neither lookup produced any workflow run. For exact rendering, use the verified CLI or the optional administrator command. The separate natural-language lookups do not count as execution turns or measurements in the comparison.

## Reading the measurements

- [Native](examples/six-router-native.md) and [Swamp](examples/six-router-swamp.md) show the first retained six-router pair. [JSON](examples/six-router-native.json) shows the fields. The [20-pair table](examples/six-router-comparison.md) leaves missing post-turn audit fields unmeasured. Earlier transcript checks are documented [separately](../322-workflow-pyats/verification.md#chat-accuracy).
- The [new export pair](examples/export-comparison.md) measured 91,722 native and 91,807 Swamp tokens. Both include cached input. Workflow times were 5.283 and 10.253 seconds, respectively. These two turns verify the new format and chat audit. A single pair with different cache conditions cannot establish an engine advantage.
- All examples use aliases and redacted evidence IDs. The underlying private archive contains the original GAIT records. Reports represent completed evaluations. Attempts refused before evaluation appear in GAIT separately.
- The two newly exposed pre-change checks used scripted six-device MCP responses for the ready path. The live stopped lab qualified the readiness guard only. Neither check has new live SSH evidence under these operation names.

## Reproduce

The Linux suites passed 272 tests on Python 3.12 and again on 3.14, plus eight Node tests. The real Swamp CLI passed the extension formatting check, catalog contract tests including both new operation plans, detached evidence tests and six native-versus-Swamp fixture comparisons. The catalog exposed 277 skills, 17 with bindings across sources and 260 pending. Spec, inventory, generation, release and reconciliation checks passed. The skill prompt estimate remains at 117,551 of 122,000 characters. Check coverage by name rather than putting the whole catalog into chat.

Use the [operator commands](../../docs/WORKFLOW-REPORTS.md) on a private host. For repeatability compare identical report and comparison selections at `--workers 1`, `--workers 2` and `--workers 4` within each output format. Keep each campaign on a dedicated version. Test fixtures use isolated temporary histories.

```sh
python3.12 -m unittest discover -s tests/workflow-studio -q
python3.14 -m unittest discover -s tests/workflow-studio -q
node --test extensions/openclaw/studio-receipt/index.test.js
python3.12 -I tests/workflow-studio/test_swamp_catalog.py --swamp
python3.12 -I tests/workflow-studio/test_swamp_evidence.py --swamp
python3.12 -I tests/workflow-studio/compare-composer.py NEW_PRIVATE_DIRECTORY
```

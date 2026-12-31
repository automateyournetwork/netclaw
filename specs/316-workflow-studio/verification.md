# Spec 316 verification

## What was tested

The pilot runs one IPv4 BGP recipe as a single local operator. The native path evaluates four counts in Python. The optional Swamp path runs one reviewed YAML workflow with the same four checks. Both use the same NetClaw collector and comparison code. The CLI and its checks have no model step. Chat invokes a model and tools.

The previous pilot, the replay and the fresh candidate runs below are separate experiments. No credentials, device mappings, trace text, private lab harnesses or deployment-specific IDs are included. The CSV files contain measured counters, timings and quality flags. They allow arithmetic checks without access to the private lab. They cannot independently prove a live device read.

## Candidate checks on Linux

Base `5585f002` (2.2.8). Linux VM, OpenClaw 2026.7.1-2, GAIT MCP, Swamp 20261230.033656.0-sha.fdde27b1. Ran in an isolated checkout. The deployed gateway and CML controller were reused. Tests used a separate directory for the setup examples.

| Check | Result |
|---|---|
| `python3.12 -m unittest discover -s tests/workflow-studio -q` | PASS, 53 tests. Also passed on Python 3.14. |
| `python3 scripts/dev/run-contract-tests.py --suite workflow-studio` | PASS, registered offline shell suite. |
| `python3.12 scripts/dev/run-contract-tests.py --suite reconcile` | PASS. |
| `python -m pytest -q tests/n2n/test_gait_emit.py tests/n2n/test_gait_segments_209.py` | PASS, 16 existing tests in an isolated Python 3.12 environment with protocol dependencies. |
| `python3 scripts/dev/verify-spec-artifacts.py` | PASS. |
| `python3 scripts/dev/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability` | PASS. |
| `python3 scripts/dev/run-contract-tests.py --list` and `--matrix` | PASS, workflow-studio included. |
| `python3 scripts/verify-catalog-coverage.py`, `python3 scripts/verify-inventory-counts.py`, `python3 scripts/dev/check-catalog-metadata.py` | PASS. |
| `python3 scripts/dev/check-skill-limits.py` | PASS with a prompt budget advisory at 96%. |
| `python3 scripts/build-catalog.py --check` and `python3 scripts/dev/prepare-release.py --check` | PASS for the merged catalog and existing 2.2.8 release metadata. No new release cut. |
| [Operator guide](../../docs/WORKFLOW-STUDIO.md) | Direct native demo and fresh Swamp repository setup passed. Both engines created, saved, ran and reran a synthetic workflow. Verified receipts, expected CRITICAL verdict and Swamp history. The account was already authenticated. |
| `python3 -I tests/workflow-studio/compare-engines.py --runtime-home "$OPENCLAW_STATE_DIR" --out NEW_FILE.json` | PASS, all 16 binary combinations of four synthetic counts matched native and the real Swamp CLI. Distinct history entries verified. One healthy, one warning, two incomplete and twelve critical. |

## Original pilot and pre-fix benchmark

The original NetClaw 2.2.7 pilot passed a menu launch, gateway authentication and TUI create/save on the Linux VM. It exercised a synthetic demo and isolated Cisco CML 2.11 IOL XE labs. The six-router chat created both names in one shared turn. The four original direct runs established working baselines. Those operations are outside the measured pairs.

[Original measurements](original.csv) cover 20 matched pairs with 40 fresh OpenClaw conversations, 278 model calls and 240 read-only summary commands. Both engines returned the expected 16 established, unchanged directional peer observations in every run. All 40 Git evaluations and 20 Swamp history entries were checked. Maximum sampled CML CPU was 4.675%. Minimum sampled free memory was 13,229 MiB.

| Original measurement | Native | Swamp |
|---|---:|---:|
| Calls | 143 | 135 |
| Total tokens | 5,036,809 | 4,825,231 |
| Cached input | 4,384,293 | 4,226,870 |
| Uncached input | 621,915 | 569,117 |
| Output including reasoning | 30,601 | 29,244 |
| Mean chat wall time | 86.72 s | 84.04 s |
| Mean workflow time | 25.43 s | 26.40 s |

The original total was 4.20% lower for Swamp. Each engine used fewer tokens in ten pairs. The 95% paired interval for the mean difference (native minus Swamp) was −14,285 to +38,828 tokens. Pair 7 accounted for 92% of the total gap. Removing it reduces the gap to 0.35%. This experiment cannot establish an engine token advantage. Native workflow execution was faster in all 20 original pairs.

### Failures retained in the totals

- Native pair 7 returned the wrong commit in chat. The original importer refused it. The test paused, retained the attempt and reconciled the counters using the exact tool output in that completed turn. No second execution was substituted. The original campaign has 39 Studio usage receipts and one independently counted turn.
- Swamp pair 7 lacked the expected GAIT session tool calls. Both workflow evaluations were committed. The two audit paths are separate.
- Swamp pair 10 omitted the last character of the baseline UUID. The stored baseline was correct.
- Three gateway warnings appeared across the 40 replies. All expected identifiers appeared in 38 replies. The exact requested GAIT line appeared in 35. Differences in Markdown alone can fail the verbatim check.

## Candidate replay

**PASS, 40 of 40.** Replayed the original private traces against verified retained reports on the VM. Each exact tool result matched the Git evaluation. Input, cached input, output, reasoning, total, call count, turn hash and duration matched every independently recorded turn. This read-only replay left the original usage records intact. It does not count as a fresh chat or a new router observation.

## Fresh candidate benchmark

In progress at draft creation. A second 20-pair run uses the same saved definitions, read-only CML scope and alternating engine order. The updated prompt explicitly invokes the candidate via a private timing adapter with `--chat`. This checks the new session code path. It does not test unprompted routing to the skill. Candidate workflow time includes GAIT MCP preflight, recording and log readback. The prompt and timing boundaries differ from the original. Do not pool these campaigns.

## Method and reproducibility

Run `python3 specs/316-workflow-studio/summarize.py` to validate pairing, check token totals and reproduce descriptive intervals from the sanitized files.

- Model was `gpt-5.6-luna` with low reasoning, fresh sessions and provider-controlled caching. Odd pairs start native, even pairs start Swamp. Runs are serial. Live evidence was collected independently for each arm, then compared against expected states and prefix counts. This is a live comparison, not immutable replay.
- A preflight checked controller health, free memory above 6 GiB, CPU below 60%, one-minute load below 3.5 and the approved node bindings. No configuration, external delivery, lab lifecycle operation or timer was part of the workload.
- Each recorded call reconciles its last-usage counters with cumulative provider deltas. Total tokens equal cached input plus uncached input plus output. Reasoning is already in output. The first cached count is the first call of a turn. Counters are not prices.
- Times are milliseconds. Wall time spans CLI start to reply. Workflow, collection and evaluation times overlap. A blank session recording time indicates no separate timing for that phase. Original session evidence represents tool references in a trace. Candidate runner evidence requires the GAIT turn and log readback to complete.
- Identifier presence, exact receipt text, gateway warnings and usage links are separate checks. An ID appearing somewhere in a reply does not certify the surrounding prose. All attempts remain in the main comparison.
- Differences use native minus Swamp. Intervals resample 20 complete pairs 10,000 times with seed 316. They are descriptive given possible dependence across successive requests, uncontrolled cache reuse and tool behavior.

## Limits

No live Hermes chat, static managed pyATS testbed, scheduled dispatch, shared workspace, production rollout, external Swamp extensions or full skill composition was qualified. The separate CML path uses server-side pyATS. No CML MCP or direct router SSH is required. No HUD, browser, Docker, mobile or full repository test matrix was run for this change. The [release and rollback plan](plan.md#release-and-rollback) is pending maintainer review.

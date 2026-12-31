# Spec 316 verification

## What was tested

The pilot runs one IPv4 BGP recipe as a single local operator. The native path evaluates four counts in Python. The optional Swamp path runs one reviewed YAML workflow with the same four checks. Both use the same NetClaw collector and comparison code. The CLI and its checks have no model step. Chat invokes a model and tools.

The previous pilot, the replay and the fresh candidate runs below are separate experiments. No credentials, device mappings, trace text, private lab harnesses or deployment-specific IDs are included. The CSV files contain measured counters, timings and quality flags. They allow arithmetic checks without access to the private lab. They cannot independently prove a live device read.

## Candidate checks on Linux

Base `5585f002` (2.2.8). Linux VM, OpenClaw 2026.7.1-2, GAIT MCP, Swamp 20261230.033656.0-sha.fdde27b1. Ran in an isolated checkout. The deployed gateway and CML controller were reused. Tests used a separate directory for the setup examples.

| Check | Result |
|---|---|
| `python3.12 -m unittest discover -s tests/workflow-studio -q` | PASS on Python 3.12 and 3.14. The initial 53 tests grew to 54 with a regression test for a valid branch in the wrong workspace. |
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

## Hosted CI

GitHub reported **61 passed and 5 failed** on [the initial draft](https://github.com/automateyournetwork/netclaw/actions/runs/52890128282). I compared the failed tests with [the base run at 5585f002](https://github.com/automateyournetwork/netclaw/actions/runs/52852114128). The same five suites failed with the same test names and failure summaries. The new Workflow Studio suite passed. These failures remain open.

| Suite | Failure on both revisions |
|---|---|
| convergence-read | Missing `OLLAMA_API_KEY` in a provisioned member fixture. |
| fastmcp | Two migration cases could not find the install-source helper in their temporary checkout. |
| n2n | Two leader enrollment cases lack a host login policy attribute. A member file count also exceeds the limit. |
| setup-installer | Four interpreter-selection tests found system Python 3.14 before fixture interpreters. |
| unit | Installer component count and environment contracts, Cisco PSIRT scope and a memory-store GAIT test referencing an undefined `_slack_public_guard`. |

The memory-store failure concerns a separate GAIT integration. This pilot changes the workflow event allowlist and Studio session handling. It leaves the memory store, installer selection and unrelated contracts unchanged.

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

[Candidate measurements](candidate.csv) cover 20 complete pairs across 41 chat attempts. The comparison includes all 40 completed turns with 264 model calls and 240 read-only summary commands. One preflight refusal is counted separately below. All 40 reports matched the expected 16 established, unchanged peer observations. Postflight verified both baseline chains, every Git evaluation and usage receipt, all 20 Swamp histories and the 40 stored GAIT session turns against their operation IDs and evaluation commits. Across 42 controller samples, the highest CPU reading was 7.625% and the lowest free memory was 13,226 MiB.

| Matched measurement | Native | Swamp |
|---|---:|---:|
| Calls | 128 | 136 |
| Total tokens | 4,422,134 | 4,735,194 |
| Cached input | 3,960,988 | 4,255,490 |
| Uncached input | 437,854 | 453,734 |
| Output including reasoning | 23,292 | 25,970 |
| Mean chat wall time | 79.88 s | 83.53 s |
| Mean workflow time | 29.03 s | 30.00 s |
| Mean policy evaluation | 0.019 ms | 1,002.115 ms |
| Mean session recording and readback | 2.71 s | 2.65 s |

**No reliable token advantage was established.** Swamp turns used 7.08% more total tokens here. Native used fewer tokens in 14 of 20 pairs. Cached input accounted for 294,502 of the 313,060 extra tokens. The 95% paired interval for mean total tokens (native minus Swamp) spans −33,031 to +1,608 per turn. The runner itself makes no model calls. Native workflow execution was faster in every pair by an average of 0.97 s. Whole-chat wall time favored native in 12 pairs, by 3.65 s on average across all 20.

The candidate used the same saved definitions, alternating engine order and read-only CML scope. The existing OpenClaw gateway retained its installed skill. The test prompt explicitly invoked the candidate checkout through a private timing adapter that called the runner with `--chat`. This exercises the session path for reruns. Automatic routing to a newly installed skill was not tested. Candidate workflow time includes GAIT MCP preflight, recording and log readback. The prompt and timing boundaries differ from the original campaign. Do not pool the two samples.

### Chat accuracy

Every completed reply included the exact evaluation receipt line. Only 38 of 40 included all expected IDs. Swamp pair 9 misstated its baseline and native pair 18 dropped the last character of its baseline. Both stored baselines matched. Swamp replies 5 and 11 gave saved version information in the engine field. Native pair 14 included a gateway warning. The stored reports and Swamp histories retained the correct engines. Use `receipt NAME` for exact identifiers. The runner's GAIT readback was checked separately from agent closeout. A trace search found an additional agent-side `gait_log` reference in 37 of 40 completed turns.

### Unmatched attempt and retry

The first Swamp request in pair 8 stopped at GAIT preflight. While the campaign was running, the reviewer initialized a separate review log on the same VM account. That changed the selected GAIT repository. Studio found a valid branch in the wrong root, recorded a refusal and stopped before any router or Swamp call. There was no report, baseline change or Studio usage receipt. The reviewer restored the lab repository, verified the original branch and explicitly repeated that slot with the same prompt. No other slot was repeated.

[The refused turn](refusal.json) took 52.76 s across six model calls and used 205,337 tokens (198,246 cached input, 6,005 uncached input and 1,086 output). Its tool result, Git refusal and per-call provider deltas were checked independently. A new offline test covers this case. The refusal belongs in the total effort, but has no paired engine execution.

Including the refusal, native used 4,422,134 tokens across 20 attempts and Swamp requests used 4,940,531 across 21. The latter includes 4,453,736 cached input, 459,739 uncached input and 27,056 output tokens. Summed wall times were 1,597.58 s and 1,723.40 s respectively. These totals have different attempt counts.

## Method and reproducibility

Run `python3 specs/316-workflow-studio/summarize.py` to validate pairing, check token totals and reproduce descriptive intervals from the sanitized files.

- Model was `gpt-5.6-luna` with low reasoning, fresh sessions and provider-controlled caching. Odd pairs start native, even pairs start Swamp. Runs are serial. Live evidence was collected independently for each arm, then compared against expected states and prefix counts. This is a live comparison, not immutable replay.
- A preflight checked controller health, free memory above 6 GiB, CPU below 60%, one-minute load below 3.5 and the approved node bindings. No configuration, external delivery, lab lifecycle operation or timer was part of the workload.
- Each recorded call reconciles its last-usage counters with cumulative provider deltas. Total tokens equal cached input plus uncached input plus output. Reasoning is already in output. The first cached count is the first call of a turn. Counters are not prices.
- Times are milliseconds. Wall time spans CLI start to reply. Workflow, collection and evaluation times overlap. A blank session recording time indicates no separate timing for that phase. Original session evidence represents tool references in a trace. Candidate runner evidence requires the GAIT turn and log readback to complete.
- Identifier presence, exact receipt text, gateway warnings and usage links are separate checks. An ID appearing somewhere in a reply does not certify the surrounding prose. Completed turns with reply errors remain in the paired comparison. The unmatched preflight refusal is reported separately and included in the all-attempt totals.
- Differences use native minus Swamp. Intervals resample 20 complete pairs 10,000 times with seed 316. They are descriptive given possible dependence across successive requests, uncontrolled cache reuse and tool behavior.

## Limits

No live Hermes chat, static managed pyATS testbed, scheduled dispatch, shared workspace, production rollout, external Swamp extensions or full skill composition was qualified. The separate CML path uses server-side pyATS. No CML MCP or direct router SSH is required. The lab campaign did not qualify the HUD, browser, Docker, mobile or full repository matrix. The [release and rollback plan](plan.md#release-and-rollback) is pending maintainer review.

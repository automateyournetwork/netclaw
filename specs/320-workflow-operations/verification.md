# Workflow Studio Phase 2D.1 and 2D.2 · 31 December 2026 UTC

[Operator guide](../../docs/WORKFLOW-OPERATIONS.md) · [Offline analysis](compare.py) · [Specification](spec.md)

**Use native by default for this workflow.** Native completed the workflow faster in all 20 matched pairs. Swamp added an average 3.813 seconds (5.4%). Total token usage was 1.13% higher on Swamp, with differences in both directions. This sample does not establish a token advantage for either engine.

[43 attempts](measurements.csv) · [40 chat checks](chat-accuracy.csv) · [Capacity](capacity.csv) · [Swamp totals](swamp-benchmark.json)

## Results per accepted chat run

All 40 accepted runs returned the same normalized report with six unchanged BGP comparisons, zero errors, zero gaps, eight fabric links and seven management links. The 560 measured MCP tool calls comprise 40 subnet calculations, 240 controller reads, 40 pyATS inventories and 240 BGP comparisons. The timing and usage columns below are arithmetic means. Differences are Swamp minus native.

| Metric | Native | Swamp | Difference | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Workflow seconds | 70.640 | 74.453 | +3.813 | +3.274 to +4.380 |
| BGP state step seconds | 65.493 | 65.689 | +0.196 | -0.310 to +0.733 |
| Gateway seconds | 102.865 | 107.383 | +4.518 | +2.764 to +6.265 |
| End-to-end CLI seconds | 106.620 | 111.163 | +4.542 | +2.823 to +6.243 |
| Model turn seconds | 101.938 | 106.408 | +4.470 | +2.708 to +6.222 |
| Model calls | 4.10 | 4.15 | +0.05 | -0.15 to +0.25 |
| Cached input | 109,850.25 | 106,848.80 | -3,001.45 | -17,530.10 to +10,912.98 |
| Uncached input | 16,586.05 | 21,008.50 | +4,422.45 | -3,294.46 to +12,222.23 |
| Output | 1,089.35 | 1,114.45 | +25.10 | -16.80 to +68.45 |
| Reasoning within output | 77.25 | 68.15 | -9.10 | -36.70 to +18.90 |
| Total tokens | 127,525.65 | 128,971.75 | +1,446.10 | -6,914.16 to +9,712.40 |

Native used **2,550,513 tokens**, including 2,197,005 cached inputs, 331,721 uncached inputs and 21,787 outputs. Swamp used **2,579,435 tokens**, including 2,136,976 cached inputs, 420,170 uncached inputs and 22,289 outputs. Cached shares of summed inputs were 86.9% native and 83.6% Swamp. The independent Swamp evidence behavior agreed with the ledger on all selected indexes, workflow time, model calls and token sums.

### Interpretation

- The BGP state step took about 65.5 seconds on either engine. Its paired difference was small. Swamp's additional time includes repository setup, validation, scheduling and history verification. Individual overheads were not separately isolated. The complete gateway turn was faster for native in 18 pairs.
- Swamp used fewer total tokens in 11 pairs. Its uncached input averaged 26.7% higher, yet each engine had lower uncached input in 10 pairs. The paired intervals for token differences span zero. Among 15 pairs with equal model call counts, Swamp averaged 32 fewer total tokens. This subset is descriptive. The full sample includes 82 native and 83 Swamp model calls.
- Average token differences changed sign by execution order. Swamp averaged 7,676 more tokens when native went first and 4,784 fewer when Swamp went first. Repeated context, model polling and shared cache conditions can affect the counters. No billing or per-engine causal claim follows from these measurements.
- Run `python3 specs/320-workflow-operations/compare.py` to recheck the paired ledger, transcription rows, Swamp selections and aggregate totals. Add `--json` for the detailed statistics. The intervals use 10,000 whole-pair bootstrap resamples with Python Random(320) and interpolated 2.5th and 97.5th percentiles of the paired mean. This was a serial experiment on one VM. Shared cache and time dependence limit generalization. The aggregate exports cannot independently authenticate the private GAIT objects or traces.

## Exceptions and chat accuracy

All 43 workflow executions had healthy, matching evidence and GAIT links. Forty-one had verifiable usage. In pair 6 the original native turn timed out at the gateway after execution. Both that attempt and its valid Swamp counterpart were excluded. In pair 16 the first Swamp turn timed out before a native counterpart was launched. Each timeout produced one verified report. Neither had one complete model turn with its original receipt. Both missing usage values remain blank, and each pair was repeated from the beginning in its original order. The 41 known turns used 5,253,313 tokens including the excluded Swamp counterpart. Only the 40 accepted turns enter the comparison.

The final prose and tool receipts were checked separately. All 40 accepted replies preserved the status, values, alert and gap lines, step outcomes, workflow time, run ID and GAIT receipt line. All 20 Swamp run IDs were present. Only **12 of 40** replies reproduced the entire output verbatim. The baseline digest appeared exactly in 13 replies and the report digest in 39. Refer to the original stored receipt for exact hashes. The audit checks presence of expected text and does not rule out additional text. The separate Swamp baseline capture reply also differed from its stored output.

## Feature qualification

- A separate natural-language OpenClaw request using Workflow Ops created an unsaved Swamp draft with the same five skills, inputs, readiness condition and scope as the timed workflow. The returned review code matched the stored draft. No command or script was provided in that prompt. The 40 benchmark turns used the more controlled adapter described below.
- A separate local IPv6 workflow was drafted, saved, run on native and rerun on Swamp through chat. Both returned the same /64 result with one calculator MCP call and no router dependence. These single checks took 2.198 and 5.182 workflow seconds respectively and are excluded from the paired means. The bounded calculator also passed six real IPv4 and IPv6 edge cases including /0, /31, /32, /127 and /128.
- The matching checkout was frozen at `5c0a16fc` on `320-workflow-operations`, based on `271372f1`. The native and Swamp snapshot captures preceded the final admission check for a matching GAIT capture receipt. That check was in place before timing. The same runtime file hashes were confirmed on the VM before and after the batch.
- On Linux, 172 offline tests passed under both Python 3.12 and 3.14. The two optional Swamp CLI suites, extension formatting, six synthetic parity scenarios, repository spec, inventory, catalog and release checks, Studio and reconciliation suites passed. One early CLI test incorrectly expected the legacy advice binding on the new source. The corrected test explicitly checks every source's bindings. A retained Phase 2C receipt verified successfully. No synthetic evidence entered these measurements.
- The catalog contains 277 skills. Eleven have at least one executable operation across all profiles. The new ops source has 13 operations on ten skills. The remaining 266 skills are draft-only. These counts do not imply full support for every action in a bound skill.

## Environment and method

- The Linux operator VM runs OpenClaw 2026.7.1-2 with gpt-5.6-luna, low thinking, and Swamp 20261230.033656.0-sha.fdde27b1. The local extension is @calcuttin/netclaw 2026.12.31.4. Native uses the same reviewed operations without a Swamp process.
- The managed CML 2.11 copy contains two spines, four leaves, eight fabric links, an unmanaged management switch and a System Bridge. The six IOL XE nodes are virtual routers. Their SSH management interfaces use DHCP, a management VRF, VM-only ingress and VTY filters, pinned host keys and a separate privilege-2 user. No physical router validation is claimed. The original topology stayed stopped.
- Controller checks succeeded with the managed copy stopped. Both engines reported zero booted routers, eight fabric links and seven management links, marked the report INCOMPLETE and skipped capture with zero pyATS calls. Only the lab operator harness controlled power. After startup, console checks confirmed the six existing ACLs and leases. An independent pyATS management read verified all six interfaces.
- OpenClaw drafted, reviewed and saved separate native and Swamp snapshot workflows. Both captured all six devices with 16 expected peer observations. Studio kept the private snapshots outside Git. Independent pyATS summaries before and after measurement confirmed the expected established states and prefix counts. The comparison measures the upstream learned BGP state relative to the fixed native capture. It does not repeat an independent peer summary on every turn.
- The timed workflow is a single saved version with a fabric /30 calculation, controller capacity, status, topology, conditional BGP comparison against the same immutable reference and a private report. One IPv4 calculator tool, six scoped CML MCP calls, one pyATS inventory and six pyATS comparisons account for 14 MCP calls per execution. Direct API identity and resource preflights plus protocol discovery are separate. Both engines use the same adapters. No fixtures or console fallback in the timed workflow.
- Each arm uses a fresh OpenClaw session, a single-use adapter for an explicit saved workflow, and a wait loop that collects the final tool output. Native runs first in odd pairs. Swamp runs first in even pairs. Actions run serially. This measures controlled chat execution. Unrestricted natural-language routing, Hermes, cron scheduling, delivery, device writes and production readiness are outside this test.
- The verifier checks version, baseline, normalized result, step states, provider counts, evaluation receipt and workspace GAIT turn. Swamp also requires the independent run history and workflow-plus-behavior hash. Exact resource samples may change. Their eligibility verdict participates in result parity.
- Workflow time includes step audit, provider startup, collection and orchestration, including Swamp setup and validation. It ends before the final evaluation. Gateway duration, Codex turn duration and outer CLI wall time overlap. Never add those timers. Counter deltas cover the completed model turn with exactly one original tool report and GAIT receipt. Cached input is a subset of input. Output includes reasoning. Missing usage stays unknown. The measured unit is a chat rerun, excluding authoring, snapshots and separate qualification checks.
- The timed campaign spanned 16:22:30 through 17:48:22 UTC including interruptions. Across 44 admission samples the CML host had at least 13,194 MiB free, peak sampled CPU of 8.925% and peak one-minute load of 1.270. The Linux VM retained at least 10,030 MiB of disk headroom. The managed lab was stopped without wiping after the final independent check. All eight managed objects and the original six routers were confirmed stopped.

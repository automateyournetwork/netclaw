# Phase 2D.4 · Six-router pyATS comparison · 31 December 2026 UTC

[User guide](../../docs/WORKFLOW-PYATS-FLEET.md) · [Measurements](measurements.csv) · [Transcript checks](chat-accuracy.csv) · [Swamp totals](swamp-benchmark.json) · [Capacity](capacity.csv) · [Separate resource checks](qualification.csv)

**Keep native as the default for this report.** It finished the workflow faster in every pair. Swamp added 3.364 seconds per workflow on average and provided independent job history. The total token difference was 0.04%. Swamp averaged 26.8% fewer uncached inputs in this sample, but the paired interval includes zero. No repeatable token or billing advantage was established.

## Per accepted chat run

Means over 20 runs per engine. Differences are Swamp minus native. The 95% intervals resample the 20 complete pairs with replacement 10,000 times using seed 322. Timers overlap. Do not add them.

| Measure | Native | Swamp | Difference | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Cached input | 91,921.95 | 96,354.65 | +4,432.70 | -6,755.87 to +16,128.41 |
| Uncached input | 16,432.65 | 12,024.50 | -4,408.15 | -12,504.13 to +3,860.29 |
| Output including reasoning | 713.00 | 734.75 | +21.75 | -32.05 to +69.90 |
| Total tokens | 109,067.60 | 109,113.90 | +46.30 | -8,430.22 to +8,469.99 |
| Model calls | 3.50 | 3.50 | 0.00 | -0.25 to +0.25 |
| Workflow seconds | 15.412 | 18.777 | +3.364 | +2.922 to +3.842 |
| pyATS MCP call seconds | 11.286 | 11.478 | +0.192 | -0.168 to +0.578 |
| Model turn seconds | 41.337 | 45.365 | +4.029 | +2.071 to +5.828 |
| Gateway seconds | 42.284 | 46.395 | +4.110 | +2.160 to +5.903 |
| End-to-end seconds | 46.146 | 50.352 | +4.205 | +2.303 to +5.955 |

Native consumed 2,181,352 tokens, including 1,838,439 cached inputs, 328,653 uncached inputs and 14,260 outputs. Swamp consumed 2,182,278, including 1,927,093 cached inputs, 240,490 uncached inputs and 14,695 outputs. Cached shares of input were 84.83% and 88.91%. Swamp used 88,163 fewer uncached inputs and 88,654 more cached inputs. Output was 435 higher. The net difference was 926 tokens.

Swamp used fewer total tokens in 6 of 20 pairs and fewer uncached inputs in 12. It averaged 3,376.2 more total tokens when native ran first and 3,283.6 fewer when Swamp ran first. In the 14 pairs with equal model-call counts it averaged 133 more total tokens and 618.9 fewer uncached inputs. These are sensitivity checks. One VM, a shared prompt cache, tool polling and varying response lengths limit generalization.

Native completed the workflow first in all 20 pairs and finished end to end first in 17. Workflow time includes provider startup, collection, step logging and orchestration up to the final report. Swamp includes local repository setup, validation, scheduling and history checks. Tool timing covers the individual MCP calls. The outer timer also includes starting the CLI, model interaction, final receipt verification and usage reconciliation. This experiment does not isolate each source of overhead.

## Chat accuracy

| Check | Native | Swamp |
| --- | ---: | ---: |
| Complete model response reproduced the compact tool text | 19/20 | 19/20 |
| First six lines in order, including verdict, engine, values, alerts, steps and timer | 20/20 | 20/20 |
| All expected identifiers present somewhere in reply | 19/20 | 20/20 |
| Original GAIT receipt line exactly reproduced | 19/20 | 19/20 |
| Verified full receipt returned by relay | 20/20 | 20/20 |

The comparison trims outer whitespace and allows a single plain or text code fence. In pair 1 the native model reply inserted a hexadecimal character into the GAIT commit. In pair 18 the Swamp reply changed the operation UUID repeated on the last line. The correct UUID was present in the header, so a presence test alone missed the mistake. Each Swamp reply also includes a separate Swamp run ID. All 20 preserved that ID. Raw model errors stayed in the sample.

All 40 attempted timed runs produced a verified receipt and complete token evidence. Verification is an admission requirement. No timed execution was excluded, replaced or repeated. The local relay reconstructs the full report from the original saved definition and GAIT evaluation. That path protects users from a transcription error. It cannot make raw chat prose authoritative. The [earlier experiment](../320-workflow-operations/verification.md) used a different workload and longer response format. These rates cannot isolate the effect of the new presentation.

## What ran

- Separate Linux checkout with OpenClaw 2026.7.1-2, gpt-5.6-luna at low thinking, Swamp 20261230.033656.0-sha.fdde27b1 and local @calcuttin/netclaw 2026.12.31.6. The runtime file hashes matched before and after timing. The active gateway was unchanged. The separate Workflow Fleet skill targets this checkout.
- OpenClaw drafted and saved two reviewed definitions using explicit Composer commands and verified review codes. The measured definition used the ops source, one CML status step, two guarded fleet reads and a private report. The benchmark used the exact saved version in 40 fresh OpenClaw sessions through the single-use chat relay. This is controlled chat execution. The sample excludes natural-language routing, authoring, separate resource qualification and scheduled delivery.
- The managed CML lab contained two spine and four leaf IOL XE virtual routers. Direct SSH used approved management interfaces, existing restricted accounts and pinned host keys. Each accepted execution checked lab readiness, ran `show ip bgp summary` and `show version` and returned HEALTHY with 16 established peer observations, no zeros, down peers or gaps, six IOL images and one IOS release. Each engine returned the same normalized result in all 20 pairs.
- Each timed run made two CML MCP calls and two pyATS inventories followed by two multi-device reads, one per command. Two six-device budgeted batches account for 12 router reads per run. The accepted sample represents 240 MCP calls and 480 underlying SSH reads. The direct controller preflights and MCP schema discovery are separate. Two concurrent workers at most were allowed per command. The engine runs were serial. Native ran first in odd pairs and Swamp in even pairs.
- Native collected BGP first in every pair. Swamp collected image inventory first. Both jobs depend on CML status, and neither depends on the other. The initial verifier assumed BGP first and stopped after the first Swamp run. We corrected it to validate both legal orders, exact commands, job status, provider counts and report parity. The original signed result passed without another run. No workflow or provider code changed.
- The resource workflow ran once on each engine before timing. Both showed 0% maximum five-minute CPU and 19% maximum processor pool utilization. Native took 22.761 workflow seconds and Swamp 24.793. These changing observations are separate from the stable timing workload. The image and utilization operations make no claim about licensing, upgrade suitability or physical sensors.
- The initial fleet BGP probe during startup saw 16 peers before all prefix counts matched. A separate serial pyATS check confirmed the entire expected map before timing and again after the last pair. Eight observations had one prefix and eight had four. The timed operation checks current aggregate counts. It has no previous-run baseline.
- Timing ran from 18:46:23 to 19:19:15 UTC. The 44 admission and final samples across the two workflows showed at least 13,199 MiB free on CML, peak sampled CPU of 8.60%, peak one-minute load of 1.692 and at least 9,026 MiB of disk space on the Linux VM. The managed copy was stopped without wiping after the final check. Its eight objects and the original lab's six routers were verified stopped.

## Recheck the evidence

Run `python3 -I specs/322-workflow-pyats/compare.py` from the checkout for the tables or add `--json`. Run `python3 -I specs/322-workflow-pyats/test_compare.py` for five synthetic ledger checks. The independent Swamp behavior matched every selected index, engine order, summed workflow duration, call count and token category. The analysis script checks these exports and the per-turn accuracy ledger. Raw chat, credentials, private identifiers, device output and GAIT objects stay on the VM.

The lab verifier checked one new execution per request, pinned version and scope, exactly one matching complete usage trace, the GAIT evaluation and usage commits and the workspace turn. Swamp history and artifact hashes were verified separately. Original model messages were rechecked using the recorded turn identity. Cached input counts once and reasoning is part of output.

On Linux, 233 Studio tests passed on Python 3.12 and again on 3.14, along with six Node plugin tests, both real Swamp CLI suites, extension formatting, six isolated parity scenarios and repository catalog, spec, reconciliation and release checks. Synthetic test results are excluded from the live comparison. The catalog now exposes 18 ops operations across 15 skills, 16 bound skills across all profiles and 261 draft-only skills. Earlier ops versions require fresh review on this checkout because the source pins changed.

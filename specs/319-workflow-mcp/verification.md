# Phase 2C qualification · 31 December 2026 UTC

**All 20 pairs matched the expected BGP observations. Native finished the workflow faster in every pair.** Swamp used less uncached input and more total tokens on average. Neither token difference was conclusive. These results support a single-operator proof of concept on live virtual routers.

[Operator guide](../../docs/WORKFLOW-MCP.md) · [44 attempts](measurements.csv) · [Capacity samples](capacity.csv) · [Swamp totals](swamp-benchmark.json) · [Separate expanded graph](extra-live.json)

## Results per accepted chat turn

| Metric | Native | Swamp | Swamp minus native | Paired 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Workflow seconds | 24.995 | 28.512 | +3.517 | +2.931 to +4.093 |
| Gateway seconds | 49.096 | 53.392 | +4.297 | +2.093 to +6.431 |
| Model calls | 3.15 | 3.30 | +0.15 | −0.15 to +0.45 |
| Cached input | 78,431.95 | 87,588.20 | +9,156.25 | −3,161 to +21,794 |
| Uncached input | 18,725.75 | 13,658.65 | −5,067.10 | −12,118 to +2,405 |
| Output | 661.65 | 720.25 | +58.60 | +3 to +115 |
| Total | 97,819.35 | 101,967.10 | +4,147.75 | −6,328 to +14,283 |

The 40 selected turns consumed 1,956,387 native tokens and 2,039,342 Swamp tokens. Cached shares of summed input were 80.7% and 86.5%. The observed Swamp changes were −27.06% uncached input, +4.24% total and +14.07% workflow time. The steps themselves are deterministic. Model requests, repeated context, cache reuse and tool polling affect the full chat turn. No price inference or whole-project usage estimate.

The 18 pairs with the explicit wait loop averaged 1,172.61 more tokens for Swamp. The 11 pairs with equal call counts averaged 52.18 more. Call counts were observed after execution. This subset is descriptive. Intervals use 10,000 whole-pair resamples with Python's Random(319). The endpoints are interpolated 2.5th and 97.5th percentiles of mean paired differences. Shared cache, background work in a separate checkout on the same VM and serial dependence limit generalization.

## Execution and controls

- The measured checkout was frozen at `c222c6d0`, based on `34dc1055`. Linux used OpenClaw 2026.7.1-2 with gpt-5.6-luna, low thinking, and Swamp 20261230.033656.0-sha.fdde27b1. The [local package](../../extensions/swamp/netclaw/README.md) ran every graph step through the same checked dispatcher as native. The community CML and IOS switch extensions were not used.
- The original stopped topology lacked free spine ports. We created a separate managed copy on CML 2.11 with two spines, four leaves, eight fabric links, an unmanaged switch and a System Bridge. Each router used Ethernet1/0, a management VRF, DHCP, a pinned SSH key and a separate privilege-2 login. Interface and VTY filters restrict inbound SSH to the Linux VM. The original six routers remained stopped.
- Selected upstream [CML and pyATS MCP tools](research.md) ran as separate stdio servers in isolated Python 3.12 environments. Controller certificate and capacity checks used additional API GETs. Every measured execution used one CML node query, two pyATS inventories and twelve Genie-parsed show calls over direct SSH. The 40 accepted runs accounted for 600 MCP calls, including 480 show calls. No fixture or console substitution.
- Chat drafted and saved `maple-fabric v1`. An initial draft lacking the unused threshold was refused. The accepted draft, save and one direct native baseline run are outside the comparison. A single-use adapter called the Studio chat execution path in each fresh OpenClaw session. This was a controlled saved-workflow test with an explicit command. It did not measure unrestricted natural language intent routing, TUI launch, scheduling or Hermes.
- Odd pairs ran native first, even pairs Swamp first. Each report matched the saved definition, six booted routers, six up/up management ports at the bound addresses, and the expected 16 established peers. Each spine received one prefix per leaf neighbor. Each leaf received four per spine neighbor. The verifier checked normalized observations, step outcomes, report contents, baseline chain and both GAIT layers. For Swamp it verified the external history and artifact hash, including the skipped conditional explanation.
- Workflow timing includes step audit, provider startup and collection, and Swamp setup, validation and history where applicable. It excludes the final receipt. Chat time uses gateway duration. The CSV records model turn and outer CLI wall time separately. These are overlapping timers. Counters come from completed Codex turn deltas containing exactly one tool report and the original GAIT receipt. Uncached input is inclusive input less cached input. Output includes reasoning. A final request counter or context gauge cannot substitute for the turn.
- Across 45 admission samples, minimum free CML memory was 13,224 MiB, peak sampled CPU 9.075% and peak load 0.813. Agent VM disk headroom reached 1,005 MiB at the last sample. The Linux root volume grew online from about 15 GiB to 25 GiB after all matched measurements. The original virtual disk stayed at 32 GiB.

## Exceptions and audit

All 44 attempted workflows completed with healthy evidence and verified evaluation and session links. Forty-two had a matching usage receipt. Pair 03’s first two Swamp turns lacked the complete tool output in their trace after an asynchronous shell return. We retained the two unknown measurements as blanks, excluded their two native counterparts and repeated the entire pair. The accepted third attempt and pairs 04–20 explicitly waited for the process on both sides. The initial verifier used the wrong GAIT path on the first native turn. We corrected the verifier and checked the existing receipt without rerunning that turn.

38 of the 40 selected model replies copied the full receipt. Native 15 changed a character of the baseline UUID. Native 19 copied the operation ID correctly in the heading and changed its last three characters on the GAIT line. Both original tool outputs were intact. Eligibility uses verified source evidence. The CSV separates exact reply, baseline, final line and presence of identifiers anywhere in the response. Retrieve the original with `compose receipt maple-fabric` and an optional Studio run UUID.

## Expanded build, separate qualification

Build `a28d050e` adds four optional read operations and Swamp planning and batch evidence review. The discovery catalog covers 277 skills. Six skill IDs have reviewed bindings and 271 remain draft-only. Unbound delivery was rejected with no plan tokens. A Swamp-generated plan for `maple-health v1` was reviewed, saved and run via the Linux Studio CLI with both engines. Each run made 43 MCP calls including 36 parsed show reads. Both measured 0% highest five-minute CPU, 20% highest processor pool memory, 16 directed CDP entries and one IOS release. The intentionally low 1% threshold triggered the expected WARNING and all ten steps including advice. Peers and results matched. Times of 83.538 s and 85.932 s are outside the benchmark. Disk expansion overlapped this supplementary check.

Swamp's `benchmark` behavior reproduced every sum from the independent selection of 20 pairs. The private snapshot contained 45 reports. Skip the baseline at index 1 and excluded attempts at 6–9. An explicit fresh OpenClaw `workflow-lab` request loaded the added lab skill and returned the correct saved definition and GAIT commit with no device run. The default pilot remains separate. All six managed routers passed running and startup configuration checks. We stopped the copy without wiping it, verified all eight elements stopped and measured 14,456 MiB free. Recheck DHCP and host keys at restart. Cold-start persistence was not exercised.

Linux passed 124 offline tests on each of Python 3.12.16 and 3.14.4, six native/Swamp fixture pairs, real CLI catalog, planning and evidence controls, extension formatting, spec checks, release consistency, catalog and both workflow-studio and reconcile contract suites. The measured revision passed 108 offline tests per Python version. No hosted CI, physical chassis, production deployment, live BGP impairment, multi-user controls, registry push or external delivery was tested.

## Recalculate

```sh
python3 -I tests/workflow-studio/verify-mcp-pairs.py
```

The checker validates alternating order, selection, provider counts, evidence consistency and arithmetic. The CSV SHA-256 is `0734d59adc20f3068ea126167ba38be7bb588e461cec15792195460f649946d8`. Private reports, traces and GAIT repositories remain on the operator host. A public ledger cannot independently authenticate those records.

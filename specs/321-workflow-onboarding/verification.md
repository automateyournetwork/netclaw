# Phase 2D.3 validation · 31 December 2026 UTC

[Operator guide](../../docs/WORKFLOW-ONBOARDING.md) · [Replay ledger](receipt-replay.csv) · [Swamp comparison](analysis-pair.json) · [Local evidence checks](verify.py)

**Use the verified receipt for exact text.** Both new chat runs produced matching results and exact relay output. The model dropped one character from the Swamp evaluation commit. The relay recovered the correct commit directly from the verified record. Model transcription remains fallible.

## Three separate checks

| Check | Result | What was exercised |
| --- | --- | --- |
| Earlier six-router runs | 40/40 exact lookups and 40/40 exact handler responses | Retained tool output, saved versions and GAIT evaluations for 20 previously accepted pairs |
| Fresh OpenClaw chat | 2/2 exact relay responses, 1/2 exact model replies | One native run, then a Swamp rerun of the same new saved analysis workflow |
| Optional slash command | Authorized response exact, unscoped request denied | Actual OpenClaw loopback gateway with a disposable profile, a synthetic local report and its real temporary GAIT evaluation |

### Replay method

The [earlier campaign](../320-workflow-operations/verification.md) had 12 verbatim model replies among 40 accepted chat runs. For every accepted ledger entry the replay found the original run, verified its definition, checked the GAIT evaluation, identified one completed trace matching the recorded counters and compared the original tool output with the new lookup. The comparison strips transport whitespace at the end. The handler check used a test command registration context and the real Python lookup. It stripped the expected surrounding code fence. The original model replies and measurements are unchanged. No model or router calls were needed for this replay.

The additional loopback test loaded the actual plugin with OpenClaw 2026.7.1-2. A gateway call without administrator scope was refused. An authorized SDK client sent the slash command via `chat.send` and retrieved the exact fenced result via `chat.history`. The disposable gateway was stopped. The active gateway's plugin settings were left unchanged.

### New chat and provider results

OpenClaw used gpt-5.6-luna with low thinking on the Linux lab VM. The first natural-language draft contained exactly the two requested operations and a report. The initial approval went to the older fixed-recipe `save` command. The composition remained a draft. An explicit `--chat compose save` with the approved code succeeded. The skill now distinguishes these commands, and the older parser points a missing recipe name at the matching composition. A second natural-language draft and approval under a fresh name succeeded without an embedded shell command. That second version was never run.

The first saved version ran through one-time OpenClaw requests with explicit version, engine and source. Both returned HEALTHY, identical normalized results, no device reads and three real MCP calls each. The approved input was a private copy of the 43-row, 31-column [sanitized prior trial ledger](../320-workflow-operations/measurements.csv). The isolated result service reported defaults of 15,000 inline characters, 500 records per page and 2,000,000 records per scan. No retained operator results were queried. The providers were `analysis-mcp` and `result-analysis-mcp`. This exercise did not start CML or use pyATS. The previous six-router test involved virtual IOL XE routers.

| Per run | Native | Swamp |
| --- | ---: | ---: |
| Cached input | 90,531 | 90,527 |
| Uncached input | 1,022 | 1,059 |
| Output including reasoning | 622 | 664 |
| Total | 92,175 | 92,250 |
| Model calls | 3 | 3 |
| Model turn seconds | 30.888 | 33.108 |
| Workflow seconds | 5.362130 | 8.620592 |
| Compact model reply exact | Yes | No |
| Verified output exact | Yes | Yes |

The compact text preserves the verdict, values, step status and run reference. Full output includes the aggregate digest and provider timings. A fresh request digest covered by GAIT prevents a previous receipt for the same version and engine from satisfying a new request. The relay checks the original definition and evaluation and returns the stored result independently of the generated reply. It cannot correct unchecked prose in another client.

The local `@calcuttin/netclaw` extension at 2026.12.31.5 validated the [paired export](analysis-pair.json) for the two evaluated reports, including their GAIT-linked usage. The measured unit is the whole completed model turn with a single original tool result. Authoring, lookup and replay costs are excluded. Timers overlap. Native ran first. Swamp used 75 more total tokens and took 3.258462 more workflow seconds in this one pair. **One pair cannot establish an efficiency difference.**

## Coverage and limits

- Both planners found 277 skills, including 13 with at least one binding across all profiles. The ops source supports 15 operations on 12 skills. Two new operations cover only aggregate export counts and isolated service defaults. No query language, open-ended tool execution or arbitrary command dispatch was added.
- The queue contains 264 disabled proposals. Offline tests rejected every pending skill in both engine selections before provider access, a total of 528 rejection cases. The 183 single-server, 25 multiple-server, 29 component-only, 24 external and 3 local classifications are disjoint. The 133 provider groups overlap. Each requires validation on a compatible target.
- Repeated discovery and review succeeded against both bundled provider inventories. The real Swamp catalog and evidence CLI suites passed. Evidence controls in those suites are synthetic. Six separate synthetic Composer cases matched between engines. Extension formatting and six Node plugin tests passed.
- The final Linux run passed 211 Studio tests on each of Python 3.12 and 3.14. The repository checks for spec artifacts, MCP reconciliation, catalog coverage and regeneration, metadata, inventory, release readiness, contract suite registration and the Studio and reconciliation suites passed. The skill prompt limit check passed at 96% utilization.
- Registry implementation pins changed. Earlier ops definitions need fresh review to run on this checkout. Their original receipts remain available. The isolated Linux checkout and its separate chat skill preserve the prior pilot. No registry publishing, shared installation rollout or live gateway configuration change was performed.
- Run `python3 -I specs/321-workflow-onboarding/verify.py` to check the sanitized ledger against the previous accuracy exhibit and recompute the token sums and timer differences. The public exhibits cannot authenticate private traces or GAIT objects by themselves.

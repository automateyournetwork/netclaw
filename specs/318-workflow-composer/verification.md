# Workflow Studio Composer validation · 31 December 2026 UTC

**Both engines produced identical healthy results on the six-router Cisco Modeling Labs fabric.** This qualifies the single-operator proof of concept for review. It does not establish comparative token efficiency or production readiness.

[How to run it](../../docs/WORKFLOW-COMPOSER.md) · [Measured runs in CSV](measurements.csv) · [Local Swamp behavior](../../extensions/swamp/netclaw/README.md)

## What ran

The separate Linux checkout was based on the 316 pilot at `1b8ce18a`. OpenClaw gateway chat used distinct session keys, the main agent, `gpt-5.6-luna` at low thinking and explicit instructions to use this checkout's skill and `--chat compose` runner. The installed pilot was left in place. These tests exercised real chat, tool calls, persistence across conversations and GAIT. Automatic skill selection, the TUI menu, Hermes and scheduled runs were outside this test. No extension was published.

Two user-defined graphs were drafted, reviewed, saved as v1 and run from separate turns. Both default to native. Each read feeds the assessment independently. The lab serializes the work.

| Saved graph | Independent reads | Join and output |
| --- | --- | --- |
| edge-dawn | Synthetic IPv4 BGP and five-minute CPU | Assess with CPU > 75%, private report, troubleshooting on alerts |
| fabric-sun | CML node readiness and real IPv4 BGP | Assess against the eligible baseline, private report, troubleshooting on alerts |

Native walks the validated graph and dispatches operations directly. Swamp `20261230.033656.0-sha.fdde27b1` used the local `@calcuttin/netclaw` behavior, one job per step. Swamp controlled dependencies and the conditional skip. The common dispatcher owned all actual reads. The CML API supplied node status and the controller's server-side pyATS console executed only `show ip bgp summary`. No CML MCP, separate pyATS MCP, community CML or IOS extension was used as the collector. Workspace session audit used GAIT MCP.

## Live CML evidence

The existing two-spine, four-leaf IOL XE lab was stopped before testing. The controller was healthy with 14,502 MiB free and zero running nodes. The operator test harness checked the lab and six node identities, started only that topology and verified boot. Composer checked identity, boot state, controller health and capacity before the read operations. The only lifecycle actions were outside the workflow. After testing, the harness stopped the lab without wiping it, verified six stopped nodes and measured 14,471 MiB free.

| Attempt in order | Result | Observations | Baseline used | Workflow | Chat |
| --- | --- | --- | --- | ---: | ---: |
| Native 1 | INCOMPLETE | 14 established, one router unknown | None | 25.692 s | 82.264 s |
| Swamp | HEALTHY | 16 established | None | 27.989 s | 85.812 s |
| Native 2 | HEALTHY | 16 established | Swamp's complete run | 25.745 s | 85.843 s |

The first read lacked usable evidence for LEAF4 even though all six nodes reported booted. The cause is unresolved. The run was retained and excluded from baseline selection. An unavailable baseline cannot detect missing peers. Independent verification used the known eight links in both directions, with one received prefix per spine-side neighbor and four per leaf-side neighbor. Both healthy runs matched the expected peers and counts, each other’s normalized observations, definition and full result digest (prefix `b36fe5d18e`). Neither had alerts or gaps. Swamp history confirmed four successful steps and the explanation skipped by its guard. Its generated workflow contained no device addresses or aliases.

## Full-turn counters

| Source | Engine | Calls | Cached input | Uncached input | Output | Total | Workflow ms | Chat ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Down | Native | 6 | 187,398 | 32,962 | 1,282 | 221,642 | 180.876 | 55,619 |
| Down | Swamp | 5 | 146,269 | 30,976 | 1,351 | 178,596 | 3,243.895 | 53,437 |
| Healthy | Swamp | 4 | 171,039 | 8,453 | 816 | 180,308 | 3,347.094 | 43,550 |
| Healthy | Native | 6 | 172,433 | 41,570 | 1,403 | 215,406 | 153.259 | 54,547 |
| CML incomplete | Native | 7 | 218,912 | 31,717 | 1,392 | 252,021 | 25,692.333 | 82,264 |
| CML healthy | Swamp | 8 | 290,911 | 41,113 | 1,459 | 333,483 | 27,988.730 | 85,812 |
| CML healthy | Native | 7 | 209,317 | 42,269 | 1,625 | 253,211 | 25,744.700 | 85,843 |

Each row maps to one verified Studio run, one linked workspace GAIT turn and one reconciled Codex trace containing the tool receipt. The operator importer records actual inclusive input less cached input as uncached. Total includes both input classes and output. Workflow time includes step audit and, on Swamp, fresh repository setup, validation and history checks. It excludes final receipt processing. Chat time is the gateway's `meta.durationMs`. The graph and advice use no model. Chat counters cover the entire execution turn including agent planning and tool handling. They exclude separate authoring, saving and refused turns, and are not a total project cost.

The healthy CML Swamp turn used 1,156 fewer uncached input tokens and 80,272 more total tokens. It took 2.244 seconds longer inside the workflow. Cache warmth, call counts, live state and baseline availability varied. This is one complete live comparison, not a 20-pair experiment. The earlier assertion-only pilot measurements cannot be pooled with composer runs.

## Failures, controls and scope

- Of 13 chat turns, four drafted or saved successfully, seven produced the reports above and two were refused. One draft used an alternate threshold separator. The parser now tests both forms. One healthy invocation omitted `compose`. The original recipe refused it. The skill and error guidance were clarified and a fresh chat turn succeeded. One draft response drew the two reads in sequence. The saved graph and Swamp dependencies had the correct join.
- Six of seven report replies reproduced the rendered receipt exactly. The synthetic Swamp down reply omitted the last character of a 40-character Git ID. The stored tool output, Git record, linked session and usage receipt all verified. Use `compose receipt` for identifiers. No raw traces, credentials, device addresses or session IDs are included here.
- An early direct Swamp smoke test mixed CLI diagnostic output with JSON. The runner now keeps stderr separate. The final direct comparison checked six native/Swamp pairs with matching definitions, result digests and step outcomes. Healthy skipped advice, down and missing were critical, busy was a warning, gap was incomplete and skipped advice, and a second memory-only graph exceeded 60%. A separate process with no Swamp on PATH refused Swamp before dispatch, recorded no successful run and executed native.
- The Linux suite ran 74 tests on each of Python 3.12 and 3.14, including catalog selection, revision checks, legacy receipts, stale bindings, invalid graphs, duplicate dispatch, guard history, source separation, baseline behavior and capacity rejection. Spec, catalog, release consistency, six reconciliation surfaces, workflow-studio and reconcile contract checks ran locally on Linux. The skill prompt budget remains at about 96%. Hosted CI was not run.
- After chat testing, skill wording, behavior description and its corresponding hash pin were updated to describe CML explicitly. The final check used the updated files for the formatter, offline tests and six direct engine comparisons. Live chat was not repeated for these wording edits.
- All 277 catalog skills can appear in a draft. Execution covers only reviewed operations in the [guide](../../docs/WORKFLOW-COMPOSER.md). CPU and memory use fixtures. The local worker shares an OS account with Studio. There is no separate security sandbox, generic skill interpreter, metered explanation model, external delivery or live mutation support. Broader rollout requires stronger isolation and additional operation bindings.

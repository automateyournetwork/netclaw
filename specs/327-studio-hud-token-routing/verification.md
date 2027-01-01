# Phase 3A and 3C qualification

The feature was exercised on Linux from an isolated checkout based on `fc2828e0`. OpenClaw 2026.7.1-2 used a separate loopback gateway, a private copy of the approved Composer library and independent GAIT repositories. The temporary gateway had cron disabled. Production schedules and their approval records stayed in the original home. The HUD and its API were exercised against the isolated evidence.

## Public review evidence

The [40-run HUD screenshot](evidence/pairs.png) shows the fresh direct pairs. The [token usage screenshot](evidence/usage.png) shows a different historical page, with seven measured and thirteen direct runs per engine. Only the aggregate part of that page is shown to keep private run identifiers out of the capture. Neither screenshot measures the external model pilot.

The [run ledger](evidence/live.csv) lists 40 direct executions (`phrase`) followed by five blocks of three pilot executions (`step` and `extract`). The `pair` number starts again at one for the pilot. In the direct rows, blank token counters mean there was no model turn. In the pilot, zero cached tokens is a measured value. The [decision ledger](evidence/model-calls.csv) includes the 30 pilot decisions and six successful offline replay decisions. Replay labels are excluded from live results.

Run `python3 specs/327-studio-hud-token-routing/evidence/check.py` from the repository root to check the row counts, pairing, timings and token arithmetic offline. Private identifiers, credentials, device responses, transcripts and GAIT stores are excluded. The checker reconciles the published observations. Only the lab harness verified the original receipts and transcripts.

## Linux regression results

| Check | Result |
|---|---|
| OpenClaw plugin | 20 passed, including explicit phrase, privilege, opt-in, malformed input, overlapping direct run and mismatched report checks |
| Workflow Studio | 322 passed on Python 3.12 and 322 on 3.14, including ten HUD reader tests |
| GAIT | 16 checks passed for emission and segment integrity |
| HUD targeted tests | 47 passed, including nine Studio UI and six Studio HTTP tests |
| Full HUD unit suite | 882 passed, one skipped because a qualified rqlited binary was absent |
| Production bundle | Built with the existing large-chunk warning |
| Repository checks | Catalog generation and descriptor parity, setup, pyATS, testbed, spec, reconciliation, inventory, metadata, skill limits, links, release checks and Studio and reconcile contracts passed |

The first UI fixture omitted required runtime readiness metadata. All five initial DOM cases timed out. The corrected suite also exercises version pinning, report rejection and narrow-screen guidance. Descriptor parity needed the VS Code package dependencies. GAIT tests needed pytest and its runtime dependencies in an isolated environment. Both reruns passed. Counts overlap across focused tests and suites.

## Signed-in browser and private chat

Chromium reached the real React HUD over loopback. The server returned 401 without a login, 403 for a signed-in request missing the installation header and 200 for the matching owner. Tests covered keyboard expansion of the approved graph, report and receipt lookup commands, clipboard output, comparison, paging through scheduled and earlier measured runs, and the mobile table scroll cue. Document width matched the 1536 and 390 pixel viewports. The live HUD model-completion interface remained unavailable on this private gateway. Private OpenClaw administrator webchat worked independently.

An unknown report ID returned the generic unavailable message. An ambiguous request using “latest” returned syntax guidance. Each had zero observed agent events. The accepted run syntax in [the plugin guide](../../extensions/openclaw/studio-receipt/README.md) always specifies the version, engine and source. Copying the command in the HUD does not submit it.

## Twenty matched live pairs

The same previously approved four-step workflow checked readiness in CML, read BGP and software images using pyATS MCP over SSH and generated the report. All six virtual routers were up, with 16 established peer observations. After convergence, each execution performed 12 read-only SSH operations. No synthetic device replies were used. The engine order was randomized within the campaign, with each engine first ten times.

| Measure | Native | Swamp |
|---|---:|---:|
| Direct private webchat runs | 20 | 20 |
| Verified exact Markdown replies | 20 | 20 |
| SSH reads | 240 | 240 |
| Mean workflow time | 17.35 s | 21.27 s |
| Median workflow time | 17.02 s | 20.47 s |
| Mean chat latency | 21.68 s | 25.60 s |
| Observed model calls | 0 | 0 |

All 20 pairs matched on status and findings. The HUD’s 40-run comparison agreed with the independent ledger. The paired mean Swamp minus native difference was +3.92 seconds, with a 95% paired bootstrap interval of +2.68 to +5.24 seconds (10,000 resamples, seed 327). Swamp finished faster in one pair. The campaign shared VM resources with some regression and browser checks. These are observations on one topology.

For each accepted command, the harness checked exactly one new evaluation, the matching workspace GAIT turn, a single final chat event, no agent events and no model usage record. It compared the response after trimming outer whitespace against a fresh rendering of the stored run. Swamp runs also had matching engine history, job states and artifact hashes. Direct reports have no model turn. The HUD correctly omits token measurements and model reply scores. The exact reply counts above come from independent harness checks.

This verifies explicit command routing and owner-only viewing of retained evidence. It does not qualify arbitrary natural-language intent recognition, browser-based execution, multi-tenant use, hardware routers or new scheduler behavior.

## Model decision pilot

An external test harness ran five additional live blocks after the 40 direct commands. In each block, the order of three cases was shuffled. The first architecture prompted for an eligible step four times using a test-only coordinator around the native dispatcher. The other two extracted a complete run intent once, checked every field, then submitted the exact authorized webchat command for native or Swamp. The harness rejected unexpected actions. The product adds no model dependency or automatic interception of ordinary chat.

All 15 reports matched the direct findings. The decision counts below are outside OpenClaw's command receipts. They came from completed JSON turns of Codex CLI 0.180.0 using gpt-5.6-luna at low effort. Each call used a fresh ephemeral process, read-only sandbox and closed response schema. Only approved task labels and result-presence flags entered the prompts. The client required a single answer with no tool activity.

| Five runs per case | Decisions | Cached input | Uncached input | Output | Tokens per run | Mean end to end |
|---|---:|---:|---:|---:|---:|---:|
| Select each reviewed step | 20 | 56,960 | 232,315 | 810 | 58,017 | 37.27 s |
| Extract once, native | 5 | 0 | 72,435 | 175 | 14,522 | 26.33 s |
| Extract once, Swamp | 5 | 0 | 72,435 | 267 | 14,540.4 | 30.66 s |

The one-decision cases averaged 75% fewer tokens than the four-decision case. This compares four fresh prompts with one, including the repeated CLI base context. A persistent agent may show different cache behavior. The two single-decision cases had identical input totals. Their 92-token difference across five requests came entirely from model output before engine execution. Reasoning was included in output. No billing estimate follows from these counts.

End-to-end time includes the separate extraction and gateway client wall clock for single-decision runs. Step selection includes decisions inside the dispatcher clock and no webchat round trip. Direct chat latency in the earlier table excludes client startup. Do not add overlapping timers.

One offline Swamp intent replay returned an unexpected event sequence. The offline decision was repeated before any pilot device access. No usage was attributed to that failed attempt. Six completed replay decisions were excluded from the live totals. No live trial was retried. This benchmark reused an approved version and does not include workflow creation, revision, repair or approval.

## Closeout

The owner-only scheduled report header explains why cron produces a direct-command receipt. All nine Studio UI tests and the bundle build passed after this text change. Chromium also verified the explanation against a retained scheduled report.

The managed topology returned to its initial stopped state with all eight nodes stopped. The test gateway, HUD and temporary stop timer were stopped. Disposable credential copies were removed. The original gateway process, daily jobs, five qualification timers and post-boundary history count were unchanged. Day 2 remains a separate qualification.

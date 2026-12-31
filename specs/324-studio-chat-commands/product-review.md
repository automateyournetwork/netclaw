# Workflow Studio product review

**PM decision · Accepted for the single-operator Linux lab.** All six chat commands worked through the installed OpenClaw TUI client. Four fresh runs covered two approved workflows on native and Swamp. Both engines reported a healthy local dataset and correctly stopped short of device reads when the six-router CML lab was down. The [20-pair network comparison](chat-examples.md#retained) used retained measurements. Live router SSH and resource collection remain untested in this release.

## Product team

The product manager owns one question for each release. Can a private operator use native execution on its own, optionally choose Swamp, and explain the result from verified evidence? The PM sets the acceptance criteria, delegates independent work, ranks findings and records what the lab actually proved. This team works on the product. Installing the chat plugin does not create agents on the gateway.

| Role | Responsibility for each change |
|---|---|
| Engineering | Implement the OpenClaw command, the saved workflow contract and its GAIT checks. Keep one report structure across engines. Add regression tests for unsafe requests and interrupted runs. |
| Product design | Walk through the [setup guide](../../extensions/openclaw/studio-receipt/README.md) as a new operator and the [results guide](../../docs/WORKFLOW-REPORTS.md) as a returning operator. Check discoverability, recovery and how users identify missing data. |
| Independent QA | Challenge authorization and repeat execution separately from report accuracy. Check a fresh run on each engine in the Linux lab and distinguish those results from retained measurements and test fixtures. |
| Simulated users | An on-call engineer recovers a run, an auditor traces it to evidence, and a capacity analyst explains engine differences. Each agent works independently and records what the output supports and what it leaves uncertain. |

The PM sends defects back to the responsible engineer or designer with a reproduction and an expected outcome. Unauthorized execution, wrong evidence, an unrequested repeat execution or invented metrics block acceptance. Record a narrower qualification when a target, client or workload was unavailable. Human usability research and a production rollout are separate decisions.

## Acceptance checks for the chat commands

1. Start from an approved version. Verify that a malformed version cannot run anything and that execution requires explicit gateway opt-in. Run the same saved version once per engine through private chat.
2. Recover both IDs with `/studio-history`. Each `/studio-report` must reproduce its run and each `/studio-receipt` must identify the corresponding GAIT evaluation. Inspect the Swamp execution reference independently.
3. Check `/studio-compare` against the corresponding version, source and result digests. A missing pair must never produce a partial comparison.
4. Check `/studio-usage` against direct runs and retained model turns. Distinguish measured zero, unmeasured usage and a command that bypassed the model. Use only paired observations for engine comparisons.

## Changes from review

| Finding | Decision |
|---|---|
| A lost response could lead an operator to submit the same command twice. | The unconfirmed reply supplies the exact history command for the saved version. The setup guide explains how to recover the run and check the workspace log if the evaluation was already committed. |
| Empty token and accuracy rows could look like zero cost or a perfect reply. | The comparison explains that a direct run bypasses the model. History and usage identify direct commands separately. |
| A scheduled job could change the newest pair between two lookups. | Each lookup freezes its own selection. The guide recommends a dedicated version and checking the same IDs before and after comparison. Showing those IDs in the comparison is a useful follow-up. |
| Empty history and unreadable evidence can produce the same message. | Keep verification failures private. A future empty state should distinguish a verified saved version with no runs from a failed lookup. |
| A user could confuse a run limit with a pair limit. | The results guide explains that 20 pairs require 40 runs. The usage command displays at most 20 runs. |

## User walkthroughs

Three agents simulated operator roles. Each selected an additional command. The lab operator relayed their requests through the installed OpenClaw TUI chat client, and each agent reviewed the [redacted gateway replies](chat-examples.md). These are task simulations with real replies. No human participants were recruited.

| Task | Observed result |
|---|---|
| [On-call recovery](chat-examples.md#on-call) | After treating the Swamp reply as lost, the operator used `/studio-history maple-review v1 1` and found the matching healthy run by ID, timestamp and elapsed time. No repeat execution was needed. Labeling the NetClaw ID in history would help distinguish it from the separate Swamp execution ID. |
| [Check an unknown receipt](chat-examples.md#auditor) | The auditor tried the placeholder UUID from the setup guide. The gateway returned an unavailable receipt and disclosed no substitute record. |
| [Explain cost and timing](chat-examples.md#analyst) | The analyst checked a retained measured pair against the usage rows. Swamp used 29,790 fewer uncached input tokens, 85 more total tokens and 4,969.922 ms more workflow time. One pair cannot establish a general advantage. |

## Independent QA

Both QA agents reviewed the [24 chat exchanges](chat-examples.md) after separate implementation reviews.

- **Execution and recovery passed.** The fresh `maple-review v1` pair reported `HEALTHY` with 43 rows, 31 columns and matching results. Native took 6,994.435 ms and Swamp took 8,393.134 ms. Reopened reports matched both original replies. Each receipt identified the expected NetClaw run, result and distinct GAIT evaluation. The malformed version, missing pair and unknown receipt yielded no substitute results. The lost-reply exercise used a real lookup. The team did not interrupt the live gateway. An automated test covers workspace logging failure after commit.
- **The live CML readiness check passed.** The [five additional exchanges](chat-examples.md#cml-native) covered `oak-load v1` on native and Swamp, followed by history, usage and comparison. Both engines queried the CML controller through MCP and found `STOPPED`, six routers and zero booted. Both skipped `pyats-platform-health.resources` and reported `INCOMPLETE` with a visible gap and identical normalized findings. Workflow times were 1,246.676 ms for native and 4,128.196 ms for Swamp. History recovered both IDs. All four fresh runs bypassed the model, so there were no token counts or reply scores to compare.
- **Historical measurement checks passed.** Independent calculations from the [historical 40-run ledger](../322-workflow-pyats/measurements.csv) matched the 20-pair comparison for all eight measured metrics, including means, medians, totals and differences. Historical reply scores from an external ledger remain distinct from GAIT-backed reply checks.

The lab operator verified all four GAIT log entries and confirmed the skipped device check in Swamp history. The reviewers checked the consistently redacted text and the measurement ledger. Remaining presentation work includes clearer run ID labels and punctuation between consecutive report notes.

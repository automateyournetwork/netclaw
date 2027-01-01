# Studio chat validation

**Accepted for a single-operator Linux lab.** The installed OpenClaw 2026.7.1-2 gateway returned 24 final chat replies. Each matched a separate read of the verified report, receipt, timeline or comparison, or the expected refusal. Both QA agents reviewed the [sanitized transcript](chat-examples.md). See the [product review](product-review.md) and [operator instructions](../../extensions/openclaw/studio-receipt/README.md).

## New executions

| Saved workflow | Engine | Workflow time | Send to final reply | Result |
|---|---|---:|---:|---|
| maple-review v1 | native | 6.994 s | 13.271 s | Healthy |
| maple-review v1 | Swamp | 8.393 s | 13.991 s | Healthy |
| oak-load v1 | native | 1.247 s | 5.769 s | Incomplete |
| oak-load v1 | Swamp | 4.128 s | 8.923 s | Incomplete |

- **Private dataset.** Each engine executed the saved operations through the analysis and result-analysis MCPs. Both found 43 rows, 31 columns and the same service limits. The normalized results matched. Reopening the reports returned the exact original Markdown.
- **Six-router CML lab.** Each engine queried the live CML MCP. The controller reported six routers and zero booted. Both correctly skipped pyATS, showed a gap for device load, and returned the same incomplete result. Swamp recorded a guarded skip. No router SSH, power operation or device configuration change was part of this check.
- **Evidence.** The Studio library held two new evaluations for each workflow. Each had a distinct direct request binding, an original GAIT evaluation and exactly one corresponding workspace log entry. Separate Swamp history lookups confirmed both workflow IDs, inputs and job results. The four executions ran serially.
- **Timing.** The workflow timer excludes outer gateway and final receipt processing. Chat latency runs from the TUI client's send to its final event. It includes the workflow. These small samples test functionality. They cannot establish relative engine performance.
- **Usage.** All 24 messages used the direct plugin path. No agent events were observed for those request IDs. The four new runs have no model turn to measure. Dashes in the token and reply accuracy fields are intentional.

## Measured model turns from prior campaigns

The [20-pair comparison](chat-examples.md#retained) read 40 retained six-router evaluations. All 20 pairs matched on status and normalized result. A separate QA calculation checked the [original measurement ledger](../322-workflow-pyats/measurements.csv).

| Historical metric | Native | Swamp |
|---|---:|---:|
| Cached input | 1,838,439 | 1,927,093 |
| Uncached input | 328,653 | 240,490 |
| Output | 14,260 | 14,695 |
| Total tokens | 2,181,352 | 2,182,278 |
| Mean workflow time | 15.412 s | 18.777 s |

Across those earlier runs, Swamp had 88,163 fewer uncached input tokens and 926 more total tokens. Caching conditions differed. No fresh 20-pair campaign ran for this change. The [two measured pine-review turns](chat-examples.md#measured) separately exercised cached and uncached breakdowns against verified usage receipts. The three additional simulated-user requests were relayed to the same gateway.

## Method and boundaries

The lab installation kept the default local state directory, loopback binding, authentication and existing plugin permissions. It appended the Studio plugin path, added its allowlist entry, and explicitly enabled execution for this pilot. A private copy of the old configuration was retained. Validation checked unrelated settings for equality. The gateway restarted during activation. The first discovery connection timed out during that restart, before any workflow request. Reconnection listed all six commands and the final gateway health check passed.

The test client used OpenClaw's installed TUI gateway client and actual chat transport, with administrator scope, isolated main-agent sessions and outbound delivery disabled. This tests gateway routing and final message content. It does not cover graphical rendering, external channels or multi-user deployment. The lab runs used the dedicated Studio checkout on the VM. No underlying workflow was reapproved. The test refused a non-explicit version, a missing second pair and an unknown receipt. A lost reply was simulated by looking up the last run. Interrupted execution and invalid authorization were covered by automated tests.

## Regression checks

| Check | Outcome |
|---|---|
| Python workflow suite | 287 passed under Python 3.12 and 287 under Python 3.14 |
| Node plugin tests | 16 passed |
| Swamp catalog and evidence | Catalog contracts passed for 277 skills. Eight fixture runs and detached evidence controls passed. |
| Native versus actual Swamp CLI | All six isolated fixture comparisons matched, including critical, warning and incomplete cases. |
| Repository checks | Spec artifacts, reconciliation, inventory, generated catalog, skill limits, release checks, suite listing, matrix and both offline contract suites passed. |

Run these checks on a Linux development host with the optional Swamp CLI. Use a fresh private directory for the last comparison.

```sh
python3.12 -m unittest discover -s tests/workflow-studio -q
python3.14 -m unittest discover -s tests/workflow-studio -q
node --test extensions/openclaw/studio-receipt/index.test.js
python3.12 -I tests/workflow-studio/test_swamp_catalog.py --swamp
python3.12 -I tests/workflow-studio/test_swamp_evidence.py --swamp
python3.12 -I tests/workflow-studio/compare-composer.py NEW_PRIVATE_DIRECTORY
```

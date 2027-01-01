# OpenClaw chat verification

Captured on the Linux lab VM through the installed TUI chat client. The text below preserves the gateway replies. Identifiers and hashes have consistent aliases. Use the original IDs in private chat. The pine-review measurements and the 20-pair birch-fabric comparison read retained results. The oak-load checks queried the live CML controller while all six routers were stopped. Elapsed times here measure chat send to final reply.

| Check | Command | Reply (ms) |
|---|---|---:|
| hist1 | `/studio-history pine-review v1 2` | 3,114 |
| invalid | `/studio-run maple-review latest native ops` | 336 |
| run-native | `/studio-run maple-review v1 native ops` | 13,271 |
| run-swamp | `/studio-run maple-review v1 swamp ops` | 13,991 |
| history | `/studio-history maple-review v1 2` | 452 |
| usage | `/studio-usage maple-review v1 2` | 311 |
| compare | `/studio-compare maple-review v1 1` | 298 |
| measured | `/studio-usage pine-review v1 2` | 426 |
| short | `/studio-history maple-review 1` | 285 |
| incomplete | `/studio-compare maple-review v1 2` | 294 |
| report-native | `/studio-report maple-review REDACTED-native-run-id` | 340 |
| receipt-native | `/studio-receipt maple-review REDACTED-native-run-id` | 303 |
| report-swamp | `/studio-report maple-review REDACTED-swamp-run-id` | 298 |
| receipt-swamp | `/studio-receipt maple-review REDACTED-swamp-run-id` | 290 |
| retained | `/studio-compare birch-fabric v1 20` | 574 |
| measured-compare | `/studio-compare pine-review v1 1` | 307 |
| on-call | `/studio-history maple-review v1 1` | 686 |
| auditor | `/studio-receipt maple-review REDACTED-ref-13` | 305 |
| analyst | `/studio-compare pine-review v1 1` | 351 |
| cml-native | `/studio-run oak-load v1 native ops` | 5,769 |
| cml-swamp | `/studio-run oak-load v1 swamp ops` | 8,923 |
| cml-history | `/studio-history oak-load v1 2` | 492 |
| cml-usage | `/studio-usage oak-load v1 2` | 644 |
| cml-compare | `/studio-compare oak-load v1 1` | 316 |

## hist1

`/studio-history pine-review v1 2`

~~~~text
```text
Studio history · pine-review
v1 · 2 runs · newest first · GAIT verified

REDACTED-ref-14 · v1 · swamp · ops · HEALTHY
2026-12-31T19:34:42Z · workflow 10252.647 ms · 91807 tokens

REDACTED-ref-15 · v1 · native · ops · HEALTHY
2026-12-31T19:34:05Z · workflow 5282.725 ms · 91722 tokens
```
~~~~

## invalid

`/studio-run maple-review latest native ops`

~~~~text
Use /studio-run NAME vN native|swamp SOURCE
~~~~

## run-native

`/studio-run maple-review v1 native ops`

~~~~text
# maple-review v1 · HEALTHY

2026-12-31T20:03:23+00:00 · native · REVIEWED OPERATIONS · 6994.435 ms

## Findings

- Alerts · none
- Gaps · none
- Advice · none
- Notes · Result analysis limits · isolated service defaults Direct Studio command. No model turn to measure.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| rows | `network-data-analysis.rows` | none | succeeded | 3193.748 |
| caps | `result-analysis.limits` | none | succeeded | 3384.75 |
| r | `studio.report` | rows, caps | succeeded | 0.042 |

## Measurements

- **rows** · rows 43 · columns 31
- **caps** · inline 15000 · page 500 · scan 2000000

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| analysis-mcp · analysis_datasets | 1 | 2.08 |
| analysis-mcp · analysis_status | 1 | 21.073 |
| result-analysis-mcp · result_status | 1 | 3.507 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| — | — | — | — | — | — | — |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `REDACTED-native-run-id`
- Swamp run · `—`
- Baseline · `—`
- Definition · `REDACTED-saved-definition`
- Result · `REDACTED-ref-16`
- GAIT commit · `REDACTED-native-evaluation`
- Format · `netclaw.report.v1`
~~~~

## run-swamp

`/studio-run maple-review v1 swamp ops`

~~~~text
# maple-review v1 · HEALTHY

2026-12-31T20:03:39+00:00 · swamp · REVIEWED OPERATIONS · 8393.134 ms

## Findings

- Alerts · none
- Gaps · none
- Advice · none
- Notes · Result analysis limits · isolated service defaults Direct Studio command. No model turn to measure.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| rows | `network-data-analysis.rows` | none | succeeded | 2752.429 |
| caps | `result-analysis.limits` | none | succeeded | 2329.088 |
| r | `studio.report` | rows, caps | succeeded | 0.011 |

## Measurements

- **rows** · rows 43 · columns 31
- **caps** · inline 15000 · page 500 · scan 2000000

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| analysis-mcp · analysis_datasets | 1 | 2.186 |
| analysis-mcp · analysis_status | 1 | 20.827 |
| result-analysis-mcp · result_status | 1 | 2.371 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| — | — | — | — | — | — | — |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `REDACTED-swamp-run-id`
- Swamp run · `REDACTED-swamp-execution`
- Baseline · `—`
- Definition · `REDACTED-saved-definition`
- Result · `REDACTED-ref-16`
- GAIT commit · `REDACTED-swamp-evaluation`
- Format · `netclaw.report.v1`
~~~~

## history

`/studio-history maple-review v1 2`

~~~~text
```text
Studio history · maple-review
v1 · 2 runs · newest first · GAIT verified

REDACTED-swamp-run-id · v1 · swamp · ops · HEALTHY
2026-12-31T20:03:39Z · workflow 8393.134 ms · direct command · no model

REDACTED-native-run-id · v1 · native · ops · HEALTHY
2026-12-31T20:03:23Z · workflow 6994.435 ms · direct command · no model
```
~~~~

## usage

`/studio-usage maple-review v1 2`

~~~~text
```text
Studio usage · maple-review
v1 · 2 runs · newest first · GAIT verified
Tokens · cached input / uncached input / output / total

REDACTED-swamp-run-id · v1 · swamp · ops · HEALTHY
— / — / — / — · direct command · no model · workflow 8393.134 ms

REDACTED-native-run-id · v1 · native · ops · HEALTHY
— / — / — / — · direct command · no model · workflow 6994.435 ms

Engine totals · measured tokens only
native · 0 measured · 1 direct · 0 unknown
— / — / — / —
swamp · 0 measured · 1 direct · 0 unknown
— / — / — / —
```
~~~~

## compare

`/studio-compare maple-review v1 1`

~~~~text
# maple-review v1 · Native and Swamp

Adjacent pairs · 1 · ops · Native first 1 · Swamp first 0

Saved definition · `REDACTED-saved-definition`

## Outcomes

| Status | Native | Swamp |
|---|---:|---:|
| HEALTHY | 1 | 1 |
| WARNING | 0 | 0 |
| CRITICAL | 0 | 0 |
| INCOMPLETE | 0 | 0 |

- Same status · 1/1
- Same result digest · 1/1
- Pairs with different results · none

## Chat accuracy

Each check counts only pairs with recorded audits for both replies. A dash means no paired measurement. Direct Studio commands bypass the model, so there is no model reply to score or token usage to measure.

| Check | Pairs | Native | Swamp | Both |
|---|---:|---:|---:|---:|
| Exact model reply | 0 | — | — | — |
| All expected identifiers present | 0 | — | — | — |
| Exact values, alerts and steps lines | 0 | — | — | — |

## Timing and usage

Each row uses pairs with both measurements. Δ is the mean of Swamp minus native. A dash indicates no paired measurement. Timers overlap.

| Metric | Pairs | Native mean | Swamp mean | Δ | Native median | Swamp median | Native total | Swamp total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Workflow (ms) | 1 | 6,994.435 | 8,393.134 | +1,398.699 | 6,994.435 | 8,393.134 | 6,994.435 | 8,393.134 |
| Model turn (ms) | 0 | — | — | — | — | — | — | — |
| Gateway (ms) | 0 | — | — | — | — | — | — | — |
| Model calls | 0 | — | — | — | — | — | — | — |
| Cached input | 0 | — | — | — | — | — | — | — |
| Uncached input | 0 | — | — | — | — | — | — | — |
| Output | 0 | — | — | — | — | — | — | — |
| Reasoning within output | 0 | — | — | — | — | — | — | — |
| Total tokens | 0 | — | — | — | — | — | — | — |

Cached share of measured input (%) · Native — · Swamp —

## Interpretation

Pairs follow the selected archive order. Result digests cover normalized workflow findings and exclude timing, engine history and capacity samples. A matching incomplete result can include skipped reads.

The selected records cannot establish equal live network state, prompt cache conditions or the number of failed attempts outside this selection.
~~~~

## measured

`/studio-usage pine-review v1 2`

~~~~text
```text
Studio usage · pine-review
v1 · 2 runs · newest first · GAIT verified
Tokens · cached input / uncached input / output / total

REDACTED-ref-14 · v1 · swamp · ops · HEALTHY
90373 / 914 / 520 / 91807 · 3 calls · workflow 10252.647 ms · turn 32893 ms

REDACTED-ref-15 · v1 · native · ops · HEALTHY
60534 / 30704 / 484 / 91722 · 3 calls · workflow 5282.725 ms · turn 26902 ms

Engine totals · measured tokens only
native · 1 measured · 0 direct · 0 unknown
60534 / 30704 / 484 / 91722
swamp · 1 measured · 0 direct · 0 unknown
90373 / 914 / 520 / 91807
```
~~~~

## short

`/studio-history maple-review 1`

~~~~text
```text
Studio history · maple-review
All versions · 1 run · newest first · GAIT verified

REDACTED-swamp-run-id · v1 · swamp · ops · HEALTHY
2026-12-31T20:03:39Z · workflow 8393.134 ms · direct command · no model
```
~~~~

## incomplete

`/studio-compare maple-review v1 2`

~~~~text
Comparison unavailable. Check history for adjacent native and Swamp pairs of one version and source.
~~~~

## report-native

`/studio-report maple-review REDACTED-native-run-id`

~~~~text
# maple-review v1 · HEALTHY

2026-12-31T20:03:23+00:00 · native · REVIEWED OPERATIONS · 6994.435 ms

## Findings

- Alerts · none
- Gaps · none
- Advice · none
- Notes · Result analysis limits · isolated service defaults Direct Studio command. No model turn to measure.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| rows | `network-data-analysis.rows` | none | succeeded | 3193.748 |
| caps | `result-analysis.limits` | none | succeeded | 3384.75 |
| r | `studio.report` | rows, caps | succeeded | 0.042 |

## Measurements

- **rows** · rows 43 · columns 31
- **caps** · inline 15000 · page 500 · scan 2000000

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| analysis-mcp · analysis_datasets | 1 | 2.08 |
| analysis-mcp · analysis_status | 1 | 21.073 |
| result-analysis-mcp · result_status | 1 | 3.507 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| — | — | — | — | — | — | — |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `REDACTED-native-run-id`
- Swamp run · `—`
- Baseline · `—`
- Definition · `REDACTED-saved-definition`
- Result · `REDACTED-ref-16`
- GAIT commit · `REDACTED-native-evaluation`
- Format · `netclaw.report.v1`
~~~~

## receipt-native

`/studio-receipt maple-review REDACTED-native-run-id`

~~~~text
```text
**HEALTHY** · 2026-12-31T20:03:23+00:00 · run REDACTED-native-run-id
maple-review v1 · native · REVIEWED OPERATIONS
Private report · {"rows": {"kind": "dataset", "rows": 43, "columns": 31}, "caps": {"kind": "limits", "inline": 15000, "page": 500, "scan": 2000000}}
Alerts · none · Gaps · none
Steps · rows=succeeded, caps=succeeded, r=succeeded
Advice · none
Notes · Result analysis limits · isolated service defaults
Capacity samples · none
Baseline unavailable
Providers · analysis-mcp · analysis_datasets · 1 calls · 2.08 ms, analysis-mcp · analysis_status · 1 calls · 21.073 ms, result-analysis-mcp · result_status · 1 calls · 3.507 ms
Swamp run —
Workflow time 6994.435 ms · report REDACTED-ref-16
Definition · REDACTED-saved-definition
GAIT commit REDACTED-native-evaluation · operation REDACTED-native-run-id
```
~~~~

## report-swamp

`/studio-report maple-review REDACTED-swamp-run-id`

~~~~text
# maple-review v1 · HEALTHY

2026-12-31T20:03:39+00:00 · swamp · REVIEWED OPERATIONS · 8393.134 ms

## Findings

- Alerts · none
- Gaps · none
- Advice · none
- Notes · Result analysis limits · isolated service defaults Direct Studio command. No model turn to measure.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| rows | `network-data-analysis.rows` | none | succeeded | 2752.429 |
| caps | `result-analysis.limits` | none | succeeded | 2329.088 |
| r | `studio.report` | rows, caps | succeeded | 0.011 |

## Measurements

- **rows** · rows 43 · columns 31
- **caps** · inline 15000 · page 500 · scan 2000000

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| analysis-mcp · analysis_datasets | 1 | 2.186 |
| analysis-mcp · analysis_status | 1 | 20.827 |
| result-analysis-mcp · result_status | 1 | 2.371 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| — | — | — | — | — | — | — |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `REDACTED-swamp-run-id`
- Swamp run · `REDACTED-swamp-execution`
- Baseline · `—`
- Definition · `REDACTED-saved-definition`
- Result · `REDACTED-ref-16`
- GAIT commit · `REDACTED-swamp-evaluation`
- Format · `netclaw.report.v1`
~~~~

## receipt-swamp

`/studio-receipt maple-review REDACTED-swamp-run-id`

~~~~text
```text
**HEALTHY** · 2026-12-31T20:03:39+00:00 · run REDACTED-swamp-run-id
maple-review v1 · swamp · REVIEWED OPERATIONS
Private report · {"rows": {"kind": "dataset", "rows": 43, "columns": 31}, "caps": {"kind": "limits", "inline": 15000, "page": 500, "scan": 2000000}}
Alerts · none · Gaps · none
Steps · rows=succeeded, caps=succeeded, r=succeeded
Advice · none
Notes · Result analysis limits · isolated service defaults
Capacity samples · none
Baseline unavailable
Providers · analysis-mcp · analysis_datasets · 1 calls · 2.186 ms, analysis-mcp · analysis_status · 1 calls · 20.827 ms, result-analysis-mcp · result_status · 1 calls · 2.371 ms
Swamp run REDACTED-swamp-execution
Workflow time 8393.134 ms · report REDACTED-ref-16
Definition · REDACTED-saved-definition
GAIT commit REDACTED-swamp-evaluation · operation REDACTED-swamp-run-id
```
~~~~

## retained

`/studio-compare birch-fabric v1 20`

~~~~text
# birch-fabric v1 · Native and Swamp

Adjacent pairs · 20 · ops · Native first 10 · Swamp first 10

Saved definition · `REDACTED-ref-17`

## Outcomes

| Status | Native | Swamp |
|---|---:|---:|
| HEALTHY | 20 | 20 |
| WARNING | 0 | 0 |
| CRITICAL | 0 | 0 |
| INCOMPLETE | 0 | 0 |

- Same status · 20/20
- Same result digest · 20/20
- Pairs with different results · none

## Chat accuracy

Each check counts only pairs with recorded audits for both replies. A dash means no paired measurement. Direct Studio commands bypass the model, so there is no model reply to score or token usage to measure.

| Check | Pairs | Native | Swamp | Both |
|---|---:|---:|---:|---:|
| Exact model reply | 0 | — | — | — |
| All expected identifiers present | 0 | — | — | — |
| Exact values, alerts and steps lines | 0 | — | — | — |

## Timing and usage

Each row uses pairs with both measurements. Δ is the mean of Swamp minus native. A dash indicates no paired measurement. Timers overlap.

| Metric | Pairs | Native mean | Swamp mean | Δ | Native median | Swamp median | Native total | Swamp total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Workflow (ms) | 20 | 15,412.133 | 18,776.618 | +3,364.485 | 15,376.436 | 18,527.682 | 308,242.656 | 375,532.353 |
| Model turn (ms) | 20 | 41,336.950 | 45,365.450 | +4,028.500 | 41,325.500 | 45,346.500 | 826,739.000 | 907,309.000 |
| Gateway (ms) | 0 | — | — | — | — | — | — | — |
| Model calls | 20 | 3.500 | 3.500 | +0.000 | 3.500 | 3.500 | 70 | 70 |
| Cached input | 20 | 91,921.950 | 96,354.650 | +4,432.700 | 91,843.500 | 91,975.000 | 1,838,439 | 1,927,093 |
| Uncached input | 20 | 16,432.650 | 12,024.500 | -4,408.150 | 21,222.500 | 2,225.500 | 328,653 | 240,490 |
| Output | 20 | 713.000 | 734.750 | +21.750 | 739.500 | 747.000 | 14,260 | 14,695 |
| Reasoning within output | 20 | 134.450 | 132.150 | -2.300 | 131.000 | 132.500 | 2,689 | 2,643 |
| Total tokens | 20 | 109,067.600 | 109,113.900 | +46.300 | 109,108.000 | 109,166.000 | 2,181,352 | 2,182,278 |

Cached share of measured input (%) · Native 84.834 · Swamp 88.905

## Interpretation

Pairs follow the selected archive order. Result digests cover normalized workflow findings and exclude timing, engine history and capacity samples. A matching incomplete result can include skipped reads.

The selected records cannot establish equal live network state, prompt cache conditions or the number of failed attempts outside this selection.
~~~~

## measured-compare

`/studio-compare pine-review v1 1`

~~~~text
# pine-review v1 · Native and Swamp

Adjacent pairs · 1 · ops · Native first 1 · Swamp first 0

Saved definition · `REDACTED-ref-18`

## Outcomes

| Status | Native | Swamp |
|---|---:|---:|
| HEALTHY | 1 | 1 |
| WARNING | 0 | 0 |
| CRITICAL | 0 | 0 |
| INCOMPLETE | 0 | 0 |

- Same status · 1/1
- Same result digest · 1/1
- Pairs with different results · none

## Chat accuracy

Each check counts only pairs with recorded audits for both replies. A dash means no paired measurement. Direct Studio commands bypass the model, so there is no model reply to score or token usage to measure.

| Check | Pairs | Native | Swamp | Both |
|---|---:|---:|---:|---:|
| Exact model reply | 1 | 1/1 | 1/1 | 1/1 |
| All expected identifiers present | 1 | 1/1 | 1/1 | 1/1 |
| Exact values, alerts and steps lines | 1 | 1/1 | 1/1 | 1/1 |

## Timing and usage

Each row uses pairs with both measurements. Δ is the mean of Swamp minus native. A dash indicates no paired measurement. Timers overlap.

| Metric | Pairs | Native mean | Swamp mean | Δ | Native median | Swamp median | Native total | Swamp total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Workflow (ms) | 1 | 5,282.725 | 10,252.647 | +4,969.922 | 5,282.725 | 10,252.647 | 5,282.725 | 10,252.647 |
| Model turn (ms) | 1 | 26,902.000 | 32,893.000 | +5,991.000 | 26,902.000 | 32,893.000 | 26,902.000 | 32,893.000 |
| Gateway (ms) | 1 | 29,041.000 | 33,902.000 | +4,861.000 | 29,041.000 | 33,902.000 | 29,041.000 | 33,902.000 |
| Model calls | 1 | 3.000 | 3.000 | +0.000 | 3.000 | 3.000 | 3 | 3 |
| Cached input | 1 | 60,534.000 | 90,373.000 | +29,839.000 | 60,534.000 | 90,373.000 | 60,534 | 90,373 |
| Uncached input | 1 | 30,704.000 | 914.000 | -29,790.000 | 30,704.000 | 914.000 | 30,704 | 914 |
| Output | 1 | 484.000 | 520.000 | +36.000 | 484.000 | 520.000 | 484 | 520 |
| Reasoning within output | 1 | 51.000 | 46.000 | -5.000 | 51.000 | 46.000 | 51 | 46 |
| Total tokens | 1 | 91,722.000 | 91,807.000 | +85.000 | 91,722.000 | 91,807.000 | 91,722 | 91,807 |

Cached share of measured input (%) · Native 66.347 · Swamp 98.999

## Interpretation

Pairs follow the selected archive order. Result digests cover normalized workflow findings and exclude timing, engine history and capacity samples. A matching incomplete result can include skipped reads.

The selected records cannot establish equal live network state, prompt cache conditions or the number of failed attempts outside this selection.
~~~~

## on-call

`/studio-history maple-review v1 1`

~~~~text
```text
Studio history · maple-review
v1 · 1 run · newest first · GAIT verified

REDACTED-swamp-run-id · v1 · swamp · ops · HEALTHY
2026-12-31T20:03:39Z · workflow 8393.134 ms · direct command · no model
```
~~~~

## auditor

`/studio-receipt maple-review REDACTED-ref-13`

~~~~text
Receipt unavailable. Check the saved run and local Studio setup.
~~~~

## analyst

`/studio-compare pine-review v1 1`

~~~~text
# pine-review v1 · Native and Swamp

Adjacent pairs · 1 · ops · Native first 1 · Swamp first 0

Saved definition · `REDACTED-ref-18`

## Outcomes

| Status | Native | Swamp |
|---|---:|---:|
| HEALTHY | 1 | 1 |
| WARNING | 0 | 0 |
| CRITICAL | 0 | 0 |
| INCOMPLETE | 0 | 0 |

- Same status · 1/1
- Same result digest · 1/1
- Pairs with different results · none

## Chat accuracy

Each check counts only pairs with recorded audits for both replies. A dash means no paired measurement. Direct Studio commands bypass the model, so there is no model reply to score or token usage to measure.

| Check | Pairs | Native | Swamp | Both |
|---|---:|---:|---:|---:|
| Exact model reply | 1 | 1/1 | 1/1 | 1/1 |
| All expected identifiers present | 1 | 1/1 | 1/1 | 1/1 |
| Exact values, alerts and steps lines | 1 | 1/1 | 1/1 | 1/1 |

## Timing and usage

Each row uses pairs with both measurements. Δ is the mean of Swamp minus native. A dash indicates no paired measurement. Timers overlap.

| Metric | Pairs | Native mean | Swamp mean | Δ | Native median | Swamp median | Native total | Swamp total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Workflow (ms) | 1 | 5,282.725 | 10,252.647 | +4,969.922 | 5,282.725 | 10,252.647 | 5,282.725 | 10,252.647 |
| Model turn (ms) | 1 | 26,902.000 | 32,893.000 | +5,991.000 | 26,902.000 | 32,893.000 | 26,902.000 | 32,893.000 |
| Gateway (ms) | 1 | 29,041.000 | 33,902.000 | +4,861.000 | 29,041.000 | 33,902.000 | 29,041.000 | 33,902.000 |
| Model calls | 1 | 3.000 | 3.000 | +0.000 | 3.000 | 3.000 | 3 | 3 |
| Cached input | 1 | 60,534.000 | 90,373.000 | +29,839.000 | 60,534.000 | 90,373.000 | 60,534 | 90,373 |
| Uncached input | 1 | 30,704.000 | 914.000 | -29,790.000 | 30,704.000 | 914.000 | 30,704 | 914 |
| Output | 1 | 484.000 | 520.000 | +36.000 | 484.000 | 520.000 | 484 | 520 |
| Reasoning within output | 1 | 51.000 | 46.000 | -5.000 | 51.000 | 46.000 | 51 | 46 |
| Total tokens | 1 | 91,722.000 | 91,807.000 | +85.000 | 91,722.000 | 91,807.000 | 91,722 | 91,807 |

Cached share of measured input (%) · Native 66.347 · Swamp 98.999

## Interpretation

Pairs follow the selected archive order. Result digests cover normalized workflow findings and exclude timing, engine history and capacity samples. A matching incomplete result can include skipped reads.

The selected records cannot establish equal live network state, prompt cache conditions or the number of failed attempts outside this selection.
~~~~

## cml-native

`/studio-run oak-load v1 native ops`

~~~~text
# oak-load v1 · INCOMPLETE

2026-12-31T20:06:19+00:00 · native · REVIEWED OPERATIONS · 1246.676 ms

## Findings

- Alerts · none
- Gaps · load
- Advice · none
- Notes · Direct Studio command. No model turn to measure.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| power | `cml-lab-lifecycle.status` | none | succeeded | 1040.173 |
| load | `pyats-platform-health.resources` | power | skipped · Lab readiness check failed | — |
| r | `studio.report` | power, load | succeeded | 0.013 |

## Measurements

- **power** · state STOPPED · routers 6 · booted 0
- **load** · — · Lab readiness check failed

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| cml-mcp · get_cml_labs | 1 | 15.117 |
| cml-mcp · get_nodes_for_cml_lab | 1 | 37.085 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| — | — | — | — | — | — | — |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `REDACTED-cml-native-run-id`
- Swamp run · `—`
- Baseline · `—`
- Definition · `REDACTED-cml-definition`
- Result · `REDACTED-ref-19`
- GAIT commit · `REDACTED-cml-native-evaluation`
- Format · `netclaw.report.v1`
~~~~

## cml-swamp

`/studio-run oak-load v1 swamp ops`

~~~~text
# oak-load v1 · INCOMPLETE

2026-12-31T20:06:28+00:00 · swamp · REVIEWED OPERATIONS · 4128.196 ms

## Findings

- Alerts · none
- Gaps · load
- Advice · none
- Notes · Direct Studio command. No model turn to measure.
- Assessment threshold (%) · —

## Workflow steps

| Step | Operation | After | Status | Time (ms) |
|---|---|---|---|---:|
| power | `cml-lab-lifecycle.status` | none | succeeded | 993.579 |
| load | `pyats-platform-health.resources` | power | skipped · Lab readiness check failed | — |
| r | `studio.report` | power, load | succeeded | 0.011 |

## Measurements

- **power** · state STOPPED · routers 6 · booted 0
- **load** · — · Lab readiness check failed

## Provider calls

| Provider and tool | Calls | Total time (ms) |
|---|---:|---:|
| cml-mcp · get_cml_labs | 1 | 9.363 |
| cml-mcp · get_nodes_for_cml_lab | 1 | 16.307 |

## Chat usage

| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| — | — | — | — | — | — | — |

| Exact model reply | All IDs present | Key lines present | Gateway (ms) |
|---|---|---|---:|
| — | — | — | — |

A dash indicates unavailable or inapplicable data.

## Evidence

- Run · `REDACTED-cml-swamp-run-id`
- Swamp run · `REDACTED-cml-swamp-execution`
- Baseline · `—`
- Definition · `REDACTED-cml-definition`
- Result · `REDACTED-ref-19`
- GAIT commit · `REDACTED-cml-swamp-evaluation`
- Format · `netclaw.report.v1`
~~~~

## cml-history

`/studio-history oak-load v1 2`

~~~~text
```text
Studio history · oak-load
v1 · 2 runs · newest first · GAIT verified

REDACTED-cml-swamp-run-id · v1 · swamp · ops · INCOMPLETE
2026-12-31T20:06:28Z · workflow 4128.196 ms · direct command · no model

REDACTED-cml-native-run-id · v1 · native · ops · INCOMPLETE
2026-12-31T20:06:19Z · workflow 1246.676 ms · direct command · no model
```
~~~~

## cml-usage

`/studio-usage oak-load v1 2`

~~~~text
```text
Studio usage · oak-load
v1 · 2 runs · newest first · GAIT verified
Tokens · cached input / uncached input / output / total

REDACTED-cml-swamp-run-id · v1 · swamp · ops · INCOMPLETE
— / — / — / — · direct command · no model · workflow 4128.196 ms

REDACTED-cml-native-run-id · v1 · native · ops · INCOMPLETE
— / — / — / — · direct command · no model · workflow 1246.676 ms

Engine totals · measured tokens only
native · 0 measured · 1 direct · 0 unknown
— / — / — / —
swamp · 0 measured · 1 direct · 0 unknown
— / — / — / —
```
~~~~

## cml-compare

`/studio-compare oak-load v1 1`

~~~~text
# oak-load v1 · Native and Swamp

Adjacent pairs · 1 · ops · Native first 1 · Swamp first 0

Saved definition · `REDACTED-cml-definition`

## Outcomes

| Status | Native | Swamp |
|---|---:|---:|
| HEALTHY | 0 | 0 |
| WARNING | 0 | 0 |
| CRITICAL | 0 | 0 |
| INCOMPLETE | 1 | 1 |

- Same status · 1/1
- Same result digest · 1/1
- Pairs with different results · none

## Chat accuracy

Each check counts only pairs with recorded audits for both replies. A dash means no paired measurement. Direct Studio commands bypass the model, so there is no model reply to score or token usage to measure.

| Check | Pairs | Native | Swamp | Both |
|---|---:|---:|---:|---:|
| Exact model reply | 0 | — | — | — |
| All expected identifiers present | 0 | — | — | — |
| Exact values, alerts and steps lines | 0 | — | — | — |

## Timing and usage

Each row uses pairs with both measurements. Δ is the mean of Swamp minus native. A dash indicates no paired measurement. Timers overlap.

| Metric | Pairs | Native mean | Swamp mean | Δ | Native median | Swamp median | Native total | Swamp total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Workflow (ms) | 1 | 1,246.676 | 4,128.196 | +2,881.520 | 1,246.676 | 4,128.196 | 1,246.676 | 4,128.196 |
| Model turn (ms) | 0 | — | — | — | — | — | — | — |
| Gateway (ms) | 0 | — | — | — | — | — | — | — |
| Model calls | 0 | — | — | — | — | — | — | — |
| Cached input | 0 | — | — | — | — | — | — | — |
| Uncached input | 0 | — | — | — | — | — | — | — |
| Output | 0 | — | — | — | — | — | — | — |
| Reasoning within output | 0 | — | — | — | — | — | — | — |
| Total tokens | 0 | — | — | — | — | — | — | — |

Cached share of measured input (%) · Native — · Swamp —

## Interpretation

Pairs follow the selected archive order. Result digests cover normalized workflow findings and exclude timing, engine history and capacity samples. A matching incomplete result can include skipped reads.

The selected records cannot establish equal live network state, prompt cache conditions or the number of failed attempts outside this selection.
~~~~

# six-router v1 · Native and Swamp

Adjacent pairs · 20 · ops · Native first 10 · Swamp first 10

Saved definition · `redacted`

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

Each check counts only pairs with recorded audits for both replies. A dash means unknown. The relay can return a verified report even when the model reply differs.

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

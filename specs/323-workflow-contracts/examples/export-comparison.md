# export-check v1 · Native and Swamp

Adjacent pairs · 1 · ops · Native first 1 · Swamp first 0

Saved definition · `redacted`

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

Each check counts only pairs with recorded audits for both replies. A dash means unknown. The relay can return a verified report even when the model reply differs.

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

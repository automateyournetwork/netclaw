# Data Model: Spec 223

## Read route (fixture row)

| Field | Meaning |
|---|---|
| `namespace` | One of the seven specs |
| `method`, `path`, `operationId` | The documented operation |
| `actions` | Its `x-actions`, verbatim |
| `route` | `root` (`list:` action), `expand` (relationship sub-collection), `record` (`read:` action), `gap` |
| `target` | Candidate MCP form: `entity:<ns>.<name>`, or `entity:<parent> -> <relationship>`; null for gaps |

## Answer ledger (planner output)

| Field | Meaning |
|---|---|
| `requested` | Distinct requested records (the denominator; never the join result) |
| `covered` | Records with every requested fact resolved |
| `unresolved` | `{record: reason}`: `ambiguous`, `forbidden`, `no_path`, `not_visible` |
| `facts` | `{record: {fact: value}}` |
| `sources` | `{record: [source reference]}` per fact: root, path, record id |
| `retrieved_at` | UTC time of the read; `observed_at` only when the record supplies it; otherwise freshness `unknown` |
| `paths_tried` | Ordered path names per fact (bounded at 3) |

## Coverage assessment (`explain-coverage` output)

Per row: `in_force` (`yes`, `no`, `unknown`), `reasons[]`, `contributes_tier` (bool), `unclassified[]` (raw unfamiliar values). Per asset: `returned_effective_tier`, `expected_effective_tier` (highest contributing ordinal), `tier_note`.

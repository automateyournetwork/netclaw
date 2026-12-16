# Cisco IQ `query`: request shape, filters and paging

Sources (spec 224 re-checked the filter, paging and grouped-read rules against the OpenAPI text, fetched 2026-12-16):
- The `system.QueryRequest` and `system.QueryResponse` schemas in the iq-system OpenAPI spec (fetched 2026-12-16).
- The guide pages `/apidocs/mcp-server`, `/apidocs/browsing` and `/apidocs/relationships`, as quoted in issue #392 (read 2026-12-08).

The `query` tool's body mirrors `POST /api/system/v1/query`. The live server is authoritative: call `describe` first (see SKILL.md, "Describe first").

## Request members (`system.QueryRequest`)

| Member | Meaning |
|---|---|
| `from` (required) | Entity type as `entity:<namespace>.<entityName>`, for example `entity:assessment.finding`, `entity:asset.physicalAsset` |
| `fieldLabels` | Structured file exports only. Reject in JSON and grouped queries |
| `filter` | CEL expression, same grammar as a collection's `filter` parameter. Null means every resource the key may read |
| `select` | Field names relative to `from`. Null or empty returns the default projection. Rejected on grouped requests |
| `orderby` | Comma-separated `field asc|desc` terms. When null, the order is still stable (by resource id), so paging works |
| `max` | Page size. The guide caps it at **100** on this endpoint (default 25), although the schema bound reads 0-50000. REST collection limits do not apply to MCP. Use `max: 0` only with `count: true`, and never on a grouped read |
| `after` | Opaque cursor from the previous response. It is positional over `orderby`, so it only works with the request that produced it |
| `count` | Adds the full filtered total. On an ordinary read it is rejected together with `after`: send it on the first page only, and remove it when adding `after`. A grouped read counts buckets and accepts `count` with `after` |
| `expand` | Related resources to nest, keyed by alias: an object for to-one, an array for to-many. Each entry (`system.ExpandRelationship`) may carry `select`, `filter`, `orderby`, `max` (1-100), `expand`, `relationship`, `after`, `count` |
| `range`, `series` | Metric reads only (`from: metric:<name>`); an entity read rejects them. New in the 2026-12-16 schema |
| `groupby`, `apply`, `having`, `compute` | Aggregation. `apply` functions: `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, and `COUNT_DISTINCT` (used in the guide's example). `apply` keys start with `_` (`_count`). `having` filters buckets, for example `_failed > 0` |

Response (`system.QueryResponse`): `items[]` (required), `after` (null on the last page), and `count` (only when requested).

## Paging (mandatory)

1. Always send an explicit `max` of 100 or less and a stable `orderby`. When the sort key can tie across a page boundary, add `id` as the last term.
2. Copy `after` from the response into the next request. On an **ordinary read**, remove `count` and change nothing else (`filter`, `select`, `orderby`, `max` stay). Repeat until `after` is `null`.
3. On a **grouped read** (`groupby`/`apply`), `count` (buckets) may stay with `after`. A grouped read rejects `select` and `max: 0`, and orders only by its `groupby` or `apply` keys. A grouped read with no `groupby` returns one bucket and no cursor.
4. Require both `items` and `after` on every root page. Only an explicit `after: null` ends paging. Missing, malformed or repeated cursors are incomplete evidence.
5. If you stop early (error, time, size), the answer is **incomplete**. Say so, and give how many pages were read and that more exist.

**Nested lists.** Each to-many `expand` pages on its own, per parent and per relationship. Its `max` is 1-100. The response's `next` for that nested list goes into the same expand's `after` on a follow-up request for that parent. Keep the same expand and `orderby`. `count` on an expand is rejected together with `after`. A parent whose nested list has an unread page is incomplete. Never move a child cursor to the outer query or a sibling. Each structured expansion alias must be in its immediate parent’s `select`. Grouped joins use aliases without structured selections.

Example, page two of an ordinary read:

```json
{"from": "entity:asset.physicalAsset", "filter": "serial in ['<s1>', '<s2>']",
 "select": ["id", "serial"], "orderby": "serial asc, id asc", "max": 100, "after": "<cursor>"}
```

## Filter grammar (documented subset of CEL)

From the `filter` parameter text in the OpenAPI specs:

- Comparison `==`, `!=`, `<`, `<=`, `>`, `>=`; logic `&&`, `||`, `!`, with parentheses.
- String methods, in method form only: `contains` (case-sensitive), `icontains`, `istartsWith`, `iendsWith` (case-insensitive). Plain **`startsWith`, `endsWith` and `matches` are not supported**. Do not change the case sensitivity of a request silently: if the user asked for an exact-case prefix, say that only a case-insensitive prefix is available.
- Tag values (`tags.<key>`, including through a relationship) accept only `==` and list membership; every string method is rejected (422). Key existence (`"env" in tags`) works.
- List membership on scalar fields with literal values: `serial in ['FOC1', 'FOC2']`. Not allowed: `null`, Boolean or nested list elements (`x in [null]`), non-literal elements. An empty list matches nothing but still validates. On relationship traversals, chain equality with `||`.
- Array fields: element membership (`"prod" in scopes`). Map entries: constant keys (``tags.`cisco.assessment.securityAdvisories` == "true"``).
- Traversal: many-to-one or one-to-one by natural key, multi-hop allowed (for example `owner.effectiveEntitlementTier.ordinal >= 3`). Not allowed: one-to-many or many-to-many in a plain comparison, a polymorphic relationship immediately followed by another polymorphic one, chains beyond the hop limit. One-to-many needs `exists()` or `all()`, for example `coverages.exists(c, c.status == "ACTIVE")`. `all()` on an empty collection is `true`: it is not evidence of anything.
- UUID fields and to-one reference comparisons take UUID literals, not resource paths (400 otherwise).

## Null semantics (state them explicitly)

The [Browsing guide](https://iq.cisco.com/apidocs/browsing), as reviewed in [#465](https://github.com/automateyournetwork/netclaw/issues/465), includes null rows for inequality and negated comparisons on ordinary nullable scalar paths. Certain relationship paths have different rules. Make the intended treatment explicit during approval. Never change an approved expression at runtime. Keep `null` out of `in` lists.

- To include nulls: `softwareType != 'NX-OS' || softwareType == null`.
- To exclude nulls: `softwareType != 'NX-OS' && softwareType != null`.
- Report null-valued rows separately ("not set"). A filter and its negation do not always add up to the total.
- A missing map key behaves as absent: test key existence (`"k" in tags`) explicitly.

## Errors that mean "wrong field"

422 / `VALIDATION_FAILED`: "The expression names a field that the resource does not have or cannot filter on, or compares a field with a value of the wrong type or an enum value that the schema does not declare." Unknown names are rejected, never ignored. Review the schema within the stop and budget policy. Changes require approval. Do not guess a different name.

## Empty results

An empty `items[]` is a successful answer. Row-level policy can hide records outside the key's effective access. An empty answer is therefore **not proof of absence**. See the coverage rule in SKILL.md.

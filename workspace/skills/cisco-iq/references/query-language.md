# Cisco IQ `query`: request shape, filters and paging

Sources:
- The `system.QueryRequest` and `system.QueryResponse` schemas in the iq-system OpenAPI spec (fetched 2026-12-11).
- The guide pages `/apidocs/mcp-server`, `/apidocs/browsing` and `/apidocs/relationships`, as quoted in issue #392 (read 2026-12-08).

The `query` tool's body mirrors `POST /api/system/v1/query`. The live server is authoritative: call `describe` first (see SKILL.md, "Describe first").

## Request members (`system.QueryRequest`)

| Member | Meaning |
|---|---|
| `from` (required) | Entity type as `entity:<namespace>.<entityName>`, for example `entity:assessment.finding`, `entity:asset.physicalAsset` |
| `filter` | CEL expression, same grammar as a collection's `filter` parameter. Null means every resource the key may read |
| `select` | Field names relative to `from`. Null or empty returns the default projection. Rejected on grouped requests |
| `orderby` | Comma-separated `field asc|desc` terms. When null, the order is still stable (by resource id), so paging works |
| `max` | Page size. The guide caps it at **100** on this endpoint (default 25), although the schema bound reads 0-50000. Use `max: 0` only with `count: true` |
| `after` | Opaque cursor from the previous response. It is positional over `orderby`, so it only works with the request that produced it |
| `count` | Adds the full filtered total. Rejected together with `after` on a structured read, so send it on the first page only |
| `expand` | Related resources to nest, keyed by alias: an object for to-one, an array for to-many. Each entry (`system.ExpandRelationship`) may carry `select`, `filter`, `orderby`, `max` (1-100), `expand`, `relationship`, `after`, `count` |
| `groupby`, `apply`, `having`, `compute` | Aggregation. `apply` functions: `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, and `COUNT_DISTINCT` (used in the guide's example). `apply` keys start with `_` (`_count`). `having` filters buckets, for example `_failed > 0` |

Response (`system.QueryResponse`): `items[]` (required), `after` (null on the last page), and `count` (only when requested).

## Paging (mandatory)

1. Always send an explicit `max` of 100 or less and a stable `orderby`.
2. Copy `after` from the response into the next request and **change nothing else**. Repeat until `after` is `null`.
3. Send `count: true` on the first page only, if you want the total.
4. If you stop early (error, time, size), the answer is **incomplete**. Say so, and give how many pages were read and that more exist.
5. Results beyond the first page are silently missing unless you page. With 100 rows per page, multi-device queries usually need several pages.

Each `expand` entry pages on its own (`max` up to 100, its own `after`). If a to-many expand may hold more than its `max`, say that the nested list may be truncated.

## Filter grammar (documented subset of CEL)

- Comparison `==`, `!=`, `<`, `<=`, `>`, `>=`; logic `&&`, `||`, `!`.
- String methods, in method form only: `contains`, `icontains`, `startsWith`, `istartsWith`, `endsWith`, `iendsWith`. For example `hostname.istartsWith("rtr-")`.
- Scalar list membership on a field of the entity itself: `serial in ["FOC1", "FOC2"]`. Membership is not documented for relationship traversals or for Boolean, null, nested or computed elements. For several related records, chain equality with `||`.
- Key existence in a map: `"env" in tags`. Dotted keys use backticks: ``tags.`cisco.assessment.securityAdvisories` == "true"``.
- Many-to-one traversal by natural key, for example `product.manufacturer.name`. That is the guide's grammar example; `manufacturer` is not in the published `product.Product` schema, so do not use it. One-to-many traversal needs `exists()` or `all()`, for example `coverages.exists(c, c.status == "ACTIVE")`. Comparing a collection directly (`coverages.status == "ACTIVE"`) is rejected.

## Null semantics (verbatim rule)

"A comparison never matches a row where the field is null, except `== null`. This includes `!=` and a negated comparison." So a filter and its negation do not always add up to the total.

- `severity` on a finding is **nullable**. `severity == 'CRITICAL' || severity == 'HIGH'` silently drops findings without a severity. Add `|| severity == null` when the question is "all failing findings", and report the null-severity ones as "severity not set".
- To include nulls in a negation, write it explicitly: `softwareType != "IOS-XE" || softwareType == null`.

## Errors that mean "wrong field"

422 / `VALIDATION_FAILED`: "The expression names a field that the resource does not have or cannot filter on, or compares a field with a value of the wrong type or an enum value that the schema does not declare." Unknown names are rejected, never ignored. Call `describe` on the entity and fix the field. Do not guess a different name.

## Empty results

An empty `items[]` is a successful answer. Row-level policy can hide records the key's owner may not read. An empty answer is therefore **not proof of absence**. See the coverage rule in SKILL.md.

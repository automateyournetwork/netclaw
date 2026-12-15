# Research: Spec 224

## OpenAPI text (fetched 2026-12-15)

- `filter` parameter: "… case-insensitive substring, prefix, and suffix match (`name.icontains`, `name.istartsWith`, `name.iendsWith`) … other functions (such as plain `startsWith`, `endsWith`, and `matches`) are not supported." "Tag values in `tags`, including relationship paths, reject `contains()`, `icontains()`, `startsWith()`, `istartsWith()`, `endsWith()`, `iendsWith()`, `matches()` … return HTTP 422." "Boolean, null, or nested list elements (`tier in [null]`) … are not supported." "A polymorphic relationship immediately followed by another polymorphic relationship … not supported."
- `system.QueryRequest.count`: rejected with `after` on a structured read; "a grouped request accepts the pair"; grouped refuses `max: 0`.
- `select`: "Rejected on a grouped request."
- `orderby`: on a grouped request, "ordering by a field of a source resource is rejected".
- `system.ExpandRelationship.after`: "Opaque cursor from a previous response's `next` … use it only with the same expand and the same `orderby`." `count` rejected with `after`. `max` 1–100.
- `assessment.FindingResult`: `ERROR`, `FAIL`, `NOT_APPLICABLE`, `PASS`, `WARNING`.
- `product.VulnerabilityProductStatus.productId`: "Opaque product identifier referencing an advisory product within the same advisory." `product.SecurityAdvisory.affectedProducts`: "Catalog products … separate from the advisory's product-tree entries."

## Null semantics

Not settled by a fetchable source:

- `/apidocs/browsing` and `/api/help` return 403 to automation.
- Issue #392 quoted the browsing guide: "a comparison never matches a row where the field is null … includes `!=`".
- Issue #443 says Cisco documents path-dependent behaviour and allows a match.

**Decision:** write rules that hold under both readings (explicit null clauses; report nulls separately).

## Decision log

- The old rule "add `|| severity == null`" widened a requested positive filter (Q1). It is replaced by: keep the filter as asked, and count nulls separately.
- An exact visible `count` does not prove coverage. Account scope, row filtering and missing entitlement all reduce rows.

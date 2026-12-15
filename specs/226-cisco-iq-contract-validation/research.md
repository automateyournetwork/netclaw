# Research: Spec 226

- MCP 2025-03-26:
  - Lifecycle: `initialize` must succeed before other requests; the server answers with its protocol version.
  - Transports: SSE streams may carry notifications and requests before the response.
  - Pagination: `tools/list` returns an opaque `nextCursor`.
- OpenAPI (fetched 2026-12-15, `scratchpad/iq-openapi`):
  - `iam.EntitlementTierListResponse.items` is annotated in assessment but plain in iam.
  - `iam.FeatureAccessOverrideListResponse.items` is annotated in asset but plain in iam.
  - The old extractor kept the first declaration only, so it was order-dependent.
- The old list regex `[a-zA-Z]+\.` missed `service-delivery.*`, and automation was not read at all.
- Existing coverage handling (spec 223) already keeps unfamiliar coverage line statuses raw. A regression test is added.

# Data Model: Spec 226

- **Finding statuses** (new): `RPC_ERROR`, `MALFORMED_RESPONSE`, `INCOMPATIBLE_PROTOCOL`.
- **Finding extras**:
  - `trace_id` (32-hex, or null);
  - `before_api` (bool, HTML error pages);
  - `probe.evidence` (`lookup returned a result (name resolution not checked)` | `connectivity only: the name was not resolved`).
- **Fixture**: `relationship_variants[component][spec] = {field: targets}`. `listable_entities` now spans seven namespaces.

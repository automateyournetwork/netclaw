# Tasks

- [x] T001 (FR-001) Require pinned host keys on every normal SSH path, label a deliberate lab exception and prevent target substitution. See `reachability/collect.py` and `analyze.py`.
- [x] T002 (FR-002) Bind each REST source to an operator-selected endpoint and tenant, private references and optional CA bundle. Refuse insecure profile overrides and redirects. See `source_profiles.py`.
- [x] T003 (FR-003) Eliminate environment mutation, isolate cache reuse across profiles and enforce the same policy on targeted reads. See `server.py` and `analyze.py`.
- [x] T004 (FR-004) Publish registered settings and migration examples with explicit scope and secret handling. See `config/components/catalog.json` and `docs/REACHABILITY.md`.
- [x] T005 (FR-005) Pin the v1 regression to the two v2.1.57 file digests. Verify the original files remain unchanged.
- [x] T006 Run the regression and release gates, update operator guidance and record verification.

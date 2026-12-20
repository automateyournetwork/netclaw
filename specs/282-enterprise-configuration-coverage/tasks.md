# Tasks

- [x] T001 (FR-001) Refresh runtime, provider, authentication, MCP and capability rows with tests, live evidence where available and explicit limits. Keep unsupported Code Mode visible. See `config/enterprise-qualifications.json`.
- [x] T002 (FR-002) Union supported MCP shapes and account for scoped local, remote, disabled and custom integrations, even when an ID recurs. Discover agents, skills and workspaces independently. See `scripts/enterprise-compat.py`.
- [x] T003 (FR-003) Separate actual configuration and explicit usage or authorization declarations from product qualification. Mark missing or unsafe sources as incomplete. See `scripts/lib/enterprise_inventory.py`.
- [x] T004 (FR-004) Use the same discovery and gap counts in preview and matrix. Include restrictions, runtime, permissions, test and qualification evidence, without secret values or file paths in reports. See `tests/enterprise-compat/`.
- [x] T005 (FR-005) Align native reachability source references with optional defaults and test empty and supplied environments.
- [x] T006 Make the isolated unit gate reproducible with the suite interpreter and an explicit nonprivate fixture mode.
- [x] T007 Run the regression and release gates, update operator guidance and record verification.

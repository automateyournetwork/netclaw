# Spec 262: the reachability MCP server and skill (issue #481 milestone 10; AC35) — 2.1.39

#481 stays open.

- **FR-1 (server):** a registered stdio MCP server, `reachability-mcp` (component `reachability`), built on the existing engine and the CLI's shared `run()`. It has two tools:
  - `reachability_analyze(request | source, destination, protocol, port, tenant, compare, reference, max_devices, max_commands, max_age_minutes, max_references)`;
  - `reachability_sources()`.
- **FR-2 (operator-owned sources):** snapshot, testbed, BIG-IP list and credentials, inventory, cache, known_hosts and insecure TLS come only from the environment. The agent passes only the question. `reachability_sources` reports kinds and counts, never values.
- **FR-3 (typed outcomes):** `result`, `clarification`, `budget_exhausted`, `invalid_request`, `not_configured`, `collection_failed`. A collection failure returns only the error type, so no credential or device detail can leak. Budgets are bounded (1-50 devices, 1-200 commands, 1-1440 minutes of freshness, 1-8 references).
- **FR-4 (no address in results):** BIG-IPs are `name=host[:port]` or are named `BIGIP_1`, `BIGIP_2`, …, never by address. The CLI accepts the same `name=host` form.
- **FR-5 (SSH host keys):** with `REACHABILITY_KNOWN_HOSTS`, only pinned device host keys are accepted (paramiko `RejectPolicy`). Without it, the earlier accept-any behaviour remains, and the setting is documented as recommended.
- **FR-6 (skill):** `reachability-analysis`. It checks sources first, relays clarifications exactly, reports the verdict, scope and cited root cause, compares with a reference flow on request, and keeps remediation advisory.
- **FR-7 (integration surfaces, docs/ADDING-AN-MCP.md):**
  - registration and installer: the `config/openclaw.json` registration through `component-launch.py`, the installer-access contract, the isolated runtime requirements, env defaults, the catalog component, skill, surface alias and profiles (recommended, multivendor, full), the generated `catalog.sh` and `env-map.js`, effects, the installer function, plan and verify entries;
  - docs: README, SOUL.md, SOUL-SKILLS.md, TOOLS.md, `.env.example` and the server README;
  - HUD: the node and keyword routing;
  - tests: the contract suites.
- **FR-8 (gate repairs found on the way):**
  - `mcp-servers/reachability-mcp` had no recorded state, so reconcile's `catalog` surface failed on main;
  - `tests/reachability` and `tests/enterprise_compat` were undeclared suites, so the contract-suite manifest check failed;
  - `tines` had no effects entry, so the setup-installer shell audit failed.
  `tests/enterprise_compat` is renamed `tests/enterprise-compat` because suite ids cannot contain `_`.

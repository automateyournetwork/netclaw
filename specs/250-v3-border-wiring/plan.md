# Plan

1. `protected_analysis_service.py`: `GrantStore`, `validate_analysis_catalog`, `AnalysisBorder`, `AnalysisMember`.
2. `protected_service.py`: properties and bridge methods; route APPROVAL_V3, RESULT_V3 and ACK_V3; allowlist. `service.py`: the three iN2N handlers.
3. `protected_runtime.py`: `ScopedInference` awaits async gates. `protected_docker.py`: `analysis_catalog`, `analysis_steps`, `analysis_evidence`, async `stop_on`.
4. `scripts/lib/protected_foundry.py`: drop null-only tool-call text.
5. HUD: server routes, client allowlist, browser API, `AnalysesView`.
6. Tests: `tests/n2n/test_protected_analysis_service_250.py`, the 249 and Foundry additions, HUD node tests.
7. Live: `labs/foundry/qualify_service.py` on the GCP x86_64 VM with Foundry `gpt-oss-120b-dz`.
8. Docs and release 2.1.27.

## Tasks
- [x] Durable grant store, budgets and audit
- [x] Border and member services; iN2N handlers; bridge methods
- [x] Partial receipts carry verified evidence of finished steps
- [x] Guard translation fix for null-only tool-call text
- [x] HUD routes, client and Analyses screen
- [x] Tests (offline and HUD)
- [x] Live: two concurrent named operators; owner revocation mid-run
- [ ] Entra principals for v3, sub-agents, memory namespaces, context reauthorization (later specs)

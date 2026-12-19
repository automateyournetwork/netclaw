# Plan

1. `protected_analysis.py`: v3 schemas and validation, `AnalysisAuthority` (Border), `StepLedger` and `AnalysisBroker` (member), `policy_revision`.
2. `protected_contract.validate_payload`: dispatch the three v3 ids, nothing else.
3. `protected_runtime.py`: `InferenceFence.claim(maximum=, steps_finished=)`, `final_answer`/`usage` for N calls, `ScopedInference(analysis=)` with authorize-before and charge-after.
4. `protected_mcp.py`: `invoke_mcp(policy_selection=True)` and the v3 skill framing.
5. `protected_docker.py`: `validate_analysis_bindings`; `run(model_gate=)`; the agent tool list, prompt, relay check, guard call limit, per-step evidence, stop reasons and the result.
6. Guard: `ProviderFence` and `protected-guard.py` accept 2-65 for hosted providers; rebuild the guard image.
7. Tests: `tests/n2n/test_protected_analysis_249.py`; the protected and HA suites unchanged.
8. Live: GCP x86_64 VM, Foundry `gpt-oss-120b-dz`, five scenarios through `labs/foundry/qualify_member.py analysis`.
9. Docs: `docs/ENTERPRISE-COMPATIBILITY.md` status rows; release 2.1.26.

## Tasks
- [x] v3 schemas, domain-separated dispatch
- [x] Border authority: grant binding, ceilings, per-step and per-model-call authorization, token charging, audit
- [x] Member step ledger (durable, no replay) and broker
- [x] N-call inference fence bound to answered tool calls; relay authorize/charge
- [x] Policy-mode MCP invocation; v3 executor branches; guard call limit from the signed approval
- [x] 39 new tests; 1,729 protected and HA tests unchanged
- [x] Live: chain (5 dependent calls), revoke, budget, tokens, unknown
- [ ] Border service wiring, persistence, HUD, Entra principals, concurrency (spec 250)

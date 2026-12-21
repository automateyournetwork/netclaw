# Qualifying an evidence profile

Use the [offline exercise, registration examples and named access procedure](../../docs/AUTHORIZED-EVIDENCE.md). The [qualification record](verification.md) separates local verification from the remaining independent checks.

1. Start with a private, synthetic, replay-only profile and the existing reachability runtime. Check a complete case and both partial patterns. Observe zero remote reads.
2. Register an approved read-only adapter and narrow its trusted selectors, cost and lifetime. Use a test service. Verify reauthorization, stale refresh, timeout handling and the actual call count.
3. For named use, grant the specific integration, profile and resources on a protected Border. Review the corresponding member policy and the engine bytes. Confirm denied access for a second principal and a different tenant.
4. Compare a verified working flow under the same settings. Inspect gaps, evidence citations and review-only guidance. Never use a hypothesis to authorize a change.
5. See the [reachability guide](../../docs/REACHABILITY.md) for supported scenarios. Remove the opt-in profile and its grants for rollback. Retain audit history and any uncertain operations. Do not reissue an unresolved query.

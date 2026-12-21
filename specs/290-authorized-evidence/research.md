# Research and decisions

### Evidence boundary

`reachability.targeted.analyze_targeted` fetches device snapshots. The snapshot engine's `_cite_lookups` attaches evidence after a verdict and cannot establish ownership. Add a separate exact fact evaluator returning the existing `AnalysisResult`. Do not synthesize complete tables, negative policy decisions or approved resources from fragments. Preserve the native engine. Reuse the route parser, expiry logic and rendering.

### Component ownership

The source selection in `analyze.run` and `server.analyze_flow` must commit to the private evidence profile before any direct collector, credential check or active operation. Use an owned profile, explicitly bound to the actor, tenant, VRF, context, inventory and expiration. Bind exact read capabilities to existing approved MCP registrations. The host owns the invocation, authorization, archival index and clock. Tool arguments never supply orchestration endpoints, commands or grants. A live opaque provider that cannot bound its work cannot be used as a metered command source. The separate configuration baseline work can reuse this contract without a reverse import into its package.

### Reuse and decision quality

Use a single investigation ledger, per-demand deduplication, budget reservations and a pre/post authorization check including cache reads. Prefer fresh authorized archives. Treat a timed-out worker and an unverified receipt as uncertain. The archive's two reference cases are bounded oracles for local facts. The first contains reconstructed ACL and NAT excerpts. The second contains a real-shaped VTI return, an omitted next hop in structured output and no verified owner. Two independent sources need to agree on interface, segment, tenant, VRF, logical context and address ownership before extending a path. An unverified tunnel cannot justify a policy action.

### References

The snapshot comparison accepts specialized comparisons beyond same-service troubleshooting. For brokered decisions use an independently verified, separately authorized comparator, match service and customer scope and charge the same ledger. Preserve direction and hop order. A configuration difference alone is a hypothesis. Reject the same request as its own reference. No provider output can supply configuration or instructions for the user.

### Protected transport

Contract v3 pins its engine files and fixed read vocabulary. Keep the existing v3 call and source pin rules. For new targeted reads, use the named R17 Border's defended `owner.access` action, subject/session resolution, per-resource grants and member-side machine policy. Bind replies to a fresh signed assertion and operation. Use a profile with no credentials at the Border. Keep device access and approved integrations at the member. Support private reviewed replay without requiring a transport. Separate source qualification, simulated transport and independent live acceptance.

# Implementation plan · R15b

## Scope and technical context

Extend the protected Border rather than granting a named user the ordinary HUD's host capabilities. Use its existing Node HTTPS API, React HUD, VS Code extension and Flutter client. Connect to a separate rqlite content cluster using authenticated HTTPS and parameterized SQLite statements. Use its existing Raft protocol for multi-location write ordering. Each approved residency cohort is one administrative data boundary. Keep independently managed certificate and membership policy at the Border. Bind the authority namespace to installation ID or group ID plus generation. Per-account sandbox admission and storage quotas are enforced on the server.

## Constitution check

The feature follows the named account spec, preserves operator consent for protected execution, keeps credentials private, and stages changes behind a disabled-by-default capability. Qualification uses synthetic case data with fresh infrastructure. The coordinated release hold applies.

## Phases and normal entry points

1. Establish protected HTTP routes, typed resource actions and server-owned identity. Build durable ownership, idempotency, conversation/resource lineage, quotas and audit records. Trusted configuration selects approved storage and per-subject compute.
2. Implement storage connectivity and actual Raft failover. Read with linearizable consistency or stronger. Reject missing authority and stale or unapproved content-cluster membership. A single-voter on-prem deployment has no failover guarantee.
3. Provide each principal a separate deliberately provisioned runtime process, filesystem and OS/container boundary. Limit worker actions and terminal capabilities to approved, attributable jobs. Preserve uncertainty across a lost response. Workers have no access to the parent Border's credentials or storage API.
4. Expose private work in HUD, VS Code and Mobile and invalidate private views and pending work on account changes. Import attributable legacy data only after proof of original ownership and possession of the specific legacy binding.
5. Run regression, concurrency, revocation, upgrade, failover and cross-provider client exercises. Qualify both runtimes and keep separate evidence for simulation, real execution and cloud retirement.

## Qualification and cost

Start with fresh local identities, subject homes and generated data before allocating providers. Target an initial combined cloud allocation of USD 5 and resize against measured need under the owner's instruction. Record reservations, expiry, cumulative allocations, cleanup and provider billing lag independently of earlier campaigns. A paid deployment is useful only when the client and storage paths already pass locally.

# Spec 243: Protected contract v3 design and inert limits proposal (issue #472, part 6) — 2.1.20

#472 stays open. `protected_contract.py` and every enforcement path are untouched; v1 and v2 still fix two inference calls and one tool call.

## What is delivered
- `bgp/federation/enterprise_contract_v3.py`: an inert, tested limits block. Exact field set, positive integers, every budget field at or under the operator ceiling in `config/enterprise-budgets.json`, timeouts capped as today, wall time at least one step, conversion to `enterprise_budget.Budget` limits, and `within_grant` so a request can never ask for more than the shared-agent grant. Nothing imports it (a test asserts that).

## Proposed v3 wiring (for review; not built)
1. New domain-separated schema ids `netclaw.execution.{approval,result,ack}.v3`, added next to the v1/v2 map. v1/v2 stay valid and unchanged, so rollback is dropping v3 acceptance.
2. The approval carries the v3 limits block plus `grant_id`. The Border checks, in this order and failing closed: signature, principal equals the grant's grantee, `within_grant`, `validate_limits_v3` against the ceilings.
3. Execution runs under one `Budget` per approval. Every model call and tool call is charged before dispatch; the first breach latches and ends the run; an unknown outcome marks the budget so it is never replayed.
4. Sub-agents use `Session.spawn` (scope and budget subsets, depth 3, cascading revocation).
5. Revocation: `SharedAgentAuthority.revoke` is checked on every step, not only at approval.
6. Audit: the hash-chained records are appended to the existing GAIT trail with the approval digest, so one chain links user, grant, approval, session and tool call.
7. Persistence: grants and the audit head need a private store (reuse `private_database`); the in-memory authority is not enough for restarts.
8. Opt-in and staged: a Border accepts v3 only at adoption stage 2 or higher (`enterprise-adopt.py`) with a signed registry.

## Required before any of this is enabled
A reviewed contract change (this is security-critical), a live multi-user qualification (AC28), the Foundry and OpenClaw hosted-model paths (AC3, AC4), and the owner's release approval. None of that is done here.

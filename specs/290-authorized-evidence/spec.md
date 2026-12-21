# Authorized evidence for reachability and reference flows

**Branch** `290-authorized-evidence` · **Created** 2026-12-21 · [Request and acceptance matrix](https://github.com/automateyournetwork/netclaw/issues/481) · [Contributor replays](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7917286636)

## User scenarios and testing

### US1 · Explain a local firewall decision (P1)

A named engineer supplies a scoped flow and selected evidence. The local ingress binding and ordered matching permit are supported. Forward and reverse route excerpts are useful. The NAT output is paged and a historical VPN candidate is the only tunnel evidence. Report the local facts and ask for exact missing information. Neither a whole-path verdict nor a configuration recommendation follows from these observations.

### US2 · Establish who owns the next hop (P1)

An IOS XE lookup has a metric but lacks the next hop and interface. A second, independent lookup identifies a static return through a tunnel interface. Reconcile each capture once. Seek exact interface, neighbor and inventory agreement in this tenant and VRF, including logical context and HA. Stop before selecting any candidate firewall if the owner is unknown or ambiguous. Ask for a fresh grant before the next resource. Preserve hidden remote segments.

### US3 · Obtain missing evidence under existing authorization (P1)

A deployment has approved integrations for memory, topology, inventory, routing, firewalls, controllers and application delivery. Ask for facts through those integrations. Check the actual operator, resource, integration, command, arguments and scope. Reuse fresh answers and deduplicate equivalent demands. Reserve the full authorized cost before any dispatch. An unsafe, expired or inconclusive demand stops safely with a scoped explanation.

### US4 · Compare paths and identify justified action (P2)

An engineer provides a known working connection to the same service, or an approved memory lookup locates one. Verify its independence, scope, freshness and success before comparison. Explain forward and reverse route, ACL, NAT, selector, identity and application-delivery differences, distinguishing a demonstrated defect from a hypothesis. Provide reviewable advice with references and prerequisites. Apply no changes.

### US5 · Use the protected workflow (P1)

A signed-in HUD user can select a reviewed capability profile and see facts, gaps, provenance, budget and expiry. Exercise the actual protected authorization boundary with local test identities. Refuse other tenants, unissued delegations, unauthorized tools, model-supplied approvals and stale or untrusted records. Preserve the existing protected and standalone workflows when no profile is available.

## Functional requirements

- **FR-001** Carry the normalized tuple, direction, tenant, VRF, logical and resource context through each demand and answer. Treat translated tuples and reference flows separately within the shared budget.
- **FR-002** Preserve timestamps, provenance, evidence class, scope, completeness and reasons. Isolate stale, conflicting, paginated, clipped, malformed or mismatched answers. Never promote a targeted excerpt to a full device policy or RIB.
- **FR-003** Support same-capture IOS XE path recovery and interface-only return routes, targeted ASA routing, policy binding, local tuple decisions, NAT dependencies and VPN candidates. Distinguish missing access beyond a tunnel from an observed denial.
- **FR-004** Reuse existing trusted registrations through an extensible capability mapping. Verify argument grammar, tool and resource authorization before each use, including cache reads. No model-chosen commands, paths, transports, origin URLs, credentials, policy files or active traffic. No automatic native or full-configuration fallback.
- **FR-005** Control memory-first collection, deduplication, freshness, device and command attempts, tool calls, model/token cost where applicable, concurrency and elapsed time. Charge nested dispatch before execution, fence unknowns against retry and expose measured consumption. Preserve existing mandatory change control and independent authorization for active verification.
- **FR-006** Carry explicit dependencies across forward, return, NAT, VPN, HA, ownership, security, identity and application-delivery decisions. No adjacent query on a device chosen by name resemblance, a mere IP match, a stale hint or an ambiguous virtual address. Require independent owner evidence and new resource admission.
- **FR-007** Return scoped standardized verdicts with evidence, last verified boundary, intervening uncertainties and precise follow-up demands. An individual permit, route, inactive tunnel or translation never proves end-to-end reachability. Limit remediation to grounded advice and retain explicit review.
- **FR-008** Integrate with existing MCP, named HUD and protected execution paths. Enforce isolation and redaction throughout results, audit, memory and delegation. Preserve immutable profiles, source integrity, existing grants and unknown-operation handling. Changes to authority require explicit opt-in.
- **FR-009** Reconcile engineering evidence against all 82 original criteria and the required scenarios. Keep synthetic, archived, live and independently accepted results distinct. Document upgrade, rollback, configuration and remaining limits.

## Measurable outcomes

1. Both representative replay patterns return INDETERMINATE, preserve every supported local fact, reject unsupported conclusions, expose the next authorized demands and dispatch zero additional reads in replay mode.
2. A known complete case and a verified block produce the appropriate scoped results. A conflict, missing return dependency, weak reference, overlapping tenant or unverified owner cannot produce a spurious confirmation. Exercise active, stale and inaccessible tunnels.
3. Show the same authorized adapter being used by an actual MCP workflow. Verify refusal before any provider call, accounting before each allowed call, no repeat after unknown outcome, deduplication, stale refresh and targeted operation on at least 300 identities.
4. Exercise named access through the existing protected contract and HUD, including grants, wrong resource, revoked permissions and tenant separation. No live customer access is implied by a local integration test.
5. Regression, catalog, setup and release checks pass. The evidence record distinguishes local engineering from the reporter's separate enterprise qualification.

## Scope and edge cases

This is a follow-up to Specs 259–285 and 287, with the managed collection boundary from 289. Preserve the existing native scanner as an explicitly chosen mode. Keep targeted and snapshot evidence distinct. Additional cases include ECMP, time skew, changing grants, private topology, mixed VRFs, unowned addresses, duplicate results and conflicting provenance. No automatic traffic generation, device writes, paid calls, cloud provisioning or publication.

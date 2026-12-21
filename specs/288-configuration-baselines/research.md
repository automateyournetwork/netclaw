# Research for #533

The [request](https://github.com/automateyournetwork/netclaw/issues/533) permits a small set of operations and incremental delivery. The ten representative scenarios and the [discovery extension](https://github.com/automateyournetwork/netclaw/issues/533#issuecomment-7913089659) determine the test inventory.

## Trust and lifecycle

**Decision.** Use the standalone protected Border's existing `owner.access` bridge. Recheck named grants and explicit tenant assignments in the [R17 transaction](../../mcp-servers/protocol-mcp/bgp/federation/named_review_store.py). Reuse the [independence checks](../../mcp-servers/protocol-mcp/bgp/federation/named_reviews.py) and append one redacted audit event per transaction. Refuse unavailable, open-lab and HA paths. Store keys under a reserved installation and generation namespace. Preflight access before reading local sources and recheck identity, revision, resource grants and time before returning.

**Rationale.** A HUD control cannot enforce resource authority. R17 already resolves sessions, CSRF, directory entitlements, revocation, attested people and GAIT delivery. Its policy supports integration, tool, workflow and device dimensions. A selected tenant is a lookup key requiring explicit coverage by the subject's grant. A broad pre-existing allowance alone must never enable a new operation. Avoid widening protected v3 or creating parallel accounts. Quorum history requires separate work.

## Tool placement

**Decision.** Add an optional FastMCP stdio component with a pure standard-library core. Give the installed tool an operator-selected, single-scope, private offline snapshot and a dry-run surface. Give the Border its own current source and store. Keep private approvals and execution out of the tool contract. Provide a dedicated skill. Check the full installer and capability registry.

**Rationale.** The existing analysis server executes constrained SQL, the Nautobot integration runs vendor jobs and reachability has a fixed two-tool contract. Reusing one as a privileged baseline manager would couple unrelated authorization. The checked-in [reachability adapter](../../mcp-servers/reachability-mcp/README.md) demonstrates the optional component pattern. The two integrations can share validated facts without extending protected command access.

## Evidence and standards

**Decision.** Normalize scoped facts in bounded adapters with no credential schema. Require exact identity, timestamp, field coverage and provenance. Select only permitted sources. An in-process broker may call an existing approved MCP adapter after reservation. A partial response may supply individually qualified fields only when an explicit task contract permits them. A route lookup from [Spec 287](../287-reconcile-parser-evidence/contracts/route-evidence.md) never proves a full routing table. An unsupported input yields a gap, even when most devices agree.

**Rationale.** Repeated lines may be repeated mistakes. Treat prevalence as review evidence and extract only supported facts. Require explicit human resolution and use declarative comparisons and typed substitutions. No general expression evaluator, shell, network template lookup, direct SSH or parallel credential store. Plain text and Markdown are the initial document inputs. Private Git reads are limited to a pinned local commit and a fixed file under operator control.

## Existing workflows

**Decision.** Normalize manual or authorized schema descriptions and bind immutable workflow identities. Exercise the checked-in [Itential gateway](../../itential/gateway-services/services.yaml) NetBox query with typed inputs and an isolated stub of its network boundary. Use adapter tests for the external job, service request and change cases. Bind preflight and separate follow-up evidence to an exact action and state. The [named change admission](../../mcp-servers/protocol-mcp/bgp/federation/named_change.py) retains its own fresh ServiceNow decision, baseline, rollback and spent markers. Decline unsupported live sends.

**Rationale.** The existing named adapter is a narrow interface-description operation. Repurposing it to launch an arbitrary playbook would bypass its contract. A drifted baseline, expired exception or changed inventory must invalidate earlier validation. A new approval cannot make an uncertain external receipt safe to retry. The existing gateway device-show example does not establish trusted host identity for a production rollout. No such workflow is invoked.

The first real decorator import revealed an unintended null property named `max 200)`. An unquoted comma split the inline description. Quoting that scalar restores the documented schema and preserves the exact service inputs. The regression uses the actual decorator and unchanged CLI entry point with a simulated NetBox transport.

## Delivery and qualification

Keep evidence for synthetic tests, actual local integrations, authenticated protected requests, read-only device replay and live automation separate. The [enterprise issue](https://github.com/automateyournetwork/netclaw/issues/472) and [reachability issue](https://github.com/automateyournetwork/netclaw/issues/481) retain their own acceptance. This work cannot move either matrix by inference.


## Qualification follow-up for AC68–AC73

The named catalog already hashes its complete owner-published template into the protected plan. The named transaction checks that digest at preparation, claim and send. This lets an operator bind a tenant to one supported service without adding a client argument, an environment-selected bypass or an extra deployment surface. The implementation uses a bounded private source read and the current named bank. No Git or provider access occurs in the transaction. Only the standalone authority can opt in. The integration test uses the existing HTTPS NetBox, ITSM and RESTCONF fixtures on loopback. A local conditional update of the fixture exercises actual admission and verification. No live change is authorized by this specification.

## Integration findings after the initial ledger

The [authorized evidence broker](../290-authorized-evidence/spec.md) now supplies a tested ledger, registration checker, signed member read and SDK adapters. Its flow contract requires host pairs. A compliance rule has no packet, so the resource contract must validate the actual selected fields and resource without inventing a destination. Keep the two profile directories and grants separate. The existing in-process adapter remains useful for a trusted caller with managed route evidence.

The public criteria describe scheduling semantics, traceable provider identifiers and configurable event handling. The first tests used callbacks. A durable recipient inbox and a real external schema and receipt transport can establish the mechanics offline. An operator still needs to enroll the exact data sources, approve the mapping, configure a scheduler and qualify the target platform. No scheduler registration or actual external service submission belongs in a source verification run.

The existing `review_reachability` function accepts a trusted result but lacks a protected call site. The named analyzer has access to the verified object before projection. Make that the only origin for an automatic recommendation review. Preserve its original operational verdict and require review even for a compliant proposal.

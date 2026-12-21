# Reconcile incomplete parser evidence

**Feature branch** `287-reconcile-parser-evidence` · **Created** 2026-12-21 · **Scope** [#534](https://github.com/automateyournetwork/netclaw/issues/534), AC01–AC20.

## User scenarios and testing

### US1 · Recover the missing hop (P1)

A network engineer asks which next hop a router selected for one address in a named routing instance. A successful parse shows a metric without the hop or interface. The engineer needs a usable answer without another login or command.

**Independent test.** Replay a single authorized IOS XE IPv4 lookup with a short static descriptor, then a pair of descriptors with distinct interfaces. Each missing field must point to its own original line. The existing metric and traffic share must survive.

1. Given a complete path, validation retains its values and source.
2. Given only a metric and matching original lines, validation recovers the missing fields, recording their origin separately.
3. Given inconsistent values or uncertain path alignment, the result identifies the conflict or gap and makes no routing decision from it.

### US2 · Keep evidence in scope (P1)

An operator needs to distinguish a successful command from a trustworthy answer. **Independent test.** Change one of the tenant, invocation, device, routing instance, command, prefix or observation time in a replay. None of the unrelated data may fill a gap. Missing, stale, oversized, paginated or unsupported evidence must say why it is unusable. The operator can review safe field provenance without exposing arbitrary device text.

### US3 · Use a lookup during reachability analysis (P2)

A path investigator needs to know the next fact to collect. **Independent test.** Provide only a matching targeted lookup to communication analysis. Show the observed paths, their sources and next evidence needs. Keep the end-to-end verdict indeterminate. A different tenant or flow must not inherit the observation. Never pick one of several possible downstream owners by guesswork.

### Edge cases

Handle a missing selected marker, a descriptor with the longer timing clause, repeated or omitted indices, unknown interface text, conflicting addresses, a prefix covering the queried host, extra route blocks, an empty response, embedded instructions, parser errors and a newer parser that already retained both fields. Limit work before processing an unbounded response.

## Requirements

- **FR-001** Bind the structured observation and original response to one authorized operation, its timestamp, parser identity and version where available, tenant, device, platform, routing instance, command and queried destination. Expose no caller-controlled authority. AC01, AC06, AC07, AC14.
- **FR-002** Evaluate the fields required by a targeted next-hop lookup independently of parser success. Recover only explicit, validated single-path and multipath attributes with unambiguous association. AC02–AC05.
- **FR-003** Preserve the original structured values, flag conflicts and show field-level source, validation, missing attributes and evidence limitations. Reject stale, truncated, unsupported or mismatched material. AC08–AC10.
- **FR-004** Retain current command restrictions, deadlines, audit and budgets. Recovery must issue zero additional commands. Treat device text as untrusted, without publishing raw output, secrets or executable instructions. AC13–AC15.
- **FR-005** Allow communication analysis to consume bounded scoped observations without representing them as a routing table, forwarding proof or a path verdict. AC11, AC12, AC17.
- **FR-006** Provide a documented extension boundary, regression cases, an end-to-end reproduction and an operator guide separating deterministic recovery from interpretation. AC16, AC18–AC20.

### Key entities

An invocation identifies one read within a particular scope. A route observation identifies one returned prefix and its ordered paths. A field records value, provenance and validation. A quality finding explains a restriction on use. A communication investigation can cite observations within its scope.

## Success criteria

- **SC-001** Both reported short-descriptor cases recover the expected next hop and interface for every path, retaining the original metrics. One command per lookup and zero retries for reconciliation.
- **SC-002** All twenty requested regression categories have test evidence. No mismatched, ambiguous or incomplete case is promoted to a usable path.
- **SC-003** A route-only investigation reports its precise evidence and zero conclusive end-to-end verdicts. No sensitive test marker reaches ordinary results or logs.

## Assumptions and clarifications

The reporter's [independent update](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7914046897) found both live scenarios indeterminate. The independent matrix remains 1 passed, 20 partial, 60 blocked and 1 inapplicable. The [upstream fix](https://github.com/CiscoTestAutomation/genieparser/issues/1014) proceeds separately. Restrict recovery to the demonstrated targeted IPv4 lookup family. Unsupported families retain existing access paths. Original evidence stays transient under the collecting integration's authority. No extra read, broad configuration snapshot, protected grant expansion or live network access follows from this work.

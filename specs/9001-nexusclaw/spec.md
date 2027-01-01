# Spec 9001 · NexusClaw after CatClaw

**Branch** `9001-nexusclaw` · **Created** 2026-12-29 · **Target** NetClaw 2.2.8

**Product direction** The owner requested the CatClaw experience on both Nexus switches. Each switch should be able to explain its own fabric, corroborate a peer's troubles and inform its existing parent. The builder owns all qualification exercises. Operators see their network.

**Scope** Extend [Spec 9000](../9000-edge-border-c9300/spec.md) and the [2.2.7 preview](../../docs/releases/2.2.7.md) for a two-leaf virtual data center. Assess every CatClaw capability. Where a platform or permission prevents an operation, give the operator the evidence, limitation and safe next step. A completion claim must state its scope and any remaining gaps.

## User Scenarios & Testing

### User Story 1 - Operate the local switch (Priority P1)

An operator signs into either switch, checks health and finds the affected tenant, endpoint, circuit or routing neighbor. They can start in the same place as on CatClaw, arrange their preferred views and move between dashboard, visualization, chat and evidence without losing their place.

**Why this matters** A leaf can have a working management address and an unusable overlay. An operator needs the relationship between layers.

**Independent test** Sign into both switches from one browser and inspect one local and one remote endpoint at each.

1. Given a working lab, opening a switch shows its own identity, evidence age and status. Switching tabs preserves the other switch's user and layout.
2. Given a learned endpoint, following it shows tenant, segment, local attachment or remote tunnel and the available routing evidence. Conventional questions have equivalent answers in chat and Canvas.
3. Given an absent sensor or an unreadable protocol, the corresponding view distinguishes unsupported, disabled, unknown and stale observations from healthy ones. No data is invented.
4. Given two viewports, moving, resizing, hiding and restoring cards does not hide the last warning or interfere with read and change controls.

### User Story 2 - Reason about trouble together (Priority P1)

A local NexusClaw recognizes a change. Its peer compares observations and exposes scope, timing, plausible impact, competing explanations and the next safe read. Their existing parent can read the finding, its uncertainty and its recovery.

**Why this matters** An isolated observation often cannot distinguish a cable issue from a telemetry gap or losing contact with an agent.

**Independent test** Exercise two identities with a lost adjacency, missing observation, peer interruption and recovery. Confirm what each observer and the parent can actually know.

1. Given healthy neighbors, a lost adjacency creates evidence on the observing side. Fresh corroboration strengthens the diagnosis. An unavailable observer leaves an explicit uncertainty.
2. Given a fault followed by missing data, the fault remains unresolved. Repeated reads of one sample never count as independent recovery observations.
3. Given a temporarily unreachable peer, the local view stays usable. The agent reconnects and repeats bounded reads when allowed. It cannot repair switch configuration by itself.
4. Given a parent with an existing read grant, health can travel through that relationship. There is no additional receiver. Access loss and delivery failure are visible and cannot be claimed as delivery.

### User Story 3 - Use trusted specialists and governed changes (Priority P1)

An operator can consult NetBox, pyATS, CVE and PSIRT specialists on each switch. They can prepare an exact change, review the effect, approve, apply, verify and audit it under the active policy.

**Why this matters** A hypothesis, an advisory match and a verified fault call for different responses.

**Independent test** Verify all four identities per leaf. Exercise creation, inspection, update and removal of a harmless lab object on the permitted target and test denials offline.

1. Given a valid switch identity, the role and change policy determine access. Machine members have no human login or authority to write.
2. Given an absent inventory record, a candidate advisory or an unanswered member, the view shows the distinction and source. Escalation provides guidance without inventory edits, unsolicited communication or quarantine.
3. Given a proposal, approval alone sends nothing to the switch. Drift, misdirected authority, uncertain outcomes and expired approvals block application or retry until resolved.

### User Story 4 - Install, verify and explain the product (Priority P1)

A maintainer can prepare a versioned deployment, identify external dependencies, check both switches and restore the last working revision. A reader can follow the README to a dedicated NexusClaw guide and understand exactly what the demonstration proves.

**Why this matters** A lab demonstration should be repeatable, reviewable and safe to describe publicly.

**Independent test** Inspect a clean build, perform the documented checks and compare every release claim against the builder's evidence.

1. Given an empty builder workspace, there is a reproducible package with no private identities, captured network data or test controls. Recovery instructions distinguish persistent and volatile state.
2. Given the full set of network exercises, the builder records observations, the agent interpretation and any mismatch. Operators cannot access exercises in the product.
3. Given a release draft, the project README, Nexus guide, article and social drafts all distinguish live results, isolated tests, prerequisites and unverified platform features.

### Edge cases

- Overlapping tenant addresses, conflicting paths, changed hostnames, unnumbered links, multiple equal-cost paths and a silent observer require explicit ambiguity.
- A previous peer observation, a backward clock, counter rollover, a duplicate event or exhausted read allowance cannot be treated as current success.
- A partial snapshot must retain unaffected evidence. A failed change cannot silently become successful on a restart.
- An operator may lose the dashboard while a local collector continues to run. A fresh login may target a different role on the other leaf.

## Requirements

### Functional requirements

- **FR-01** Each leaf must run its own NetClaw Edge, local observation, federation identity and four machine-only specialists on that switch. Identify every dependency that operates outside the switch.
- **FR-02** Sign-in must use the switch's authentication policy and distinguish roles. Sessions and private preferences must remain scoped to their user and switch. Dashboard access must use trusted private HTTPS.
- **FR-03** Provide a CatClaw capability inventory covering dashboard controls, cards, diagnostics, visualization, memory, clients, alerts, changes, install and recovery. Classify each as verified, available with stated limits, unavailable or still outstanding. Do not score an outstanding item as parity.
- **FR-04** Correlate interfaces, CDP and LLDP, routing and forwarding, OSPF, IS-IS, BGP, EVPN, VXLAN, VRFs, L2 and L3 VNIs, MAC and IP learning, anycast gateways and redundancy. Distinguish FHRP, BFD, multicast, port channels and virtual port channels when present.
- **FR-05** Show the last verified result and age of syslog, SNMPv3, gNMI, NX-API, NETCONF and RESTCONF. Separate configured listeners from received events and active read checks. Protect credentials throughout.
- **FR-06** Support ordinary questions about the same evidence, including follow-ups, reachability and incidents. Explain what cannot be proven by control-plane state. Never report that traffic passed without a relevant measurement.
- **FR-07** Support reciprocal, permission-scoped observations and bounded liveness checks. Keep the measured network distinct from the relationship between agents. Avoid disclosing private configuration, credentials or user chat to a peer.
- **FR-08** Track incidents, recovery and uncertainty within the existing agents. Correlate independent observations and identify their sources. Let the existing authorized parent see bounded health information. No separate monitoring service.
- **FR-09** Display source, age, scope and status for all four specialist roles. Separate vulnerability candidates from confirmed exposure, and missing source records from confirmed drift.
- **FR-10** Maintain proposal, approval, explicit apply, guarded verification, rollback information and audit for bounded resource lifecycles. Recovery of observation and agent connectivity is allowed. Switch repair, external notifications, quarantine and inventory updates require explicit authority.
- **FR-11** Provide a versioned build, preflight, operating guide, rollback and release evidence. Existing Catalyst installations must keep their current default behavior.
- **FR-12** Keep exercises, case identifiers, expected answers, test-only routes, test data and fault injection out of all shipped runtime surfaces. Run and grade the exercises independently.
- **FR-13** Produce a top-level README update, a NexusClaw README, release notes, a modern_website article and LinkedIn and short social drafts. Omit private topology, credentials and identifying captures. Keep publication separate from drafting.

### Key entities

- **Leaf and specialist** identify which switch owns an observation and which role collected it.
- **Fabric observation** associates measured state with time, scope, origin, limits and relevant dependencies.
- **Incident** ties one or more observations to a condition, impact, confidence, next read and recovery evidence.
- **Change record** ties author, target, proposal, approval, baseline, result, rollback and uncertainty together.
- **Qualification record** is builder-owned evidence containing a test expectation, independent observation, actual interpretation and assessment. It stays outside the operator experience.

## Success Criteria

### Measurable outcomes

- **SC-1** Verify two distinct on-switch agents, eight local specialist identities, reciprocal peering and a separately authenticated observation of each leaf by the existing parent. Retain evidence of which services remain external.
- **SC-2** Account for every capability in the CatClaw inventory. Prove the core sign-in, card layout, visualization, chat, Canvas, comparison and approval paths in the designated lab or identify the failed gate by name.
- **SC-3** Run 100 distinct network assertions against the two-leaf lab. Independently grade 100 corresponding ordinary language answers. Report network passes, explained limitations, failures and exclusions separately. Neither synthetic faults nor test-specific answers may inflate a live count.
- **SC-4** Run 100 independent offline fault and uncertainty tests, including stale and mismatched identity. Demonstrate a fault, loss of evidence and recovery with two isolated real agents. No false recovery or unauthorized change.
- **SC-5** Verify all requested management feeds individually on both switches. Prove the bounded change lifecycle and restoration on the authorized switch. No change to the other leaf's forwarding configuration.
- **SC-6** Confirm zero shipped test features, run Catalyst regressions and inspect the final install package. Every acceptance claim has a recorded outcome and a stated platform boundary.
- **SC-7** Deliver all five publication materials plus release notes. No private lab details or unsupported performance, security or self-healing claims.

## Operator follow-up · 30 December

The owner requires live evidence from each installed leaf. A passing test, a visible panel, an advertised remote skill and a returned task are four different observations. Keep missing data visible. Never insert exercise packets, observations, canned answers or example records in the live product.

- **FR-15** Match the CatClaw dashboard and visualization inventories separately, including conditional protocol cards and the visualization-only tree. Identify absent operator workflows even where the leaf exposes richer fabric evidence.
- **FR-16** Show the measured system queuing policy, priority, bandwidth allocation and available counters alongside network QoS. A policy percentage cannot establish load, drops or congestion.
- **FR-17** Receive bounded NetFlow and IPFIX records on the switch. Attribute records to their real observation point and exporter. Separate native exports from on-box software and interface deltas. Expose age, protocol, talkers, traffic mix and history in the dashboard, visualization and local answers.
- **FR-18** Allow only an explicitly scoped packet source. Limit traffic, capture duration, size and access. Exclude management, payload content, arbitrary filters, interface selection outside the installation allowlist and raw command input. Keep export local and session protected.
- **FR-19** Discover the paired leaf's remote specialists and the parent's Jev capabilities through authenticated NCFED. Use existing grants only. A signed-in operator can send an explicit bounded read or advisory request, see its destination and receipt, and retrieve only their own answer. An advice response cannot cause a device change.
- **FR-20** Recover the private connection without changing trust, privileges or routing. Verify both dashboards, authenticated event delivery, current evidence, four specialists per switch and parent acceptance independently after deployment.
- **FR-21** Let an operator opt in to a named HTTPS dashboard link, switch name, known release and six local protocol checks for the existing pinned parent. Bind every check to the inventory observation time. Empty or incomplete evidence cannot assert a pass. Keep the leaf-to-leaf projection unchanged. The link leads only to this switch's normal authenticated dashboard. Show different leaf identities, counts, observation freshness and check results in the parent HUD. Verify the published data and the rendered links separately.
- **FR-22** Give the parent separate incident counts, switch gauges, fabric and management checks, member liveness and specialist assessments. Missing evidence or unresolved findings prevent an overall green verdict. Preserve provider timestamps, identify previous evidence and distinguish release candidates from confirmed device exposure. Never sum overlapping advisory and CVE references. An expired inventory must display as stale. Keep the existing grants and use only a bounded, read-only handoff for optional feed and member summaries.
- **FR-23** On the switch, describe a peer's incident report in terms of coverage, open incidents, uncertainty and observation time. Zero open incidents cannot attest to the peer's security. Make that distinction visible in Incident watch and in local answers without widening the peer inventory or running a specialist task.
- **FR-24** Preserve the oldest source time across the Cisco disk cache, provider memory and dependent CVE results. Distinguish a successful lookup from a security verdict. On an authorized CVE check, compare the Cisco references with the dated CISA Known Exploited Vulnerabilities catalog. Report coverage, unavailable evidence and incomplete lookups explicitly. Keep the catalog local to the provider, send CISA no device or query details and require separate platform review even for a listed CVE.
- **FR-25** During a requested pyATS check, run AEtest on the original Genie parse of the authorized sample. Assess observed OSPF, IS-IS, EVPN, NVE and VNI states plus CPU and memory. Distinguish test outcomes from parser agreement and security coverage. Incomplete inputs and absent runs remain unknown. Reuse the existing provider process boundary, read list and grants.

## Assumptions

The owner selected a virtual two-leaf NX-OS proof of concept with an IOS core, four logical endpoints, an existing Itential Gateway and an approved private access path. Physical-only behavior, external authentication servers and production change control require separate qualification. No new public listener, external receiver, unapproved traffic disruption, switch reload, publication or social send follows from this specification.

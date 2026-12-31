# Implementation plan · NexusClaw

**Branch** `9001-nexusclaw` · **Date** 2026-12-29 · **Input** [Spec 9001](spec.md)

## Summary

Deliver a qualified two-leaf deployment and maintainable source for NetClaw 2.2.8. Start with the [preview](../../docs/releases/2.2.7.md). Test the boundaries first, implement per story, qualify an isolated release build, then update both lab instances and grade them using independent network observations. Keep operation, qualification and editorial review separate.

## Technical context

**Language/Version**: Python 3.12 in the current isolated environments, Python 3.10+ builder utilities, Node 24.19+, JavaScript, TypeScript and existing client languages.

**Primary Dependencies**: Existing FastMCP, Starlette, NX-API, gNMI, NETCONF, RESTCONF, Docker, NCFED, Vite, React, Three.js and the builder's isolated pyATS environment. No new receiver or full runtime stack on the management host.

**Storage**: Separate per-switch Edge, peer and member state. Existing audit and SQLite change stores, bounded atomic incident records, scoped browser preferences, private builder artifacts. No scenario artifacts in release payloads.

**Testing** Pytest, Node tests, browser workflows, clean install inspection, virtual switches, an isolated two-agent exercise and independent parallel console reads. Report CI separately.

**Target Platform** NX-OS 10.6(2)F in an isolated CML lab with two Nexus 9300v images and one IOS core. Production hardware and reload persistence require independent acceptance.

**Project Type**: Existing Edge product profile, on-switch agents, build tools and guides.

**Performance Goals** Avoid network calls on every UI redraw. Keep status reads bounded and shared. A change in health should be queued within two reporting intervals while channels are available. Preserve the existing liveness window, read quotas and an interactive reserve. No unbounded history or queues.

**Constraints** Use switch AAA, least-privilege collectors and signed-in sessions. Preserve previous results on incomplete reads. Do not add a test page, command, public bridge, new Gateway process or autonomous switch changes. Keep the existing Catalyst path as default.

**Scale/Scope** Two leaf authorities, four specialists per leaf, one parent, four logical hosts, 100 live assertions, 100 language assessments and 100 offline perturbations. Every unqualified surface remains visible in the capability inventory.

## Constitution check

| Principles | Design gate | Verification |
|---|---|---|
| I–IV, VIII–IX | Baseline before action, retain GAIT, rollback, no production action or automatic repairs | Check identity, drift, approval and uncertain outcomes. Compare snapshots before and after. |
| V–VII | Reuse the existing Edge MCP, native observation tool and machine-only members | Fixed inputs, read grants, integration and compatibility tests |
| X–XIII | Update dashboard, visualization, catalog, skill, environment and guides as one release | Validate catalog, manifests and distribution contents. No private network material in Git. |
| XIV–XV | Respect publish authority and leave IOS XE defaults intact | Independent regression runs and drafts pending review |
| XVI–XVII | Spec, plan, tasks, execution, qualification, article | This directory plus website draft and short posts |

The profile is externally deployed, as is Spec 9000. It does not add an always-on agent component to global OpenClaw installations. The component catalog and MCP documentation must explain this boundary. The owner requested modern_website as the editorial destination.

## Project structure

### Documentation

[Research](research.md) · [Data model](data-model.md) · [Contracts](contracts/edge.md) · [Qualification steps](quickstart.md) · [Tasks](tasks.md) · [Verification](verification.md)

### Source code

- `mcp-servers/catalyst-edge-mcp/nxos/` holds the collector, typed tables, local answers, session-aware surfaces, health, approved actions and static dashboard.
- `mcp-servers/protocol-mcp/bgp/federation/` owns the existing authenticated transport. Only opt-in Nexus publication may project a Nexus summary.
- `ui/netclaw-visual/src/viz-edge/` and `deploy/catalyst-edge/` own visualization source, distributable assets and on-box processes.
- `scripts/catalyst-edge/` holds builder and preflight tools. The default Catalyst kit remains independently testable.
- `tests/nexus_edge/` holds synthetic fixtures, product boundary checks and independent qualification code. Private network inputs stay off Git.
- `docs/nexusclaw/`, `docs/releases/` and the separate modern_website content tree explain the results.

## Dependency sequence

1. Establish observation, identity and product boundary tests.
2. Add per-user dashboard controls, evidence, fabric reasoning, client adapters and measured visualizations.
3. Add durable health, per-recipient inventory receipts and incident explanations. Validate recovery and isolation with fixtures before live use.
4. Verify specialist results, governed changes, package and rollback. Keep active switch changes scoped to the existing approvals.
5. Exercise both leaves and independently grade the product. Reconcile evidence, document limits and produce reviewable release collateral.

## Follow-up deployment order

Inventory cards and visualization panels separately. Verify real switch outputs and peer permissions. Cover new trust, parsing and expiry rules with regression tests, then share typed evidence across local answers, cards and visualization. Extend the existing single-switch observer, private Edge service and Border only. Match remote results against pinned, currently available peers and a local session. Keep the catalog, packet outputs, model state and release input manifests independent. Keep private evidence outside the release. Verify changes on the first leaf, then the second, and inspect both from the parent.

## Complexity tracking

The second image shares one implementation across the border and all four specialist roles. Existing private HTTPS and service dependencies remain explicit. No new application database, long-running test process or separate receiver is introduced.

## Qualification follow-up · member shutdown

Both virtual hosts retained a former member with exit code 137 and no OOM indication. On an isolated copy of the qualified image, the ordinary Docker stop also exceeded its eight-second deadline. Interrupting the same member allowed its Python cleanup to complete. For the existing rolling-upgrade goal, exercise normal stop as a first-class lifecycle path. Interrupt only the connection loop, close the channel and runtime and always release the database. Verify all four roles in a network-isolated namespace, including a failed connection, re-enrollment protection and restart with the same identity. Keep qualification inputs out of the product.

# Feature Specification: NetClaw Border on Itential Gateway 5

**Feature Branch**: `222-itential-gateway-border`
**Created**: 2026-12-13
**Status**: Implemented (experimental), released in NetClaw 2.1.0
**Release**: NetClaw 2.1 (first spec of the 2.1 series; experimental)
**Input**: User description: "NetClaw 2.1 foundation — NetClaw Border on Itential Gateway 5. A NetClaw image built from the official Itential Gateway 5 image, with a fresh NetClaw Border (and optional Risk members) installed on the gateway itself. The Platform sees only the Border, as an always-on gateway service; members are never exposed directly. Bidirectional with the Itential Platform; persistent Border with a HUD URL and its full surface."

## Context and series

NetClaw 2.1 brings a NetClaw Risk (Border plus members) to the Itential Platform. This is 100% new work: a new image, a new Border and new members, built for the gateway. No existing NetClaw install, deployment or image is reused or adopted. This spec is the foundation. It delivers the place the Border lives (a Gateway 5 container with NetClaw installed on it), keeps the Border persistent, and makes it visible to the Platform as one gateway service.

The 2.1 series:

| Spec | Scope |
|---|---|
| **219 (this spec)** | NetClaw-on-Gateway image; fresh persistent Border and members inside the gateway; gateway registration; Border exposed to the Platform as a gateway MCP service; the Gateway 5 service pattern (Python, OpenTofu, Ansible) |
| 220 | NetClaw → Platform: admin, build and operate (full refresh of NetClaw's Itential skills and Itential MCP) |
| 221 | Platform → NetClaw: FlowAI agents (agent to agent), workflows and an integration model call the Border |
| 222 | Itential identity and RBAC for the HUD, VS Code, Mobile and Slack |
| 223 | Work Center manual tasks bridged to NetClaw approvals (phone and watch) |
| 224 | Incorporate the open source infra agent skills library |

Docs and specs in this series MUST NOT name any customer, trial tenant or partner. They refer to "an Itential Platform".

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A NetClaw Border lives on an Itential gateway (Priority: P1)

An operator starts one container from the NetClaw gateway image. The container is a working Itential Gateway 5 that connects to the operator's Itential Platform as its own gateway cluster. It is also a fresh NetClaw Border, installed new, never adopted from an existing NetClaw. The Border keeps running when the operator walks away, and survives a container restart with its identity, keys, enrollments and audit history intact.

**Why this priority**: Everything else in 2.1 needs a Border that lives on the gateway. Without it there is nothing for the Platform to call and nothing to call the Platform from.

**Independent Test**: Start the container on a clean volume. Confirm that the Platform lists the gateway cluster as connected, and that the Border reports healthy at its HUD URL. Restart the container and confirm the same Border identity (same key fingerprint) and the same audit history.

**Acceptance Scenarios**:

1. **Given** a clean volume and a gateway certificate registered with the Platform, **When** the operator starts the container, **Then** the Platform shows the gateway cluster as connected within 2 minutes and the Border health check passes.
2. **Given** a running Border, **When** the container restarts, **Then** the Border comes back with the same identity, enrollments and audit trail, without operator action.
3. **Given** a host that already runs another NetClaw install, **When** the container starts, **Then** the new Border shares no state, ports, keys or identity with the existing install.

---

### User Story 2 - The Platform sees the Border, and only the Border (Priority: P1)

An Itential builder opens the Platform and finds NetClaw as tools on the NetClaw gateway, ready for a FlowAI agent or a workflow. The tools come from the Border. The Border's members (for example a pyATS member and a NetBox member) are reachable only through the Border. The Platform never connects to a member, even when the member runs inside the same container.

**Why this priority**: This is the security and architecture line of the whole series. The Border is a real NCFED Border, and the Platform is just another party that talks to it.

**Independent Test**: List the NetClaw gateway's MCP services and tools on the Platform. Confirm that every tool is served by the Border. Run a tool that needs a member, and confirm in the Border's audit that the Border delegated to the member. Confirm that no member endpoint is reachable from outside the container.

**Acceptance Scenarios**:

1. **Given** a Border with two enrolled members, **When** the Platform lists the gateway's services, **Then** exactly one NetClaw MCP service appears, served by the Border, and its tools name the member capabilities the Border chooses to expose.
2. **Given** a Platform tool call that needs a member, **When** it runs, **Then** the Border authorizes it, delegates to the member over NCFED, returns the result, and writes one audit record linking the Platform job or agent session to the member invocation.
3. **Given** any network position outside the container, **When** someone tries to reach a member directly, **Then** the connection is refused.

---

### User Story 3 - The gateway runs NetClaw's automation services (Priority: P2)

The NetClaw gateway hosts Gateway 5 services that Platform workflows and FlowAI agents run: a Python service, an OpenTofu plan and an Ansible playbook, all against lab targets (a public NetBox demo instance and the owner's CML devices). Credentials are stored encrypted on the gateway and never appear in service files, commands, logs or the repository.

**Why this priority**: This proves the classic Itential pattern (gateway services) on the same gateway the Border lives on. A later 2.1 spec builds on it.

**Independent Test**: Run each service through the Platform's run-service operation. Confirm a completed status and real data from the targets. Search the service files, repository and logs for the credential values and confirm they are absent.

**Acceptance Scenarios**:

1. **Given** the NetBox credentials stored as encrypted gateway secrets, **When** the Platform runs the NetBox Python service, **Then** it completes and returns NetBox objects.
2. **Given** the same secrets, **When** the Platform runs the OpenTofu service, **Then** the plan completes read-only and returns its outputs.
3. **Given** a pyATS testbed for the CML lab, **When** the Platform runs the Ansible service against a CML device, **Then** it completes and returns the device's show-command output.

---

### User Story 4 - The Border keeps its full NetClaw surface (Priority: P2)

The operator reaches the gateway-hosted Border the same ways as any 2.0 Border: the HUD at a stable URL, the VS Code extension, the Mobile app and Slack. Other NetClaw Borders federate with it over NCFED exactly as with any other Border.

**Why this priority**: The owner wants a persistent Border with "all of the things", not a headless adapter. Identity (the 2.1 identity spec) and approvals (the 2.1 approvals spec) build on these surfaces.

**Independent Test**: Open the HUD URL. Connect the VS Code extension and the Mobile app. Send a Slack message that reaches the Border. Peer with a second NetClaw Border over NCFED and exchange one capability call.

**Acceptance Scenarios**:

1. **Given** the running container, **When** the operator opens the HUD URL, **Then** the HUD shows this Border, its members and its peers.
2. **Given** an existing NetClaw Border elsewhere, **When** the two peer over NCFED, **Then** the session establishes and a capability call succeeds both ways, under the same rules as 2.0.
3. **Given** Slack configured for the Border, **When** the operator asks the Border to run a gateway service, **Then** the Border runs it through the Platform and replies with the result.

---

### Edge Cases

- The Platform's gateway manager is unreachable: the gateway keeps retrying. The Border, HUD and NCFED peers keep working, and Platform-facing tools report "Platform unavailable" instead of hanging.
- Another process already holds the gateway cluster's connection: the gateway must report the conflict clearly, and the Border must not attempt a second registration.
- A Platform-imported secret arrives unencrypted (a known gateway behaviour): services that use it fail with a clear error. Secrets are created only through the gateway's own encrypting client.
- A member is down: tools that need it return a clear "member unavailable" result, and the Platform job fails with that reason rather than timing out.
- The container image is amd64 and the host is Apple Silicon: it must run under emulation, with documented resource expectations.
- Low host disk: the image build must report the space it needs before starting, and must not prune unrelated images or containers.
- Container replaced with a newer image: Border state, gateway database and secrets carry over from the persistent volume.

## Requirements *(mandatory)*

### Functional Requirements

**Image and lifecycle**

- **FR-001**: The project MUST provide a NetClaw gateway image built on the official Itential Gateway 5 image (pinned 5.5.x). The image MUST keep the gateway's own behaviour unchanged.
- **FR-002**: The image MUST install a fresh NetClaw Border at first start, and optionally one or more Risk members, using NetClaw's own installer path. It MUST NOT read, adopt or copy any existing NetClaw install on the host.
- **FR-003**: All NetClaw and gateway state (identity, keys, enrollments, audit, gateway database, secrets) MUST live on persistent volumes and survive container restart and image replacement.
- **FR-004**: The container MUST supervise the gateway server, the Border and its members, restart any that exit, and expose one health signal covering all of them.
- **FR-005**: The image MUST be reproducible from repository files plus the pinned upstream gateway image, with no customer- or tenant-specific value baked in. Site values (Platform address, certificates, cluster id) MUST come from runtime configuration.

**Gateway registration**

- **FR-006**: The project MUST provide a repeatable procedure that registers a new gateway cluster with an Itential Platform: create an endpoint (non-CA) certificate, register it, and create the cluster.
- **FR-007**: The procedure MUST refuse to reuse a cluster id that another gateway already holds, and MUST NOT modify any other gateway or its assets on the Platform.

**Border exposure to the Platform**

- **FR-008**: The Border MUST be registered on its own gateway as a gateway MCP service, so that Platform workflows and FlowAI agents can discover and call its tools.
- **FR-009**: The Platform MUST see only the Border. Members MUST NOT be registered as gateway services, and member listeners MUST NOT be reachable from outside the container.
- **FR-010**: The Border MUST authorize every Platform call under NetClaw's existing peer and grant rules (read-only by default), treating the Platform as an authenticated caller with its own identity.
- **FR-011**: Every Platform call MUST produce a Border audit record that carries the Platform's job or agent-session reference, the tool, the member (if delegated), the decision and the outcome.

**Gateway services**

- **FR-012**: The project MUST provide a Gateway 5 service set for the NetClaw gateway: at least one Python service, one OpenTofu plan and one Ansible playbook against lab targets, each with a decorator schema that rejects unknown inputs.
- **FR-013**: Service credentials MUST be created as encrypted gateway secrets through the gateway's own client. They MUST NOT appear in service files, the repository, command lines or logs.
- **FR-014**: Read-only services (inventory queries, OpenTofu plans with data sources only) MUST be the default. Any service that changes a device or a system of record MUST be marked as a write and gated by an approval (approval wiring arrives in the 2.1 approvals spec).

**Surface and federation**

- **FR-015**: The Border MUST serve its HUD at a stable URL and accept the VS Code extension, the Mobile app and Slack, with the same authentication rules as a 2.0 Border until the 2.1 identity spec replaces them with Itential identity.
- **FR-016**: The Border MUST federate with other NetClaw Borders over NCFED exactly as a 2.0 Border does.

**Experimental hygiene**

- **FR-017**: Repository content for this series MUST NOT name any customer, trial tenant or partner, and MUST NOT contain Platform addresses, client ids, certificates or secrets.

### Key Entities

- **NetClaw gateway image**: The Gateway 5 image plus NetClaw. Has a pinned upstream gateway version and a NetClaw version.
- **Gateway cluster**: The Platform's record of the NetClaw gateway (cluster id, certificate, groups, connection status).
- **Border**: The NCFED Border installed on the gateway. Has a persistent identity, members, peers, grants and an audit trail.
- **Member**: An NCFED Risk member (for example pyATS or NetBox) enrolled to the Border. Internal to the container; never a Platform-facing object.
- **Border MCP service**: The single gateway MCP service through which the Platform reaches the Border's exposed tools.
- **Gateway service**: A Python, OpenTofu or Ansible service on the NetClaw gateway, with its decorator and secret references.
- **Gateway secret**: An encrypted credential stored on the gateway, referenced by name only.
- **Platform call record**: The audit link between a Platform job or agent session and the Border's decision and outcome.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: From a clean volume, an operator gets a connected gateway and a healthy Border in under 15 minutes, following only the documented steps.
- **SC-002**: After 5 consecutive container restarts, the Border keeps the same identity and loses no audit records.
- **SC-003**: 100% of the NetClaw tools listed on the Platform are served by the Border; 0 member endpoints are reachable from outside the container.
- **SC-004**: 100% of Platform calls to the Border appear in the Border audit with the Platform's job or session reference.
- **SC-005**: The Python, OpenTofu and Ansible services each complete successfully through the Platform at least 3 times in a row against the lab targets.
- **SC-006**: A repository scan finds 0 credential values, Platform addresses or customer, tenant or partner names in this series' files.
- **SC-007**: A second NetClaw Border peers with the gateway-hosted Border and completes a capability call in each direction.

## Assumptions

- The owner's Itential Platform is a sandbox where creating a new gateway cluster, a service account, model profiles and test assets is allowed. Existing gateways and their assets are left untouched.
- The lab runs on the owner's Mac under Docker Desktop. The upstream gateway image is amd64-only and runs under emulation. Docker disk is tight, so the build must be lean and must not prune unrelated images.
- The gateway image is Alpine-based. NetClaw components that cannot run on it (for example heavy local machine-learning stacks) are left out of the gateway Border profile; the Border uses hosted models.
- The Platform's FlowAI model provider stays on its existing OpenAI-compatible router with an Astra GPT 6.x model. The Border's own model access is separate.
- NetBox targets the public NetBox demo instance. CML devices come from a pyATS testbed the owner supplies.
- Platform-side identity, RBAC mapping and Work Center approvals are out of scope here and arrive in the 2.1 identity and approvals specs. Until then the Border uses 2.0 authentication for its surfaces.
- No release is published without owner approval (the existing release gate).

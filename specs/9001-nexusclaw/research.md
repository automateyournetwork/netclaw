# Design decisions and evidence

Reviewed on 2026-12-29 against the 2.2.7 preview, [Spec 9000](../9000-edge-border-c9300/spec.md), the [CatClaw guide](../../docs/catclaw/README.md) and three independent source reviews of UI, federation and packaging.

## Platform boundary

**Decision.** Use the existing Edge installation profile and the switch's local Docker runtime. Keep each border, the four members, the observer and the observation journal on that switch. Separate browser transport, optional management relays, specialist service credentials and heavyweight parsing from device state.

**Reason.** The two virtual devices demonstrated this split. The [Cisco Docker chapter](https://www.cisco.com/c/en/us/td/docs/dcn/nx-os/nexus9000/106x/programmability/cisco-nexus-9000-series-nx-os-programmability-guide-106x/m-using-docker-with-cisco-nx-os.html) lists 16 GB as a hardware support prerequisite. A smaller virtual proof of concept qualifies neither production hardware nor reboot persistence. Check actual memory, filesystem and Docker data root. Keep runtime state, image layers and release archives separate.

**Alternatives.** Hosting a second border on the builder fails the placement requirement. A Catalyst IOx kit would assume a different application host, budgets, credentials and platform controls.

## User experience and identity

**Decision.** Reuse the layout, evidence, chat and client contracts where the platform supports them. Add Nexus adapters around the existing observations. Preserve switch-bound login, distinguish unknown data from a disabled protocol and keep critical state visible. Scope browser preferences and draft handoff to installation, account and page. Isolate switch sessions even when sharing a hostname.

**Reason.** The preview had 21 fabric cards but recreated their contents each refresh. A selected address could lose its tenant. The Catalyst layout, events, trend and visualization utilities are reusable, while its IOS-specific pollers cannot be called on NX-OS. Conventional browser cookies are shared across ports. An early Nexus route return bypassed native clients.

**Alternatives.** Do not reuse a device-specific CLI collector for a different platform or share a sign-in across two authorities. Record applicability for all 25 extended CatClaw modules and all core workflows.

## Health and parent reporting

**Decision.** Use the existing peer's observation monitor, acknowledged inventory channel and fixed read-only observation tool. Advertise a small, typed health projection only to named authorized recipients. Record whether the current revision reached its recipient. Use changes to prioritize bounded, permission-checked reads. Continue serving detailed observations on request. Distinguish channel authentication, inventory acknowledgment and independent evidence.

**Reason.** The existing receiver caches inventory before returning its version. A new receiver, a new protocol, arbitrary text in a heartbeat or modifying the Gateway are unnecessary. A missing optional comparison, stale observation or repeated read must not close an incident. A monitor that only polls every 15 minutes misses short-lived events.

**Alternatives.** The generic CatClaw health file is visible to every federated identity. Use a per-recipient projection instead. Autonomous switch reconfiguration and automatic quarantine fall outside this proof of concept.

## Observation and qualification

**Decision.** Enforce bounded read commands, explicit parsing and independent evidence windows. Record 40 paired fabric checks plus 60 forwarding, host and core assertions. Ask 100 ordinary, independently graded questions. Exercise 100 separate copied-input perturbations. Include a signed-channel lifecycle with two sandbox agents. Keep all test code under tests or in the private builder workspace.

**Reason.** Host HTTP responses, measured ICMP delivery and the core's return paths cannot be derived from leaf control-plane tables alone. A remote management neighbor can be real without being a transit cable. A CPU spike can make a valid run fail. Retain those runs and distinguish diagnostic uncertainty from success.

**Alternatives.** Shipping a report, test routes or canned answers would teach the product the test. Changing an active link to prove a negative would disrupt the demonstration without adding independent evidence.

## Release and service boundaries

**Decision.** Build the operator image and the peer/member image from a pinned, explicit source selection. Include the switch collector, preflight, templates, manifest and private provider instructions. Check launch permissions for the UI and the peer independently. Bind state without mounting the Docker socket. Retain separate credentials, authorization database and observation state across upgrades.

**Reason.** The preview build alone cannot deploy a second switch. The provider imports sibling Cisco PSIRT code and uses a separate Genie-capable environment. Its credentials stay outside the image. [NX-API CLI](https://www.cisco.com/c/en/us/td/docs/dcn/nx-os/nexus9000/106x/programmability/cisco-nexus-9000-series-nx-os-programmability-guide-106x/m-nx-api-cli.html) and [NETCONF](https://www.cisco.com/c/en/us/td/docs/dcn/nx-os/nexus9000/106x/programmability/cisco-nexus-9000-series-nx-os-programmability-guide-106x/m-netconf-agent.html) have different transport and authorization requirements. Record actual successful reads per feed.

**Alternatives.** Do not inject a globally privileged MCP registration, copy an entire working directory into a kit or distribute private management records.

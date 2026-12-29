# From CatClaw to NexusClaw

The baseline is the [CatClaw guide](../../docs/catclaw/README.md), [Spec 9000](../9000-edge-border-c9300/spec.md), `hud_page.py`, `card_ext.py`, all 25 `ext_*.py` modules, the client adapters and the 2.2.7 preview. Read the [qualification record](verification.md) before treating a capability as live. A row below inventories the capability, even if a specific device cannot supply the data.

## Core workflows

| CatClaw reference | NX-OS treatment | Qualification boundary |
|---|---|---|
| FR-001–003, application, capacity, restart | Docker-hosted Edge, border, observation and four members per leaf. Check image, RAM, storage and identity. | Virtual on-box placement proved. Full switch reload and physical recovery outstanding. |
| FR-004–008, events and measurements | Normalized syslog, authenticated SNMPv3 traps, on-demand management reads, gNMI measurements, timeline and feed age | Verify successful receipts independently. No default assumption of polling, flow export or continuous delivery. |
| FR-009–012, identity | Private HTTPS, switch AAA and scoped sessions, roles, idle expiry and throttling | Local switch users qualified in the lab. TACACS+ and RADIUS depend on switch policy and separate servers. |
| FR-013–017, FR-022, FR-025–027, changes | Explicit lab target, typed resources, fingerprint, rollback, approval, separate apply, verification, reconciliation and audit | One reversible loopback workflow. No generic command execution or autonomous configuration. |
| FR-018, shell | Collector uses bounded local reads. No user shell or Guest Shell entry point. | Catalyst-specific Guest Shell remains unavailable. |
| FR-019–020, installer | Private environment, explicit provisioning and release preflight | No automatic feeder configuration on an arbitrary switch. |
| FR-021, FR-024, federation | Independent native borders, authenticated observations and per-role members | Separate on-box identity and off-box provider work. |
| FR-023, chat and Canvas | Local deterministic answers and optional configured gateway with bounded evidence | Local answers work without a model. No on-switch LLM. |
| FR-028, rotation and resource checks | Fresh switch login and operator authorization, private provider credentials and measured resource preflight | Rotate persisted service material under change control. Full hot rotation across all providers remains unqualified. |
| Dashboard | Restore order, width, collapse, lock and visibility. Pin operational warnings and action controls. | Test refresh, keyboard and phone widths separately. |
| Viz | Faceplate, topology, federation, resource and event views, spanning tree when observed | No inferred per-flow or per-queue statistics. |
| Clients | Browser and Canvas are primary. Adapt existing typed owner reads where supported. | Native clients require installation identity, role and enrollment verification. |
| NetBox | Exact-device lookup, missing-record and interface differences, onboarding preview | A grant to inspect does not allow inventory writes. |
| CVE, PSIRT, pyATS | Scoped role checks, advisory and parser evidence | Candidate matches require independent validation. No autonomous mitigation. |
| Memory | Per-user chat and evidence history plus local incident state | No transfer of private conversations to peer or parent. Full memory parity requires a configured runtime. |
| Approval and alerts | Reviewable changes, active findings and authorized health to the existing parent | No external messaging or user notification without explicit integration approval. |

## Extended modules

The first column identifies the matching file in `mcp-servers/catalyst-edge-mcp/`.

| Module | Nexus evidence or limitation |
|---|---|
| ext_cdp | CDP and LLDP by local and advertised port, with management links separate from transit |
| ext_controlplane | Attached CoPP policy and system metrics when available. No invented ASIC or punt counters. |
| ext_diag | Local and remote endpoint, tenant and route lookup. Independent probes stay in the builder. |
| ext_fhrp | Observe HSRP and VRRP elections. Distributed anycast is separate. No active election speaker. |
| ext_hardware | Module, fan, power, temperature and capacity evidence when supplied. Virtual sensors may be absent. |
| ext_identity | Switch AAA policy, SSH and license information where readable. Separate browser and management TLS. |
| ext_ioxapp | Nexus application readiness, resource and specialist state replace IOx-specific facts. |
| ext_jev | Local incident decisions, evidence and next reads. No separate Jev execution claim. |
| ext_l2stability | Errors, blocked ports, STP and storm counters where available. |
| ext_latency | Collection duration, evidence age and observation skew. Packet latency needs actual packet measurements. |
| ext_monitors | Feed status, authenticated event history and incident transitions. |
| ext_netflow | Flow river requires flow export. No fabricated flow or source-destination rates. |
| ext_pcap | Catalyst capture workflow is not qualified on NX-OS. No unrestricted capture. |
| ext_physical | Port speed, MTU, optics availability and errors. Virtual Nexus has no PoE draw or cable TDR. |
| ext_portfacts | Join port state with CDP, LLDP, MTU, counters, endpoints and tenant identity. |
| ext_protocols | OSPF, IS-IS, BGP, EVPN, NVE, VXLAN, VRFs, VNI and resilience evidence. No speaker impersonation. |
| ext_qos | Observed network QoS policy and class bindings. |
| ext_qosq | Hardware queues require a supported source. Absent data remains unknown. |
| ext_slack | No live Slack integration in this deployment. Parent inventory is independent of chat delivery. |
| ext_stp | Mode, root and per-VLAN counts. |
| ext_stptree | Per-VLAN roles and forwarding state. One leaf cannot prove unseen topology. |
| ext_time | Report switch clock and actual NTP association evidence. No IOx time bridge. |
| ext_tokens | Local lookups use no model tokens. Gateway estimates require a configured model and usage receipts. |
| ext_trends | Samples of CPU, memory and interface rates, with age and reset handling. |
| ext_vrf | Separate tenant and default routing, RD, VNI, SVI, learned and imported endpoints. |

A complete inventory is different from one-for-one qualification. Where support depends on data, access, hardware or a client, the verification record states what was actually exercised.

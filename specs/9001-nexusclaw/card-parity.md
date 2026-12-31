# CatClaw and NexusClaw by card

On December 30, 2026, both CML Nexus 9300v switches served **22 dashboard views with 86 distinct card IDs** to an approver and **27 visible Viz sections**. Both browser widths passed. The count includes conditional sections and actions. A card title alone cannot establish live data, platform support or feature parity.

The CatClaw inventory includes the base cards, extension cards and five conditional routing cards from the Edge HUD, plus a separate visualization inventory. See the [workflow comparison](parity.md), [source HUD](../../mcp-servers/catalyst-edge-mcp/hud_page.py), [NX-OS views](../../mcp-servers/catalyst-edge-mcp/nxos/static/fabric.js) and [Viz layout](../../ui/netclaw-visual/nexus-viz.html). A single CatClaw card may map to several Nexus panels. The right column describes which functions were actually exercised.

| Inventory | References | Live | Adapted | Conditional | Gap |
|---|---:|---:|---:|---:|---:|
| Dashboard | 54 | 25 | 21 | 6 | 2 |
| Viz | 23 | 12 | 9 | 2 | 0 |

**Live** means the corresponding operator function had a real lab observation. **Adapted** means the source, workflow or scope differs. **Conditional** means a feature or hardware signal was absent from this lab. **Gap** identifies an unavailable direct operation. These counts describe coverage and cannot be converted into a parity percentage.

## Dashboard

Open the named tab under `/edge` using the fragment in the table. The traffic, member and advisory cards may depend on the account role, peer consent, enrollment and available measurements.

| CatClaw reference | Result | NexusClaw location | Evidence and limits |
|---|---|---|---|
| Routing health (`rhcard`) | Live | `#routing` · OSPF underlay · IS-IS adjacencies · IPv4 and IPv6 BGP · IPv4 forwarding paths | Session, adjacency and route views are separate from reachability probes. |
| CPU (5 min) (`vitals.cpu`) | Adapted | `#overview` · Switch health | Use the NX-OS load and history periods reported by this platform. A Catalyst five-minute metric may differ. |
| Memory (`vitals.memory`) | Live | `#overview` · Switch health | Switch memory and the Edge container limit have different scopes. |
| Temperature (`vitals.temperature`) | Conditional | `#operations` · Chassis and sensors | The virtual chassis can omit physical sensor readings. |
| Feeds (`feeds`) | Live | `#telemetry` · Management feeds | Each source has its own status and receipt time. An idle feed cannot prove delivery. |
| Security · PSIRT advisories (`psirtcard`) | Live | `#security` · Cisco PSIRT | Inspect advisory candidates for the measured release. Review applicability independently. |
| Security · CVE check (`cvecard`) | Live | `#security` · CVE · NVD and CISA KEV | Live NVD references require applicability review. Dated KEV coverage was verified on the provider and awaits a fresh on-switch receipt. |
| NetBox (`nbcard`) | Live | `#members` · NetBox | Both peers returned no matching inventory entry. The preview has no inventory side effects. |
| Checks · on-demand tests (`testcard`) | Adapted | `#diagnostics` · Independent checks | Operators can run a parser check or a paired read. The builder runs the lab cases separately. |
| Last test results (`testlast`) | Adapted | `#agents` · Fabric comparison | Last comparison with observation times. Member results retain their own source and age. |
| Security posture (`seccard`) | Adapted | `#security` · Control plane policing | Early reads showed no attached policy. Later reads confirmed CoPP on both leaves. Release findings need separate review. |
| CDP neighbours (`ext_cdp`) | Live | `#ports` · CDP and LLDP | CDP and LLDP share the interface table. Discovery alone cannot prove routing. |
| Control plane and tables (`ext_controlplane`) | Adapted | `#operations` · Control plane policing | Use policy attachment and system evidence. Physical ASIC punt counters require a compatible source. |
| Diagnostics (`ext_diag`) | Adapted | `#diagnostics` · Evidence clocks · Trace an endpoint | Read collection times, inspect a binding and compare agents. The browser has no generic command box. |
| First-hop redundancy (HSRP / VRRP) (`ext_fhrp`) | Conditional | `#availability` · HSRP and VRRP · Gateway design | HSRP and VRRP have election semantics. These leaves run distributed anycast, with no live FHRP group. |
| Hardware health (`ext_hardware`) | Conditional | `#operations` · Chassis and sensors | Module and environment data depend on what the chassis returns. |
| Logins, certificates and licence (`ext_identity`) | Adapted | `#operations` · Access and licensing | Switch AAA, SSH and licensing evidence. The separate browser certificate is verified at the HTTPS entry point. |
| Border container (IOx) (`ext_ioxapp`) | Adapted | `#operations` · Edge application | Docker memory, limits and worker uptime replace the Catalyst IOx view. |
| Jev (decision support) (`ext_jev`) | Live | `#jev` · Current evidence for review · Jev readiness | Six advisory requests plus readiness. Readiness and a scored evidence review returned through the parent. The other five decisions were not executed. |
| Layer 2 stability (`ext_l2stability`) | Adapted | `#operations` · Layer 2 stability · Spanning-tree roles | Use spanning tree and available storm and movement evidence. Missing signals stay unknown. |
| Latency test (how fast is CatClaw?) (`ext_latency`) | Live | `#diagnostics` · Dashboard response time | Measure three actual authenticated reads from the current browser. Sign-in and view navigation are measured separately. |
| Monitors, subscriptions and traps (`ext_monitors`) | Adapted | `#telemetry` · Recent device events · NX-OS local events | Show remote event receipts separately from the NX-OS log read and gNMI measurements. |
| NetFlow / IPFIX flows (`ext_netflow`) | Adapted | `#traffic` · Flow observation · Latest flow records · Observed windows · last 15 min · Top sources · 15 min · Protocols & destination ports · 15 min | The software exporter derives IPFIX and NetFlow v9 records from actual scoped headers. No native ASIC exporter ran on these VMs. |
| Packet capture (`ext_pcap`) | Adapted | `#capture` · Header observation · Packet headers | Bounded, role-limited Ethernet and IPv4 headers. No management port, payload store or arbitrary capture request. |
| Cables, optics and power (`ext_physical`) | Conditional | `#operations` · Optics and port health | Port and optics evidence is conditional. A virtual link cannot qualify a physical cable or PoE test. |
| Port facts (faceplate layers) (`ext_portfacts`) | Adapted | `#ports` · Ports and error counters · CDP and LLDP | Inspect interface facts and open the Viz faceplate. The virtual switch has no Catalyst stack. |
| Routing protocols and LLDP (`ext_protocols`) | Adapted | `#routing` · OSPF underlay · IS-IS adjacencies · IPv4 and IPv6 BGP | OSPF, IS-IS and BGP are live. See Interfaces for LLDP and EVPN for overlay control. |
| Quality of service (`ext_qos`) | Live | `#qos` · Queuing policy · Network QoS and queues · Applied service policies · Traffic markings · 15 min | Shows policy, egress assignments and observed DSCP values. A marking is not proof of scheduling. |
| Queue statistics (hardware) (`ext_qosq`) | Conditional | `#qos` · Hardware queue counters | Four queue classes were reported. The switch supplied no per-queue hardware counters, so drops remain unknown. |
| Slack (direct to CatClaw) (`ext_slack`) | Gap | `#assistant` · Shift handover | Direct Slack delivery is unavailable. A manually copied, identifier-free summary stays local until the operator shares it. |
| Spanning tree (`ext_stp`) | Live | `#operations` · Spanning-tree roles | VLAN root and forwarding roles from local spanning tree. |
| Time and NTP (`ext_time`) | Live | `#operations` · Switch clock and NTP | The first run had no selected peer. A later read showed a selected management time source on both leaves. |
| LLM usage (tokens, estimated cost) (`ext_tokens`) | Adapted | `#assistant` · Chat usage | Count only successful replies for the current browser session. Local lookup makes no model call. Provider spend and token usage are unavailable. |
| Trends and what is normal (`ext_trends`) | Adapted | `#operations` · Recent measurements | Switch and interface history with age and counter reset handling. No trained normal range. |
| VRFs (`ext_vrf`) | Live | `#tenants` · VRFs and SVIs · Distributed gateways · VXLAN segments | Distinguish tenant VRFs, route targets where available, SVIs and VNI membership. |
| Events (`events`) | Live | `#telemetry` · Recent device events · NX-OS local events | Search the event timeline separately from switch log observations. |
| Interfaces (`interfaces`) | Live | `#ports` · Ports and error counters | Physical and logical interfaces, states and links. |
| L3 interfaces (`l3card`) | Adapted | `#tenants` · Distributed gateways | SVIs and anycast gateway context. Routing and Interfaces carry other Layer 3 evidence. |
| Interface counters (`ctrcard`) | Live | `#ports` · Ports and error counters | Inspect switch counters. Viz shows deltas only after usable samples. |
| Members on this box (`memcard`) | Live | `#members` · Local Border roster | Four local Risk roles. The provider that runs heavy parsers and holds upstream credentials is separate. |
| NetClaw Mobile (`mobilecard`) | Adapted | `#assistant` · Phone and editor | Native access advertises typed reads and chat. Phone-width browser testing is separate from a native app test. |
| Add a member (`enrollcard`) | Gap | `#assistant` · Member enrollment | The UI shows enrollment status. Adding a machine member requires the deployment kit. |
| Enrolled with the Border (`rmemcard`) | Live | `#members` · Local Border roster | Check identity, active state and verified device scope separately. |
| Remote members via NCFED (`fedmemcard`) | Live | `#remote` · Pinned inventory · NetBox · pyATS & Genie · Cisco PSIRT · NVD · CVE | Every paired role returned a completed read from the opposite switch. |
| gNMI telemetry (`gnmicard`) | Live | `#telemetry` · Management feeds | gNMI receipt age and interface measurements. The NX-OS telemetry feature flag alone cannot verify this feed. |
| Federation (`fedcard`) | Live | `#agents` · Agent federation · Incident watch · Fabric comparison | Pinned channels, comparison, fault history and delivery to the existing parent. |
| Change workflow (`change_workflow`) | Adapted | `#changes` · Change control · State transitions · Recent samples | Typed proposal, approval, apply, verification and rollback on eligible resources. The required identity and role checks remain in force. |
| Model (`modelcard`) | Adapted | `#assistant` · Chat usage | Local fabric lookup is deterministic. Model selection is managed at the configured gateway. |
| Timeline (`tlcard`) | Adapted | `#telemetry` · Recent device events | Original event timestamps, source and severity with separate local log samples. |
| BGP (`protocols.bgp`) | Live | `#routing` · IPv4 and IPv6 BGP | Inspect address families and sessions. Overlay EVPN is separate. |
| OSPF (`protocols.ospf`) | Live | `#routing` · OSPF underlay | Neighbors and states for the selected scope. |
| IS-IS (`protocols.isis`) | Live | `#routing` · IS-IS adjacencies | Adjacency level, state and interface evidence. |
| EIGRP (`protocols.eigrp`) | Conditional | `#diagnostics` · Protocol enablement | Only feature status in this lab. No live EIGRP neighbor qualification. |
| EVPN-VXLAN (`protocols.evpn`) | Live | `#evpn` · BGP EVPN peers · VTEPs and NVE peers · Ingress replication and IMET · EVPN routes by RD | Overlay BGP, NVE peers, replication and EVPN routes. Endpoint bindings, MAC and ARP have their own view. |

## Viz

Open `/viz` with the same switch session. The mapping uses visible section headings.

| CatClaw reference | Result | NexusClaw location | Evidence and limits |
|---|---|---|---|
| Visual overview (`c-hero`) | Adapted | Switch faceplate · Switch health | Overview combines the fabric, host and traffic views. |
| NetFlow flow river (`c-river`) | Adapted | NetFlow v9 & IPFIX · flow river | Sampled software export. A quiet observation can have no visible stream. |
| NetFlow talkers, mix and history (`c-nfv`) | Live | Top sources · Protocol & service mix · Observed flow history | Group sampled observations by source, protocol and collection window. |
| QoS visuals (`c-qosv`) | Adapted | Queue scheduling · DSCP distribution | Scheduling policy and observed markings. No inferred hardware throughput. |
| Topology map (`c-topo`) | Live | Fabric paths | Separate discovery, adjacency, tunnel and binding relationships. |
| Spanning-tree tree (`c-stp`) | Adapted | Fabric paths | Select the spanning-tree layer and VLAN. It reflects local evidence only. |
| Trends (`c-trend`) | Adapted | Switch load · Interface measurements | Historical load and rates. No learned baseline. |
| Clocks (`c-clock`) | Live | Clocks & synchronization | Clock source and synchronization have distinct evidence. |
| Health rings (`c-health`) | Live | Switch health | Use reported health observations. |
| Switch faceplate (`c-face`) | Adapted | Switch faceplate | Rendered ports and layers come from discovered Nexus interfaces. |
| Ports (`c-ports`) | Live | Physical port totals · Interface measurements | Port states, counters and rates. |
| CPU, memory, temperature (`c-rib`) | Conditional | Switch load · Chassis & sensors | CPU and memory are available. Temperature requires a reporting sensor. |
| Busiest ports (`c-flow`) | Live | Busiest interfaces | Counter deltas have a different source from sampled flow records. |
| Event rate (`c-ev`) | Live | Event activity | Bounded event history with receipt times. |
| NetFlow (`c-nf`) | Adapted | Observed flow history · NetFlow v9 & IPFIX · flow river | IPFIX and v9 cover different ports. One capture feeds both views. |
| QoS (`c-qos`) | Adapted | Edge resources and network QoS · Queue scheduling | Hardware queue drops require actual counters. |
| Box memory (`c-mem`) | Live | Edge resources and network QoS · Switch load | Application and switch memory are kept separate. |
| Federation (`c-fed`) | Live | Agent federation · Risk members and findings | Transport identity and heartbeats were observed live. The additional per-role findings were checked against saved responses. |
| Protocol neighbours (`c-proto`) | Live | Protocol neighbors · EVPN & VXLAN segments · Fabric control plane | Routing status and overlay segments. |
| Hardware (`c-hw`) | Conditional | Chassis & sensors | Virtual platform limits apply. |
| Tokenomics (`c-tok`) | Adapted | Chat usage | Session reply counts and mode. No provider billing estimate. |
| Traps and monitors (`c-mon`) | Live | Traps & monitors | Separate syslog, SNMPv3 and gNMI freshness. |
| Data sources (`c-src`) | Live | Evidence coverage · Management feeds | Source state, collection errors and feed evidence. |

## Beyond a one-to-one comparison

Dashboard coverage and the checks advertised to the parent are separate inventories. The last live Nexus cards carried six routing and overlay checks. The [package verification](verification.md#independent-pyats-health-checks--december-31-utc) covers seven independent pyATS AEtest sections and a dated CISA KEV comparison. Both await updated on-switch evidence. Four Catalyst checks still lack direct equivalents in the Nexus parent report. They cover the broader pyATS security audit, local accounts, plain HTTP exposure and running versus startup configuration. An absent check cannot establish a pass.

Start with Endpoints to cross-reference MAC, ARP and L2RIB entries. Select a MAC, IP or VNI and check whether a binding is local or learned across the overlay. Use Tenants for the SVI and VRF, then EVPN & VXLAN for the NVE peer and route paths. The agreement or disagreement between the two agents is a separate observation under Agents. Each operator can inspect their own evidence without adding builder tests or reports to the product.

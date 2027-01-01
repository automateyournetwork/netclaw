# Changelog

NetClaw source releases use `2.x.y` (previously `1.x.y`). Feature specs increment the minor version and reset the patch; fixes, documentation and maintenance increment the patch. Every release records its numbered specs. Component and mobile distribution versions are independent.

## [2.2.9] - 2026-12-31

Public name: NetClaw 2.3. CatClaw gains a read-only endpoint explorer: MAC, ARP and IPv6 neighbour tables joined into one bounded view, with trace, move and duplicate-IP detection. The Border now re-advertises its health to federated peers every 90 seconds, so a parent HUD no longer shows a stale CatClaw card. DHCP snooping, device-tracking and 802.1X/MAB views join the explorer, and the HUD page "CatClaws" becomes "Federated Claws" with filters, fold controls and pagination. The Edge build check no longer trips on `secret(...)` function calls. [Spec 9003](specs/9003-catclaw-endpoint-explorer/spec.md) · [Release notes](docs/releases/2.2.9.md)

## [2.2.8] - 2026-12-29

The parent HUD now labels expired reports, opens named Nexus dashboards and distinguishes fabric incidents from specialist findings. The opt-in Nexus assessment has 40 checks. A partial report, missing sensor or pending advisory review prevents green. Operators can explicitly request an updated report from a connected, verified Catalyst peer.

NexusClaw runs a Border and four scoped specialists on each NX-OS leaf. Operators can follow an endpoint through MAC, ARP and EVPN, inspect sampled IPFIX and NetFlow v9, and compare QoS policy with observed markings. The dashboard adds remote member checks, scoped Jev advice, browser diagnostics and chat usage. The existing parent receives bounded incident and recovery reports. Secure event handling preserves SNMPv3 elapsed time across clock corrections. Builder exercises stay outside the product. [Card-by-card coverage](specs/9001-nexusclaw/card-parity.md) distinguishes measured results from missing operations.

[Spec 9001](specs/9001-nexusclaw/spec.md) · [NexusClaw guide](docs/nexusclaw/README.md) · [Release notes](docs/releases/2.2.8.md) · [Qualification and limits](specs/9001-nexusclaw/verification.md)

Installs the rustunifimcp 0.10.1 and rust-proxmoxmcp 1.2.1 security releases. Spec [305-unifi-mcp](specs/305-unifi-mcp/spec.md). See [release notes](docs/releases/2.2.8.md).

## [2.2.7] - 2026-12-29

NexusClaw adds an opt-in NX-OS profile to NetClaw Edge. Inspect a VXLAN EVPN fabric, ask local questions, compare signed peer observations and review bounded lab changes. [Spec 9000](specs/9000-edge-border-c9300/spec.md) · [Release notes](docs/releases/2.2.7.md)

## [2.2.6] - 2026-12-29

CatClaw compares HSRP and VRRP switch groups with optional Border participants and shows their roles in the routing view. [Spec 9000](specs/9000-edge-border-c9300/spec.md) · [Release notes](docs/releases/2.2.6.md)

## [2.2.5] - 2026-12-29

CatClaw kits now include the local pyATS-lite server that Edge runs and omit the unused full pyATS MCP checkout. [Spec 9000](specs/9000-edge-border-c9300/spec.md) · [Release notes](docs/releases/2.2.5.md)

## [2.2.4] - 2026-12-29

CatClaw keeps the dashboard and reverse tunnel available when optional overlay files are unreadable. The installer now verifies file access as the service user. [Spec 9000](specs/9000-edge-border-c9300/spec.md) · [Release notes](docs/releases/2.2.4.md)

## [2.21.3] - 2026-12-28

NetClaw 2.2.2, CatClaw speaks up: a regular update and urgent alerts in Slack (off by default), "normal here" markers, late answers for questions that were missed, a calmer start after a restart, and the fan count fixed. [Release notes](docs/releases/2.21.3.md)

## [2.21.2] - 2026-12-27

NetClaw 2.2.1, CatClaw Slack fixes: several questions in a row work, the real members run when the owner asks in Slack, CatClaw has its own bootstrap files (half the size), and NetBox changes need a signed, single-use approval. [Release notes](docs/releases/2.21.2.md)

## [2.21.1] - 2026-12-27

CatClaw patch: a second Slack question in the same thread joins the queue; the owner's name is a setting; website and README fixes. [Release notes](docs/releases/2.21.1.md)

## [2.21.0] - 2026-12-27

NetClaw 2.2: CatClaw, the Edge Border on a Catalyst 9300, with Slack, federation grants, the VS Code and Mobile CatClaw areas and a one-command installer (`scripts/catclaw-install.sh`).
[Spec 9000](specs/9000-edge-border-c9300/spec.md) · [Release notes](docs/releases/2.21.0.md)

## [2.20.0] - 2026-12-25

UniFi Network controllers through the external, signed rustunifimcp 0.9.1 server (spec [305-unifi-mcp](specs/305-unifi-mcp/spec.md)): read-only by default (13 tools), lab and two-person change sets (20), and opt-in direct-commit device and client actions (21). See [release notes](docs/releases/2.20.0.md).
## [2.19.1] - 2026-12-24

Reachability now preserves spaced port ranges and asks for clarification on invalid port numbers and JSON booleans.

Spec [248-reachability-core](specs/248-reachability-core/spec.md). See [release notes](docs/releases/2.19.1.md).

## [2.19.0] - 2026-12-24

Security, runtime and installer hardening from community reviewer Bobby G Roberts (@BobbyGR): verified installer sources, locked AWS MCP runtimes, isolated MCP environments, multivendor command authorization, HUD session binding, reduced container privileges and pinned MCP packages. Thank you, Bobby.
[Spec 306](specs/306-community-security-hardening/spec.md) · [Release notes](docs/releases/2.19.0.md)

## [2.14.1] - 2026-12-23

Proxmox `migrate-system` no longer imports the agent-writable token store, so a planted approver token cannot reach two-person mode.

Spec [286-proxmox-mcp](specs/286-proxmox-mcp/spec.md). See [release notes](docs/releases/2.14.1.md).
## [2.18.0] - 2026-12-23

Operators can run a short, approved Python script on an IOS XE device itself, in Guest Shell.
[Spec 304](specs/304-guest-shell/spec.md) · [Release notes](docs/releases/2.18.0.md)

## [2.17.0] - 2026-12-23

Operators can take a small, approved packet capture on a real IOS XE port or its control plane.
[Spec 300](specs/300-packet-capture/spec.md) · [Release notes](docs/releases/2.17.0.md)

## [2.16.0] - 2026-12-23

Operators can save a device's state before a change and see exactly what is different afterwards.
[Spec 299](specs/299-state-compare/spec.md) · [Release notes](docs/releases/2.16.0.md)

## [2.15.0] - 2026-12-23

Operators can read and stream live values from IOS XE over gNMI. Subscriptions, data filters and large responses now work correctly for every vendor.
[Spec 302](specs/302-live-telemetry/spec.md) · [Release notes](docs/releases/2.15.0.md)

## [2.14.0] - 2026-12-23

Operators can make NETCONF changes on IOS XE that the device undoes by itself unless they are kept.
[Spec 298](specs/298-netconf/spec.md) · [Release notes](docs/releases/2.14.0.md)

## [2.13.0] - 2026-12-23

Operators can check whether a Catalyst switch is ready for a software upgrade, with blockers, risks and open questions listed separately.
[Spec 303](specs/303-upgrade-readiness/spec.md) · [Release notes](docs/releases/2.13.0.md)

## [2.12.0] - 2026-12-23

Operators can check whether a Catalyst 9000 switch's hardware matches its software, and find stuck programming, full tables and rising drops.
[Spec 301](specs/301-hardware-forwarding/spec.md) · [Release notes](docs/releases/2.12.0.md)

## [2.11.0] - 2026-12-23

Operators can read selected YANG data over RESTCONF and make one approved change with read-back and undo. RESTCONF changes with JSON bodies now work.
[Spec 297](specs/297-restconf/spec.md) · [Release notes](docs/releases/2.11.0.md)

## [2.10.0] - 2026-12-23

Operators can inspect Embedded Event Manager policies and add approved applets that capture evidence of intermittent faults. Configuration rollback now works on IOS XE and checks its result.
[Spec 296](specs/296-eem/spec.md) · [Release notes](docs/releases/2.10.0.md)

## [2.9.0] - 2026-12-23

Operators can check a Catalyst switch's licenses, enforcement and reporting deadlines. Overdue reporting is found even when every license reads as in use.
[Spec 295](specs/295-license-status/spec.md) · [Release notes](docs/releases/2.9.0.md)

## [2.8.0] - 2026-12-23

Operators can check a Catalyst switch stack's members, ports, redundancy and shared power, and learn what the next failure would do. A standalone switch is not mistaken for a broken stack.
[Spec 294](specs/294-stack-health/spec.md) · [Release notes](docs/releases/2.8.0.md)

## [2.7.0] - 2026-12-23

Operators can check a Catalyst switch's power, fans, temperature and reset history. Power is compared across sources so an unpowered supply is not overlooked.
[Spec 293](specs/293-platform-health/spec.md) · [Release notes](docs/releases/2.7.0.md)

## [2.6.0] - 2026-12-23

Operators can ask whether a copper cable is bad and run an approved test, search Genie parsers and collect related IOS XE evidence in one call. The managed pyATS runtime moves to 26.9.
[Spec 292](specs/292-pyats-cable-diagnostics/spec.md) · [Release notes](docs/releases/2.6.0.md)

## [2.5.0] - 2026-12-22

Operators can read Proxmox VE clusters through the pinned, signed rust-proxmoxmcp server and opt in to governed lab changes, two-person approval or one-step direct-commit tools. Guest protection always holds.
[Spec 286](specs/286-proxmox-mcp/spec.md) · [Release notes](docs/releases/2.5.0.md)

## [2.4.1] - 2026-12-22

Reachability keeps the full destination hostname in plain-language requests, including names such as `app.example.com` that start with hexadecimal characters.
[Spec 248](specs/248-reachability-core/spec.md) · [Release notes](docs/releases/2.4.1.md)

## [2.4.0] - 2026-12-21

Operators can review engineering standards, assess compliance, inspect policy conflicts in reachability advice, prepare validated service proposals and track workflow outcomes. Signed member reads and private assessment windows are opt-in.
[Spec 288](specs/288-configuration-baselines/spec.md) · [Release notes](docs/releases/2.4.0.md)

## [2.3.0] - 2026-12-21

Reachability can use targeted MCP evidence through expiring profiles, compare verified working flows and report precise gaps. Named HUD users can request signed, individually authorized member reads.
[Spec 290](specs/290-authorized-evidence/spec.md) · [Release notes](docs/releases/2.3.0.md)

## [2.2.0] - 2026-12-21

Managed pyATS now reuses captured output when parsing fails. Operators can enable selective static loading, bounded concurrent reads, device and command budgets, request-scoped connection reuse and compact or structured answers.
[Spec 289](specs/289-pyats-performance/spec.md) · [Release notes](docs/releases/2.2.0.md)

## [2.1.63] - 2026-12-21

Managed pyATS can reconcile short IOS XE route descriptors without repeating a device query. Reachability cites targeted evidence separately from packet paths.
[Spec 287](specs/287-reconcile-parser-evidence/spec.md) · [Release notes](docs/releases/2.1.63.md)

## [2.1.62] - 2026-12-20

Standalone reachability now follows NX-OS IPv4 and IPv6 routing, routed ACLs and return traffic with VRF, VLAN, bundle and redundancy evidence. Incomplete reads stay visible.
[Spec 285](specs/285-reachability-nxos/spec.md) · [Release notes](docs/releases/2.1.62.md)

## [2.1.61] - 2026-12-20

Standalone reachability now excludes unsupported or conflicting platform identities before parsing, explains missing evidence, restricts references and controller data to the current tenant and qualifies incomplete successes. The release also synchronizes the skill catalog description and corrects the loopback POST fixture.
[Spec 284](specs/284-reachability-platform-gaps/spec.md) · [Release notes](docs/releases/2.1.61.md)

## [2.1.60] - 2026-12-20

Normal standalone SSH collection now requires pinned host keys. REST profiles bind a single tenant to named appliances, credential files and per-source CA trust. Multiple BIG-IP or NetScaler hosts require profile entries. The protected v1 regression now checks the exact reviewed v2.1.57 files without a remote Git reference.
[Spec 283](specs/283-reachability-source-trust/spec.md) · [Release notes](docs/releases/2.1.60.md)

## [2.1.59] - 2026-12-20

The compatibility tools now report observed configurations separately from product qualifications and operator assertions. They include scoped MCP instances, agent workspaces, provider and skill metadata, gaps and reviewed execution limits. Reachability registrations keep all supplied settings as runtime references and use safe defaults when absent.
[Spec 282](specs/282-enterprise-configuration-coverage/spec.md) · [Release notes](docs/releases/2.1.59.md)

## [2.1.58] - 2026-12-20

Operators can rebuild a protected Foundry member from pinned public inputs, run a bounded probe and enroll a separate member over iN2N TLS. The HUD now waits for slow analysis preparation before checking status. An Entra engineer completed an approved read-only analysis. Model Router and independent validation remain open.
[Spec 281](specs/281-foundry-protected-services/spec.md) · [Release notes](docs/releases/2.1.58.md)

## [2.1.57] - 2026-12-20

Communication analysis, milestone 28 (issue #481: AC45): **the HUD Analyses workflow in a real browser.**
- **Fix:** the protected HUD server refused every `/api/hud/analyses*` route (they were added in 2.1.27 without being allowed). The Analyses screen now works on a named Border.
- **Browser check:** a new script drives the workflow in Chrome end to end.

All 82 #481 criteria are now met.
[Spec 280](specs/280-hud-analyses-browser/spec.md) · [Release notes](docs/releases/2.1.57.md)

## [2.1.56] - 2026-12-20

Communication analysis, milestone 27 (issue #481: AC80): **a regression matrix across all evidence families.**
- **Matrix:** 13 families are each run as successful, failing, partially observable and ambiguous scenarios.
- **Fix:** BIG-IP port-lockdown and NetScaler drops now come with advisory remediation.

#481 stays open (AC45).
[Spec 279](specs/279-reachability-regression-matrix/spec.md) · [Release notes](docs/releases/2.1.56.md)

## [2.1.55] - 2026-12-20

Communication analysis, milestone 26 (issue #481: AC56, AC57, AC74): **other-host references, VPN and identity comparison, overlapping customers.**
- **References:** they can come from neighbouring permitted hosts and load-balancing pool members.
- **Comparisons:** VPN protection and ISE identity are now compared too.
- **Overlapping customers:** customer VPNs with the same address space stay separate, and another VRF's VPNs are no longer shown in a result.

#481 stays open.
[Spec 278](specs/278-reachability-reference-hosts-vpn-identity/spec.md) · [Release notes](docs/releases/2.1.55.md)

## [2.1.54] - 2026-12-20

Communication analysis, milestone 25 (issue #481: AC48, AC49, AC53): **tenant isolation, secrets, untrusted text.**
- **Tenants:** memory, cache and conclusion reports are scoped per tenant.
- **Secrets:** REST/JSON evidence loses credential fields before it is cached or analyzed.
- **Untrusted text:** device text loses terminal escapes. Instruction-like device text is flagged in `content_trust`, never echoed and never followed.

#481 stays open.
[Spec 277](specs/277-reachability-isolation-trust/spec.md) · [Release notes](docs/releases/2.1.54.md)

## [2.1.53] - 2026-12-20

Communication analysis, milestone 24 (issue #481: AC51): **active verification under independent authorization.**
- **Plan:** ping and traceroute from the first managed router are proposed with a plan hash.
- **Approve:** they run only under an authorization from `approve_active.py`. It is approved by someone other than the requester, signed, single use, at most 60 minutes, and bound to the exact plan.
- **Run:** probe results are evidence, and a disagreement is a conflict.
- **Fix:** SSH reads continue until the device closes the channel (IOS ping output was cut at the first timeout).

#481 stays open.
[Spec 276](specs/276-reachability-active-authorization/spec.md) · [Release notes](docs/releases/2.1.53.md)

## [2.1.52] - 2026-12-20

Communication analysis, milestone 23 (issue #481: AC36): **visual output with evidence.**
- **Formats:** a Mermaid flowchart, a self-contained SVG (hop boxes with evidence tooltips) and a script-free HTML report with the evidence table.
- **Where:** `--output mermaid|svg|html` on the CLI, or `visual` on the MCP tool.
- **Safety:** device text is escaped in every format.
- **Fix:** NetScaler ACL and unserved-port drops now give one root cause, not two.

#481 stays open.
[Spec 275](specs/275-reachability-visual/spec.md) · [Release notes](docs/releases/2.1.52.md)

## [2.1.51] - 2026-12-20

Communication analysis, milestone 22 (issue #481: AC34): **NetScaler.**
- **What is analyzed:**
  - virtual servers (chosen by protocol and port), services and service-group members with their state;
  - the backend source: SNIP, net profile or USIP; MAC (DSR) mode;
  - traffic domains;
  - content switching (default target);
  - extended ACLs, applied versus configured;
  - SNIP and NSIP management access;
  - HA state.
- **Collection:** read-only NITRO GETs (`--netscaler` / `REACHABILITY_NETSCALER*`).
- **Fix:** a disabled virtual server now blocks the verdict, on BIG-IP as well.

#481 stays open.
[Spec 274](specs/274-reachability-netscaler/spec.md) · [Release notes](docs/releases/2.1.51.md)

## [2.1.50] - 2026-12-20

Communication analysis, milestone 21 (issue #481: AC24): **IPv6 access lists.**
- **IOS/IOS-XE:** `ipv6 traffic-filter` lists are evaluated in order, ending with the IOS implicit entries. They are collected only when a filter is applied.
- **ASA:** unified access lists are evaluated for IPv6 (`any`, `any6`, `any4`, IPv6 hosts, prefixes and objects).

#481 stays open.
[Spec 273](specs/273-reachability-ipv6-acl/spec.md) · [Release notes](docs/releases/2.1.50.md)

## [2.1.49] - 2026-12-20

Communication analysis, milestone 20 (issue #481: AC29): **Cisco ACI.**
- **Evidence:** tenants, VRFs, bridge domains, EPGs, L3Out external EPGs, contracts, filters, taboos and learned endpoints, read from the APIC (one login, then read-only class queries; `--apic` / `REACHABILITY_APIC*`).
- **Decision:** the fabric's EPG-to-EPG decision, covering isolation, unenforced VRFs, preferred groups, vzAny, scope, reverse filters, deny subjects and the reply.
- **Tests:** live on the DevNet always-on APIC.

#481 stays open.
[Spec 272](specs/272-reachability-aci/spec.md) · [Release notes](docs/releases/2.1.49.md)

## [2.1.48] - 2026-12-20

Communication analysis, milestone 19 (issue #481: AC28): **FTD and FMC, configured versus deployed policy.**
- **Deployed policy:** read from the FTD (LINA access list with FMC rule names, interface limits, trust and Snort-decided L7 rules).
- **Configured policy:** read from the FMC REST API (token request plus allowlisted GETs). This adds the `--fmc` option and the `REACHABILITY_FMC*` settings.
- **Comparison:** `policy_deployment` compares the two decisions for each FTD hop. A pending deployment explains a difference; with nothing pending, a difference is reported as inconsistent evidence.

Fixture-qualified. #481 stays open.
[Spec 271](specs/271-reachability-ftd-fmc/spec.md) · [Release notes](docs/releases/2.1.48.md)

## [2.1.47] - 2026-12-20

Communication analysis, milestone 18 (issue #481: AC24-AC27, AC31, AC62-AC69, AC71): **Cisco ASA**.
- **Access decisions on real addresses:** interface and global access lists, the security-level default, stateful replies, and objects and object-groups.
- **NAT:** twice NAT and object NAT in ASA order, including exemptions.
- **VPN:** crypto maps and VTIs.
- **Failover and contexts:** active/standby failover, and security contexts as logical devices.
- **packet-tracer:** recorded as simulation evidence and compared with the analysis (`--asa-trace`).

Fixture-qualified, because no ASA is available in the lab. #481 stays open.
[Spec 270](specs/270-reachability-asa/spec.md) · [Release notes](docs/releases/2.1.47.md)

## [2.1.46] - 2026-12-20

Communication analysis, milestone 17 (issue #481: AC09, AC12, AC13, AC16):
- **IOS zone-based firewall:** zones, zone-pairs and inspect policies, with stateful inspect replies, one-way `pass` and the self zone.
- **`topology`:** devices, interfaces, subnets, VRFs, zones, route domains and HA groups, with evidence, classification and time on every relationship.
- **Stored conclusions:** checked on each analysis, and invalidated when the evidence they used changes or expires.
- **Evidence classes:** inferences and simulations are recorded as such, with their sources' age.

#481 stays open.
[Spec 269](specs/269-reachability-zones-topology/spec.md) · [Release notes](docs/releases/2.1.46.md)

## [2.1.45] - 2026-12-20

Communication analysis, milestone 16 (issue #481: AC21, AC38, AC40):
- **High availability:** HSRP and VRRP groups. The active router is operational, or inferred and stated as such. It is the source's first hop and owns the virtual address. A failover that changes the outcome is reported, and split brain is a conflict. A BIG-IP that is not ACTIVE does not serve its virtual servers.
- **Budgets:** tool-call, retry and result-token budgets join the device, command and time budgets. The model budget is zero and enforced.
- **Collection:** concurrent, with a limit. Only transient failures are retried, with backoff, within budget.

#481 stays open.
[Spec 268](specs/268-reachability-ha-budgets/spec.md) · [Release notes](docs/releases/2.1.45.md)

## [2.1.44] - 2026-12-20

Communication analysis, milestone 15 (issue #481: AC30). Cisco ISE identity and authorization evidence:
- each endpoint's active ISE session (user, endpoint, access device and port, authorization profiles, security group, posture), read through MnT;
- the session's downloadable ACL, read through ERS when ISE exposes it and evaluated at the access device in both directions. A deny is a root cause there, naming the user; unreadable contents leave the result CONDITIONAL;
- no session, failed authentication and unreadable sessions reported as such; TrustSec groups named, not yet evaluated.

GET-only allowlist (no change of authorization). New settings `REACHABILITY_ISE`, `REACHABILITY_ISE_USER` and `REACHABILITY_ISE_PASSWORD`, plus CLI `--ise`. Verified live, read-only, against the DevNet ISE 3.2 sandbox. #481 stays open.
[Spec 267](specs/267-reachability-ise/spec.md) · [Release notes](docs/releases/2.1.44.md)

## [2.1.43] - 2026-12-20

Communication analysis, milestone 14 (issue #481: AC19). Policy-based routing and route leaking:
- IOS interface PBR is evaluated before the routing table: route-map order, AND/OR matching, next hop, default next hop, VRF next hop, `set vrf` and `set interface`;
- clauses that are not evaluated, undefined match lists and IPv6 PBR make the hop unknown, never absent;
- leaked routes cross VRFs by next-hop VRF (`via N (VRF)`), static `global` or an egress interface in another VRF;
- `routing_policy` in the result records every policy decision and VRF change.

Also fixes static-route parsing that read a `tag` or `name` value as an interface or distance. #481 stays open.
[Spec 266](specs/266-reachability-pbr-leak/spec.md) · [Release notes](docs/releases/2.1.43.md)

## [2.1.42] - 2026-12-19

Communication analysis, milestone 13 (issue #481: AC02). IPv6 end to end on IOS-XE:
- IPv6 routing tables (default and per configured VRF) and IPv6 interfaces, collected only for IPv6 questions;
- link-local next hops resolved only on their own link, never guessed;
- IPv4 access lists no longer applied to IPv6; IPv6 traffic filters named as not evaluated;
- BIG-IP `default-inet6` routes.

Fixes the IPv6 allowlist entry `show ipv6 route vrf *`, which IOS-XE rejects. #481 stays open.
[Spec 265](specs/265-reachability-ipv6/spec.md) · [Release notes](docs/releases/2.1.42.md)

## [2.1.41] - 2026-12-19

Communication analysis, milestone 12 (issue #481: AC59, AC60). Evidence-based routing recommendations for confirmed routing root causes (no route, discard route, down egress interface, unresolved recursive next hop, forwarding loop). Each names the prefix, VRF (route leaking when needed), next hop, mechanism (static or a dynamic protocol both sides run) and dependencies. Whatever the evidence cannot supply is listed under `needs`, never guessed. #481 stays open.
[Spec 264](specs/264-routing-remediation/spec.md) · [Release notes](docs/releases/2.1.41.md)

## [2.1.40] - 2026-12-19

Communication analysis, milestone 11 (issue #481: AC11, AC77). Reuse through NetClaw's existing memory MCP. Each result returns memory-ready facts (VPN topology, working reference, verdict), and `remembered` takes `memory_get_facts` responses back. Remembered references are tried first but used only if they still work. A remembered VPN shows what changed or where to collect next. Memory never confirms a root cause. Verified live with the real reachability and memory MCP servers. #481 stays open.
[Spec 263](specs/263-reachability-memory/spec.md) · [Release notes](docs/releases/2.1.40.md)

## [2.1.39] - 2026-12-19

Communication analysis, milestone 10 (issue #481: AC35). The engine is now a registered MCP server, `reachability-mcp` (component `reachability`), with the `reachability-analysis` skill. Sources come only from the operator's environment, results never carry device addresses, and SSH host keys can be pinned. All integration surfaces are covered. Three gates that were failing on main are repaired: reconcile `catalog`, the contract-suite manifest, and the setup-installer effects audit. Verified live over MCP stdio against the workshop CSR and BIG-IP. #481 stays open.
[Spec 262](specs/262-reachability-mcp/spec.md) · [Release notes](docs/releases/2.1.39.md)

## [2.1.38] - 2026-12-19

Communication analysis, milestone 9 (issue #481: AC46, AC47, AC52, AC54; AC35 and AC45 in part). Contract v3 protected analyses can now call `reachability_analyze`. It is its own granted resource. The pinned engine runs in the member with no network access, over only the analysis's own brokered device reads. Every call is a budgeted step, and sub-agents get it only when it is delegated. The v1 adapter and the fixed v3 command set are unchanged. Verified live through the full protected chain against the workshop CSR. #481 stays open.
[Spec 261](specs/261-protected-reachability/spec.md) · [Release notes](docs/releases/2.1.38.md)

## [2.1.37] - 2026-12-19

Communication analysis, milestone 8 (issue #481: AC05, AC42, AC43). Targeted collection over a large inventory: start at the source and query only the devices where the evidence ends, round by round. Unreachable devices are recorded, and an exhausted budget returns a scoped result naming the next device. Tested with 300 synthetic identities (6 queried) and live with 300 identities around the workshop devices (2 queried). #481 stays open.
[Spec 260](specs/260-targeted-scale/spec.md) · [Release notes](docs/releases/2.1.37.md)

## [2.1.36] - 2026-12-19

Communication analysis, milestone 7 (issue #481: AC65, AC68-AC76). The engine now covers IOS and IOS-XE site-to-site IPsec: crypto maps and protected tunnels. It discovers remote prefixes without the remote network, lists every VPN with classified state, and correlates route, selector, NAT and state per flow. A NAT-related selector mismatch is a root cause. A flow into a VPN stops at the last verified hop and is never ALLOWED on tunnel state. Keys are never collected. Verified read-only live on two IOS-XE versions. #481 stays open.
[Spec 259](specs/259-ios-vpn/spec.md) · [Release notes](docs/releases/2.1.36.md)

## [2.1.35] - 2026-12-19

Communication analysis, milestone 6 (issue #481: AC55, AC56, AC57, AC58, AC66, AC78). A failing flow can now be compared with a working reference flow, supplied or derived from permits in the evidence, and a supplied one is used only if it works. The comparison covers routing, security policy, NAT and load-balancing legs. It reports the earliest divergence (confirmed when it matches the root cause), lists other differences as contributing factors, gives remediation that never copies the reference, and runs under a reference budget. Verified live on the workshop CSR and BIG-IP. #481 stays open.
[Spec 258](specs/258-reference-flows/spec.md) · [Release notes](docs/releases/2.1.35.md)

## [2.1.34] - 2026-12-19

Communication analysis, milestone 5 (issue #481: AC62, AC63, AC64, AC67). The engine now models IOS and IOS-XE NAT: per-hop packet identity, the IOS order of operations, static, port-forward, network, dynamic pool and overload, outside static and existing translations. A NAT exemption is recognized, and a dynamic translation between private networks is flagged as a possible missing exemption. Replies are reverse-translated, and NAT return-path failures become root causes. Access lists now see the translated identity. Unknowns stay unknown. #481 stays open.
[Spec 257](specs/257-ios-nat/spec.md) · [Release notes](docs/releases/2.1.34.md)

## [2.1.33] - 2026-12-19

Communication analysis, milestone 4 part 1 (issue #481: AC24, AC25, AC31). IOS and IOS-XE IPv4 access lists are now evaluated in order with the implicit deny, including object-groups, port operators and `established`. Each list is checked where IOS applies it, on both the forward and return paths. An undefined or empty list permits; outbound lists skip router-originated traffic. Unknowns stay conditional, and a deny is reported as a root cause with advisory remediation. Verified read-only on the DevNet IOS XE 17.15 sandbox. #481 stays open.
[Spec 256](specs/256-ios-acl-eval/spec.md) · [Release notes](docs/releases/2.1.33.md)

## [2.1.32] - 2026-12-19

Enterprise compatibility, part 16 (issue #472: AC23, AC24): `enterprise-adopt.py preview` shows a promotion or rollback without changing anything. Promotions record the security records head. Rollback restores configuration only: it refuses if audit records were lost or rewritten, an uncertain operation is missing or GAIT history was rewritten, proves the record stores are untouched, and keeps an append-only adoption history. Tested on real stores, and run on the lab VM against a live-run database. #472 stays open.
[Spec 255](specs/255-adoption-rollback/spec.md) · [Release notes](docs/releases/2.1.32.md)

## [2.1.31] - 2026-12-19

Enterprise compatibility, part 15 (issue #472: AC16, AC18): hosted runtimes can pin up to four existing workspace skills for v3 analyses. The binding names them and its signed digest covers their bytes; a changed skill refuses the run. A negative-test sweep against real services shows that prompts, direct API calls, MCP annotations, Code Mode, sub-agents and member requests cannot widen authorization. A sub-agent's tool-call share must now fit its parent's remainder. Qualified live on x86_64 with Foundry: pinned skills in a run, a changed skill refused, an injected task kept to its approval. #472 stays open.
[Spec 254](specs/254-negative-skills/spec.md) · [Release notes](docs/releases/2.1.31.md)

## [2.1.30] - 2026-12-19

Enterprise compatibility, part 14 (issue #472: AC9, AC14): contract v3 analyses can delegate to sub-agents (`delegate_task`). The Border signs each sub-agent as a child analysis with the same user, grant, member, model and tools, on a subset of the parent's resources. Its spend is charged to the parent's budget in the same transaction, and it cannot delegate again. Sub-agents stop when their parent stops (user cancel, grant revoke or change, budget). Any analysis stops once its user's account is disabled. Late results are withheld. HUD grants sub-agents and links them. Qualified live on x86_64 with Foundry: a delegation, and a user cancelling while the sub-agent ran. #472 stays open.
[Spec 253](specs/253-v3-subagents/spec.md) · [Release notes](docs/releases/2.1.30.md)

## [2.1.29] - 2026-12-19

Enterprise compatibility, part 13 (issue #472: AC12, AC13, AC17, AC19, AC20): contract v3 analyses get private per-user memory (`memory_get`, `memory_put`), run on the Border only for authorized steps and with explicit write permission; network writes stay refused. The analysis catalog is filtered to each user's grants. The owner can amend a grant, which stops analyses approved under the old version (`grant_changed`), and results that arrive after their access ended are withheld (receipt kept). Qualified live on x86_64 with Foundry: memory across one user's analyses and not across users; an amendment mid-run. #472 stays open.
[Spec 252](specs/252-v3-memory-reauth/spec.md) · [Release notes](docs/releases/2.1.29.md)

## [2.1.28] - 2026-12-19

Enterprise compatibility, part 12 (issue #472: AC28 in part): contract v3 analyses can read an IOS-XE device with a fixed set of read-only show commands (no configuration or secrets), alone or together with the subnet calculator in one analysis. A separate pinned adapter reuses the v1 pyATS adapter unchanged; v1/v2 and the named-device path stay `show version` only. The Linux x86_64 Unicon 25.2 build is qualified for v3 next to the macOS one. Qualified live on x86_64 with Foundry gpt-oss-120b against a real CSR1000v: concurrent device-centric and cross-integration analyses by two named operators, isolated; owner revocation mid-run. #472 stays open.
[Spec 251](specs/251-v3-device-analysis/spec.md) · [Release notes](docs/releases/2.1.28.md)

## [2.1.27] - 2026-12-19

Enterprise compatibility, part 11 (issue #472: AC10, AC11, AC15, AC22, AC28 in part): contract v3 runs behind the real Border and member services. Owner-issued grants, per-analysis budgets and a hash-chained audit are durable; the member asks its Border before every tool step and model call over iN2N; named users manage, run and follow analyses on a new HUD screen. Fixes the Foundry guard forwarding a literal `null` tool-call text, found live. Qualified live on x86_64 with Foundry gpt-oss-120b: two named operators ran concurrent analyses, isolated from each other; an owner's revocation stopped a run with a signed partial receipt. Entra principals for v3 are not yet admitted. #472 stays open.
[Spec 250](specs/250-v3-border-wiring/spec.md) · [Release notes](docs/releases/2.1.27.md)

## [2.1.26] - 2026-12-19

Enterprise compatibility, part 10 (issue #472: AC2, AC8, AC15, AC21, AC22): protected contract v3 approves one multi-step analysis (task, read-only tools and resources, budget) instead of one exact call. The Border's policy authorizes every tool step and model call against a live owner-issued grant and the operator ceilings, charges real token usage, and latches on breach. The member's durable step ledger never replays an unknown step. v1/v2 are unchanged; v3 is opt-in and domain-separated. Qualified live on x86_64 with Foundry gpt-oss-120b for a named non-owner: five dependent tool calls; revocation mid-run; a token budget latched; an unknown outcome stopped without replay. Border service wiring and the HUD follow in spec 250. #472 stays open.
[Spec 249](specs/249-contract-v3-analysis/spec.md) · [Release notes](docs/releases/2.1.26.md)

## [2.1.25] - 2026-12-19

Enterprise compatibility, part 9 (issue #472, AC4): a protected member runs a hosted Microsoft Foundry model on the current OpenClaw, 2026.12.16, on native x86_64. The new `microsoft-foundry` hosted profile is paired with the pinned 2026.12.16 amd64 image and the Foundry guard. The Anthropic hosted profile, the Ollama calculator and the legacy runtime keep their own rules. Qualified live end to end: the official image, relay, and DefenseClaw guard as real containers, Foundry gpt-oss-120b, one owner-approved subnet-summary read, two provider calls. Registry entry `provider:microsoft-foundry-responses` is now PARTIALLY_SUPPORTED. #472 stays open.
[Spec 246](specs/246-openclaw-current-foundry/spec.md) · [Release notes](docs/releases/2.1.25.md)

## [2.1.24] - 2026-12-19

Communication analysis core (issue #481, milestone 1): requests in plain language or JSON with targeted clarifying questions; evidence with classes and freshness; ALLOWED/BLOCKED/CONDITIONAL/INDETERMINATE verdicts with scope; routing on IOS/IOS-XE and F5 BIG-IP; BIG-IP load-balancer legs and port lockdown; read-only, budgeted, cached collection. Qualified live on a workshop CSR1000v and BIG-IP. Acceptance matrix in docs/REACHABILITY.md. #481 stays open. Also adds the missing research.md to specs 235-247 so the spec-artifact check passes.
[Spec 248](specs/248-reachability-core/spec.md) · [Release notes](docs/releases/2.1.24.md)

## [2.1.23] - 2026-12-19

VAID example review follow-ups from Allan (VAID): a three-hop test proves a revoked middle link refuses its descendant, even without issuer cascade; the README describes the in-tree NetClaw import; the install lines pin vaid-mint 0.12.0 and vaid-pop 0.3.0; and the RevocationCheck seam is described as pluggable, with only its default in-memory list non-durable.
[Spec 247](specs/247-vaid-review-followups/spec.md) · [Release notes](docs/releases/2.1.23.md)

## [2.1.22] - 2026-12-19

Enterprise compatibility, part 8: the protected guard runner can run Microsoft Foundry behind DefenseClaw. DefenseClaw inspects Chat Completions; the fence translates strictly to the Foundry Responses API. Qualified live on native x86_64 with the real runner container and a real Foundry deployment. #472 stays open.
[Spec 245](specs/245-foundry-guard-runner/spec.md) · [Release notes](docs/releases/2.1.22.md)

## [2.1.21] - 2026-12-19

Enterprise compatibility, part 7: a protected-execution guard for Microsoft Foundry over the OpenAI Responses API (pinned host and deployment, no server-side storage or state, function tools only), qualified live against Foundry. Fixes a read loop in the Anthropic and Foundry guards that turned a self-closing response into an unknown outcome. Model Router and the runner wiring remain; #472 stays open.
[Spec 244](specs/244-foundry-responses-guard/spec.md) · [Release notes](docs/releases/2.1.21.md)

## [2.1.20] - 2026-12-17

Enterprise compatibility, part 6: a reviewable design for protected contract v3 (multi-step limits, grant binding, budget charging, revocation, audit) and an inert, tested limits validator. Nothing enforces it; the signed contract is unchanged. #472 stays open.
[Spec 243](specs/243-contract-v3-design/spec.md) · [Guide](docs/ENTERPRISE-COMPATIBILITY.md) · [Release notes](docs/releases/2.1.20.md)

## [2.1.19] - 2026-12-17

Enterprise compatibility, part 5: staged adoption (observe, pilot, shared, general) with evidence-gated promotion, a signed-registry requirement from the shared stage, and checksum-verified rollback. Records stages only; enables nothing. #472 stays open.
[Spec 242](specs/242-staged-adoption/spec.md) · [Guide](docs/ENTERPRISE-COMPATIBILITY.md) · [Release notes](docs/releases/2.1.19.md)

## [2.1.18] - 2026-12-17

Enterprise compatibility, part 4: per-user memory and discovery namespaces for shared agents, with no cross-user reads, path-escape or symlink access, scoped discovery, and offboarding purge. Not yet wired into memory-mcp or protected execution; #472 stays open.
[Spec 241](specs/241-user-namespaces/spec.md) · [Guide](docs/ENTERPRISE-COMPATIBILITY.md) · [Release notes](docs/releases/2.1.18.md)

## [2.1.17] - 2026-12-17

Enterprise compatibility, part 3: a tested core for shared agents. The owner grants a named user an agent with fixed tools, devices, budget and expiry; the user can only use their own grant; revoking or expiring it stops every sub-agent under it; every decision is in a tamper-evident audit log. Not wired into protected execution; #472 stays open.
[Spec 240](specs/240-shared-agent-grants/spec.md) · [Guide](docs/ENTERPRISE-COMPATIBILITY.md) · [Release notes](docs/releases/2.1.17.md)

## [2.1.16] - 2026-12-17

Enterprise compatibility, part 2: operators can sign the qualification registry with their own key and require the signature, and a tested budget tracker covers model calls, tokens, tool calls, time, output and device scope, including capped delegation to sub-agents. Not yet wired into protected execution; #472 stays open.
[Spec 239](specs/239-enterprise-signing-budgets/spec.md) · [Guide](docs/ENTERPRISE-COMPATIBILITY.md) · [Release notes](docs/releases/2.1.16.md)

## [2.1.15] - 2026-12-17

ISE MCP gains a read-only `ers_get_by_id` tool and a guide to the admin groups each API family needs. Follow-up to the 2.1.12 fixes.
[Spec 238](specs/238-ise-get-by-id/spec.md) · [Guide](docs/ISE-MCP.md) · [Release notes](docs/releases/2.1.15.md)

## [2.1.14] - 2026-12-17

An optional VAID example shows a Border named assertion carried past NetClaw's edge as a credential an independent MCP server can verify, narrowed at each hop and refused after revocation. A new fail-closed gate checks the whole chain and every link's revocation. Adapted from the VAID project's example (Apache-2.0).
[Spec 237](specs/237-vaid-integration/spec.md) · [Example](examples/netclaw-vaid/README.md) · [Release notes](docs/releases/2.1.14.md)

## [2.1.13] - 2026-12-17

First part of the enterprise compatibility request: a coverage matrix of every configured MCP server and skill, a reviewed qualification registry, a read-only migration preview and a budget policy schema. Enforcement is unchanged and the issue stays open for the rest. Thanks to BMWfan for [the request](https://github.com/automateyournetwork/netclaw/issues/472).
[Spec 236](specs/236-enterprise-compat-foundation/spec.md) · [Guide](docs/ENTERPRISE-COMPATIBILITY.md) · [Release notes](docs/releases/2.1.13.md)

## [2.1.12] - 2026-12-17

ISE MCP tools that returned lists, needed a node name, or used a CA bundle path with capital letters now work with FastMCP 4.x and ISE 3.4. Two endpoints ISE 3.4 no longer serves are removed. Thanks to slgfire for [the report](https://github.com/automateyournetwork/netclaw/issues/473).
[Spec 235](specs/235-ise-mcp-fastmcp4-fixes/spec.md) · [Release notes](docs/releases/2.1.12.md)

## [2.1.11] - 2026-12-16

The optional Tines component ships a NetClaw-authored server with 13 tools to list, read and export stories, inspect runs and events, and, when switched on, create, update, replace and run them. Writes and runs are off by default, limited to approved teams, and previewed until confirmed. Contributed by Sif Baksh.
[PR #468](https://github.com/automateyournetwork/netclaw/pull/468) · [Spec 231](specs/231-tines-stories-mcp/spec.md) · [Release notes](docs/releases/2.1.11.md)

## [2.1.10] - 2026-12-16

Protected members can run OpenClaw 2026.10.35 on two pinned CPU calculator profiles alongside an existing interactive installation. Read-only compatibility checks identify the required image and version. Thanks to BMWfan for [the compatibility report](https://github.com/automateyournetwork/netclaw/issues/466).
[Migration guide](docs/PROTECTED-OPENCLAW.md) · [Spec 233](specs/233-protected-openclaw-runtime/spec.md) · [Release notes](docs/releases/2.1.10.md)

## [2.1.9] - 2026-12-16

Cisco IQ now checks one complete account response, protects approved predicates and expanded fields, and enforces call limits in the bounded read command. The workflow examples, current read matrix and selective upgrade guide address [BMWfan's report](https://github.com/automateyournetwork/netclaw/issues/465).
[Spec 232](specs/232-cisco-iq-read-reliability/spec.md) · [Release notes](docs/releases/2.1.9.md)

## [2.1.8] - 2026-12-16

Fix Slack channel and plugin activation on Itential Gateway Borders. Operators who opt in can request one reviewed, read-only Network Ops report and follow its Work Center review in the same Slack thread. Decisions stay in Work Center.
[Gateway setup](docs/NETCLAW-ON-ITENTIAL-GATEWAY.md#request-netclaw-network-ops-from-slack) · [Spec 230](specs/230-slack-network-ops/spec.md) · [Release notes](docs/releases/2.1.8.md)

## [2.1.7] - 2026-12-15

The optional SolarWinds Orion integration adds four read-only tools and nine SWQL recipes for node, alert, interface and performance investigations. The client checks queries before sending them to SWIS, limits results and supports pinning a trusted self-signed certificate. Contributed by Oluyemi Oshunkoya.
[PR #463](https://github.com/automateyournetwork/netclaw/pull/463) · [Spec 229](specs/229-solarwinds-readonly-mcp/spec.md) · [Release notes](docs/releases/2.1.7.md)

## [2.1.6] - 2026-12-15

The Panorama component now ships a read-only server with 12 tools for firewall health, sync, job status, policy matching, rule and object searches, audit comments, logs and reports. It replaces the previous third-party package. Existing `PANOS_HOSTNAME` and `PANOS_API_KEY` settings remain available as fallbacks. Contributed by Oluyemi Oshunkoya.
[PR #462](https://github.com/automateyournetwork/netclaw/pull/462) · [Spec 228](specs/228-panorama-readonly-mcp/spec.md) · [Release notes](docs/releases/2.1.6.md)

## [2.1.5] - 2026-12-15

Guided Entra ID single sign-on in the HUD (issue #446). Identity administrators get an **Administration → Single sign-on** wizard with these steps:
- **Prepare**: sign-in and sign-out URLs plus a manifest template.
- **Credential**: a Border-generated certificate or a write-only client secret.
- **Import**: the Entra manifest, with secret values refused.
- **Map**: groups or app roles to accounts and resource roles.
- **Validate**.
- **Test sign-in**: no session is created and no account is suspended.
- **Activate**: one step, hot swap with rollback.
- **Export**: non-secret settings.

Tested offline with a fake Entra; not live-validated against a real tenant.
[Spec 227](specs/227-entra-sso-wizard/spec.md) · [Release notes](docs/releases/2.1.5.md)

## [2.1.4] - 2026-12-15

Cisco IQ API coverage and contract validation (issue #445). A `tools/list` RPC error is `RPC_ERROR`, not `ZERO_TOOLS`, and an empty probe envelope is `MALFORMED_RESPONSE`, not `OK`. Initialization and the protocol version are checked. SSE responses are matched by id, and every tool page is consumed. The probe labels connectivity-only evidence. `traceparent` ids are kept and never invented. The mock now uses tool-specific inputs, and the field fixture covers all seven OpenAPI specs with order-independent relationship annotations. The docs gain evidence levels and a Partner Viewer row. Offline only.
Also fixes a 2.1.3 regression: netapi `policy-check` reported every tool as unverified; netapi now uses the classifier's name-only mode.
[Spec 226](specs/226-cisco-iq-contract-validation/spec.md) · [Release notes](docs/releases/2.1.4.md)

## [2.1.3] - 2026-12-15

Cisco IQ runtime security and multi-account (issue #444). Policy classification counts an allowlist entry only with `verified: true` (new `unverified` bucket). Read-only readiness is reported separately from connectivity and policy: an advertised `mutate` or unknown tool is not ready. A new `--account` binding and `qualify` command check, before any business query, that the key sees exactly the expected account. Corrections from `suggestedRequest` are sent only when they keep the approved scope. Mock-tested, not live-validated.
[Spec 225](specs/225-cisco-iq-runtime-security/spec.md) · [Release notes](docs/releases/2.1.3.md)

## [2.1.2] - 2026-12-15

Cisco IQ query and assessment correctness (issue #443). Paging follows the published contract: no `count` with `after`; grouped reads keep their bucket count; nested cursors become expand `after`; unique tie-breakers. Null severities are counted separately, with explicit null clauses. Only supported filter methods are allowed. Each assessment answer reports visible, complete and evaluated, and splits records into assessed (A), unresolved (B) and not evaluated (C). It never says "no findings" for B or C. A new offline `lint-query` command checks request bodies. Mock-tested, not live-validated.
[Spec 224](specs/224-cisco-iq-assessment-correctness/spec.md) · [Release notes](docs/releases/2.1.2.md)

## [2.1.1] - 2026-12-15

Cisco IQ schema-driven queries (issue #442): the `cisco-iq` skill plans any question from the schema (no fixed starting entity). It tries up to three equivalent paths per fact, treats `FORBIDDEN` as terminal, never joins on hostname alone, and reports a ledger of requested, covered and unresolved records with sources. Coverage and entitlement follow Cisco's schema (source line status governs, inclusive UTC dates, highest tier by ordinal, a null tier hides findings), with a new offline `explain-coverage` command. A route matrix lists all 171 documented reads across the seven OpenAPI specs, with 10 named gaps. Mock-tested, not live-validated.
[Spec 223](specs/223-cisco-iq-schema-driven-queries/spec.md) · [Release notes](docs/releases/2.1.1.md)

## [2.1.0] - 2026-12-15

NetClaw on the Itential Platform (spec 222, experimental). An image built from the Itential Gateway 5 image runs the gateway, a NetClaw Border and its loopback Risk members (NetBox, pyATS, CML, Itential) in one container. The Platform sees only the Border, through `netclaw-border-mcp` (7 tools plus one Border-fronted tool per member, every call audited, change-shaped capabilities refused). The image also ships gateway services (Python, OpenTofu, Ansible) with encrypted gateway secrets, Itential sign-in for the HUD and VS Code, models from the Platform's Model Registry, a read-only itential member and a FlowAI delegation skill. Live-verified on a sandbox Platform; Slack not yet. Guide: `docs/NETCLAW-ON-ITENTIAL-GATEWAY.md`.
Contributed by Garrett Masters (G Talks Tech), first merged as untagged 2.0.8:

Auvik MCP live-API corrections and triage tools (spec [220-auvik-live-api-fixes](specs/220-auvik-live-api-fixes/spec.md)). Statistics tools always send `filter[thruTime]` (Auvik's live API rejects calls without it, HTTP 400) and now return the series, report period and device the live reply carries, with `requested_stat` beside Auvik's renamed `stat_type`. Lifecycle status filters match in any casing (the live API returns `Expired`, not `expired`) and rows carry `has_problem`. Alerts read their entity from `relationships`. New read-only tools `auvik_alert_summary` and `auvik_config_changes` (22 tools); descriptions tightened so the manifest shrinks from about 6,956 to 6,343 tokens. Offline-tested with synthetic live-shape fixtures; live tenant verification pending. 
SonicWall NSM, read-only: new optional component `sonicwall` installs the MIT upstream `GTalksTech/sonicwall-mcp` at a reviewed commit and registers `sonicwall-mcp` over stdio with its compact profile (6 tools over 46 NSM SaaS reads, about 2,000 tokens). Site status and health checks, fleet posture (firmware/PSIRT, licences, security services, HA, drift), rule and management exposure, change history (key names only), analytics and host search. No write tools; non-GET refused before any I/O; unavailable data is never reported as healthy. Skill `sonicwall-nsm-ops`. Offline-tested; not yet validated against a live tenant through NetClaw.
[Spec 219](specs/219-sonicwall-nsm-mcp/spec.md) · [Spec 220](specs/220-auvik-live-api-fixes/spec.md) · [Spec 222](specs/222-itential-gateway-border/spec.md) · [Release notes](docs/releases/2.1.0.md)

## [2.0.7] - 2026-12-12

NetScaler (Citrix ADC) MCP, read-only by default (issue #399): a NetClaw proxy (`netscaler-mcp`) in front of the official `netscaler/netscaler-mcp-server` Tech Preview image (pinned by digest, experimental). Only NITRO GET/stat operations pass; reads on the HA secondary are refused; output is capped with visible truncation. Writes need an explicit enable, a named approver, an approved ServiceNow change, a verified primary, a baseline and a read-back. `scripts/netscaler-mcp.sh` runs the container loopback-only over verified HTTPS and prints the read-only command policy (never nsroot). Skill `citrix-netscaler-adc-ops`; guide `docs/NETSCALER.md`. Docker-lab tested against a mock appliance; not validated on a real appliance.
[Spec 218](specs/218-netscaler-adc-mcp/spec.md) · [Release notes](docs/releases/2.0.7.md)

## [2.0.6] - 2026-12-12

NetAPI known-attacker checks (issue #397): the keyless remote `netapi-mcp` (`https://mcp.netapi.com/mcp/public`, Streamable HTTP) with an optional account token (`scripts/netapi-enable.sh account`), a deny-by-default tool policy, and the read-only `netapi-threat-check` skill. The skill drops private and internal addresses before sending, caps and paces calls to the published limits, never reports "all clear", and attributes data under CC BY 4.0. The service is operated by the issue's author; see `docs/THREAT-INTELLIGENCE.md`. Live-tested against the public endpoint with benign inputs.
[Spec 217](specs/217-netapi-threat-mcp/spec.md) · [Release notes](docs/releases/2.0.6.md)

## [2.0.5] - 2026-12-12

Qualys VM and Policy Compliance for network devices (issue #394): Qualys's official `qualys-cli-mcp` 1.0.0 (pinned, dedicated venv) runs behind a NetClaw launcher that forces the write guard, removes the generic `qualys_cli` command tool and allows exactly 8 read tools. The `qualys-network-assessment` skill reports VM findings, Policy Compliance failures and per-device coverage (assessed / stale / not assessed / unmatched / not visible) against the approved inventory; credentials live only in the OS keyring (`docs/QUALYS.md`). Mock-tested, not live-validated.
[Spec 216](specs/216-qualys-vm-compliance/spec.md) · [Release notes](docs/releases/2.0.5.md)

## [2.0.4] - 2026-12-12

Cisco IQ tool-error model (issue #393): the `cisco-iq` skill reads tool failures inside successful MCP responses (`isError`, `problems[]`, `suggestedRequest`), documents the full error-code table and the stop rule (same `code` at the same `at` twice → `describe` first), and treats `FORBIDDEN` as terminal. `diagnose --live` reports transport, HTTP auth, tool-list drift and tool-level errors as distinct statuses; a new offline `explain-error` command classifies a saved result. Mock-tested, not live-validated.
[Spec 215](specs/215-cisco-iq-tool-errors/spec.md) · [Release notes](docs/releases/2.0.4.md)

## [2.0.3] - 2026-12-12

Cisco IQ query workflows (issue #392): the `cisco-iq` skill gains a describe-first rule, paging (`max` ≤ 100, follow `after` until null), the vulnerability-findings-on-approved-devices workflow with the CVE chain, advisories/field notices/end-of-life, and a three-state coverage rule so an empty result is never "all clear". Every field name is checked against Cisco's published OpenAPI specs or marked "confirm via describe". Mock-tested, not live-validated.
[Spec 214](specs/214-cisco-iq-query-workflows/spec.md) · [Release notes](docs/releases/2.0.3.md)

## [2.0.2] - 2026-12-12

Cisco IQ contract drift fixed against the official guide (issue #391): service-account-owned keys are the recommended choice for unattended agents (they get `discover`/`describe`/`query`, never `mutate`); the policy allowlists the three read tools and denies `mutate`; `diagnose` maps the documented HTTP status table; the registration now sets `transport: streamable-http` (existing installs: run `scripts/cisco-iq-enable.sh update`). Mock-tested, not live-validated.
[Spec 213](specs/213-cisco-iq-contract-drift/spec.md) · [Release notes](docs/releases/2.0.2.md)

## [2.0.1] - 2026-12-12

Elastic Agent Builder MCP (`elastic-mcp`, issue #358): Elastic's official MCP endpoint in your own Kibana (9.2+, Enterprise license when self-managed), with Spaces, a read-only API key, a deny-by-default tool policy, `scripts/elastic-enable.sh` (enable/rotate/diagnose), and the read-only `elastic-observability` skill for network log investigation. Live-tested on Elasticsearch and Kibana 9.6.0.
[Spec 212](specs/212-elastic-agent-builder-mcp/spec.md) · [Release notes](docs/releases/2.0.1.md)

## [2.0.0] - 2026-12-11

NetClaw 2.0: one NetClaw for the whole team (issue #310). Named sign-in with local accounts and bring-your-own SSO (Entra ID, Google, GitHub, Apple, OIDC/Keycloak). Private workspaces and personal memory, reviewed team knowledge, roles from provider groups enforced on the Border, approvals by a different person, and full audit exported to GAIT with 90-day retention defaults. Also: a guided multi-user setup, `netclaw-upgrade.py` with snapshot and rollback, HUD administrator screens, and a cross-user isolation gate on every PR. The HUD, VS Code extension and Mobile all move to 2.0.0. `NETCLAW_HUD_LEGACY_LOCAL` is removed. Named member execution is on by default (`NETCLAW_R17_NAMED_EXECUTION=0` turns it off per installation). 2.0 clients check the Border's version and offer an update when they are too old. Security: 2.0 includes the remediation of assessment NCA-2026-11-16 (113 items; both Criticals and all 8 Highs fixed). Several integrations now refuse by default what 1.x allowed (BGP open mesh, Nautobot writes, ANTA, Redfish, RAG, multivendor SSH/SoT, NSO); each has a documented variable to restore it. Mobile push is Border-signed, components move to fastmcp 4.1.2 and `certifi>=2026.10.18`, and re-running `./scripts/install.sh` after the upgrade rebuilds existing component environments.
Specs [202](specs/202-border-local-login/spec.md), [203](specs/203-multi-user-isolation/spec.md), [205](specs/205-enterprise-sso/spec.md), [206](specs/206-rbac-delegation-audit/spec.md), [207](specs/207-personal-memory/spec.md), [208](specs/208-shared-knowledge/spec.md), [209](specs/209-r20a-audit-enterprise-gaps/spec.md), [210](specs/210-r20b-closure-2-0/spec.md), [211](specs/211-security-audit/spec.md) · [Release notes](docs/releases/2.0.0.md) · [Upgrading to 2.0](docs/UPGRADE-2.0.md)

## [1.27.1] - 2026-12-01

Hotfix: `nerdgram-mcp` sets `transport: streamable-http`; without it OpenClaw used
legacy SSE and NerdGram answered 400, so no NerdGram tools loaded.
[Spec 201](specs/201-nerdgram-skill/spec.md) · [Release notes](docs/releases/1.27.1.md)

## [1.27.0] - 2026-11-29

NerdGram1337 Mermaid diagram library as a remote MCP (`nerdgram-mcp`) with the
`nerdgram-diagrams` skill: read token 8 tools, read-write 21.
[Spec 201](specs/201-nerdgram-skill/spec.md) · [Release notes](docs/releases/1.27.0.md)

## [1.26.1] - 2026-11-29

The managed pyATS MCP requires a per-session bearer. The pinned standalone
server defaults to loopback and requires authentication for remote binds.
[Spec 160](specs/160-dynamic-pyats-testbeds/spec.md) · [Release notes](docs/releases/1.26.1.md)

## [1.26.0] - 2026-11-23

Spec [200-genie-network-worlds](specs/200-genie-network-worlds/spec.md). See [release notes](docs/releases/1.26.0.md).

## [1.25.0] - 2026-11-19

Spec [198-percepxion-oob-skill-refresh](specs/198-percepxion-oob-skill-refresh/spec.md). See [release notes](docs/releases/1.25.0.md).

- `percepxion-oob`: a short `SKILL.md` with setup, workflows and source-of-truth detail in `references/`; corrected tool parameters; W9 finds a device's console path from NetBox or Nautobot, and W10 runs the console coverage gate before a change.

## [1.24.0] - 2026-11-12

Spec [195-production-integrations](specs/195-production-integrations/spec.md). See [release notes](docs/releases/1.24.0.md).

## [1.23.0] - 2026-11-12

Spec [194-rag-structured-ingestion](specs/194-rag-structured-ingestion/spec.md). See [release notes](docs/releases/1.23.0.md).

## [1.22.1] - 2026-11-12

Spec [192-skill-guardrails](specs/192-skill-guardrails/spec.md). See [release notes](docs/releases/1.22.1.md).

- Skill guardrails: when to propose `n2n_kill` (`n2n-federation`), only the operator sets `NETCLAW_LAB_MODE` (`protocol-participation`), and a three-condition test before an emergency change bypasses CR approval (`pyats-config-mgmt`).

## [1.22.0] - 2026-11-11

Spec [186-member-spec-providers](specs/186-member-spec-providers/spec.md). See [release notes](docs/releases/1.22.0.md).

- Member specs may name any provider the Border configures (`<provider>/<model>`, key references only) or a Claude/ChatGPT subscription login (`"auth": "subscription"`); staged members run on the federation runtime instead of the system `python3`.

## [1.21.0] - 2026-11-10

- Members get the MCP servers their skills call (35 of 42 profiles), and an env slice with exactly the variables those servers reference; never ServiceNow/comms secrets, never the Border's `.env` or home.
- Member specs: `in2n-member-home.py --spec`, `netclaw risk add spec`, `in2n-migrate.py --spec` provision a member from a JSON spec (servers, skills, tool allowlist) with its own workspace, stores and allowlisted config; dangerous built-ins and Border-only servers refused.

Specs [183-member-mcp-mappings](specs/183-member-mcp-mappings/spec.md) and [184-member-spec](specs/184-member-spec/spec.md). See [release notes](docs/releases/1.21.0.md).

## [1.20.0] - 2026-11-08

- `n2n_task_wait`: wait for a delegated task (50 s slices, `still_running`/`not_found`/retryable `error`); the `n2n-federation` skill uses it when available.
- `rag_search(collection="investigations" | "all")` searches past investigation snapshots, with date filters before a newest-first cap and searched/skipped counts.

Spec [181-convergence-investigation-tools](specs/181-convergence-investigation-tools/spec.md). See [release notes](docs/releases/1.20.0.md).

## [1.19.1] - 2026-11-08

- The Border renews its hub credential under the same risk CA and key: on the rotation schedule when `N2N_CERT_MODE` is on, and in every mode within 7 days of expiry when a member asks for attestation. Before, members rejected a Border running past the certificate's 90 days.

Spec [180-hub-credential-renewal](specs/180-hub-credential-renewal/spec.md). See [release notes](docs/releases/1.19.1.md).

## [1.19.0] - 2026-11-08

Spec [179-convergence-setup](specs/179-convergence-setup/spec.md). See [release notes](docs/releases/1.19.0.md).

- New `convergence-setup` skill: installs Convergence from a pinned convergence-platform release as a Docker trial, on an existing K3s cluster (Helm or Argo CD), or on a new K3s cluster on Proxmox VE, after showing the plan and getting approval.
- `convergence_vm_security` and a HUD VM Security section: advisory VM findings with coverage, from the scope accepted in proposal 176; a labelled synthetic source lets you try it without a hypervisor.
- Convergence docs, catalog and integration test pin convergence-platform `v0.1.5` instead of the fork commit.

## [1.18.7] - 2026-11-06

Spec [177-defenseclaw-sidecar-identity](specs/177-defenseclaw-sidecar-identity/spec.md). See [release notes](docs/releases/1.18.7.md).

- `defenseclaw-sidecar.service` starts the gateway with `defenseclaw-gateway start`, so the DefenseClaw CLI (`skill enable`/`disable`, audit recording of scans, `defenseclaw-gateway status`) reaches the gateway NetClaw supervises. systemd still restarts it after a crash. Regenerate and restart the unit to update an existing Risk host.

## [1.18.6] - 2026-11-05

- Generate a single-use Mobile enrollment QR directly from the HUD Mobile panel or the VS Code Mobile & edge view. The ordinary onboarding path no longer requires discovering and running the CLI token command.
- Preserve device identity through interrupted enrollment and reconnect; show expiry, consumption and explicit replacement in the issuing interface.
- Verified actual HUD/editor QR images on an iPhone simulator, including a signed successful read and restart recovery without repeated execution.
- Coordinated component versions: VS Code 1.6.1 and Mobile 1.0.4 (7), with independent distribution status recorded in the release evidence. Owner-requested patch release for this scoped usability update.

Spec [175-cloud-mobile-enrollment](specs/175-cloud-mobile-enrollment/spec.md). See [release notes](docs/releases/1.18.6.md).

## [1.18.5] - 2026-11-04

The Border stops routing skills a member cannot load (spec 174):

- After connecting, each member asks its own OpenClaw which scoped skills it will not load (missing settings, disabled, not installed, or past OpenClaw's skill limit) and reports them. The Border routes those skills only to members that can load them, leaves them out of the risk's advertised skills, and logs the reason. On an operator Risk, the pyats member could load 1 of its 18 scoped skills, all of them routable.

Spec [174-member-skill-status](specs/174-member-skill-status/spec.md). See [release notes](docs/releases/1.18.5.md).

## [1.18.4] - 2026-11-03

Delegated skills report tool failures (spec 171):

- Every delegated skill request, from the Border to a member and from a federated peer, now tells the agent that if a tool or command the skill needs is missing or fails, it replies with that error and stops, rather than substituting output it produced another way. A member whose mind-map server failed had returned a hand-written placeholder file, which the Border recorded as a completed task.

Spec [171-skill-failure-reporting](specs/171-skill-failure-reporting/spec.md). See [release notes](docs/releases/1.18.4.md).

## [1.18.3] - 2026-11-02

Domain-verified certificates renew again (spec 170):

- ACME issuance and renewal give lego the DNS provider's credentials (for example `CLOUDFLARE_DNS_API_TOKEN`) from `~/.openclaw/.env` or `mesh.systemd.env`. Since 2026-09-27 the mesh launchers pass only `NETCLAW_`/`N2N_`/`BGP_` settings to the daemon, so lego never saw them and every renewal failed. Only the variables `lego dnshelp` lists for the configured provider are passed, and only to lego.
- Renewal skips lego's random pre-renewal sleep (up to about 8 minutes), which outlasted the 180-second run timeout and held operator rotation requests.

Spec [170-acme-renewal-credentials](specs/170-acme-renewal-credentials/spec.md). See [release notes](docs/releases/1.18.3.md).

## [1.18.2] - 2026-11-02

A member turn that runs out of time now says so (spec 169):

- An embedded member turn that exceeds its time budget fails with "agent turn for session '<session>' timed out after <n>s" instead of an empty error, so the Border's task status shows the timeout.
- Any delegated task that fails with a message-less exception records the exception's type name rather than an empty error.

Spec [169-task-timeout-error](specs/169-task-timeout-error/spec.md). See [release notes](docs/releases/1.18.2.md).

## [1.18.1] - 2026-11-01

Fixes for existing Risks on OpenClaw 2026.10, found while moving a multi-agent Risk to system member units and OpenClaw 2026.10.9 (spec 168):

- Embedded member turns pass `--agent main` when the member home has several agents including `main` (or `--agent $N2N_MEMBER_AGENT`). OpenClaw 2026.10 and later refuse an unnamed `--session-id` turn when the home has several agents, and member homes copy the Border's agent entries, so every delegated task failed on a multi-agent Border. Homes with one agent keep the unnamed command.
- A failed embedded turn records the CLI's own error message (single line, capped; never stderr) instead of only "Agent process exited 1".
- Re-running the installer replaces workspace `AGENTS.md`/`USER.md`/`TOOLS.md` (and the other bootstrap files) that are symlinks into the NetClaw checkout with copies. OpenClaw 2026.10 refuses symlinked bootstrap files, so older installs ran without NetClaw's agent instructions and the operator's profile.

Spec [168-openclaw-2026-10-compat](specs/168-openclaw-2026-10-compat/spec.md). See [release notes](docs/releases/1.18.1.md).

## [1.18.0] - 2026-11-01

Spec [162-netconverterai](specs/162-netconverterai/spec.md): guarded NetConverter conversion, exact-file hosted approval, private pyATS candidate application, installer modes and a dedicated Risk member. Actual approved synthetic conversions, modeled Batfish checks, protected IOS-XE rehearsal and native Border/member discovery are recorded with their limits. Includes the minor fixes found during live qualification and preserves upstream Convergence and production-mode work through 1.17.1. See [release notes](docs/releases/1.18.0.md).

## [1.17.1] - 2026-11-01

Production-mode fixes found by live qualification (spec 167):

- Recognise DefenseClaw 1.x's OpenClaw plugin route (plugin enabled, allowed and loaded; proxy reachable) as model-guarded, alongside the `defenseclaw/<model>` provider route. Unknown provider domains stay blocked fail-closed by the proxy.
- Member homes carry only the DefenseClaw plugin entries and the Border's `security.mode`, so production members run guarded instead of refusing or bypassing the guard.
- Member list and health report `starts_on_route` for down on-demand members, so a Border routes to them instead of reporting them unavailable.
- `gateway_ws` resolves env SecretRef gateway tokens and refuses unsupported SecretRef sources instead of sending an object as the token.
- `defenseclaw-enable.sh`, `install.sh` and `netclaw-secure-start.sh` install a pinned, checksum-verified DefenseClaw release instead of piping unpinned installers; OpenShell is opt-in and must match a reviewed checksum. Docs cover non-interactive setup, provider registration and the DefenseClaw SecretRef gateway-token limitation.

Spec [167-production-mode-qualification](specs/167-production-mode-qualification/spec.md). See [release notes](docs/releases/1.17.1.md).

## [1.17.0] - 2026-10-31

- Cold-start on-demand iN2N members as confined system instances on OpenClaw 2026.10.9 and later: `in2n-services.py coldstart install` adds a hardened `netclaw-coldmember@.service` template and a polkit rule that lets only the installing operator start or stop only those instances, without sudo at run time. Posture and production cold-start use it when installed and authorized.

Spec [166-coldstart-system-members](specs/166-coldstart-system-members/spec.md). See [release notes](docs/releases/1.17.0.md).

## [1.16.0] - 2026-10-31

- Keep hardened iN2N members working on OpenClaw 2026.10.9 and later: always-on members can run as system units (`in2n-services.py generate|enable --system`, sudo -n only) with full confinement, and the Risk posture reports confinement unavailable instead of claiming a configuration that cannot run OpenClaw members.
- Add an opt-in `scripts/border-harden.py` that places an OpenClaw Border in the Docker sandbox and turns off Skill Workshop learning, dry-run by default.
- Hand Convergence observations from the HUD to the Border through Canvas with a bounded evidence envelope; add an optional `convergence` Risk member profile and stronger evidence guidance (capability search, latest-100 bound, record-only semantics, provenance).
- Name routable specialty capabilities when a Risk route has no capable member.

Specs [164-convergence-border](specs/164-convergence-border/spec.md) and [165-convergence-confinement](specs/165-convergence-confinement/spec.md). See [release notes](docs/releases/1.16.0.md).

## [1.15.0] - 2026-10-31

- Add an optional, disabled-by-default Convergence reader and HUD for retained flow summaries and same-window evidence.
- Include isolated Linux installation, viewer-scoped access, coverage labels and disposable demo/host integration checks.

Spec [162-convergence-read](specs/162-convergence-read/spec.md). See [release notes](docs/releases/1.15.0.md).

## [1.14.0] - 2026-10-30

- Add static/dynamic testbed choice and source selection to VS Code, new-plan terminal setup and `setup.sh`.
- Pin upstream pyATS MCP dynamic tooling and compose reviewed inventories through a managed build/validate/activate lifecycle.
- Add source contracts, examples and fixture coverage for 12 named platforms plus structured/REST exports; preserve static inventory and existing change controls.

Spec [160-dynamic-pyats-testbeds](specs/160-dynamic-pyats-testbeds/spec.md). See [release notes](docs/releases/1.14.0.md).

## [1.13.1] - 2026-10-29

Minor fixes, addressed oldest to newest:

- #262 / [Spec156](specs/156-openclaw-env-defaults/spec.md): resolve optional MCP defaults during installation for qualified native runtimes; preserve operator overrides and required inputs.
- #300 / [Spec157](specs/157-hermes-canvas-retry/spec.md): retain Canvas ancestor context across Hermes conversation-setup retries.
- #301 / [Spec158](specs/158-hermes-chat-recovery/spec.md): recover the original submitted question while preserving edited or cleared drafts and preventing duplicate transcript entries.
- #302 / [Spec159](specs/159-hermes-uncertain-capacity/spec.md): explicitly release a reviewed unknown admission reservation without erasing uncertainty or replaying work.

See [release notes](docs/releases/1.13.1.md) for upgrade guidance and verification limits.

## [1.13.0] - 2026-10-25

Spec [155-border-channel-setup](specs/155-border-channel-setup/spec.md). See [release notes](docs/releases/1.13.0.md).

## [1.12.0] - 2026-10-24

- Install separate Focused NetClaws and mixed OpenClaw/Hermes Risks from VS Code, CLI or assistant-guided plans, with exact native review and independent homes/credentials.
- Add a canonical setup catalog, durable pause/resume, verified connection handoff, private reports and ownership-safe cleanup.
- Include Windows/WSL return fixes and three additional actual Mac installer passes; retain explicit incomplete platform qualification.

Spec [153-ide-installer](specs/153-ide-installer/spec.md). See [release notes](docs/releases/1.12.0.md).

## [1.11.0] - 2026-10-16

- Add VS Code native workspace Markdown read/edit/upload without delete, verified owned-claw lifecycle and offline recovery, and Save & Restart.
- Preserve native OpenClaw workspace expansion and isolate systemd discovery from neighboring installations.
- Document exact Mac and WSL acceptance, source/helper upgrade requirements and unsupported symlink/live-lifecycle boundaries.

Spec [152-workspace-claw-controls](specs/152-workspace-claw-controls/spec.md). See [release notes](docs/releases/1.11.0.md).

## [1.10.0] - 2026-10-11

- Add an AYN-inspired VS Code workbench with responsive cards/forms, branded artwork, clearer connection setup and attributable3D BGP visualization.
- Add reviewed testbed YAML/JSON/CSV management and contextual per-MCP configuration/setup.
- Add DefenseClaw/OpenShell security rule, mode, status and log controls with explicit shared-scope and weakening reviews.
- Record local source acceptance and remaining vendor/platform limits. Packaging, deployment and release/Marketplace publication remain held.

Spec [151-extension-experience](specs/151-extension-experience/spec.md). See [release notes](docs/releases/1.10.0.md).

## [1.9.0] - 2026-10-11

- Prepare the unpublished NetClaw VS Code extension for existing installations, with integrated Chat, Canvas, Avatar, RAG, observation panels, reviewed controls and opt-in assistant access.
- Keep runtime execution, federation, authorization and audit in the existing NetClaw; no base runtime or installer changes.
- Record exact Mac and Windows/WSL evidence and retain the final RAG-delta WSL confirmation as outstanding. Marketplace and source-release publication remain on hold.

Spec [150-vscode-extension](specs/150-vscode-extension/spec.md). See [release notes](docs/releases/1.9.0.md).

## [1.8.0] - 2026-10-10

- Add selected-installation Hermes NCFED Border/member execution, protected operator delegation, contextual peer chat and bounded qualified subnet work.
- Carry additive harness metadata alongside capabilities without granting authority; preserve unknown values and existing enrollment/authorization.
- Persist admission/effect ownership, uncertain outcomes and cancellation state without automatic replay.
- Update Mobile to 1.0.3 (6): Summary Border type, durable request/reconnect recovery, voice-origin preservation, explicit media limits and Chat/Siri/Watch/Live Activity states. Signed build uploaded to App Store Connect; no public release.
- Preserve existing OpenClaw paths and document actual acceptance coverage and remaining platform qualification.

Spec [149-hermes-ncfed-federation](specs/149-hermes-ncfed-federation/spec.md). See [release notes](docs/releases/1.8.0.md).

## [1.7.0] - 2026-10-10

- Connect Hermes to shared HUD Chat, Canvas, local Avatar, owned history and runtime panels through a private MCP bridge and protected companion.
- Persist runtime selection and isolated installation state; qualify the real read-only subnet tool and skill with request-correlated evidence.
- Add durable admission, bounded recovery and cooperative stop without automatic replay; preserve populated homes and existing OpenClaw workflows.
- Explain runtime choices, upgrade steps and exact Mac/WSL qualification. Hermes n2n/iN2N federation follows in spec 149.

Spec [148-hermes-hud-integration](specs/148-hermes-hud-integration/spec.md). See [release notes](docs/releases/1.7.0.md).

## [1.6.2] - 2026-10-10

Spec [147-installer-followups](specs/147-installer-followups/spec.md). See [release notes](docs/releases/1.6.2.md).

## [1.6.1] - 2026-10-09

- Import filled checkout dotenv settings before runtime onboarding while preserving existing runtime credentials; add a previewable repair command.
- Stop installation when onboarding fails and honor the selected OpenClaw state/config paths.

Spec [146-dotenv-onboarding-preservation](specs/146-dotenv-onboarding-preservation/spec.md). See [release notes](docs/releases/1.6.1.md).

## [1.6.0] - 2026-10-09

- Add John/Lobster Avatar as a shared HUD Chat interface with authenticated local macOS speech and playback/camera controls.
- Repair OpenClaw model/history compatibility and preserve the selected CLI when pinning Node.
- Include an optional disabled experimental Tavus foundation; hosted acceptance and cloned voice remain deferred.

Spec [144-tavus-netclaw-pal](specs/144-tavus-netclaw-pal/spec.md). See [release notes](docs/releases/1.6.0.md).

## [1.5.0] - 2026-10-05

- Upgrade 35 owned FastMCP servers to FastMCP 4.0.11 / MCP SDK 2.3.0 with modern and legacy protocol support and explicit stateless HTTP for Dot and reviewed UML.
- Add reviewed external source migrations, isolated bounds, safe GAIT runtime promotion/restore, and framework regression coverage.
- Publish the migration inventory, test evidence and rollback guide; five external ports and licensed RADKit validation remain open.

- Add current MCP Tasks for 298 tools across 35 integrations, including the pinned persistent pyATS runtime and selective FastMCP Tasks adoption.

Coordinated specs [141](specs/141-fastmcp-stateless-upgrade/spec.md) and [142](specs/142-mcp-async-tasks/spec.md). See [release notes](docs/releases/1.5.0.md).

## [1.4.0] - 2026-10-01

- Add trusted-interface HUD access, configured-agent compatibility, model/effort controls, context/account quota indicators and runtime Settings.
- Preserve active chats and reopen previous browser-owned conversations with their original gateway context.

Coordinated specs 135–140; see the [release plan](specs/140-hud-chat-workflows/release-plan.md) and [release notes](docs/releases/1.4.0.md).

## [1.3.0] - 2026-10-01

- NetClaw can be connected to a ChatGPT Dot as an OAuth-protected MCP plugin (`netclaw-dot-mcp`): three read-only synthetic tools plus an asynchronous `netclaw_ask` / `netclaw_job_result` bridge to the local agent.
- Single-owner OAuth 2.1 (authorization code + PKCE, passphrase-gated approval), audit-first execution, nginx installer helper and operator guide; experimental and lab-data only.

Spec [134-netclaw-dot](specs/134-netclaw-dot/spec.md). See [release notes](docs/releases/1.3.0.md).

## [1.2.1] - 2026-10-01

- Isolate legacy installer Python dependencies and bind MCP launchers to their runtimes.
- Report dependency failures accurately; fix independent component paths, Nautobot source selection and gNMI startup.

Spec [133-installer-python-isolation](specs/133-installer-python-isolation/spec.md). See [release notes](docs/releases/1.2.1.md).

## [1.2.0] - 2026-09-29

- Equinix Fabric and Network Edge MCP integration with two skills, OAuth, scoped Risk membership, installer/setup and HUD entries.
- Documented Fabric create/update/actions gated by observed baselines, exact-operation ServiceNow approval and GAIT; delete is not exposed upstream.

Spec [132-equinix-fabric-mcp](specs/132-equinix-fabric-mcp/spec.md). See [release notes](docs/releases/1.2.0.md).

## [1.1.0] - 2026-09-28

- Standard Chat is now the default HUD view, alongside preserved Canvas and native OpenClaw in a separate tab.
- Isolated conversations, draft/error recovery, safe native UI navigation and corrected empty gateway reply classification.

Spec [130-chat-interface-switch](specs/130-chat-interface-switch/spec.md). See [release notes](docs/releases/1.1.0.md).

## [1.0.0] - 2026-09-28

First official versioned source release, including the function-first HUD (spec127), optional Jev Science Officer (spec125), README refresh (spec126), and contribution/release foundation (spec129), on top of the existing network engineering platform.

- 233 skills and 173 MCP integrations, with selective installation.
- Operations panels, preserved Canvas, specialist federation, cited document retrieval, mobile and Zoom integration surfaces.
- Numbered Spec Kit contribution workflow, PR template and repeatable versioned releases.
- Restored the protected HUD inventory statement required by documentation reconciliation.

See [full release notes and validation boundaries](docs/releases/1.0.0.md).

## NetConverter unpublished development history

These branch-local milestones predate reconciliation with upstream 1.17.1; they are not additional published releases. Their final source release is 1.18.0.

## [NetConverter pre-release 1.15.5] - 2026-11-01 (source milestone; unpublished)

Minor fix from Spec162's real Risk qualification: bind each Border/member MCP to
its reviewed local federation API before native registration freezes environment
aliases. Previously the installer could verify tool discovery while the tools
still addressed default port 8179. A regression reproduces the stale endpoint and
checks both native and companion registrations against each selected port.
Focused-claw endpoint settings retain their existing behavior.

The first Risk install completed, but its actual delegation trial failed and the
agent attempted an unrequested configuration repair. That attempt is retained as
failed evidence. A fresh clean run then passed all 26 effects, required verification,
rendered HUD and real native Border/member authenticated discovery. All 44 scoped
Spec162 tasks and three additional live loops are complete, with simulated review
inputs explicitly distinguished from human approval.
See [Spec162 verification](specs/162-netconverterai/verification.md).

## [NetConverter pre-release 1.15.4] - 2026-11-01 (source milestone; unpublished)

Minor fix for Spec162 Risk composition: add the missing dedicated OpenClaw
NetConverter member profile to the shared VS Code/terminal setup catalog. The
Border remains a router with no NetConverter component or account credential;
the member owns its guarded MCP, skill and private integration state. A regression
reproduced the previously rejected member plan and verifies Border isolation.

The owner requested an automated disposable Border-plus-one-member installation
test with simulated review input. Actual runtime/federation/guard evidence is
tracked separately from human native review. See [verification](specs/162-netconverterai/verification.md).
Extension code remains 1.5.0; profiles are read from the selected source catalog.

## [NetConverter pre-release 1.15.3] - 2026-11-01 (source milestone; unpublished)

Minor fixes discovered during real Spec162 native runtime and appliance qualification:

- Include the two public reference snapshots imported by the installed HUD, fixing its first-load module failure.
- Resolve the native gateway's environment SecretRef for authenticated HUD and Terminal Intent requests; unresolved explicit references fail closed.
- Add an explicitly started, authenticated, installation-bound foreground pyATS session for clients that close STDIO between turns. Keep the original tool identities, live inventory binding, private task store and one-use apply controls. Process exit requires fresh composition and review.
- Bind migration baseline receipts to the real captured private artifact and reject reference-note substitution before API APPLY and again in the configuration consumer. The live agent exposed this gap; the original baseline remained retained.
- Record actual CML capacity juggling, IOS-XE target/peer boot and private baseline collection, including retained failed bootstrap/legacy SSH attempts and independently verified target host-key rotation.

Spec [162-netconverterai](specs/162-netconverterai/spec.md). See [milestone notes](docs/releases/1.15.3.md) and current [qualification evidence](specs/162-netconverterai/verification.md). Extension source remains **1.5.0**; no extension code changed in this patch.

## [NetConverter pre-release 1.15.2] - 2026-10-31 (source milestone; unpublished)

Minor fixes discovered in the owner-approved real Spec162 rehearsal installation:

- Install the NetConverter guard's Python environment under the selected runtime root so native dependency observation accepts it without weakening source ownership or symlink checks.
- Make the native pyATS installer and observer use the same qualified revision and required source files as the staged runtime installer. This removes a stale pin that installed a server without dynamic-testbed support.
- Verify an actual OpenClaw/Claude turn, agent-driven NetConverter authentication/capability discovery, native MCP discovery and the repaired dynamic pyATS runtime. Keep the original partial installation report and separate maintenance evidence.
- Record remaining CML connectivity, image, protected application and live behavior gaps; no 100% acceptance or deployment claim.

Spec [162-netconverterai](specs/162-netconverterai/spec.md), including a correction to the Spec160 native installation path. See [milestone notes](docs/releases/1.15.2.md). Extension source remains **1.5.0**; no extension code changed in this patch.

## [NetConverter pre-release 1.15.1] - 2026-10-31 (source milestone; unpublished)

Minor fixes discovered using the real Spec162 account:

- Recognize successful hosted account envelopes and reject explicit failed envelopes.
- Preserve nested review verdicts, manual-work counts, partial/truncated evidence and absent reports without exposing private prose.
- Correct text/XML capability guidance and record two separately approved real synthetic routing conversions, including verified downloads and unresolved review items.
- Restore isolated Batfish startup compatibility for its pinned pybatfish client with `setuptools<81`.
- Add three live qualification loops; retain the native UI and actual appliance/application/forwarding gates. Source checks do not establish 100% live acceptance.

Spec [162-netconverterai](specs/162-netconverterai/spec.md). See [milestone notes](docs/releases/1.15.1.md). Extension source remains **1.5.0**; no extension code changed in this patch.

## [NetConverter pre-release 1.15.0] - 2026-10-30 (source milestone; unpublished)

- Add optional NetConverter hosted-readonly/local-Terminal setup, account-bound discovery and native exact-file submission approval.
- Keep source, conversion reports and candidate application private; extend the existing Local/Lab API and pyATS identities with one-use artifact binding and unknown-outcome recovery.
- Add a migration skill, virtual-target rehearsal procedure, evidence templates and staged community article; correct Batfish partial-parse/query-failure interpretation.
- Record five review/fix/test iterations. Live NetConverter account/client discovery, vendor-target acceptance and native UI/platform qualifications remain open; controlled tests do not complete those gates.

Spec [162-netconverterai](specs/162-netconverterai/spec.md). See [milestone notes](specs/162-netconverterai/source-milestone-1.15.0.md). Coordinated extension source: **1.5.0**, unpublished.

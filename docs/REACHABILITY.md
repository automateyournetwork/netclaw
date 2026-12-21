# Communication analysis (issue #481)

This page tracks the reachability, root-cause and remediation work in
[issue #481](https://github.com/automateyournetwork/netclaw/issues/481).
The [independent December 21 review](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7914046897)
reported 1 pass, 20 partial, 60 blocked and 1 inapplicable criterion. Both live scenarios remained indeterminate.
An observed permit or a route does not settle the NAT, return path, VPN or firewall ownership questions.
The [remaining acceptance work](https://github.com/automateyournetwork/netclaw/issues/481#issuecomment-7915740909)
includes adaptive authorized MCP collection, authenticated HUD use, VPN visibility and comparison with working paths.
The engineering table below describes upstream work. Independent acceptance is tracked separately.

## Authorized evidence profiles (2.3.0)

[Start with a synthetic replay](AUTHORIZED-EVIDENCE.md) or use approved read-only MCP providers. A profile selects a separate evidence broker, including memory hints when authorized. It can request an exact missing fact under the active subject, tenant, VRF, logical context and execution budget. No native collection fallback occurs. Use the authorized operator action in the HUD for signed, scoped member reads. This workflow and the existing protected v3 analysis have distinct grants.

A targeted route, local permit or tunnel candidate remains useful even when the whole result is indeterminate. The [local verification](../specs/290-authorized-evidence/verification.md) covers both contributed replays and the original scenarios. The [test crosswalk](../specs/290-authorized-evidence/criteria.md) maps each criterion below to its engineering evidence. Independent qualification remains open.

## Native collection and snapshots

The engine is in `mcp-servers/reachability-mcp/reachability/` (standard library only), with a read-only CLI,
`mcp-servers/reachability-mcp/analyze.py`. Since 2.1.39 (spec 262) it is also the registered MCP server `reachability-mcp`
(`reachability_analyze`, `reachability_sources`), installed as the `reachability` component, with the
`reachability-analysis` skill. The operator configures its sources (`REACHABILITY_*`); the agent passes only the question.
Normal live SSH requires `REACHABILITY_KNOWN_HOSTS`. The [source guide](REACHABILITY-SOURCES.md)
explains verified REST connections, named sources, separate accounts and tenant selection. Migrate multi-host
BIG-IP and NetScaler settings before updating. The direct collectors and the protected worker use distinct authority.

Memory (2.1.40, spec 263) works through NetClaw's existing memory MCP:
- Each result returns `memory_facts` (VPN topology, the working reference and the verdict) to store with `memory_record_fact`.
- `remembered` takes `memory_get_facts` responses back:
  - remembered working references are tried first, and used only if they still work now;
  - a VPN that changed since it was remembered becomes a contributing factor;
  - a destination behind a remembered VPN names the device to collect;
  - a verdict change since last time is reported.
- Memory never confirms a root cause.

Routing recommendations (2.1.41, spec 264) cover confirmed routing root causes only: no route, a discard route, a down egress interface, an unresolved recursive next hop, and a forwarding loop. Each recommendation names:
- the prefix: connected on a managed device, else the most specific managed route;
- the VRF, with route leaking when the prefix is only in another VRF;
- the next hop: a managed neighbor that forwards onward, never one inside a loop;
- the mechanism: a dynamic protocol both sides run, otherwise static;
- the dependencies: next-hop resolution, the return route and re-analysis of policy.

Anything the evidence cannot supply is listed under `needs`. Stale evidence and non-routing causes get no routing recommendation.

IPv6 (2.1.42, spec 265):
- IOS-XE IPv6 routing tables (`show ipv6 route` and, per configured VRF, `show ipv6 route vrf <name>`) and IPv6 interfaces (`show ipv6 interface brief`, including link-local addresses) are collected for IPv6 questions only.
- A link-local next hop resolves only to the managed device that shares the link; when more than one could, the path stops rather than guessing.
- IPv4 access lists never filter IPv6. An applied `ipv6 traffic-filter` is named, but not evaluated yet, so the result is CONDITIONAL.
- BIG-IP IPv6 self IPs and `default-inet6` routes are used.
- An unreadable IPv6 table is a limitation for that device's IPv6 view only.

Policy-based routing and route leaking (2.1.43, spec 266):
- `ip policy route-map` on the interface a packet enters is evaluated before the routing table:
  - entries run in sequence order;
  - `match ip address` lists are ORed within one statement and ANDed across statements;
  - the supported set clauses are `set ip next-hop` (the first usable next hop), `set ip default next-hop` (only without an explicit route), `set ip vrf V next-hop`, `set vrf V` and `set interface`;
  - a deny entry, no match, or no usable next hop means normal routing.
- Router-originated traffic and packets addressed to the router are not policy-routed.
- A clause that is not evaluated (for example `verify-availability` or tracking), an undefined match list, or IPv6 PBR makes the hop unknown, so the result is INDETERMINATE. It is never assumed absent.
- Leaked routes cross VRFs in three ways: a next hop shown as `via N (VRF)`, a static route with `global`, or an egress interface in another VRF.
- `routing_policy` in the result lists each policy decision and each change of VRF, with evidence.

Cisco ISE identity (2.1.44, spec 267), with `--ise` or `REACHABILITY_ISE`:
- For the source and destination addresses, the active ISE session is read through the MnT API: user, endpoint MAC, access device and port, authorization profiles, security group, posture and the downloadable ACL. All requests are GETs on an allowlist; change-of-authorization and disconnect paths are refused.
- The downloadable ACL's contents come from the ERS API when it is enabled. The access device applies it to traffic the endpoint sends, so the analysis evaluates it there: on forward paths for the source, and on return paths for the destination. A deny is a root cause at the access device, naming the user.
- ISE turns ERS off by default. Without ERS the ACL is named but its contents can't be read, so the result is CONDITIONAL and never assumed to permit.
- No session, a failed authentication and an unreadable session are each reported as such. A TrustSec security group is named; group-based policy (SGACL) is not evaluated yet.
- `identity` in the result lists every session finding, with evidence.

High availability, budgets and collection limits (2.1.45, spec 268):
- **HSRP and VRRP** (`standby` and `vrrp` in the configuration):
  - group state comes from `show standby brief` and `show vrrp brief`, which are collected only from devices that use them;
  - a source whose network has several redundant gateways starts at the active (or master) router, without a question;
  - a virtual address used as a next hop resolves to the active router;
  - without collected state, the active router is inferred from priority and the result says so;
  - two active members are a conflict, and the gateway is asked for.
  - For the source's group, the forward path through each other member is computed. A different outcome on failover is a contributing factor, and makes the result CONDITIONAL when the active router was only inferred.
- **BIG-IP failover** (`cm/failover-status`): a STANDBY or OFFLINE unit does not serve its virtual servers. The result names this and is at most CONDITIONAL.
- **Budgets:**
  - device, command and time budgets, plus a tool-call budget (the analysis, each reference analysis and each targeted round);
  - a retry budget;
  - a model budget of zero, enforced: the engine never calls a model;
  - a result-token budget (`--max-result-tokens`; the MCP tool defaults to 24000). Long lists are shortened and recorded under `truncated`. The verdict, root causes and limitations are never cut, so a result can still exceed the budget.
- **Collection limits:** devices are collected concurrently, at most `--max-concurrency` at a time (default 4). Budget charging is thread-safe. Transient failures (timeouts, refused or reset connections) are retried with backoff within the retry and time budgets. Authentication failures, HTTP error statuses and allowlist refusals are never retried.

Zones, topology and stored conclusions (2.1.46, spec 269):
- **Zone-based firewall (IOS/IOS-XE):** interfaces in security zones are read from the configuration. The zone-pair and inspect-policy section is collected only from devices that use zones. Each hop is decided by zone:
  - no zone on either interface: not filtered;
  - one interface zoned and the other not: dropped;
  - same zone: passed;
  - between zones: the zone-pair's class maps (`match access-group`, `match protocol`, nested class maps), in order;
  - no zone-pair: dropped;
  - traffic to the router itself (`self`): allowed unless a zone-pair names `self`.
- An inspected session's replies are allowed. `pass` covers one direction only, so a reply needs its own zone-pair. A class that cannot be decided, or zoned interfaces whose policy was not collected, leave the result CONDITIONAL.
- **`topology`:** devices, interfaces, subnets, VRFs, zones, BIG-IP route domains and HA groups on the analyzed paths. Each relationship carries its evidence, classification and observation time. Links between managed devices that share a subnet are inferred, with their own inferred evidence.
- **Stored conclusions:** with a cache (or `--conclusions`), each analysis is stored with a per-device fingerprint of its evidence. The next analysis of the flow reports each earlier conclusion as valid, superseded, expired or invalidated. Conclusions for other flows that used changed evidence are invalidated too. The store holds no device output.
- **Evidence classes:** inferences and simulations are recorded as `inferred` and `simulation` evidence and are as old as their sources.

Cisco ASA (2.1.47, spec 270; fixture-qualified, since no ASA is available in the lab):
- **Evidence:** `show version`, `show route`, `show interface ip brief`, `show running-config` and `show failover`; for a multi-context unit, `show context` and each context's evidence. Interfaces are named by `nameif`. Only these commands and validated `packet-tracer` commands can be sent.
- **Access decisions** (on real, untranslated addresses):
  - the inbound interface access list, then `access-group global`, then the implicit deny;
  - without an access list, higher to lower security level is allowed and lower to higher is denied; equal levels need `same-security-traffic`;
  - replies of a permitted connection are allowed (ICMP only with `inspect icmp`);
  - network objects, object-groups, service objects and port object-groups are evaluated; `time-range` entries are undecided when they could match.
- **NAT** in ASA order: twice NAT, object NAT (static first, then longer prefixes), then `after-auto`. A static destination is un-translated before the route lookup; the source is translated at egress. Identity rules are NAT exemptions, and a missing VPN exemption is a root cause.
- **Crypto maps and VTIs** join the VPN inventory and the selector checks.
- **Failover and contexts:** a standby unit makes the result CONDITIONAL. Each routed security context is its own logical device; transparent contexts are reported and excluded.
- **packet-tracer:** each ASA hop names its command. With `--asa-trace` it is run, recorded as simulation evidence and compared with the analysis. A disagreement is reported as a conflict, and neither side is assumed right.

FTD and FMC (2.1.48, spec 271; fixture-qualified, since the DevNet FMC sandbox did not answer and no FTD is available):
- **Deployed policy:** read from the FTD itself. The FTD data plane runs ASA code, so it is analyzed like an ASA: `access-list CSM_FW_ACL_ advanced` entries keep their FMC rule names (from the `rule-id` remarks); `ifc` limits an entry to its ingress interface; `trust` is a permit that skips Snort; and L7 rules (applications, URLs, users) are decided by Snort, so they are undecided here.
- **Configured policy:** read from FMC with `--fmc` or `REACHABILITY_FMC`. The analysis takes the access rules (zones, networks, ports, disabled and monitor rules, the default action), the objects they use, each interface's security zone and the devices with changes not yet deployed. The FMC request is a token request plus allowlisted GETs.
- **`policy_deployment`:** for each FTD hop, the configured rule and the deployed rule for the flow. The device's deployed policy decides the verdict.
  - When the two differ and FMC has changes waiting, the pending deployment explains it, and the advice is to review and deploy.
  - When they differ and nothing is pending, the evidence is inconsistent (an out-of-band change, a failed deployment, or evidence from different times), and the result is CONDITIONAL.

Cisco ACI (2.1.49, spec 272; live on the DevNet always-on APIC 6.1(4h), read-only):
- **Evidence:** with `--apic HOST` (or `REACHABILITY_APIC`), one login, then a class query for each object type the decision needs: tenants, VRFs, bridge domains and subnets, EPGs, L3Out external EPGs and subnets, contracts, subjects, filters, entries, taboos, vzAny and learned endpoints.
- **Classification:** each address is placed in its EPG: a learned endpoint first, then the EPGs of the bridge-domain subnet that holds it, then the longest-matching `import-security` external EPG subnet in the other endpoint's VRF.
- **Decision**, as the fabric enforces it:
  - the same EPG is allowed, unless intra-EPG isolation applies (then only an intra-EPG contract allows);
  - an unenforced VRF is allowed, and so are two members of an enabled preferred group;
  - otherwise a contract the source consumes and the destination provides, directly or through vzAny, within its scope, with a matching filter entry. Deny subjects and taboos win over permits;
  - with no matching contract, the implicit deny.
- **Direction and replies:** traffic from the provider to the consumer matches only the reversed filter. The reply is checked too, so a subject without "reverse filter ports" is found as a reply drop. An unknown client port is taken to be in the dynamic range 32768-65535, and the result says so.
- **Several candidate EPGs** with different outcomes give CONDITIONAL, and an EPG inferred from a subnet is never treated as certain. A fabric-only question gets a `fabric` path from leaf to leaf; with device evidence too, a fabric deny is a root cause.

IPv6 access lists (2.1.50, spec 273):
- **IOS/IOS-XE:** an interface with an `ipv6 traffic-filter` is evaluated. The list comes from `show ipv6 access-list`, which is read only from devices that apply one. Entries are evaluated in order, with sequence numbers and match counts, then the IOS implicit entries (`permit icmp any any nd-na`, `permit icmp any any nd-ns`, `deny ipv6 any any`).
  - An applied list that is not defined permits.
  - An entry with options that are not evaluated (DSCP, flow label, routing headers) is undecided, which gives CONDITIONAL.
  - An ICMPv6 type in an entry is never assumed to be the flow asked about.
- **ASA:** the unified interface and global access lists are evaluated for IPv6 packets. `any` and `any6` match, `any4` and IPv4 hosts never do, and IPv6 hosts, prefixes and network objects and groups (nested) are resolved. Then the implicit deny; with no list, security levels.

NetScaler (2.1.51, spec 274; fixture-qualified, because no NetScaler was available):
- **Evidence:** with `--netscaler name=host` (or `REACHABILITY_NETSCALER`), the analysis reads the appliance over NITRO, with read-only GETs of an allowlist of configuration resources. A refused resource is reported, never taken as empty.
- **Routing:** SNIPs, NSIP and VIPs are NetScaler-owned addresses, and traffic domain n is routing context `td<n>`.
- **Two legs, as for BIG-IP:**
  - client to the virtual server, chosen by protocol and port, with an exact port before `*`. A port that no virtual server accepts is dropped;
  - the NetScaler to each bound service or service-group member, with member state (UP, DOWN, OUT OF SERVICE, UNKNOWN). The source becomes the SNIP or the net-profile address, or stays the client address with USIP. MAC mode (direct server return) keeps the destination.
- **Content switching:** a content-switching virtual server follows its default target, and its policies are a stated limitation.
- **Extended ACLs:** they filter what the NetScaler receives, in priority order. Only entries the kernel applied decide. Entries that are configured but not applied, and that would decide differently, are a conflict with advice to `apply ns acls`.
- **Management access:** SNIPs and the NSIP answer SSH, GUI and SNMP only with management access.
- **HA:** a Secondary node does not serve the virtual server.
- **Fix:** a disabled virtual server now blocks the verdict, on BIG-IP as well as NetScaler. It was named as the root cause before, but the verdict stayed ALLOWED.

Visual output (2.1.52, spec 275). Each format renders the same result, with its evidence: `--output mermaid|svg|html` on the CLI, or `visual` on the MCP tool.
- **mermaid:** a flowchart for chat and Markdown. Each hop is coloured by its decision, edges name the egress interface and next hop, the root cause is attached to the hop that drops, and load-balancer legs are their own nodes.
- **svg:** one lane per path and a box per hop. Each box's tooltip gives the detail and the evidence (id, class, observation), and a legend explains the colours.
- **html:** a self-contained report: verdict, scope, the SVG, root causes, recommendations, policy decisions, transformations, legs, conflicts, limitations, the evidence table and the explanation. It has no scripts, no external resources, and a restrictive Content-Security-Policy.
- **Safety:** device text is untrusted, so it is escaped for each format, and Mermaid identifiers come from positions, never from device names.

Active verification under independent authorization (2.1.53, spec 276). The analysis is passive. Checks that send traffic are never run on its own say-so:
- **Plan:** a live result carries `active_verification.plan`: ping and traceroute from the first managed IOS/IOS-XE hop, sourced from the client-facing interface, in the flow's VRF. Commands are built only from validated tokens, and the plan has a hash over the flow, the devices and the exact commands.
- **Approve:** someone other than the requester runs `approve_active.py --plan RESULT --approver NAME --requester NAME`, reads the commands and types `approve`. That mints an authorization for exactly that plan and requester, valid once, for at most 60 minutes, signed with a 0600 approval key (`approve_active.py --new-key`). The agent never handles the key. An MCP caller can only pass back an authorization a person gave it.
- **Run:** the server or CLI verifies the signature, plan hash, requester, approver independence, expiry and single use (a 0600 nonce ledger), then runs exactly the planned commands within the command budget. Anything else is refused and reported.
- **Compare:** results are `active-verification` evidence. Agreement is a contributing factor. A disagreement is an `active_verification_disagrees` conflict and never replaces the passive verdict: ICMP may be treated unlike the flow, and the probe's source is the router, not the client.

Isolation, secrets and untrusted text (2.1.54, spec 277):
- **Tenants:** memory flow entities are `flow:<tenant>/<vrf>:<source>-><destination>` when a tenant or VRF is given, and remembered VPN facts carry their tenant; facts of another tenant are ignored and said to be. Cached evidence is reused only for the tenant it was collected for. Stored-conclusion reports count only the requester's tenant.
- **Secrets:** every REST/JSON payload loses credential-named fields (password, secret, token, key, community, PSK and similar) at any depth before it is cached or analyzed, as CLI output already did line by line.
- **Untrusted text:** device text loses terminal escapes and control characters. Text that reads like instructions to a model is listed in `content_trust` by device and source only, adds a limitation, and never changes a decision.

References with other hosts; VPN and identity comparison; overlapping customers (2.1.55, spec 278):
- **Other hosts:** with no supplied or remembered reference, after the other-port candidates come other hosts the evidence permits on the same protocol and port, next to the failing destination or source. They come from access-list host entries and the other members of the destination's load-balancing pool (BIG-IP or NetScaler), in the same /24 (IPv4) or /64 (IPv6), nearest first and at most 3 per side. They are of the request's tenant only.
- **VPN differences:** VPN protection is compared device by device on the forward paths: which tunnel or crypto map, its state and selector.
- **Identity differences:** ISE identity is compared by endpoint role: session or none, authorization profiles, security group, downloadable ACL and posture. A guest whose flow fails is compared with a working colleague, and the differing dACL and group are named.
- **Overlapping customers:** two customers with the same local and remote prefixes in two VRFs behind different tunnels need an explicit VRF. Each follows only its own tunnel, and one tunnel failing never changes the other's answer. A VPN in a VRF the flow never used is removed from the result and memory facts, and only its count is reported.

Regression matrix (2.1.56, spec 279):
- **Coverage:** `tests/reachability/test_reachability_regression_matrix_279.py` runs 13 evidence families through successful, failing, partially observable and ambiguous scenarios. Stale evidence never confirms a verdict in any family.
- **Fix it found:** a BIG-IP port-lockdown drop and a NetScaler unserved port (or management service refused) had a root cause but no advice. They now carry advisory remediation (category `adc`), and every ADC advice is marked advisory.

HUD browser run (2.1.57, spec 280):
- **Browser check:** `ui/netclaw-visual/scripts/check-analyses-browser.mjs` drives the built HUD in Chrome through the real protected HUD server, against a synthetic Border bridge. No model, provider or device is involved.
- **What it shows:** a named user with a reachability grant prepares, reviews and runs an analysis, then sees the `reachability_analyze` step and its verdict. A second user without a grant sees no analysis controls, and anonymous requests are refused.
- **Bug it found:** the protected server allowed none of the `/api/hud/analyses*` routes (added in 2.1.27), so the Analyses screen could not work in a deployed HUD. The routes are now allowed for named Borders only, and a server test covers them.

- Requests in plain language or JSON, IPv4 or IPv6, with protocol, ports, tenant and VRF. What cannot be
  derived becomes a targeted question: no port is never "every port", and a name with several addresses,
  several VRFs or several possible gateways are never chosen silently.
- Routing on Cisco IOS and IOS-XE and on F5 BIG-IP: longest-prefix match, recursive next hops, ECMP,
  discard routes, loops, down interfaces, VRFs, forward and return paths, asymmetric routing, and configuration
  that the routing table does not reflect.
- F5 BIG-IP load balancing as two legs, client to virtual server and virtual server to each pool member, with
  member health, address and port translation and SNAT. A working virtual server never hides failed backends.
  Self-IP port lockdown is evaluated.
- IOS and IOS-XE IPv4 access lists (2.1.33, spec 256):
  - **Coverage:** standard, extended and numbered lists, evaluated in order with the implicit deny. Wildcards (including non-contiguous ones), port operators and named ports, network and service object-groups, and `established` are all handled.
  - **Where they apply:** each list is checked where IOS applies it. On the forward path that is ingress on the first hop, egress at each device and ingress at the next device. The return path is checked with the reply's identity (`established` matches).
  - **IOS rules encoded:**
    - an applied list that is undefined or empty permits everything (and is reported);
    - outbound lists do not filter router-originated packets;
    - standard lists match the source only.
  - **Unknowns are never decided silently.** An entry that cannot be decided from the request (an unknown client port, an unsupported keyword, an undefined object-group, an interface where NAT could change the address) makes the result conditional and names the entry.
  - **Evidence and output:** `show ip access-lists` is preferred, with its sequence numbers and hit counts. A deny names the list, interface, direction and entry as the root cause, with advisory remediation.
- IOS and IOS-XE NAT (2.1.34, spec 257):
  - **Packet identity hop by hop:** every hop carries the packet as it enters and as it leaves, so each access list sees the address IOS would show it.
  - **IOS order of operations:** inside to outside is routing then translation; outside to inside is translation then routing.
  - **Rules:** inside source static (1:1, static port forwards including to an interface address, network static), dynamic list rules with a pool or interface overload, outside source static, and existing translations from `show ip nat translations`.
  - **Static globals:** a device answers for its static global addresses on the outside network.
  - **Exemptions and unintended translation:** a deny in a dynamic rule's list is reported as an exemption. A dynamic translation between two private networks is flagged as a possible missing exemption.
  - **Replies:** a reply is translated back by the translation the forward packet created. A reply that cannot route back to the translated address, or that arrives without reverse translation, is a return-path root cause.
  - **Unknowns:** a list that is undefined or might not decide leaves the source unknown, never guessed. Route-map, NVI and `inside destination` rules are reported as not evaluated.
- Communication analysis inside protected analyses (2.1.38, spec 261):
  - **The tool:** contract v3 analyses can call `reachability_analyze(source, destination, protocol, port)`, for named users, through the full protected chain, without open-lab mode.
  - **Permission:** the tool has its own resource, `reachability`. The owner must grant it, the user approves it in the review, and a sub-agent gets it only when it is delegated.
  - **Input:** the engine runs in the member with no network access of its own. Its only input is this analysis's finished, brokered device reads (Genie-parsed `show ip route` and `show ip interface brief`), so it can never use more device access than the grant allows.
  - **Pinning:** the engine is pinned by a digest of every module. The digest is part of the signed analysis and is re-checked on each run.
  - **Output:** the verdict, the path, and the next hops where the evidence ends, so the agent reads the next in-scope device and calls it again.
  - **Not covered:** the running configuration is not read in protected analyses, so interface access lists, NAT and VPN are not evaluated there; every result says so. The open-lab CLI evaluates them.
  - **In the HUD:** it appears automatically as a binding on the Analyses screen.
- Targeted collection over a large inventory (2.1.37, spec 260, `--inventory`):
  - Nothing is collected up front. The device that owns or is attached to the source is queried first.
  - Each round queries only the inventory devices that own a next hop where the analysis left the evidence. That includes an attached host that is itself an inventory device, such as a load balancer.
  - Unreachable devices are recorded, not fatal.
  - When the device or command budget runs out, the result is scoped to what was collected and names the device that would have been queried next.
- IOS and IOS-XE site-to-site IPsec (2.1.36, spec 259):
  - **VPN types:** policy-based crypto maps and route-based tunnels (`tunnel mode ipsec`, or GRE with tunnel protection).
  - **Remote prefixes** are discovered without access to the remote network, from selector permits and from routes through a tunnel.
  - **Every VPN is listed,** including inactive ones. State comes from `show crypto session brief` and interface state. Each fact is classified as configured, operational or inferred.
  - **Per-flow correlation:** the analysis correlates the route, the matching selector, NAT before encryption and the tunnel state.
  - **NAT-related selector mismatch:** a source translated before the crypto check so that its packet no longer matches the selector is a root cause, with advisory exemption remediation.
  - **Remote endpoints:** a remote destination ends at the VPN device as the last verified hop, never ALLOWED, because a tunnel is not end-to-end proof. A remote source enters at its VPN.
  - **Collection** reads only `crypto map` and `crypto ipsec` sections; keyrings, ISAKMP keys and certificates are never collected.
- Reference flows (2.1.35, spec 258):
  - A failing flow is compared with a known-working one, either supplied (`--reference`) or derived from authorized evidence (`--compare`).
  - Derived candidates are the same source and destination on a port the evidence shows permitted (access-list permits, BIG-IP port lockdown), nearest first.
  - A supplied reference is used only if the evidence shows it working.
  - The analyses are aligned hop by hop: the earliest divergence (routing, security policy, NAT or load balancing) comes first, marked confirmed when it matches the root cause on fresh evidence, and every other difference is a contributing factor.
  - Remediation never copies the reference's configuration.
  - Reference analyses have their own budget, and collected evidence is reused.
- Every hop cites evidence with a classification, timestamps and freshness. Stale evidence never confirms a
  root cause. The verdict is ALLOWED, BLOCKED, CONDITIONAL or INDETERMINATE with its scope; anything on the
  path that is not evaluated yet (route-map NAT, IPv6 access lists) makes an ALLOWED conditional instead of being assumed.
- Collection runs only allowlisted show commands and REST GETs, reuses fresh cached evidence, charges a
  device and command budget, and stores no credentials.

## Targeted route evidence

For a single destination, use the existing managed `pyats_run_show_command` with the following arguments on an authorized IOS XE testbed. Replace the illustrative device, VRF and address with approved targets.

```json
{"device_name":"edge","command":"show ip route vrf BLUE 192.0.2.10","output_mode":"route_evidence","timeout":30,"retries":1}
```

Use the static operator testbed, one direct SSH connection with an independently verified private known-hosts file, no connection cache and an idle inventory. The SSH options must use the [existing strict endpoint contract](../scripts/lib/protected_pyats.py) with `-F /dev/null -o GlobalKnownHostsFile=/dev/null -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/absolute/private/known_hosts`. The configured device name must match the CLI hostname and the session must enter privileged exec directly. No automatic configuration, reconnect or retries are enabled. A static device's `custom.tenant` identifies its evidence scope. An absent tenant matches only another unscoped context. This standalone selection does not grant access to tenant data. Isolate testbeds and snapshot files by operator authority.

Check the following separately.

1. `status` describes execution. A timeout gives no permission to retry.
2. `parsed` says whether Genie returned a structured object. An empty result can still accompany a successful read.
3. `evidence.quality` describes this specific lookup. `complete` means the parser supplied the required fields. `recovered` means deterministic comparison supplied at least one missing field. Each path has `sources`, a descriptor line and a selection marker. The parser version, invocation ID, observation time, host, VRF and device stay attached.
4. Incomplete, unsupported, stale, conflicting, rejected or truncated data cannot fill a gap. Review the stated reason before considering another authorized read. Raw data stays in the collector. The model receives no raw fallback.

For offline analysis, place the returned `evidence` object in the `route_lookups` list in the operator's private `REACHABILITY_SNAPSHOT` JSON file. Call `reachability_analyze` with the original tenant, `vrf`, `destination` and optionally `source_device` together with the source and protocol. The analyzer validates the saved shape and checks the exact queried host, even for a covering prefix. It accepts up to 64 inputs and cites at most 16 distinct observations. Apply the same authorization to the file as the original read. An invocation ID is a correlation reference, not a credential.

A targeted observation can guide the next ownership or policy check. It never becomes a full routing table or a confirmed forwarding decision. A lookup-only result stays `INDETERMINATE`. The protected v3 contract still has its existing command set. Reapprove the engine digest before using updated source in a protected installation.

### Extend validation

Declare each new task and platform in reviewed collector and validation code. Define its mandatory fields, exact resource and command match, output and time ceilings, supported raw grammar, allowed structured fields and conflict behavior. Supply a separate replay validator and one-read regression with hostile and partial inputs. Unsupported families must return an explicit gap. A language model may explain a result but cannot supply observed fields or authorize collection. See the [contract](../specs/287-reconcile-parser-evidence/contracts/route-evidence.md) and [test evidence](../specs/287-reconcile-parser-evidence/verification.md).

## NX-OS routed paths

Set the testbed OS to `nxos` or `nx-os`. In targeted mode, match the inventory platform, address and SSH port
to the testbed. Use [verified host keys and a customer-scoped testbed](REACHABILITY-SOURCES.md). Use a separate,
private cache after an upgrade or account change. The full and targeted collectors share one passive read list.

| Evidence | Commands | Interpretation |
|---|---|---|
| Identity and IPv4 | `show version`, `show ip route vrf all`, `show ip interface brief vrf all` | Check the OS before the other reads. Match selected unicast routes by VRF and prefix. |
| IPv6 questions | Also `show ipv6 route vrf all`, `show ipv6 interface brief vrf all` | Use the IPv6 table, including scoped link-local next hops. |
| Interface policy | `show running-config interface`, `show access-lists` | Retain selected interface fields and routed ACL bindings. Evaluate ordered entries in both directions and cite sequence and match count when available. |
| Switching and redundancy | `show vlan brief`, `show port-channel summary`, `show vpc brief`, `show hsrp brief` | Include SVI state, physical bundle membership, available vPC peer and consistency state, and observed IPv4 HSRP roles. |

Budget nine reads per uncached switch for IPv4 and eleven for IPv6, plus any retries. SSH reads over 32 MiB
per command or past the channel deadline fail collection. The interface query reaches the device in full.
Only the scoped subset survives in the cache. Keep the entire snapshot private. If the account cannot read
all VRFs or ACLs in this installation's authorized scope, use an approved scoped evidence provider or offline
snapshot. A tenant label cannot grant permission to read another customer's VRFs.

The `devices` snapshot row accepts `platform: nxos` and command-keyed `outputs`. Use complete NX-OS text.
For routing and IPv4 interface status the corresponding Genie dictionaries are supported as well. A missing
family, truncated route, unconfirmed next hop, unreadable bound ACL or unsupported interface policy limits
the conclusion. Check `limitations`, `hypotheses`, both directions in `paths`, and the VLAN and bundle edges
in `topology`. A routed delivery cannot prove Layer 2 continuity, an overlay tunnel, port or VLAN ACL behavior,
policy-based routing, a locally generated packet's policy or a working application. Validate those separately.

This support is passive and standalone. Protected analyses retain their own granted command set and engine pin.
See the [fixture scope and independent qualification steps](../specs/285-reachability-nxos/verification.md).

## Platform coverage

Check `platform_gaps` before trusting a complete path. Each entry gives the device alias, reported platform, source
and exclusion reason. Missing or contradictory metadata and unsupported platforms are excluded before route parsing.
An unlabelled historical router snapshot needs an identifiable OS marker in `show version`. A dedicated appliance
section supplies the type for older snapshots. Unrecognized version numbers alone provide no platform identity.

Full testbed collection lists unsupported entries without opening their connections. Targeted collection counts
unsupported entries within the current tenant and reports any it reaches as explicit gaps. The engine retains
independently proven blocks. Platform gaps reduce an otherwise allowed result to conditional. With no usable
evidence the result is indeterminate. Only eligible sources can supply a working reference. The JSON report keeps
the full gap list, the text summary names the first twelve, and the diagrams show the count.

## Example

```bash
cd mcp-servers/reachability-mcp
# add --compare to find a working reference flow in the evidence and show where the two part
export REACHABILITY_KNOWN_HOSTS="$HOME/lab/known_hosts"
python3 analyze.py --testbed ~/lab/testbed.yaml --source-profiles "$HOME/lab/sources.json" \
    --cache ~/.local/share/netclaw/reachability "can 10.0.12.85 reach 10.0.13.212 on tcp 443"
```

On the workshop lab this answers BLOCKED: the router forwards to the BIG-IP, whose self IP port lockdown
allows tcp 22, 53, 161, 4353 and 8443 but not 443.

## Acceptance matrix

The 82 rows track implementation in the indicated paths. “Done” records the implementation milestone and its
stated scope. Independent customer acceptance is still open, including protected collection, cross-platform
paths and reuse of existing authorizations. See the limitations below.

| Criterion | Requirement | Status | Reference |
|---|---|---|---|
| AC01 | Accept natural-language and structured communication requests. | Done | `model.parse_natural`, `model.normalize`; CLI |
| AC02 | Normalize source, destination, protocol and port information, including applicable IPv4 and IPv6 cases. | Done | IPv4 and IPv6 requests normalize, and IPv6 is analyzed end to end on IOS-XE routing (default and VRF tables, link-local next hops) and BIG-IP self IPs and routes; IPv6 traffic filters are named, not evaluated (2.1.42) |
| AC03 | Resolve tenant, VRF and logical context or request targeted clarification. | Done | tenant filter and VRF/tenant/first-hop clarifications in `engine.analyze` |
| AC04 | Identify source and destination networks using authorized available evidence. | Done | `engine.locate` (owned or attached networks) |
| AC05 | Automatically identify relevant devices and integrations. | Done | targeted collection queries only the devices a flow reaches, starting at the source, from an inventory of identities and addresses (2.1.37) |
| AC06 | Construct ordered candidate communication paths. | Done | `routing.walk` ordered hops |
| AC07 | Represent multiple and ambiguous forwarding paths without inventing certainty. | Done | ECMP and alternative paths kept separate; mixed outcomes are CONDITIONAL |
| AC08 | Evaluate forward and applicable return paths. | Done | forward and return paths |
| AC09 | Distinguish configuration, operational, simulated, historical and inferred evidence. | Done | every evidence item is classified: configuration and operational from devices, inferred (shared-subnet links, an HA active router from priority), simulation (failover what-ifs), historical (stored conclusions and memory), derived and hypothesis; an inference is as old as its sources (2.1.46) |
| AC10 | Produce standardized ALLOWED, BLOCKED, CONDITIONAL and INDETERMINATE verdicts with explicit scope. | Done | `Verdict`, `Scope`; ALLOWED states its scope |
| AC11 | Reuse sufficiently fresh existing discovery and memory information before live querying. | Done | fresh cached evidence is reused before any device query; memory MCP facts are reused before deriving references, and stale ones are flagged (2.1.40) |
| AC12 | Represent devices, interfaces, subnets, VRFs, security zones and logical contexts. | Done | devices, interfaces, subnets, VRFs, IOS security zones (zone-based firewall evaluated), BIG-IP route domains and HA groups in `topology` (2.1.46) |
| AC13 | Preserve provenance and observation timestamps for topology relationships. | Done | each topology relationship carries its evidence, classification (configuration, operational, inferred) and observation and collection times (2.1.46) |
| AC14 | Represent partially discovered and unmanaged network segments. | Done | unmanaged next hop ends the path and names the last verified hop |
| AC15 | Keep overlapping customer and VRF network identities separate. | Done | per-VRF tables; overlapping VRF test |
| AC16 | Refresh and invalidate outdated evidence and affected conclusions. | Done | stale and unknown-age evidence cannot confirm a root cause; stored conclusions are checked on each analysis and invalidated when a device's evidence changes (for every affected flow) or expires (2.1.46) |
| AC17 | Evaluate connected, static, default and dynamic routing information. | Done | IOS-XE connected, local, static, default and dynamic RIB entries; BIG-IP self and static routes |
| AC18 | Perform applicable longest-prefix matching and recursive next-hop resolution. | Done | `routing.lookup`, `routing.resolve` |
| AC19 | Evaluate VRF routing, route leaking and policy-based routing. | Done | VRF routing; route leaking by next-hop VRF, static `global` and egress interface; IOS interface PBR (match lists, next hop, default next hop, VRF next hop, `set vrf`, `set interface`), with unsupported clauses and IPv6 PBR reported as unknown (2.1.43) |
| AC20 | Distinguish configured routes from effective operational forwarding. | Done | configured-but-not-installed connected and static routes reported as conflicts (live: Gi1.800) |
| AC21 | Account for ECMP, redundant paths and high-availability relationships. | Done | ECMP; HSRP and VRRP groups (operational or inferred active router, first hop, virtual next hops, failover outcome, split-brain conflict); BIG-IP failover state (2.1.45) |
| AC22 | Detect applicable routing loops, discard routes and unresolved forwarding dependencies. | Done | loops, Null0 discard, recursion limit and unresolved next hops |
| AC23 | Evaluate asymmetric routing and stateful return-path implications. | Done | asymmetric forward/return detection makes ALLOWED conditional |
| AC24 | Evaluate ordered firewall rules, ACLs, network objects and service objects. | Done | IOS/IOS-XE IPv4 access lists with object-groups (2.1.33) and IPv6 traffic filters with the IOS implicit entries (2.1.50); ASA interface and global access lists for IPv4 and IPv6 (any, any4, any6, IPv6 hosts, prefixes and objects) with network objects, object-groups, service objects, port object-groups and time ranges (2.1.47, 2.1.50); BIG-IP self-IP port lockdown; FTD deployed access lists (2.1.48) |
| AC25 | Identify effective security decisions, including implicit deny behavior where supported. | Done | IOS implicit deny and permit-all for undefined or empty lists (2.1.33); ASA: the interface list then the global list then the implicit deny, the security-level default without lists, same-security-traffic, stateful replies and `inspect icmp` (2.1.47); zone-based firewall (2.1.46); BIG-IP port lockdown |
| AC26 | Support relevant ASA single-context, multi-context and high-availability analysis. | Done | single-context units; each routed security context as its own logical device (transparent contexts reported and excluded); active/standby failover (a standby unit makes the result CONDITIONAL; active/active is reported as unknown) (2.1.47, fixture-qualified: no ASA in the lab) |
| AC27 | Integrate applicable ASA packet-tracer results while identifying them as simulations. | Done | each ASA hop names its packet-tracer command; collected output (`--asa-trace`) is SIMULATION evidence compared with the analysis; a disagreement is a conflict and makes the result CONDITIONAL (2.1.47, fixture-qualified) |
| AC28 | Distinguish configured FMC policy from deployed FTD policy. | Done | the deployed policy is read from the FTD (LINA `CSM_FW_ACL_` entries with FMC rule names, interface limits, trust and Snort-decided L7 rules); the configured policy from the FMC REST API (rules, objects, zones); both are evaluated for the flow; a difference is explained by the pending deployment, or reported as inconsistent evidence (2.1.48, fixture-qualified) |
| AC29 | Evaluate relevant ACI tenant, EPG, L3Out and contract relationships. | Done | tenants, VRFs (enforced or not), bridge domains, EPGs, L3Out external EPGs, preferred groups, vzAny, intra-EPG isolation, contracts (scope, tenant-then-common resolution, subjects, filters, reverse ports, deny actions) and taboos, between endpoints classified from learned endpoints, bridge-domain subnets or external subnets; the reply is checked too (2.1.49, live on the DevNet always-on APIC 6.1) |
| AC30 | Incorporate relevant ISE identity and authorization evidence. | Done | ISE MnT sessions (user, endpoint, access device and port, authorization profiles, security group, posture) and the session's downloadable ACL (ERS), evaluated at the access device in both directions; no session, failed authentication, unreadable sessions and ACLs reported, SGACL named but not evaluated; live read-only against ISE 3.2 (2.1.44) |
| AC31 | Evaluate firewall policies using the applicable platform-specific packet identity. | Done | IOS: ingress lists before routing and NAT, egress lists after (2.1.33); ASA: access lists on real (untranslated) addresses, after un-NAT (2.1.47); ISE dACLs at the access device (2.1.44) |
| AC32 | Identify relevant load-balancer virtual IPs and backend services. | Done | `f5.virtuals`, `f5.match_virtual` |
| AC33 | Represent client-to-VIP and VIP-to-backend communication as separate legs where applicable. | Done | client-to-vip and vip-to-backend legs |
| AC34 | Incorporate relevant NetScaler and other supported application delivery evidence. | Done | F5 BIG-IP (2.1.24 onward) and NetScaler (2.1.51): load-balancing and content-switching virtual servers chosen by protocol and port, services and service-group members with their state, SNIP or net-profile source or USIP, MAC (DSR) mode, traffic domains, extended ACLs (applied versus configured), SNIP and NSIP management access, and HA state; NetScaler qualified on NITRO-shaped fixtures (no NetScaler available) |
| AC35 | Integrate existing analysis capabilities through a reusable, extensible capability architecture. | Done | one engine behind the CLI, the registered `reachability-mcp` server and `reachability-analysis` skill (2.1.39), and the protected v3 tool (2.1.38) |
| AC36 | Provide structured, human-readable and visual outputs with supporting evidence. | Done | structured JSON, the text explanation, and visual output (2.1.52): a Mermaid flowchart, a self-contained SVG with each hop's evidence, and a script-free HTML report with the evidence table, from the CLI (`--output mermaid|svg|html`) and the MCP tool (`visual`); device text is escaped in every format |
| AC37 | Avoid mandatory full-inventory polling for individual communication requests. | Done | only devices on the walked path are needed; no inventory poll |
| AC38 | Enforce configurable device, command, tool, model and token budgets. | Done | device, command, time, tool-call, retry and result-token budgets; the model budget is zero and enforced (the engine calls no model) (2.1.45) |
| AC39 | Count actual underlying commands and nested operations accurately. | Done | each underlying command is charged (`Budget.charge`) |
| AC40 | Apply concurrency, time and retry limits. | Done | time budget and per-command timeouts; bounded concurrent collection; bounded retries of transient failures only (2.1.45) |
| AC41 | Reuse cached and previously collected evidence instead of unnecessary duplicate queries. | Done | private cache reused while fresh (live: second run used 0 queries) |
| AC42 | Stop safely when an analysis budget is exhausted and return a scoped result. | Done | collection stops at the device, command or time budget; the result is scoped to the evidence collected and names the next device (2.1.37) |
| AC43 | Demonstrate bounded targeted analysis against a synthetic inventory of at least 300 device identities. | Done | 300 synthetic identities: only the 6 devices on the path are queried (test); live, an inventory of 300 identities (the workshop CSR and BIG-IP plus 298 synthetic) queried 2 devices in 2 rounds with 17 commands (2.1.37) |
| AC44 | Report measurable evidence reuse and actual budget consumption. | Done | budget consumption and reuse flags in the result |
| AC45 | Provide the workflow to authenticated and authorized HUD users. | Done | offered as a binding on the HUD Analyses screen to granted users (2.1.38); exercised in a real browser through the protected HUD server (2.1.57): a named user with a reachability grant prepares, reviews and runs an analysis and sees the reachability_analyze evidence step and verdict; a user without a grant sees no analysis controls; anonymous requests are refused. The run found and fixed the protected server refusing every analyses route |
| AC46 | Operate through supported protected execution without requiring open-lab mode. | Done | `reachability_analyze` in contract v3; live through Border, member, OpenClaw, DefenseClaw guard and Foundry against the workshop CSR (2.1.38) |
| AC47 | Enforce permissions throughout discovery, analysis, delegation and reporting. | Done | its own granted resource; device reads limited to the analysis's devices; sub-agents only when delegated; per-user receipts (2.1.38) |
| AC48 | Prevent cross-tenant information leakage through overlapping addresses, shared memory or references. | Done | other tenants' evidence is never loaded; references are tenant-scoped (2.1.35); memory flow entities carry tenant and VRF, and remembered VPN facts of another tenant are ignored; cached evidence is never reused for another tenant; stored-conclusion reports count only the requester's tenant (2.1.54) |
| AC49 | Protect credentials and secrets throughout the workflow. | Done | credentials stay in the session and the server environment; CLI output is line-redacted and every REST/JSON payload (BIG-IP, NetScaler, APIC, FMC, ISE) loses credential-named fields before it is cached or analyzed; cache, conclusions, ledger and keys are 0600; a sweep proves no secret reaches results, explanations, visuals, memory facts, cache or conclusions; the protected path is covered by spec 261 (2.1.54) |
| AC50 | Enforce read-only behavior by default and prevent unauthorized writes. | Done | show-command and GET allowlists; no write path exists |
| AC51 | Require appropriate independent authorization for active verification. | Done | active checks (ping, traceroute from the first managed IOS/IOS-XE hop) are only proposed, with a plan hash; they run only under an authorization a person other than the requester issues for that exact plan with `approve_active.py` (HMAC under a 0600 key the agent never handles, single use, at most 60 minutes), exactly as planned, within the budget; results are evidence and a disagreement is a conflict (2.1.53, live on the DevNet always-on router) |
| AC52 | Prevent budget, authorization or approval bypass through nested tools and agent delegation. | Done | every engine call is one brokered, budgeted step; the engine reads no devices itself; delegated sub-agents share the budget (2.1.38) |
| AC53 | Treat untrusted tool output and model-generated instructions as untrusted across security boundaries. | Done | device output is data: redacted, stripped of terminal escapes and control characters, escaped in every visual, never executed; instruction-like device text is reported by device and source (never echoed) in `content_trust` and never changes a decision; agent-supplied memory and references are validated and rejected when malformed; active checks need a human authorization the agent cannot mint (2.1.54) |
| AC54 | Preserve existing security controls and auditability. | Done | v1/v2 and the fixed v3 command set unchanged; pinned engine bytes; live audit chain valid (2.1.38) |
| AC55 | Accept a known-working reference flow alongside a failing communication flow. | Done | a supplied reference flow (`--reference`, `reference.compare`) is analyzed alongside the failing flow and used only if the evidence shows it working (2.1.35) |
| AC56 | Identify suitable reference flows from existing authorized evidence. | Done | references from authorized evidence of the request's tenant: another permitted port to the same destination (access-list permits, BIG-IP port lockdown, 2.1.35), another permitted host next to the destination or source (access-list host entries, load-balancing pool members, same /24 or /64, nearest first), and remembered working references from memory used only if they still work (2.1.55); bounded by the reference budget |
| AC57 | Compare routing, security policy, NAT, VPN and identity-related differences between reference and failing flows. | Done | routing, security policy, NAT and load-balancing legs hop by hop (2.1.35); VPN protection device by device (tunnel, selector, state) and ISE identity by role (session, authorization profiles, security group, downloadable ACL, posture) (2.1.55) |
| AC58 | Identify the earliest confirmed divergence and investigate additional contributing factors. | Done | the earliest divergence is first, marked confirmed when it matches the root cause on fresh evidence; every other difference is a contributing factor (2.1.35) |
| AC59 | Provide evidence-based remediation recommendations for confirmed routing problems. | Done | no route, discard, down interface, recursive next hop and loop, confirmed causes only; none on stale evidence or an unmanaged next hop (2.1.41) |
| AC60 | Routing recommendations include the correct prefix, VRF, next hop, routing mechanism and relevant dependencies. | Done | prefix and its source, VRF and route leaking, next hop and egress, static or the shared dynamic protocol, return route and adjacency dependencies, `needs` when unknown (2.1.41) |
| AC61 | Do not blindly copy configuration from a reference flow. | Done | remediation is advisory and never copies configuration |
| AC62 | Track original and translated packet identities across multiple network devices. | Done | original and translated identity at every hop on forward and return paths, across IOS and ASA devices on one path (2.1.34, 2.1.47) |
| AC63 | Identify relevant NAT rules and platform-specific processing behavior. | Done | IOS NAT and its order of operations (2.1.34); ASA twice NAT, object NAT (static before dynamic, longer prefixes first) and after-auto, with un-NAT before the route lookup (2.1.47); rules not evaluated (IOS route-map/NVI, ASA service translation) are named |
| AC64 | Detect missing NAT exemptions and unintended address or port translations when sufficient evidence exists. | Done | IOS list-based exemptions and ASA identity NAT exemptions; a missing exemption for VPN traffic is a root cause with platform advice; private-to-private dynamic translation flagged (2.1.34, 2.1.36, 2.1.47) |
| AC65 | Detect NAT-related VPN selector mismatches. | Done | IOS and ASA crypto maps: a source translated before the crypto check is a root cause with exemption remediation (2.1.36, 2.1.47) |
| AC66 | Compare NAT behavior between verified working and failing reference flows. | Done | NAT and policy compared between working and failing flows on IOS and ASA (2.1.35, 2.1.47) |
| AC67 | Evaluate reverse translation and NAT-related return-path problems. | Done | IOS and ASA replies reverse-translated by the forward translation; no route back or no reverse translation is a return-path root cause (2.1.34, 2.1.47) |
| AC68 | Discover remote VPN prefixes without requiring management access to the remote network. | Done | remote prefixes from IOS and ASA selectors and from routes through protected tunnels (2.1.36, 2.1.47) |
| AC69 | Support policy-based and route-based VPN discovery. | Done | IOS and ASA crypto maps (policy-based) and IPsec/GRE and ASA VTI tunnels (route-based) (2.1.36, 2.1.47) |
| AC70 | Include configured but currently inactive VPN tunnels in topology representations. | Done | every configured VPN is listed with its state (up, idle, not established, interface down, or unknown when not collected) (2.1.36) |
| AC71 | Identify VPN relationships for remote sources and remote destinations. | Done | IOS and ASA: a remote destination tied to its VPN and selector, a remote source entering at its VPN (2.1.36, 2.1.47) |
| AC72 | Correlate routing, VPN selectors, NAT behavior and tunnel state. | Done | per flow: the route, matching selector, NAT before encryption and tunnel state are correlated in `vpn_relations` (2.1.36) |
| AC73 | Distinguish configured, inferred, operational and verified VPN information. | Done | configuration, operational state and inferred remote prefixes are labelled; nothing is labelled verified without active verification (2.1.36) |
| AC74 | Preserve customer and VRF separation for overlapping VPN-connected networks. | Done | VPNs are held per device, interface and VRF and matched only on the egress interface the flow uses (2.1.36); overlapping customers (same local and remote prefixes in two VRFs behind different tunnels) need an explicit VRF, follow only their own tunnel, are unaffected by the other's tunnel state, and never see the other customer's VPN in the result or memory facts (2.1.55) |
| AC75 | Identify the last verified hop when the remote network cannot be inspected. | Done | an unmanaged next hop or VPN peer ends the path and names the last verified hop (2.1.24, 2.1.36) |
| AC76 | Do not classify an established IPsec tunnel as proof of end-to-end application reachability. | Done | a flow into a VPN is never ALLOWED on tunnel state alone; the result says an established tunnel is not proof of delivery (2.1.36) |
| AC77 | Reuse VPN topology and reference-flow evidence through existing memory capabilities. | Done | `memory_facts` out and `remembered` in, through the memory MCP; references live round trip; VPN topology change detection and hypotheses on fixtures (2.1.40) |
| AC78 | Respect configured analysis budgets when investigating reference flows. | Done | a separate reference-analysis budget (`--max-references`); evidence collected once under the device and command budget is reused (2.1.35) |
| AC79 | Provide remediation recommendations without executing configuration changes. | Done | remediation is advisory only |
| AC80 | Provide automated regression coverage for successful, failing, partially observable and ambiguous scenarios. | Done | one regression matrix (2.1.56) across 13 evidence families (routing, BIG-IP, IOS and IPv6 access lists, zone firewall, ASA, FTD/FMC, ACI, NetScaler, ISE, VPN, overlapping customer VPNs): successful (ALLOWED with paths and evidence, no root cause), failing (BLOCKED with an evidenced root cause and advisory remediation), partially observable (stale evidence is INDETERMINATE in every family; undecidable policy is CONDITIONAL with a hypothesis; paths leaving evidence or beyond a VPN peer are not confirmed) and ambiguous (clarification instead of a guess); plus each family's own tests |
| AC81 | Do not misclassify stale, inferred or incomplete evidence as a verified root cause. | Done | stale evidence moves root causes to hypotheses |
| AC82 | Distinguish confirmed root causes, plausible contributing factors and unverified hypotheses. | Done | root causes, contributing factors and hypotheses are separate |

## Known limitations

The original protected v3 path uses fixed IOS and IOS-XE reads and excludes device configuration (spec 261).
The direct collectors, parser fixtures, and HUD tests have separate evidence. The live device checks include
- one IOS-XE CSR1000v (17.03.05) and one BIG-IP (14.1.5.2) in the workshop lab;
- read-only collection of access lists from Cisco's public DevNet IOS XE 17.15 sandbox (spec 256). Its lists are defined but empty and applied nowhere.

Access-list decisions, address translations and other platform-specific behavior have fixture coverage.
The earlier devices supplied NAT roles, statistics and empty translation tables. Applied policies, complex translations,
multi-context firewalls, controller policy and return paths still require independent deployment evidence.
For the scope of each release, use its verification record. The developer-tenant sign-in and analysis in
[spec 281](../specs/281-foundry-protected-services/verification.md) used a read-only router and a calculator.

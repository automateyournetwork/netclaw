# Spec 9001 verification

Results below distinguish the two-leaf virtual deployment, isolated container tests, and local fixtures. Device names, original captures, probe addresses, receipts, exact configuration and session state stay in the private lab archive. [Parity and limits](parity.md) tracks the wider CatClaw inventory.

## Builder tests

The builder exercised two actual NexusClaw processes on an internal Docker network with separate private state and a reciprocal read grant. Only the two fixture observations changed. Each observation used a bounded capture derived from the virtual fabric. The first qualification used the 2.2.8 development image r5.

| Stimulus | Observed |
|---|---|
| Before grant | Health withheld |
| Both grants and fresh reports | Pin verified on each channel. Both sides acknowledged inventory version 2. All 40 checks aligned. |
| One adjacency changed from FULL to INIT in one input | The other agent received the red summary. Each agent independently read the peer. OSPF and ECMP were affected, 38 checks remained aligned. |
| OSPF input timed out | The original local observation became unknown. The peer held both prior findings open and returned 34 aligned, six unknown. |
| One clean sample on each switch | Both agents reported recovery in progress. Re-reading the same samples did not resolve anything. |
| Second distinct clean sample on each switch | Both had 40 aligned and zero open. Both had matching receipts at inventory version 8. |
| Internal test link disconnected for 95 seconds | Missing acknowledgements became unconfirmed. The existing six-missed-heartbeat rule closed the channels. Both reported an agent-channel issue and withdrew current remote evidence. |
| Internal link restored | The existing supervisor reconnected after about 15 seconds without new credentials or approval. Two successful status observations resolved the channel issue. Current version 14 and 13 inventory receipts, zero open on both. |

The test does not establish automatic network repair. The peer's notice can prioritize a new read. It cannot replace an independent observation. The isolated exercise required no dedicated incident receiver and no production device writes.

Six initial ledger failures covered entity identity, partial reads, optional checks, follow-up loops, clock handling and capacity. The corrected tests pass. Thirty delivery cases cover scope changes, missing credentials, certificate changes, changed channels, stale health, content limits and mismatched or delayed receipts. One recorded question initially ranked parallel link speeds above LLDP. After protocol weighting, all 40 questions selected the expected check and showed the evidence and next read.

## Change control

The approved DC1 loopback exercise predates this revision. All three operations recorded separate proposed, approved and verified states. The unused interface was absent before and after. The only differences in the independent interface-configuration captures were the two NX-OS time headers. The 2.2.8 suite rechecks the typed change contracts, drift, policy, approval, audit and unknown-result handling. No additional live change is counted for those fixtures.

## On-switch release qualification · December 29, 2026 (Toronto)

The builder inspected both virtual Nexus 9300v switches with NX-OS 10.6(2)F, one IOS core and four logical application endpoints running in two Linux nodes. The five-node topology fit the CML Free lab. Each leaf had 12 GiB of memory. Each agent, its collector and the four member processes ran on that leaf. The former temporary stand-in stayed stopped. No Gateway sidecar, new incident receiver, LAN bridge or automatic configuration action was introduced.

### Package and replacement

The reviewed application source was `ba70cbcfc212e697b27a5faa29b0b811075ee913`. The two image IDs below identify the actual builds. Rebuilding later can resolve newer base images or dependencies, so inspect the resulting manifest again.

| Artifact | Result |
|---|---|
| Edge | 177,041,408 archive bytes, 167 application files, image `sha256:38faa145064e21fd58e13af1d6c305ca54aa0612b6a28c87fbc020d063b95bdf` |
| Peer and specialist roles | 126,693,888 archive bytes, 201 application files, image `sha256:7c4f868ea1f683c6f060e26085fe09a7b12e1c04b4a2af3abc481fc8fc8e0767` |
| Manifest and launcher | All nine checksums matched on the builder and both switches. Rolling preflight required 366 MiB for Edge and 314 MiB for the peer. Available space on the Docker volume exceeded both checks. The installed layers shared the same parent chain. |
| Cutover | One leaf at a time. Compared prior application, live adjacency and identity state. Stopped the previous members and peer. Preserved their private directories and paused the previous dashboard to copy its state. Started the new dashboard isolated and checked its local HTTPS service. Moved only the private management-side port. Verified the single connected route and no default. Restarted each scoped role. Retained the former containers stopped. |
| Isolation | Twelve running containers across two switches. Both sets matched the image IDs above. Each Edge ran as 10001 and its peer and four members as 10002. Read-only image roots, private writable state, read-only sample mounts and no Docker socket. All previous peer certificate pins matched. |
| Runtime | An early clean installation exposed non-traversable application directories. Fixed image modes and checked effective layers. The initial upgrade also exposed missing CoPP evidence and a transiently expired remote report with clock skew. The final publisher renews newer observations earlier. It preserves both the source timestamp and the 150-second expiry. |

The virtual switches use a volatile Docker data root. A switch reload, unattended restart, physical hardware and production hardening remain unqualified. Private access still requires the laboratory HTTPS and management transport. The collector and the on-switch programs do not need a hosted model for local answers.

### Transport and identity

Each switch verified its own operator login through NX-API. Both instances shared a browser and hostname on different ports. Logging out of one preserved the other. Reordering a card on the first instance left the second layout unchanged. After refresh, both retained their own settings. Each switch showed both the local and remote binding, interface or VTEP, segment and selected tenant. Session tests separately verified the account boundary. No live RADIUS or TACACS+ service was used.

| Read or receipt | Evidence from each leaf |
|---|---|
| NX-API CLI and NX-API REST | Local hostname and DME topSystem name. Initial reads failed in the isolated namespace. They resumed on the private connection. |
| gNMI | Interface stream, 64 physical port records and 33 advertised models. |
| NETCONF | Fresh operator read of the hostname, NETCONF 1.1 and 41 capabilities. |
| RESTCONF | Operator GET of the OpenConfig system hostname matched the selected leaf. |
| Syslog | One distinct [Cisco test message](https://www.cisco.com/c/en/us/support/docs/switches/nexus-9000-series-switches/226394-troubleshoot-secure-syslog-on-nexus.html) per device, received over the private mutual-TLS relay. |
| SNMPv3 | The earlier histories retained 11 and two receipts respectively. After restart the cards correctly showed quiet. Both switches offered an explicit test notification under `test pfm snmp test-trap fan`. Each sender reported a dummy event. Each on-box receiver authenticated and decoded one new `cefcFanTrayStatusChange` via authPriv. Independent fan state was identical before and after. These were transport checks, never hardware failures. |

The launcher exposed no default native discovery. With the client option enabled, both native installation identifiers, switch login, eight read endpoints and logout passed through the trusted lab HTTPS connection. A different installation ID was rejected. Native and browser cookies could not substitute for each other. This checks the API. It does not qualify a published VS Code client, Mobile QR enrollment or external sign-in providers.

### What the parent actually saw

On an early live run, the second leaf reported **98% CPU** in a single sample. The first leaf independently flagged paired capacity with 8.81% and 98% CPU. The existing Itential Gateway cached two red health summaries. Matching local acknowledgements identified inventory versions 14 and 4 respectively. The leaves' BGP, IS-IS, OSPF and NVE evidence remained available and all 60 independent probes passed. A console recheck on the affected leaf showed 75.77% idle. That recheck did not establish the cause of the spike.

| Stage | First leaf | Second leaf | Gateway evidence |
|---|---|---|---|
| Initial observation | Paired capacity finding | Local resource finding | Red, versions 14 and 4 |
| First clean observation | Capacity recovering | System recovering | Yellow, versions 17 and 6 |
| Second distinct clean observation | Capacity in history | System in history | Yellow, versions 19 and 8. Only time and control-plane issues remained open. |

These versions belong to their original channel sessions. After the complete image replacement, the builder compared new versions 17 and 8 with the then-current receipts and revisions again. Version numbers alone cannot establish delivery across a restart. During handover, some polls saw a pending acknowledgement or a prior version in the dashboard cache. Those polls were excluded from delivery confirmation. The old staging label was corrected on the first agent after verifying the actual peer. Only its name and update timestamp changed.

The remaining warnings are real. Both switches had no configured NTP peer and reported no policy attached in `show copp status`. The clocks were roughly 34 to 36 seconds behind the builder. The switches were close enough to compare current observations, but timestamps from independent systems need review. No NTP or control-plane policy was applied. The parent received bounded health metadata via its existing inventory. No notification, address list, raw command output or automatic remediation was sent with the notice.

### Specialist checks

Both agents reported exactly four active, live, scoped members. All eight issued authenticated task results. The two devices shared a software release, so the repeated candidate lists are not additive.

| Role | Independent check and interpretation |
|---|---|
| NetBox | No exact device name match on either switch. The preview did not create or update inventory. |
| Cisco PSIRT | Seven release-level advisory candidates, five Critical, one High and one Medium. Platform and feature applicability remained unconfirmed. |
| CVE | All 18 NVD records referenced by the Cisco results returned. The lookup was scoped to those references. |
| pyATS | Genie 26.11 and the Edge parser agreed directly on seven of nine comparisons per switch. Genie read two of four MAC/IP rows and ten of eleven IP interfaces. A second parse isolated the trailing VNI labels and the `forward-enabled` address marker. Counts rose to four and eleven. The original two differences remain visible as review items. |

The four role processes reside on each switch. The private off-switch provider owns API credentials and the full Genie dependency set. The pyATS check parses the same nine bounded inputs. The builder used separate live node probes for reachability.

### Operator experience

Chrome exercised the 15 views at 1,510 and 390 CSS pixels on **both** live instances. Keyboard movement, card width, hide, reload and restore passed. The 3D faceplate and agent view rendered, a port selection changed the detail, pause and resume worked, and the phone view had zero horizontal page overflow. The `/viz` shortcut, native visualization route, chat and Canvas loaded without browser or HTTP errors after the switch-specific Canvas identity response was added. That response exposes no user or external identity.

A second run put both switch logins in one Chrome context. The agent comparison button opened an unsent draft. Standard chat and Canvas each answered a tenant endpoint question on both leaves with the expected MAC, remote VTEP, gateway and VNI. The test read the authenticated response and checked that the browser displayed the answer. All seven tools in the local MCP profile returned data on each switch. No arbitrary command or configuration tool was advertised.

### Independent qualification runs

The final build passed three separate sets of checks. These groups have different meanings and are never combined into a single traffic or remediation score.

| Group | Result | What was measured |
|---|---|---|
| Network | **100 of 100** | Forty reciprocal observations compared through Itential, plus sixty distinct assertions against direct host, IOS and Nexus output. The parallel run issued 141 reads and probes across five nodes, including supporting observations. |
| Local answers | **100 of 100** | Fifty questions per live leaf over 289.1 seconds. Forty answers included the paired observation, both values, operational meaning and next check. Sixty identified the local forwarding evidence and limits of that evidence. |
| Isolated fault and uncertainty checks | **100 of 100** | Eighty directional faults and twenty missing, malformed, stale or conflicting evidence cases. Each used a fresh copy. No fault was injected into the live fabric. |

The 60 direct checks covered 12 directional HTTP identity reads, 12 ICMP payload checks, 12 host next-hop decisions, four first hops, four neighbor caches, four host-to-campus pings, four IOS-sourced return pings, two VTEP probes with DF, two IS-IS paths, two selected eBGP paths and two IOS return ECMP checks. A 1,472-byte payload test permitted fragmentation. The 1,550-byte DF checks exercised a chosen path. An installed route does not measure traffic distribution.

The final observations were 38.3 seconds apart. The complete evidence window was 81.9 seconds. An authenticated Gateway request to each distinct identity took 2.29 seconds for the pair. The grader rejected absent sources, mismatched identities and invalid time windows. It checked HTTP identity and actual ICMP responder, then required the relevant paired dependencies to agree. The chat client sent questions without a test identifier, expected answer or probe output. It checked the installation ID, local provenance and required values. For example, an HTTP question had to identify the bindings and segment and acknowledge that no request had been sent. Only the separate HTTP client could confirm the serving identity.

[The evidence grader](../../tests/nexus_edge/evidence.py) and [ordinary language checks](../../tests/nexus_edge/questions.py) live under tests. The source allowlist and image audits exclude builder data. An authenticated request for the former exercise route returned 404 on each switch. Neither dashboard contained exercise commands, data or links.

Earlier runs are retained. A management discovery link had been counted as transit, one capture stalled, and a high CPU reading prevented a clean replay baseline. The live CPU incident is reported above. During the later MCP checks a second brief console spike reached 97.49% on one leaf and then returned to 47%, 8.81% and 7.78%. The normal sample interval missed this short event. The incident journal did not receive it. Sampled monitoring cannot guarantee detection of every transient.

IPv6 BGP, LACP, HSRP, VRRP, BFD and PIM were excluded from paired totals. There was no configured vPC domain. The tested gateways used distributed anycast. See the [capability inventory](parity.md) for the platform-specific limits.

## Release checks

The standalone Nexus contracts passed in the clean environment prepared by `scripts/dev/run-contract-tests.py --suite nexus_edge --prepare`. The direct Nexus run passed 172 tests. That count is included in the combined run below.

| Check | Result |
|---|---|
| Catalyst and Nexus together | 1,847 passed and seven environment-dependent Catalyst cases skipped. All seven subsequently passed in the environments described below. |
| Federation | 60 passed across inventory, HUD inventory, authenticated channel baselines, TLS, dead-peer dampening and authorization. |
| Visualization | 78 JavaScript tests passed. The browser checks above used the installed assets on both switches. |
| Package | 18 kit checks passed after a documentation addition exercised the file allowlist. The added backend README stays outside the image. All 358 staged input files matched the tested build by content and mode. |
| Release | Seven preparation tests passed. The release metadata check accepted 2.2.8. Catalog generation, metadata and coverage passed for 131 components and 276 skills. Ruff F and E9 checks passed on the changed Nexus Python paths and shared chat adapter. |
| Editorial review | The operator guide, project README and release notes link to this evidence. In a private copy of the website the draft was excluded from content generation. A preview with only the copy enabled passed build, link, SEO, schema and Astro checks. Chrome verified the article at 1,510 and 390 CSS pixels. The LinkedIn and short drafts remain outside the product repository. |

The seven follow-up cases covered the form with jsdom, the VS Code profile with the extension build dependencies, the public-chat guard with the memory module on its import path, the lean pyATS 26.11 fake-device run, the missing-client branch in a separate environment without ncclient and two Catalyst checks against the existing locally extended NVD checkout. Those two checks refer to a local integration outside a clean source checkout. The Nexus CVE member uses the separately tested provider and the Cisco references. These reruns do not add duplicate passes to the combined count.

The website review used the separate local Network Quest public tree for the website's existing mounted links. The initial preview without that input reported missing game assets. The completed link check found zero unexpected broken internal links. Neither the website nor the social posts were published.

## Acceptance map

| Spec 9001 criterion | Evidence | Remaining limit |
|---|---|---|
| SC-1 · On-box identity | Two Borders, eight machine members, two Edge applications, signed peer reads and two authenticated parent observations | Private management transport and full parser stay external |
| SC-2 · Operator workflows | [Capability inventory](parity.md), two-browser-width run, simultaneous login and real answers in chat and Canvas | Catalyst hardware functions and native application enrollment are separate |
| SC-3 · Live qualification | 40 reciprocal checks, 60 direct checks and 100 graded questions | The 60 answers that need independent measurements explicitly say so |
| SC-4 · Incident handling | 100 offline cases, two isolated agents and the observed live CPU incident | Automatic transport recovery only. No autonomous switch repair. |
| SC-5 · Feeds and change control | Seven source checks per leaf, earlier restored loopback and current change regression tests | Operator NETCONF and RESTCONF are on demand. The loopback test was limited to one leaf. |
| SC-6 · Delivery boundary | Source and image inspection, authenticated absence of the old route, shared regression suites and rolling deployment | Physical hardware and a boot cycle remain untested |
| SC-7 · Documentation | Project README, NexusClaw guide, release notes, article, LinkedIn and short post drafts | Publication is separate from review |

# Spec 9001 verification

Results below distinguish the two-leaf virtual deployment, isolated container tests, and local fixtures. Device names, original captures, probe addresses, receipts, exact configuration and session state stay in the private lab archive. [Parity and limits](parity.md) tracks the wider CatClaw inventory.

## Live parent verification on December 31

**T040 passed for the two virtual leaves.** Both signed-in switch dashboards worked. The existing Itential Gateway acknowledged a distinct 40-check publication from each on-box Border. The Gateway received two yellow cards with distinct NX-OS names and trusted links. Neither switch had an open fabric incident in the samples below.

| Separate delivery receipts | OK | Review | Unknown | What needed review beyond the four member results |
|---|---:|---:|---:|---|
| First leaf | 31 | 6 | 3 | Two earlier on-demand reads |
| Second leaf | 32 | 5 | 3 | No selected time source in this sample |

These snapshots were taken at different times. Each lacked a temperature and recent syslog and SNMPv3 trap receipts. Earlier events cannot prove current delivery. Both NETCONF and RESTCONF reads succeeded on demand. Both switches selected the private time source during qualification, with intermittent loss of selection. The live CoPP reads confirmed an attached policy.

**Member evidence.** Each leaf reported seven Cisco advisory candidates for the measured release, including five rated Critical. The 18 NVD references overlap that evidence. Zero of those 18 were listed in the December 31 CISA catalog. Applicability to the virtual device remains unconfirmed. Neither inventory lookup found an exact match. All seven pyATS AEtest sections passed on each leaf, with two of nine Genie comparisons still under review. The two differences involved MAC/IP entries and an SVI. The on-switch results, the reads from the opposite leaf and the bounded parent summaries preserved those findings.

**Delivery and recovery.** The first installation exposed a comparison error. The peer gets incident counts while the parent also receives local assessments. The parent could acknowledge a valid update while the sender still showed a pending receipt. Commit [3c9a6a5d](https://github.com/automateyournetwork/netclaw/commit/3c9a6a5ddc16ba3faa27b12ea171b0ebcca04e4a) checks the report prepared for each recipient. Three regression tests cover assessment changes, swapped or expired receipts and incident-only publication. The Nexus suite passed 348 tests. Both switches and the parent agreed on the new versions and revisions. During the second Border replacement, the first leaf and the parent recorded a channel fault, recovery and resolution over about 33 seconds. The switch configurations and delegation grants were preserved.

**How the UI was verified.** Both named HTTPS links opened the intended switch after switch AAA. An approver exercised 22 views, 86 distinct dashboard cards and 27 Viz sections per switch across desktop and phone widths with no reported browser errors. The Gateway check used its live inventory and the HUD renderer at 390 and 1440 pixels. The same reports became stale when the test clock passed expiry. The owner’s signed-in Gateway browser was unavailable. The rendering check used a separate browser and left the live clock and inventory unchanged.

**Independent checks.** The repeat run aligned 40 paired observations and passed 60 direct probes. All 100 distinct chat questions passed, 50 on each switch. Sixty answers explained which measurements required independent probes. A separate set of 100 offline changes to copied observations exercised detection and uncertainty. No generated case was sent to the network. Eight directed member reads and two Jev readiness requests completed. Readiness alone does not establish that an advisory was run.

**Cold start.** The host was available while the existing CML lab was stopped. Starting it restored the saved switch configurations. The volatile Docker storage required a separate application restore. The builder checked six roles, a collector and private paths per leaf. The kit check covered 373 release inputs, 59 application files and 13 provider files. Unattended recovery from a cold start is unqualified. Keep the kit, protected state and recovery instructions outside the virtual switches.

## Two-leaf follow-up · December 30, 2026 (Toronto)

See the [parent health follow-up](#parent-card-scope-and-freshness) for the later installation, links, lost connectivity and qualification pending at that stage. The December 29 evidence below describes the first installation and earlier findings. The [card and visualization inventory](card-parity.md) names the actual equivalents, adaptations, missing hardware evidence and missing workflows.

### Installed application and transport

The reviewed runtime source was `d9d3410cc045f84ec3610db241f1bea07149c964`. The later host-side kit check also verified the saved archives. All ten manifest checksums matched. The Edge archive contained 173 application files (image `sha256:507c91d97b0be123ba9e2a5413202fe31c479922b47b14706d0f25bcc03d45c1`). The peer archive contained 207 (image `sha256:daa041b59b093668e0808bfef5ed4e0a54e4f9a95dbb05dae30da88adbd102f0`). These IDs identify the build inspected for this run.

Each switch ran six application containers. The updated Border used the new peer image. The four machine members on each leaf retained their previously verified installation. Edge ran the verified application files on the existing Edge container. This incremental deployment tested the updated application in place. The archive inspection and isolated image checks are separate results. The prior containers and state were retained for recovery. A truncated console response on the second switch led to independent readback before continuing. No uncertain write was replayed.

The first incremental transfer missed two shared JavaScript files alongside `chat_app.py`. A real browser reported HTTP 500 on `/chat/ext.js` even though the two archives were complete. Both switches then received the two reviewed helper files. Authenticated no-store responses matched the correct bytes. Chat and Canvas both returned local and remote endpoint evidence on both leaves. A regression checks both entry pages, their scripts, authentication and missing, empty or unreadable helpers in a saved image.

When the CML host became unreachable, the two private URLs returned 503. Once the host answered again, both HTTPS paths were serving the application within 55 seconds. Both agent reports were current at the existing Itential Gateway within 102 seconds. These are observed upper bounds for this interruption. The lab retained its existing trust and routing. The management host and CML VM must stay available. A Mac reboot and a virtual switch reload were not tested.

### Source and clock checks

| Evidence on each switch | Observation |
|---|---|
| NX-API CLI and NX-API REST | Both had current reads. |
| NETCONF and RESTCONF | Both authenticated on demand as an operator. A successful read is distinct from a standing stream. |
| gNMI and local NX-OS log | Current subscription evidence and a separate local log read. |
| Syslog and SNMPv3 | Authenticated event receipts on both leaves. The private syslog path used TLS. SNMPv3 used authentication and privacy. |
| IPFIX and NetFlow v9 | Both decoders received data from the local software exporter. The virtual platform rejected native flow configuration. |

A one-time time correction did not hold. The virtual clocks began drifting again. Both switches selected a restricted management NTP source. Running and startup state matched after verification. The event receiver retains its 45-second timestamp limit. SNMPv3 engine age now uses elapsed time through wall-clock corrections. Both leaf reports were fresh at the Gateway after synchronization. The virtual switches continued to report no attached CoPP policy.

For the traffic test, actual web servers on the two Linux nodes answered 76 requests. Capture used only selected fabric ports and bounded IPv4 headers. Management and payloads were excluded. One 12.3-second observation on the second switch contained 170 accepted headers and 86 decoded records, comprising 36 IPFIX and 50 NetFlow v9 records. One allowed port was quiet. The two formats cover separate port groups. These counts cannot establish total wire traffic or the forwarding silicon's performance. Four scheduler classes and observed DSCP markings were visible. No physical queue-drop counters were available.

### Operator and federation results

| Check | First leaf | Second leaf |
|---|---:|---:|
| Dashboard views / distinct approver cards / structured explanations | 22 / 86 / 31 | 22 / 86 / 31 |
| Visible Viz sections | 27 | 27 |
| Page start including sign-in in one local run | 6.183 s | 6.209 s |
| Already-loaded view change, median (range) | 54 ms (31–64) | 59 ms (38–64) |
| Three diagnostic reads | 27, 33, 39 ms | 27, 30, 48 ms |
| Compare switches in the browser | 40 aligned | 40 aligned |
| Active local machine members | 4 | 4 |
| Completed specialist reads on the other leaf | 4 | 4 |

The run checked desktop and 390-pixel layouts, navigation, MAC and ARP details, traffic evidence, heartbeat ages and view errors. The timing sample describes that run only. Some actions still wait on AAA, a fresh read or a remote provider. Both origins used switch sign-in. Browser enrollment of an additional member and direct Slack delivery remain unavailable. See [all 54 dashboard references and 23 Viz references](card-parity.md).

NetBox returned a valid absence. A second parser agreed on seven of nine comparisons. Two required review. In one peer read, the local, original Genie and format-adjusted counts were 4, 2 and 4 for Layer 2 and 11, 10 and 11 for interfaces. The diagnostic preserved the original differences. Eighteen CVE results and seven PSIRT results were candidates. The test did not establish vulnerability or patch applicability.

Both leaves discovered the existing parent's six Jev skills. Readiness was checked again after recovery. One evidence assessment from each leaf returned a score during the rollout. The other five advertised operations were not individually executed. Tests separately covered revoked authority, a lost channel, malformed results, session ownership and uncertainty after submission.

During the second Border replacement, the first leaf reported a lost agent channel to the parent. The issue opened at 13:45:22 and resolved at 13:45:52 after two clean observations. This exercise did not withdraw a route or trigger any automated switch change. The earlier live CPU event is recorded below.

### Independent acceptance

At 14:59:15 the two switch samples were 18.9 seconds apart. The builder collected 141 observations across two switches, the IOS core and two Linux hosts in a 41.6-second window. It kept actual probes separate from answers and offline mutations.

| Population | Result | Boundary |
|---|---:|---|
| Paired switch assertions | 40 / 40 aligned | The devices agreed within the accepted sample window. |
| Direct tests | 60 / 60 passed | Host, path and core evidence came from the independent builder. |
| Ordinary questions | 100 / 100 passed | Fifty per leaf. Sixty answers explicitly bounded what switch evidence could prove. A route alone cannot prove delivery, MTU or ECMP distribution. |
| Offline perturbations | 100 / 100 detected | 80 directional changes and 20 invalid or unavailable observations on isolated copies. No fault was injected into the running fabric. |

Original answers and digests, the complete case ledger, failed attempts and private screenshots were retained outside the repository. No exercise route or special test prompt was installed. The previous loopback exercise remains the live CRUD evidence. No new write was inferred from a successful diagnostic.

### Local checks for this revision

- The standalone Nexus contract runner passed. The direct suite passed 229 tests. The Catalyst run passed 1,677 with six skips and four warnings. A selected federation regression run passed 153 tests with seven warnings.
- The two renderer tests and 78 Viz tests passed. The browser run used the assets on the switches.
- The strengthened image inspector accepted both saved archives. Spec artifacts, FastMCP, task adoption, all six declaration surfaces, seven release tests, release metadata, generated Python catalog, catalog metadata and coverage passed.
- See [PR checks](https://github.com/automateyournetwork/netclaw/pull/595/checks) for repository-wide results. The earlier CI baseline is preserved below.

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

The first complete deployment used `ba70cbcfc212e697b27a5faa29b0b811075ee913`. The two image IDs below identify that deployment. The member-only update is recorded separately below. Rebuilding later can resolve newer base images or dependencies, so inspect the resulting manifest again.

| Artifact | Result |
|---|---|
| Edge | 177,041,408 archive bytes, 167 application files, image `sha256:38faa145064e21fd58e13af1d6c305ca54aa0612b6a28c87fbc020d063b95bdf` |
| Peer and specialist roles | 126,693,888 archive bytes, 201 application files, image `sha256:7c4f868ea1f683c6f060e26085fe09a7b12e1c04b4a2af3abc481fc8fc8e0767` |
| Manifest and launcher | All nine checksums matched on the builder and both switches. Rolling preflight required 366 MiB for Edge and 314 MiB for the peer. Available space on the Docker volume exceeded both checks. The installed layers shared the same parent chain. |
| Cutover | One leaf at a time. Compared prior application, live adjacency and identity state. Stopped the previous members and peer. Preserved their private directories and paused the previous dashboard to copy its state. Started the new dashboard isolated and checked its local HTTPS service. Moved only the private management-side port. Verified the single connected route and no default. Restarted each scoped role. Retained the former containers stopped. |
| Isolation | Twelve running containers across two switches. Both sets matched the image IDs above. Each Edge ran as 10001 and its peer and four members as 10002. Read-only image roots, private writable state, read-only sample mounts and no Docker socket. All previous peer certificate pins matched. |
| Runtime | An early clean installation exposed non-traversable application directories. Fixed image modes and checked effective layers. The initial upgrade also exposed missing CoPP evidence and a transiently expired remote report with clock skew. The final publisher renews newer observations earlier. It preserves both the source timestamp and the 150-second expiry. |

The virtual switches use a volatile Docker data root. A switch reload, unattended restart, physical hardware and production hardening remain unqualified. Private access still requires the laboratory HTTPS and management transport. The collector and the on-switch programs do not need a hosted model for local answers.

### Specialist stop and restart

An inspection of both retained pyATS containers showed exit code 137 without an out-of-memory flag. On a network-isolated copy of the first deployed image, normal stop forced termination after 8.11 seconds. A control using SIGINT on the same build exited in 0.08 seconds with the expected interrupt code 130. The Python member was PID 1 and had no SIGTERM handler. The fix interrupts both a running dial and a retry wait, closes the member channel and runtime and releases the database. A repeated stop cannot cancel that cleanup.

The corrected member source was `88ef301bf9a081eaabf65f9242e99659bb8c2ed8`. Exactly one of the 358 staged inputs changed between the two application builds, `deploy/catalyst-edge/nexus/member.py`. The new kit passed inspection and all nine builder checksums. Its Edge image `sha256:eb8c8d7766a011e9e684d3f52b892f64bc69e217ac413ca698e26128abcdf2ac` had all 14 filesystem layers identical to the running Edge. Its peer image `sha256:5ba243a5319354b8b93256f8ca46e84548f58e4036d1ee0e3082b0bdad925a98` shared the first 13 layers with the existing peer.

| Environment | Observed result |
|---|---|
| Isolated process tests | Seven regression cases passed for connected, connecting, disconnected and unrelated cancellation, including repeated signals. |
| Isolated image with no Border | Four normal stops returned zero in 0.13–0.15 seconds. All four databases passed integrity checks. |
| Isolated complete deployment | All four members connected to the Border, stopped normally, reconnected on restart and stopped again. All eight stops returned zero in 0.076–0.136 seconds. All 28 member key, certificate and installation files were unchanged. Existing enrollment could not be overwritten. |
| First and second leaf in sequence | Verified the four-file member package and trusted manifest per switch. Preflight required 313 MiB. Free Docker space was 582 and 596 MiB respectively. Rolled one role at a time with the old container stopped before copying its state. Used the old worker's tested SIGINT path. Preserved old containers and their original private mounts. |
| Current installation | All eight specialist containers use the corrected image. The two running dashboards and two running Borders retained their original IDs, processes and images from the first deployment. No new forwarding or management configuration. Both per-switch identity digests matched the baseline. All eight role databases passed read-only integrity checks. All eight roles returned fresh task IDs under the same authorities. Both new parent receipts matched. |

The twelve normal stop measurements were on the isolated builder. The switches exercised role replacement, reconnection and fresh task execution. The builder also stopped all temporary agent copies, including the final isolated fixture. The existing Gateway and the private transport stayed running.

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

During this earlier run both switches had no configured NTP peer and showed no policy attached in `show copp status`. The clocks lagged the builder by roughly 34 to 36 seconds. The parent received bounded health metadata through its existing inventory. Later collector reads verified a selected time peer and attached control-plane policy on both switches. See [parent card scope and freshness](#parent-card-scope-and-freshness) for the separate specialist results.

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
| Local answers | **100 of 100** | Fifty questions per live leaf over 290.2 seconds. Forty answers included the paired observation, both values, operational meaning and next check. Sixty identified the local forwarding evidence and limits of that evidence. |
| Isolated fault and uncertainty checks | **100 of 100** | Eighty directional faults and twenty missing, malformed, stale or conflicting evidence cases. Each used a fresh copy. No fault was injected into the live fabric. |

The 60 direct checks covered 12 directional HTTP identity reads, 12 ICMP payload checks, 12 host next-hop decisions, four first hops, four neighbor caches, four host-to-campus pings, four IOS-sourced return pings, two VTEP probes with DF, two IS-IS paths, two selected eBGP paths and two IOS return ECMP checks. A 1,472-byte payload test permitted fragmentation. The 1,550-byte DF checks exercised a chosen path. An installed route does not measure traffic distribution.

The original passing run had 38.3 seconds of skew and an 81.9-second window. After the member rollout, the two observations were 23.4 seconds apart in a 79.0-second evidence window. An authenticated Gateway request to each distinct identity took 2.31 seconds for the pair. Two earlier attempts returned 40 aligned checks but the oldest sample was 90.49 and 105.74 seconds old respectively. Both were excluded by the 90-second qualification limit and preserved privately. The grader rejected absent sources, mismatched identities and invalid time windows. It checked HTTP identity and actual ICMP responder, then required the relevant paired dependencies to agree. The chat client sent questions without a test identifier, expected answer or probe output. It checked the installation ID, local provenance and required values. For example, an HTTP question had to identify the bindings and segment and acknowledge that no request had been sent. Only the separate HTTP client could confirm the serving identity.

[The evidence grader](../../tests/nexus_edge/evidence.py) and [ordinary language checks](../../tests/nexus_edge/questions.py) live under tests. The source allowlist and image audits exclude builder data. An authenticated request for the former exercise route returned 404 on each switch. Neither dashboard contained exercise commands, data or links.

Earlier runs are retained. A management discovery link had been counted as transit, one capture stalled, and a high CPU reading prevented a clean replay baseline. The live CPU incident is reported above. During the later MCP checks a second brief console spike reached 97.49% on one leaf and then returned to 47%, 8.81% and 7.78%. The normal sample interval missed this short event. The incident journal did not receive it. Sampled monitoring cannot guarantee detection of every transient.

IPv6 BGP, LACP, HSRP, VRRP, BFD and PIM were excluded from paired totals. There was no configured vPC domain. The tested gateways used distributed anycast. See the [capability inventory](parity.md) for the platform-specific limits.

## Release checks · December 29

The standalone Nexus contracts passed in the clean environment prepared by `scripts/dev/run-contract-tests.py --suite nexus_edge --prepare`. The final direct Nexus run passed 179 tests. That count is included in the combined run below.

| Check | Result |
|---|---|
| Catalyst and Nexus together | 1,860 passed together after the member fix. The single skip requires ncclient to be absent. It passed separately without that library. |
| Federation | 60 passed across inventory, HUD inventory, authenticated channel baselines, TLS, dead-peer dampening and authorization. |
| Visualization | 78 JavaScript tests passed. The browser checks above used the installed assets on both switches. |
| Package | 18 kit checks passed after a documentation addition exercised the file allowlist. The added backend README stays outside the image. All 358 staged input files matched the tested build by content and mode. |
| Release | Seven preparation tests passed. The release metadata check accepted 2.2.8. Catalog generation, metadata and coverage passed for 131 components and 276 skills. Ruff F and E9 checks passed on the changed Nexus Python paths and shared chat adapter. |
| Editorial review | The operator guide, project README and release notes link to this evidence. In a private copy of the website the draft was excluded from content generation. A preview with only the copy enabled passed build, link, SEO, schema and Astro checks. Chrome verified the article at 1,510 and 390 CSS pixels. The LinkedIn and short drafts remain outside the product repository. |

The original run passed 1,847 tests and skipped seven Catalyst cases. The subsequent runs covered the form with jsdom, the VS Code profile with the extension build dependencies, the public-chat guard with the memory module on its import path, the lean pyATS 26.11 fake-device run, the missing-client branch in a separate environment without ncclient and two Catalyst checks against the existing locally extended NVD checkout. Those two checks refer to a local integration outside a clean source checkout. The Nexus CVE member uses the separately tested provider and the Cisco references. These reruns do not add duplicate passes to the combined count.

The website review used the separate local Network Quest public tree for the website's existing mounted links. The initial preview without that input reported missing game assets. The completed link check found zero unexpected broken internal links. Neither the website nor the social posts were published.

## Parent card scope and freshness

The following stages have different evidence. The earlier release observations above retain their original timestamps and limitations.

1. **Live fabric and device links.** At `cee6f117`, after private time synchronization and control-plane policy verification, both switches had zero open fabric incidents. Both authenticated named HTTPS paths opened their own dashboard. Each switch delivered six protocol checks and the correct hostname, release and link to the existing pinned parent. The Gateway matched the sender's version and revision for each sample. All 40 paired fabric comparisons aligned and the 60 direct path checks passed. Those checks do not assess security. A green card from this earlier generation was too broad.
2. **Live Gateway.** The updated web component identifies NX-OS and distinguishes two named links. A signed-out read and refresh both returned 401. The remaining ten supervised processes and the grants digest were unchanged. Both Nexus channels had already lost connectivity. The deployed model marked both cached six-check reports stale. Private Chrome rendering of the same inventory showed two stale badges at widths of 390 and 1440 pixels. A signed-in browser session on the Gateway was unavailable for this observation.
3. **Isolated release images.** The two inspected Linux images at `580062d1` passed a read-only handoff test using the Edge and peer service UIDs. Both earlier specialist reports produced 40 checks and yellow cards in offline Chrome. Both later reports with no specialist results showed unknown assessments. The four image readbacks and six browser views used captured evidence. No replay was inserted in a running agent or Gateway. The production HUD build passed, 857 HUD tests passed and one was skipped. The Nexus suite passed 276 Python tests and three renderer tests. The EOS suite passed 61. Catalyst passed 1,689 with six skips and four warnings.
4. **At this stage.** Switch access was lost before the 40-check kit could be installed. The outstanding acceptance required new member requests, a current signed publication per leaf, the corresponding parent receipt, a separately authenticated dashboard and verification that existing fabric and grant state were preserved. The earlier 40 paired comparisons concern the network and are a different test.

In the recorded specialist run the two leaves shared the same release. Each result contained seven Cisco advisory candidates and 18 associated NVD records. The release totals overlap. Genie and the local parser agreed on seven of nine comparisons before formatting diagnostics. NetBox returned no exact name match. Treat these as dated findings requiring review even when every member is reachable. No additional security probes or device remediation were performed.

### Specialist results in Overview, Viz and chat

Build `c2f399c8` carried the same typed classifications into the signed-in overview, Viz, local answers and bounded chat context. A cached security response keeps its provider time. NetBox uses `observed` for an interface count, so the inventory result takes its time from the switch sample. Repeating a task during its cooldown preserves the earlier result and age.

The kit inspector checked 373 source files, both image archives and a 59-file application update. In isolated containers without network access, the Edge user wrote the limited summary and the peer user read it through the read-only mount. The local and parent readings matched on all four roles in all four archived switch responses.

| Archived input | Fabric checks OK | OK out of 40 | Review | Unknown |
|---|---:|---:|---:|---:|
| First leaf with specialist results | 6 | 26 | 9 | 5 |
| Second leaf with specialist results | 6 | 25 | 9 | 6 |
| First leaf after the earlier app restart | 6 | 31 | 0 | 9 |
| Second leaf after the earlier app restart | 6 | 31 | 0 | 9 |

The earlier records included time, policy, interface counter and management read warnings alongside the four specialist findings. The later records had no current specialist results. They also lacked a sensor reading, two on-demand reads and recent events on two receivers. The nine unknowns precluded a green assessment. These are evaluations of dated inputs. The [live qualification](#live-parent-verification-on-december-31) followed on December 31.

Chrome rendered the saved responses at 390 and 1440 pixels with network traffic blocked. The overview and Viz showed four connected members with four review results. The links to security and member evidence worked. Both older switch publications displayed as stale on the Gateway model. All six parent views and eight leaf panels passed their focused error and accessibility checks.

Local results included 281 Nexus, 61 EOS, 1,689 Catalyst, 4 renderer, 78 Viz and 857 HUD tests passing in their respective runs. Catalyst skipped six tests and HUD skipped one. Both web builds and the release, catalog and registration checks passed. The Viz rebuild used the repository lockfile, including Three.js 0.188.0. Git whitespace checks passed on authored files. The generated dependency chunk retains whitespace in the library's shader source.

### Incident status in the paired view

The earlier peer report described open incidents with a colour. On both switches the indicator could turn green while the specialist results were unavailable. A renderer test and a chat test reproduced that ambiguity. Build `5d342291` displays a peer count, observation time, coverage and any critical condition in Overview and Agents. The local answer separates that report from the four specialist results. The existing peer inventory, task grants and refresh schedule are unchanged.

The builder checked four retained responses at 390 and 1440 pixels in isolated Chrome. All 16 Incident watch panels showed the peer count and its scope. Eight additional panels showed the original specialist results in Overview and Viz. The focused accessibility and browser checks passed. Expired, missing, incomplete and critical peer reports have separate tests. Both release images passed the isolated handoff again. The four 40-check outcomes in the table above were unchanged.

The updated tests passed 282 Nexus, 5 renderer, 61 EOS and 1,689 Catalyst cases. Catalyst recorded the same six skips and four warnings. All 100 recorded question checks passed, including 60 answers with explicit limits. The 100 separate offline fault cases were detected. This exercise used the original observations and made no new forwarding measurements.

### Advisory age and CISA coverage · December 31 UTC

Build `5c0d79e7` corrects two misleading signals. The provider previously timestamped a Cisco disk cache hit with the time of the new request. The browser also displayed a green verification badge for a successful NVD lookup. The corrected views label the lookup, show its age and preserve the need for a separate applicability review.

I checked the measured NX-OS release directly against Cisco and NVD, then compared its references with the [CISA catalog](https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json) and [official mirror](https://github.com/cisagov/kev-data). The two December 30 catalogs were byte-identical. They contained 1,882 entries. Zero of the 18 Cisco references appeared in that edition. Cisco returned the same seven candidates. The product lists did not explicitly identify the virtual 9300v. Neither the catalog comparison nor the product names settle applicability.

The packaged provider ran in a separate process against the original cache. Both isolated Linux images preserved an observation over seven minutes old. The Cisco and NVD results remained warnings. The CISA summary included only the date, 18 checked and zero listed. Re-evaluation past the retention limit returned unknown. The source archive contained 13 matching provider files. All 373 staged inputs, the two images and the 59-file incremental application bundle passed inspection.

The Nexus suite passed 318 tests. Six renderer tests and 61 EOS tests passed. The four archived reports retained the counts in the table above. All 100 question checks and the separate offline fault checks passed again. The new release and catalog checks passed with the documented legacy exceptions.

The Catalyst regression suite passed 1,690 cases with five skips and four warnings. Each skipped case passed separately. Two static checks read a private copy of the installed, locally modified NVD source. The other three ran with a real pyATS environment and fixture device, the memory module on its import path, and a separate environment without the optional NETCONF client, respectively. These checks add no live switch evidence.

These provider runs used public release data only. They did not publish heartbeats or renew either switch report. The Gateway then carried six checks per leaf. T040 was still open for the full switch-to-Gateway observation, including the updated provider and both authenticated device links.

### Independent pyATS health checks · December 31 UTC

Build `e9cac29f` ran seven AEtest sections against the same nine saved NX-OS command responses used by Genie. These are historical observations. The provider did not log in to a switch or execute new commands. The health verdict covers observed OSPF, IS-IS, EVPN, NVE and VNI states, plus CPU and memory usage at or below 90%.

| Saved sample | Observed CPU | Passed | Failed | Unknown |
|---|---:|---:|---:|---:|
| First leaf | 7.26% | 7 | 0 | 0 |
| Second leaf | 21.70% | 7 | 0 | 0 |
| Second leaf during a separate high CPU interval | 96.45% | 6 | 1 (CPU) | 0 |
| Control with the resource output withheld | — | 5 | 0 | 2 |

All three complete samples retained seven of nine parser matches. The native Genie parse missed two labelled MAC/IP rows and one forward-enabled SVI. Reformatting those fields for a diagnostic reparse explained the differences. The two warnings remained visible even when all seven health sections passed. The CPU failure remained visible despite equal parser coverage.

The packaged provider and member communicated over an isolated mutual TLS connection. A NetBox identity received HTTP 403 when it requested a pyATS check. The local and remote views, answers and parent summaries agreed on the outcomes. Chrome checked five sets of results at 390 and 1440 pixels, including Cisco and NVD warnings. A separate keyboard check on both leaves' saved dashboards preserved focus and scroll position across refresh. The focused accessibility and layout checks passed.

The updated suites passed 345 Nexus, seven renderer, 61 EOS and 1,690 Catalyst cases. Catalyst retained five skips and four warnings. The 100 saved question checks and 100 separate offline faults passed. The package contained 373 verified inputs, including the 13 provider files. Both Linux images and the 59-file application update passed inspection. At that stage T040 still required current reports from both leaves and a matching Gateway inventory.

## Acceptance map

| Spec 9001 criterion | Evidence | Remaining limit |
|---|---|---|
| SC-1 · On-box identity | Two Borders, eight machine members, two Edge applications, signed peer reads and two authenticated parent observations | Private management transport and full parser stay external |
| SC-2 · Operator workflows | [Capability inventory](parity.md), two-browser-width run, simultaneous login and real answers in chat and Canvas | Catalyst hardware functions and native application enrollment are separate |
| SC-3 · Live qualification | 40 reciprocal checks, 60 direct checks and 100 graded questions | The 60 answers that need independent measurements explicitly say so |
| SC-4 · Incident handling | 100 offline cases, two isolated agents and the observed live CPU incident | Automatic transport recovery only. No autonomous switch repair. |
| SC-5 · Feeds and change control | Ten source checks per leaf on December 30, earlier restored loopback and current change regression tests | Operator NETCONF and RESTCONF are on demand. Flow export uses software. The loopback test was limited to one leaf. |
| SC-6 · Delivery boundary | Source and image inspection, authenticated absence of the old route, shared regression suites and rolling deployment | Cold start required manual application restoration. Physical hardware remains untested. |
| SC-7 · Documentation | Project README, NexusClaw guide, release notes, article, LinkedIn and short post drafts | Publication is separate from review |

## Pull request checks

[PR #595](https://github.com/automateyournetwork/netclaw/pull/595) targets `main`. The first GitHub run for `1c2954dc` passed 64 of 69 checks, including both Edge suites, release metadata and the declaration checks. The builder compared each of the 15 failed test names with [the merged 2.2.7 PR](https://github.com/automateyournetwork/netclaw/pull/594). All 15 also failed there. The comparison establishes the baseline only. These are still failing checks.

| GitHub job | Existing failure in the first run |
|---|---|
| [FastMCP](https://github.com/automateyournetwork/netclaw/actions/runs/52648590318/job/162928090454) | Two temporary checkout cases lacked `scripts/install-source.py`. |
| [Convergence reads](https://github.com/automateyournetwork/netclaw/actions/runs/52648590318/job/162928090471) | The member fixture expected an Ollama setting. |
| [Setup installer](https://github.com/automateyournetwork/netclaw/actions/runs/52648590318/job/162928090853) | Four interpreter-selection fixtures found Python 3.14 on the runner. |
| [Unit](https://github.com/automateyournetwork/netclaw/actions/runs/52648590318/job/162928090918) | Five cases concerned a sandbox device key, registry count, generated environment, PSIRT environment declaration and the memory audit fixture. |
| [N2N](https://github.com/automateyournetwork/netclaw/actions/runs/52648590318/job/162928090806) | Two HA service fixtures lacked a host login policy. The standalone HA member closure had 232 files against a 200-file budget. |

The run at `3c9a6a5d` passed 66 of 71 checks. The same five jobs failed. The 15 failed test identifiers matched [the merged baseline](https://github.com/automateyournetwork/netclaw/pull/604/checks) exactly.

No unrelated checks were skipped, muted or reclassified to pass this PR. Inspect the [current checks](https://github.com/automateyournetwork/netclaw/pull/595/checks) for the latest head.

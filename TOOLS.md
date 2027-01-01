# TOOLS.md — Local Infrastructure Notes

## Edge on Nexus

Use the [NexusClaw guide](docs/nexusclaw/README.md) for the independently deployed NX-OS profile. Each switch has its own evidence, browser session, agent and optional Risk members. Read `edge_status` and `edge_posture` before describing a device. Compare two fresh, authenticated observations before using peer evidence. Inventory acknowledgements establish machine receipt only.

## Workflow Studio pilot

The [Studio HUD](docs/WORKFLOW-HUD.md) reads saved reports. A local Linux
OpenClaw owner can start the HUD server with `NETCLAW_STUDIO_EDITOR=1`
to enable the [visual editor](docs/WORKFLOW-EDITOR.md). This setting is
independent of the webchat plugin. Check history after a lost reply.

[Schedule management](docs/WORKFLOW-SCHEDULES-HUD.md) additionally requires
`NETCLAW_STUDIO_SCHEDULES=1`, the Studio plugin's run and scheduling permissions,
and local OpenClaw command cron. Review the exact saved version, engine,
scope and time before approval. Removing a schedule preserves the receipts.

The [operator guide](docs/WORKFLOW-STUDIO.md) covers the local chat runner,
managed pyATS inventory and IPv4 BGP reads, private per-installation state,
GAIT references and optional Swamp assertions. The native demo needs Python
and Git. No timer, device authorization or external service is enabled by default.

The [composer](docs/WORKFLOW-COMPOSER.md) supports versioned synthetic and read-only CML graphs.
The optional local `@calcuttin/netclaw` extension dispatches individual approved steps.

## Protected Foundry pilot

The [operator guide](docs/FOUNDRY-QUALIFICATION.md) covers reproducible Linux amd64 inputs, temporary credential mounts, verified TLS and per-user grants. A protected IOS XE binding needs an independently trusted host key and the exact CLI hostname. Keep a failed step with an unknown outcome in the audit record.

## Spec199 closed for the owner-approved Ohio scope — 2026-11-26

39/39 tasks complete; all five stages accepted and retired. Final nine-Border mesh passed27 named cells, original result/ACK verification, native recovery and late guard/quorum faults. All83 tracked final cloud resources/DNS and final local operation containers/networks are absent;23 private archives are verified. True AWS cross-region resilience remains deferred; AWS qualification is three distinct Ohio AZs. Azure/GCP retain three regions each.

Read `specs/199-aws-multicloud-ha/closure-20261126.md`. Authoritative ledger/evidence: `~/.local/share/netclaw/spec199-stage5-20261126-v1/`; zero open reservations, conservative allocationsUSD11.53 AWS/USD9.00 external plus protectedUSD5/USD1 reserves. Billing lag is explicit. The finite guard is unloaded. Never replay spent actions or restart retired guards. The owner authorized Spec199 source reconciliation, commit/push/merge, completed-branch retirement and a separate NET CLAW MULTI CLOUD writeup on 2026-11-26. See `specs/199-aws-multicloud-ha/integration-20261126.md`. Version/package publication remains held. Source integration is tracked in [PR #375](https://github.com/automateyournetwork/netclaw/pull/375). Preserve detached Spec20097fc1f1a, recordings, owner services and private evidence. Earlier199 checkpoints are historical and superseded.

Spec199 cleanup lesson: Azure Network Watcher ETags are mutable revisions. Verify the original creation chain, unchanged configuration and empty child inventories; retain Activity Log lag and lack of an atomic incarnation precondition. See the closure for the narrow repair.

Skills define *how* tools work. This file is for *your* specifics — the environment details that are unique to your deployment.

## Threat intelligence

Use the optional GreyNoise Community and threat intelligence MCP components for external IP and indicator reputation. [Configuration and provider keys](docs/THREAT-INTELLIGENCE.md)

## Network Devices

Devices are defined in `testbed/testbed.yaml`. Update that file with your SSH-accessible Cisco devices.

```
### Example Device Map
- R1 → 10.1.1.1, Core Router, IOS-XE 17.9
- R2 → 10.1.1.2, Distribution Router, IOS-XE 17.9
- SW1 → 10.1.2.1, Access Switch, IOS-XE 17.9
- SW2 → 10.1.2.2, Access Switch, IOS-XE 17.9
```

## Platform Credentials

Strict remote federation uses the selected installation's private
`N2N_ENDPOINT_REGISTRY`; members select `N2N_BORDER_REGISTRY_ID`. Only a Border
using optional ngrok loads `NGROK_AUTHTOKEN`, which is transport-only. Account API keys used for
inventory are separate operator credentials and are not inherited by the agent.
See [ngrok transport operations](specs/168-ngrok-transport-contract/deferred-docs/NGROK-TRANSPORT.md). Reserved addresses,
account limits, DNS ownership and certificate issuance must be verified for each
operator; repository examples confer no entitlement or access.
The installed ngrok3.36.1 config checker rejected `tcp://` upstream origins;
the renderer uses bare loopback host:port under reserved TCP endpoints. Validate
the rendered config with the actual installed agent before activation.
Spec168 account check on2026-11-01 at19:04:54 UTC succeeded using root `.env`
`NGROK_API_KEY`: complete inventory found zero reserved TCP addresses and one
existing ephemeral endpoint, unchanged. The owner confirmed the Free plan,
which does not support reserved TCP addresses. The owner subsequently selected
direct cloud TCP, so no paid ngrok plan is needed for this pilot. Optional ngrok
live qualification still needs suitable entitlement; API access alone does not
qualify transport. See [deployment choices](specs/168-ngrok-transport-contract/deferred-docs/DEPLOYMENT-TOPOLOGIES.md).
See the [live runbook](specs/168-ngrok-transport-contract/live-runbook.md).
Root `NGROK` is the separate agent authtoken (HTTP400/ERR_NGROK_206 when earlier
tested as an API key). An earlier `NGROK_*` name scan missed this exact spelling;
never infer credential absence from an assumed naming prefix. The credentials
list omits token values, so it did not establish that the two credentials belong
to the same account. No agent authentication or tunnel activation was performed.
Fresh local/GCP pilot preparation is in Spec168 `fresh-pilot.md`.

Spec168 current GCP pilot (2026-11-01): project netclaw-506315, Montréal VM
netclaw-r01-20261101, private10.168.0.2/public34.95.60.45. Twelve managed resources;
actual IP relocation/recovery and unchanged on-prem enrollment key verified.
Public full HUD: https://r01-gcp-montreal.lobsternet.automateyournetwork.com/
GoDaddy A/TTL600 and Let's Encrypt HTTPS live; Caddy renews from private persistent
state. Owner fully delegated R01 activation/DNS/HTTPS/relocation, then explicitly
requested full Chat/Canvas/RAG and own Anthropic Sonnet. Isolated pinned OpenClaw
supports Sonnet4.6;5.5 rejected its thinking format, preserved as a failed attempt.
On-prem member is a fresh Mac subnet-calculator, not the owner's pyATS claw.
External transport probe usesAS64519 (cloudAS64520); oldAS64521 is retired.
Browser Chat and actual member tool correlation, RAG indexing/cited retrieval and
Canvas answer all passed. R01 is40/40; details in Spec168 resume/verification.
HUD RAG helper calls are serialized; independent clients still require coordination.
All private state/process ownership/evidence: ~/.local/share/netclaw/spec168-direct-cloud-pivot-20261101/.
IAP remains for private administration. Users/SSO/RBAC remain R15–R17; stop afterR01.



Optional NetConverter settings belong to the selected installation: mode,
account reference, separate API key, private workspace and operator-installed
licensed executable. See [NetConverter operations](docs/NETCONVERTER.md).
Never infer account entitlement from signup, or a target image from a lab
template. Native relay reachability can differ from Python socket reachability;
verify the actual selected transport before declaring a device unavailable.
Keep private addressing and raw device observations in local session memory.

The managed pyATS launcher selects `<claw>/netclaw-changes` for the API/consumer
artifact boundary. It keeps upstream logs private and publishes process-bound
inventory receipts when listing devices. These receipts authorize no writes.

Credentials belong to the **selected installation's** private `.env`. The historical default is `~/.openclaw/.env`; a separate setup-owned OpenClaw or Hermes home has its own file. Verify the selected home and installation identity first. Never borrow another claw's credentials or put values in skill files, plans, reports or this document. [Separate-claw setup](docs/GETTING-STARTED-VSCODE.md) includes Spec155 Comms in source 1.13.0 / extension 1.3.0. Publishing these artifacts does not install or change any existing local runtime.

The source Comms installer distinguishes native conversation ingress, Twilio API
and voice tools, and Zoom meeting services. Use [Comms setup](docs/COMMS-SETUP.md)
for account preparation and exact owner placement. Installer discovery is inert;
configuration, authentication, transport and message delivery retain separate results.

```
### Batfish Configuration Analysis (reference only — actual values in .env)
- Batfish Host        → BATFISH_HOST (default: localhost)
- Batfish Port        → BATFISH_PORT (default: 9997)
- Batfish Network     → BATFISH_NETWORK (default: netclaw)
- Docker Container    → batfish/batfish (ports 9997, 9996)

### Connection Details (reference only — actual values in .env)
- pyATS Testbed       → PYATS_TESTBED_PATH
- NetBox              → NETBOX_URL, NETBOX_TOKEN
- ServiceNow          → SERVICENOW_INSTANCE_URL, SERVICENOW_USERNAME, SERVICENOW_PASSWORD
- Cisco APIC          → APIC_URL, APIC_USERNAME, APIC_PASSWORD
- Cisco ISE           → ISE_BASE, ISE_USERNAME, ISE_PASSWORD
- NVD API             → NVD_API_KEY
- F5 BIG-IP           → F5_IP_ADDRESS, F5_AUTH_STRING
- Catalyst Center     → CCC_HOST, CCC_USER, CCC_PWD
- Microsoft Graph     → AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET
- SuzieQ              → SUZIEQ_API_URL, SUZIEQ_API_KEY
- gNMI Telemetry      → GNMI_TARGETS (JSON), GNMI_TLS_CA_CERT, GNMI_TLS_CLIENT_CERT, GNMI_TLS_CLIENT_KEY
- Azure Network MCP   → AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET, AZURE_SUBSCRIPTION_ID
- Canvas/A2UI Viz     → No new credentials (uses existing MCP server connections)
- Chrome DevTools MCP  → No credentials, no env vars at all (config is CLI flags only; auth is via manual browser sign-in)
- Token Optimization  → ANTHROPIC_API_KEY (reused), NETCLAW_TOKEN_PRICING_OVERRIDE (optional)
- GitLab MCP          → GITLAB_PERSONAL_ACCESS_TOKEN, GITLAB_API_URL (default: gitlab.com)
- Jenkins MCP         → JENKINS_URL, JENKINS_AUTH_BASE64 (remote HTTP, Basic Auth)
- Auvik              → AUVIK_USERNAME, AUVIK_API_KEY, AUVIK_BASE_URL (optional)
- HaloPSA / HaloITSM  → HALO_BASE_URL, HALO_CLIENT_ID, HALO_CLIENT_SECRET, HALO_TENANT, HALO_SCOPE (OAuth2 client-credentials)
- Claroty xDome MCP   → CLAROTY_API_URL (default: https://api.medigate.io), CLAROTY_API_TOKEN, CLAROTY_VERIFY_SSL, CLAROTY_TIMEOUT, CLAROTY_RATE_LIMIT_PER_MIN (default: 2000)
- Twitter MCP         → TWITTER_API_KEY, TWITTER_API_SECRET, TWITTER_ACCESS_TOKEN, TWITTER_ACCESS_SECRET, TWITTER_HEARTBEAT_ENABLED (default: false)
- Cisco PSIRT MCP     → CISCO_CLIENT_ID, CISCO_CLIENT_SECRET (OAuth2 client-credentials via id.cisco.com), CISCO_PSIRT_CACHE_DIR, CISCO_PSIRT_CACHE_TTL_S (default 21600)
- Globalping MCP      → GLOBALPING_TOKEN (bearer, remote endpoint mcp.globalping.dev; 401 without it)
- Topolograph MCP     → TOPOLOGRAPH_API_TOKEN (bearer), TOPOLOGRAPH_MCP_URL (optional, overrides the default hosted endpoint); remote HTTP, read-only, 401 without the token
- NetAPI MCP          → none by default (keyless public endpoint); optional NETAPI_TOKEN (free NetAPI account token, account endpoint, set only via scripts/integrations/netapi-enable.sh account --token-stdin)
- NerdGram MCP        → NERDGRAM_TOKEN (bearer, created on the NerdGram host; read = 8 tools, read-write = 21), NERDGRAM_MCP_URL (optional, default http://127.0.0.1:8787/mcp); remote HTTP, 401 without the token
- Elastic Agent Builder → ELASTIC_KIBANA_URL, ELASTIC_SPACE (optional), ELASTIC_MCP_NAMESPACES (optional, default platform.core,observability), ELASTIC_API_KEY (ApiKey, read-only, feature_agentBuilder.read); all written by scripts/integrations/elastic-enable.sh; remote HTTP, 401/403 without a valid key
- Zoom RTMS MCP       → ZOOM_CLIENT_ID, ZOOM_CLIENT_SECRET, ZOOM_ACCOUNT_ID, ZOOM_RTMS_WEBHOOK_SECRET, N2N_ZOOM_CHANNEL_PORT, N2N_ZOOM_CHANNEL_SECRET (see docs/ZOOM-MEETING-INTELLIGENCE.md, spec 118)
```

## Convergence evidence

Optional `convergence-read-mcp`: `convergence_flow_summary`, `convergence_flow_evidence` and `convergence_vm_security` (advisory VM findings with coverage; review only, never a verdict). Fixed site/exporters, private viewer key and explicit enablement; see [connection guide](docs/CONVERGENCE.md). The OpenClaw `convergence` member supplies evidence to the Border for authorized correlation. No collection, case mutation or automated investigation.

## Detailed Per-Integration Notes

For **detailed infrastructure notes on specific MCP servers/skills** (GitLab, Chrome DevTools, Computer Use, Jenkins, Atlassian, Token Optimization, gNMI, Memory MCP, MemPalace, Twitter, UE5, Sketchfab, Claroty), read `TOOLS-REFERENCE.md`:
- Not auto-loaded — this file has a size budget, so the verbose per-integration reference material lives separately
- Load with: `read("~/.openclaw/workspace/TOOLS-REFERENCE.md")`
- Same pattern as `SOUL.md` deferring to `SOUL-SKILLS.md`/`SOUL-EXPERTISE.md` — read it when a task needs that level of detail, don't hold it in context otherwise

## Slack Integration

On an opted-in Itential Gateway, the bound operator can mention the bot with `run NetClaw Network Ops for <report subject>` or `NetClaw Network Ops status` in the original thread. The private plugin handles session starts and verified Work Center links. Never substitute an old session or decide a task from chat.

```
### Channels
- #netclaw-alerts     → P1/P2 critical alerts
- #netclaw-reports    → Scheduled health reports, audit results
- #netclaw-general    → General queries, P3/P4 notifications
- #incidents          → Active incident threads
```

## Microsoft Teams Integration

```
### Teams Channels (if using Microsoft Graph for Teams delivery)
- #netclaw-alerts     → P1/P2 critical alerts, CVE exposure
- #netclaw-reports    → Health reports, audit results, reconciliation
- #netclaw-changes    → Change request updates, completion notices
- #network-general    → P3/P4 notifications, topology updates

### SharePoint Sites
- Network Engineering → Topology diagrams, audit reports, config backups
```

## SSH Access

```
### Jump Hosts / Bastion
- (your bastion host, if applicable)

### Console Servers
- (your console server, if applicable)
```

## Site Information

```
### Sites
- Site-A → Primary data center
- Site-B → DR site
- Lab    → Non-production test environment (relaxed change control)
```

## Protected Border personal memory

R18 stores personal notes and their search data together in the owner’s approved workspace cohort. Retention comes from the shared `netclaw-federation/retention.json` policy (90 days by default, `scripts/retention-config.py`). The older HUD setting `memoryRetentionDays` remains a deprecated alias: if it disagrees with the file, the shorter value applies and `retention_conflict` is raised. Source chat, user exports and backups have separate retention. The [operator guide](specs/207-personal-memory/quickstart.md) covers expiry, recovery and the three clients.

R19 uses an explicitly designated team cohort, a local MiniLM encoder and an independently configured named authority. Review and search use current R17 grants. Installed NetBox and ISE profiles provide fresh evidence. [Team knowledge operator guide](specs/208-shared-knowledge/quickstart.md)


## Memory MCP Server (NetClaw Native)

10 MCP tools for hybrid persistent memory combining structured storage, semantic search, and entity graphs:
- **Facts**: `memory_record_fact`, `memory_get_facts`, `memory_invalidate`, `memory_timeline` — temporal key-value storage with automatic supersession
- **Semantic Search**: `memory_store_session`, `memory_recall` — ChromaDB + sentence-transformers for fuzzy session recall
- **Decisions**: `memory_record_decision`, `memory_get_decisions` — audit trail with context, rationale, and CR references
- **Graph Links**: `memory_link_entities`, `memory_query_graph` — entity relationships (peers_with, depends_on, connects_to)
- Transport: stdio, Python 3.11+, uvx package, fully offline
- Data: `~/.openclaw/memory/` (SQLite + ChromaDB)
- No credentials required

## RAG Knowledge Base MCP Server (NetClaw Native)

10 MCP tools for the offline, user-curated document knowledge base (separate from Memory — RAG holds what USERS upload, Memory holds NetClaw's own experience):
- `rag_ingest` — WHEN a document file on disk should be learned
- `rag_ingest_base64` — WHEN a Slack attachment should be learned (decode → ingest)
- `rag_ingest_url` — WHEN the user asks to ingest a web page (always preview crawl scope first)
- `rag_search` — WHEN a question concerns vendor procedures, customer standards, install steps, or ingested content (NEVER for live network state or past sessions)
- `rag_list` — WHEN the user asks what the knowledge base contains
- `rag_stats` — WHEN asked about corpus size/health or retrieval telemetry
- `rag_update_metadata` — WHEN a document's doc_type/title/version needs fixing
- `rag_delete` — WHEN the user asks to remove a document (confirm with the user first)
- `rag_reindex` — WHEN chunking/embedding config changed (confirm with the user first)
- `rag_snapshot` — ONLY when the user explicitly asks to store live output for later comparison (confirm scope; never automatic)
- Transport: stdio, Python 3.10+, fully offline (hybrid dense+BM25 retrieval, local reranker, cited results)
- Data: `~/.openclaw/rag/` (ChromaDB + SQLite + BM25 pickles + retained sources) — never touches `~/.openclaw/memory/`
- No credentials required

## N2N Federation MCP Server (NetClaw Native)

39 MCP tools proxying the local `bgp-daemon-v2` HTTP API for claw-to-claw federation over NCFED.

**Itential Gateway field note (Spec 222, 2026-12-21).** The running mesh reads
`/var/lib/netclaw/border/mesh.systemd.env` after the generated Border environment.
Use the installed `scripts/write-env.py` for a persistent `N2N_CERT_MODE=enforce`
setting. Check other external peers for TLS support before restarting only
`border-mesh`. Verify `n2n_posture.channel_security.mode`, member health and
the actual inventory build separately. Certificate enforcement and Risk mode
are independent.

If the inventory guard reports FR-007, identify the matching variable by name
without logging its value. On the tested Gateway, `NETCLAW_HUD_AUTH=itential`
matched a member skill name because the guard treats AUTH as sensitive.
Isolating that non-secret selector in the **mesh-only** override resolved the
collision. Keep the HUD's Itential sign-in setting in Compose and verify a
signed-out HUD API request still returns 401 with Itential sign-in required.
Keep all secret scans enabled. For a pinned outbound dial, compare the
listener's presented TLS public key and the dialer's `n2n/keys/self.crt`
public key using SHA-256 over DER SubjectPublicKeyInfo on a direct channel.

Observability / endpoint hygiene tool (feature 100 — see `specs/100-federation-log-observability/`):
- `n2n_forget_endpoint(peer, actor="operator")` — WHEN a peer's recorded dial endpoint is known-wrong (it moved, its tunnel rotated, or it will not return) and `n2n_health` shows repeated dial failures against it. A permanently-unreachable peer with a stale endpoint was the single largest source of federation log noise (23,366 lines in 7 days before this feature); clearing the endpoint stops it at the source. The peer stays federated and keeps trust material, chat setting and audit history — only the dial address is cleared, and it reconnects automatically the moment it re-registers by contacting this Border. A live channel is left running. Idempotent.
- Config (dead-peer log dampening, all optional): `N2N_RECONNECT_DAMPEN` (`0` = full bypass, restores per-attempt WARNING logging for diagnosis), `N2N_RECONNECT_DEAD_CEILING_S` (default `900`), `N2N_RECONNECT_DEAD_AFTER` (default `20`), `N2N_RECONNECT_ENDPOINT_STALE_S` (default `86400`), `N2N_RECONNECT_SUMMARY_INTERVAL_S` (default `300`), `N2N_RECONNECT_STABLE_AFTER_S` (default `120`)
- No new credentials.
 Replication-specific tools (feature 065, chroma-to-chroma vector replication — see `workspace/skills/n2n-federation/SKILL.md` for when/how to use them):
- `n2n_replicate` — WHEN the user wants a standing local copy of a consenting peer's RAG collection (not just a one-off answer — use `n2n_knowledge_query` for that). Returns a `task_id` immediately; does not block.
- `n2n_replicate_resync` — WHEN a previously replicated collection needs refreshing to match the source's current content (full replace, same async pattern)
- `n2n_replicate_delete` — WHEN the user wants a local replica removed entirely (distinct from revoking the grant, which only blocks *future* replication)
- Requires a `knowledge_replica` grant via `n2n_grant`, distinct from the `knowledge` (query-only) grant feature 064 uses
- Config: `N2N_REPLICATION_MAX_CHUNKS` (default `20000`) caps the size of a collection replication will transfer; `N2N_REPLICATION_BATCH_SIZE` (default `200`) sizes each page pulled from the source
- No new credentials — reuses existing NCFED peer identity/consent state

NetClaw Mobile edge-node tool (feature 066 — see `mobile/netclaw-mobile/README.md` and `specs/066-netclaw-mobile-ncfed-edge/`):
- `n2n_notify_phone(peer, content, kind="text")` — WHEN the operator or agent wants to explicitly push a message to an enrolled phone (`kind`: `text`/`voice`/`image`). Reachable identically from Slack, TUI, HUD, or agent reasoning. NEVER a blanket mirror — only content pushed through this tool ever reaches the phone. Falls back to a platform push notification automatically if the device is disconnected.
- Enrollment itself is operator-side, not an MCP tool: `netclaw risk token --edge [label]` renders a scannable QR (`scripts/netclaw`)
- Config: `N2N_EDGE_WS_PORT` (Border-only, the phone-facing WebSocket listener port); `FCM_SERVICE_ACCOUNT_JSON`/`APNS_KEY_PATH`/`APNS_KEY_ID`/`APNS_TEAM_ID`/`APNS_BUNDLE_ID`/`APNS_USE_SANDBOX` (optional — only needed for the disconnected-device push-notification fallback)
- No new credentials for the connected-phone path — reuses the same domain-verified/self-signed credential as eN2N/iN2N (feature 060)

NetClaw Mobile command channel (feature 067 — see `specs/067-ncfed-mobile-command-channel/`): **no new MCP tool**. A phone's typed/spoken/QR-triggered request reaches you as a real agent turn over the existing edge connection (`n2n/edge/ask`, wire-level only) — you answer it the same way you'd answer Slack/CLI, calling `n2n_route`/`n2n_delegate`/`n2n_invoke`/`n2n_chat` yourself if the question needs a member or a federated peer. Always state plainly whether you answered directly or are relaying a member's/peer's answer — the phone's conversation view has no other way to know. A phone request never carries elevated or reduced trust versus Slack/CLI/TUI.

NetClaw Mobile biometrics and capture (feature 068 — see `specs/068-ncfed-mobile-biometrics-capture/`): **no new MCP tool**, two slices:
- Biometric approval: your existing `notify_approval` hook (fired by the same tool/skill/delegation approval flow that already drives the CLI/HUD approval surface) now also pushes to every connected phone (`n2n/edge/message` with `content_type="approval"`, wire-level only); the phone's operator resolves it there with device biometrics before `resolve_approval` runs with `via="biometric"` — everything else about the approval (grant/deny semantics, audit trail) is unchanged.
- Capture: a phone can attach a photo/video/audio capture to its own `n2n/edge/ask` request (arrives to you as an ordinary multimodal ask). You can also request a capture FROM a phone via the existing `n2n_delegate`/capability-routing path — an edge node advertising `camera.capture`/`camera.record_video`/`audio.record` in its member scope is selected by the same `RiskRouter` matching used for any other member's capability; a capability the operator disabled in Settings is simply absent from that scope, never a special refusal case.

## MemPalace AI Memory

19 MCP tools for persistent, structured, local-only AI memory across sessions ([source](https://github.com/milla-jovovich/mempalace)):
- **Palace**: status, wings, rooms, taxonomy, search, duplicates, AAAK spec, add/delete drawers
- **Knowledge Graph**: entity query, add/invalidate temporal triples, timeline, stats
- **Navigation**: room traversal, cross-wing tunnels, graph stats
- **Agent Diary**: write/read specialist agent journals (AAAK-compressed)
- Transport: stdio, Python 3.9+, no credentials, fully offline
- `MEMPALACE_MCP_SCRIPT` → cloned repo `mcp_server.py`

## Twitter MCP Server (NetClaw Native)

16 MCP tools for Twitter/X integration — bidirectional (pay-as-you-go tier) via stdio transport:

**Posting Tools (9):**
- **Posting**: `twitter_post_tweet`, `twitter_post_thread`, `twitter_post_tweet_with_media`, `twitter_delete_tweet`
- **Rate Limits**: `twitter_get_rate_limits` — quota monitoring
- **Heartbeat**: `twitter_generate_heartbeat_content`, `twitter_post_heartbeat` — autonomous CCIE-persona tweets (opt-in)
- **Deduplication**: `twitter_check_duplicate`, `twitter_get_history` — 30-day memory-backed history

**Bidirectional Tools (7):**
- **Mentions**: `twitter_get_mentions` — fetch @mentions, `twitter_classify_mention` — categorize intent
- **Conversation**: `twitter_get_conversation` — thread context for context-aware replies
- **Reply**: `twitter_generate_reply` — CCIE-level draft, `twitter_reply_to_tweet` — post with human approval
- **Tracking**: `twitter_mark_processed` — prevent duplicate handling, `twitter_get_user_history` — interaction memory

- Content guardrails: IPv4/IPv6 sanitization (RFC 5737/3849), MAC/credential/hostname blocking
- Human approval required for all replies (Constitution Principle XIV)
- Spam detection: account age, follower ratio, username patterns, content patterns
- `TWITTER_API_KEY`, `TWITTER_API_SECRET`, `TWITTER_ACCESS_TOKEN`, `TWITTER_ACCESS_SECRET`
- `TWITTER_MENTION_POLL_INTERVAL` — polling frequency (default 300s)

## Unreal Engine 5.8 MCP Server

The Unreal Engine 5.8 MCP server is built into UE5.8+ and provides enterprise-grade 3D network topology visualization via HTTP transport. Tool names below are confirmed against a real running UE5 8.0 MCP server (not the originally-assumed names) — see `workspace/skills/ue5-network-viz/SKILL.md` for the full incident history behind these:

- **Tool Search Mode**: `list_toolsets`, `describe_toolset`, `call_tool` — meta-tools for discovering and executing UE5 tools. `call_tool` takes `toolset_name` (full path, e.g. `editor_toolset.toolsets.scene.SceneTools`) and `tool_name` as the **short** method name only (e.g. `add_to_scene_from_class`) — passing the fully-qualified `toolset.method` string as `tool_name` silently returns "Unknown tool" on some builds.
- **`editor_toolset.toolsets.scene.SceneTools`**: `add_to_scene_from_class`, `add_to_scene_from_asset`, `remove_from_scene`, `find_actors`, `load_level`, `get_current_level` — spawn/find/remove device and link actors
- **`editor_toolset.toolsets.actor.ActorTools`**: `set_actor_transform`, `set_label`, `add_tag`, `get_components` — position, label, and tag actors. `set_actor_transform` has been observed to reset omitted fields (e.g. location, when only scale is set) to `(0,0,0)` on some builds despite its own docs claiming otherwise — always pass location + rotation + scale together.
- **`editor_toolset.toolsets.object.ObjectTools`**: `set_properties`, `get_property` — set mesh/material properties on a spawned actor
- **`editor_toolset.toolsets.asset.AssetTools`**: `load_asset`, `find_assets`, `save_assets`, `create_folder` — load basic-shape meshes, manage `/Game/` folders
- **`editor_toolset.toolsets.programmatic.ProgrammaticToolset`**: `execute_tool_script` (`{"script": "<python>"}`) — run a script inside UE5's embedded Python in one MCP round trip instead of one call per actor. **Not universally available**: some UE5 8.0 builds' script sandbox forbids `import unreal` (only stdlib modules allowed), making this batch path unusable — the skill falls back to per-actor calls automatically when this happens. Still used for config/metrics panels and hierarchical zoom (045-ue5-digital-twin); everything else that used to depend on this (interface actors, labels, the legend, status/traffic/trap/incident/ping coloring, camera control) has since moved to the confirmed-real toolsets below, which are plain MCP calls unaffected by the script sandbox.
- **`editor_toolset.toolsets.material_instance.MaterialInstanceTools`**: `create(folder_path, asset_name, parent)`, `set_vector_parameter(instance, name, value)`, `set_scalar_parameter`, `list_parameters`, `set_parent`, `clear_parameters` — create/modify `MaterialInstanceConstant` assets. Confirmed live 2026-07-03: `/Engine/BasicShapes/BasicShapeMaterial` (the material this skill's own primitive meshes already use) exposes a `Color` vector parameter and a `Roughness` scalar — the confirmed-working, non-scripted way to recolor a spawned actor (`actors.apply_color_to_actor_ref()`).
- **`EditorToolset.EditorAppToolset`**: `SetCameraTransform`/`GetCameraTransform`, `FocusOnActors`, `CaptureViewport` (returns a base64 PNG directly), `GetVisibleActors`, `SelectActors`, `WorldPosToScreenCoords` — real, non-scripted viewport/camera control and screenshot capture. `CaptureViewport`'s `annotations` overlay config has the same "marked optional but actually required" schema quirk as elsewhere in this list — pass `captureTransform` and every `annotations` sub-field explicitly (`gridSpacing`/`gridExtent`/`gridHeight`/`maxLabelDistance`/`maxLabels` all `0`, plus a valid `classFilter`) to suppress the grid/label overlay.
- **`ObjectTools.set_properties`/`get_properties` on mesh/material properties (`staticMesh`, `overrideMaterials`) must target the actor's StaticMeshComponent, not the actor itself.** Confirmed live 2026-07-03: setting `staticMesh` on the actor reference silently no-ops (`get_properties` afterward still shows `"None"`); resolving the component first via `ActorTools.get_components` and targeting that works. This had been silently breaking mesh assignment since 044 shipped.
- **The base primitive meshes (`/Engine/BasicShapes/Cube.Cube`, `Sphere.Sphere`, `Cylinder.Cylinder`) are already 100cm (1m) per side/diameter at `scale=1.0`.** This codebase assumed 1cm and used `scale=100` for "1 meter" devices, actually producing 100-meter devices (confirmed via `ActorTools.get_actor_bounds`) — the root cause of most rendering-looks-wrong reports throughout 044/045. Any new mesh-scale constant should be verified against `get_actor_bounds()` on a live build before trusting a comment's stated intent.
- URL: `http://127.0.0.1:8000/mcp` (local-only, loopback). Endpoint only accepts POST — a bare `curl` GET correctly returns HTTP 405, that's the server confirming it's up.
- **045-ue5-digital-twin** extends the base topology renderer into an interactive digital twin: interface-level actors, live traffic/health/SNMP-trap-driven color state, ping/traceroute animation, on-demand config/metrics panels, PagerDuty incident correlation, historical playback, and NetBox/Infrahub-sourced hierarchical zoom — all orchestrated by `workspace/skills/ue5-network-viz/` reusing `snmptrap-mcp`, `gnmi-mcp`, PagerDuty, NetBox, and Infrahub's existing MCP integrations rather than adding new ones. See `workspace/skills/ue5-network-viz/SKILL.md`'s "Digital Twin Capabilities (045)" section for the full command reference.
- Requires: UE5.8+ with MCP plugin enabled (Edit > Plugins > "Unreal MCP")
- Auto-start or manually: `ModelContextProtocol.StartServer` in UE5 console
- `UE5_MCP_URL` → server endpoint (default: `http://127.0.0.1:8000/mcp`)
- Client note: some builds respond over a keep-alive `text/event-stream` even after the real answer has been sent — a client that waits for the full response body to complete (rather than reading the SSE stream line-by-line and stopping at the first complete JSON-RPC object) can hang for the full timeout on an answer that already arrived.

## Sketchfab MCP Server

The Sketchfab MCP server ([gregkop/sketchfab-mcp-server](https://github.com/gregkop/sketchfab-mcp-server), vendored at `mcp-servers/sketchfab-mcp-server/`) provides 3D model search/download for `workspace/skills/threejs-network-viz/`'s optional real-stencil mode (046-threejs-network-viz, User Story 5) — it is not used by any other skill.

- **Tools (3)**: `sketchfab-search` (query/tags/categories/downloadable/limit), `sketchfab-model-details` (full model metadata including license, given a model ID), `sketchfab-download` (format gltf/glb/usdz/source, given a model ID)
- Transport: stdio (Node.js), registered as `sketchfab-mcp` in `config/openclaw.json`
- Requires: `SKETCHFAB_API_KEY` (get one at https://sketchfab.com/settings/password → API Tokens); `SKETCHFAB_USERNAME` is reference/attribution only, not required by the API
- Install: `cd mcp-servers/sketchfab-mcp-server && npm install && npm run build` (produces `build/index.js`, the file `config/openclaw.json` points at)
- **Patched during 046's implementation**: the upstream server's `sketchfab-model-details` tool silently dropped the `license` field from its formatted text output, even though the real Sketchfab API returns it — confirmed live against `https://api.sketchfab.com/v3/models/{uid}`. Without it, `threejs-network-viz/assets.py` has no way to verify a candidate model is actually CC0-licensed before using it. Fixed in `mcp-servers/sketchfab-mcp-server/index.ts`'s `formatModelForDisplay()` (see the "NetClaw patch" comments) and rebuilt. **If this vendored server is ever re-cloned fresh from upstream, this patch must be reapplied and rebuilt before real-stencil mode's license verification will work.**
- Sketchfab's catalog is mixed-license — the `sketchfab-search` tool has no license filter parameter, so every candidate must be individually verified via `sketchfab-model-details` before download (never trust `downloadable: true` alone as a license signal). The real Sketchfab API's CC0 license record has `slug: "cc0"`, `uid: "7c23a1ba438d4306920229c12afcb5f9"` — confirmed live against `GET /v3/licenses`.
- Not every downloadable model has a ready-made glTF/GLB export — `sketchfab-download` silently substitutes a different format (source/gltf/usdz) when the requested `glb` isn't available for that specific model; callers must check the tool's response text for the exact "in glb format." success phrasing rather than assuming success means the requested format was honored.
- In practice, CC0-licensed models specific to network equipment are essentially nonexistent on Sketchfab — confirmed via live searches during development ("router", "server rack", "electronic box" all returned zero or irrelevant CC0 results). Procedural-shape fallback in `threejs-network-viz` is the expected common case, not a rare edge case.

## ComfyUI MCP Server

The ComfyUI MCP server ([shawnrushefsky/comfyui-mcp](https://github.com/shawnrushefsky/comfyui-mcp), cloned at install time — not vendored/committed — into `mcp-servers/comfyui-mcp/`) is the AI image-generation backend for `workspace/skills/comfyui-topology-viz/` (120-comfyui-topology-viz) — it is not used by any other skill.

- **Tools used (6 of 41)**: `get_status` (reachability), `list_models` (checkpoint discovery), `search_templates`/`get_template` (built-in text-to-image workflow selection), `run_workflow` (async submission), `get_task_result` (polling to a ComfyUI-reported terminal state). The full server exposes 41 tools across setup/templates/generation/composition/discovery/queue-management/memory/preferences categories; this skill deliberately uses only the discovery+template+async-submission path, not raw workflow-graph authorship.
- Transport: stdio (Node.js), registered as `comfyui-mcp` in `config/openclaw.json`
- Requires: `COMFYUI_URL` — the endpoint of a separately-running ComfyUI instance (this server does not install or manage ComfyUI itself). No API key of its own.
- Install: `cd mcp-servers/comfyui-mcp && npm install && npm run build` (produces `dist/index.js`, the file `config/openclaw.json` points at)
- **Real behavior found live during 120's implementation, not documented upstream**: if the configured `COMFYUI_URL` cannot be reached, `comfyui-mcp` does **not** report a failure — it silently falls back to port-scanning common local ports (`discoverySource: "port-scan"` in its `get_status` response) and connects to *whatever* ComfyUI it finds there instead, even for a completely non-routable configured host. `comfyui_client.py` in `comfyui-topology-viz` guards against this by comparing the response's `comfyuiUrl`/`discoverySource` against what was actually configured and treating a mismatch as unreachable — never trust `comfyuiConnected: true` alone as proof the *configured* endpoint was used.
- `list_models({"type": "checkpoints"})` returns `{"checkpoints": [...]}`; calling with `{"type": "all"}` instead **omits empty categories from the response entirely** (a `checkpoints` key won't even be present if none are installed) — always request the specific type you need rather than parsing `"all"`.
- `run_workflow`'s `workflow` parameter requires a full ComfyUI workflow JSON (API format) — it does not accept a bare text prompt. Use `search_templates(taskType="txt2img")` → `get_template(templateId, parameters={prompt, checkpoint, ...})` to get a populated workflow without authoring raw node graphs.
- `npm audit` on the built server reports 10 vulnerabilities (1 low, 2 moderate, 7 high) in transitive dependencies (`hono`, `path-to-regexp`, `qs`, `sharp`, `ws`) used for the server's own internal HTTP/media handling, not this skill's stdio-only usage — tracked non-blocking, same treatment as `sketchfab-mcp-server`'s own audit findings. Do not run `npm audit fix --force` without testing afterward — it force-upgrades `sharp` with a breaking change.

## topology-diagram-mcp / image-style-mcp (spec 121 federated topology viz)

Two new NetClaw-authored MCP servers, together spec 121's federated two-stage pipeline for
`comfyui-topology-viz` — same skill entry point as spec 120's `comfyui-mcp`-based path above, now
tried first when a live topology source is available, with spec 120's original path as the
automatic fallback (`generation_path` in the response says which was used). Neither server is
usable standalone; both run on the `johns-risk/viz` federation member, invoked from Border via
`n2n/tools/call` (never in-process on Border — FR-005). See
`specs/121-federated-topology-viz/research.md` for the full design.

- **`topology-diagram-mcp`** (Stage A): one tool, `render_structural(snapshot_id, devices, links)`
  → `{image_base64, format, positions, device_count}`. Deterministic — networkx (Kamada-Kawai
  layout) + Pillow (drawing), procedural per-role icon shapes (circle=router, port-ticked
  rect=switch, brick-hatched rect=firewall, diamond=load_balancer, monitor glyph=client). No
  diffusion model, no external CLI. The original design called for N2G → draw.io XML → the draw.io
  desktop CLI; that path doesn't work headlessly on this host (no `drawio` CLI anywhere, `graphviz`'s
  system package needs interactive `sudo` this environment doesn't have) — research.md R3a.
- **`image-style-mcp`** (Stage B): one tool, `style_image(image_base64, style_prompt,
  negative_prompt)` → `{styled_image_base64, format}`. Talks to ComfyUI **directly via REST**
  (`/prompt`, `/history/{id}`, `/view`, `/upload/image`) — not through `comfyui-mcp`'s task
  tracker, confirmed broken in spec 120 (see the ComfyUI MCP Server section above). Runs an
  image-edit workflow (Qwen-Image-Edit-2509 GGUF, `UnetLoaderGGUF` + `CLIPLoader` +
  `TextEncodeQwenImageEdit` + `ReferenceLatent`, `denoise≈0.5` — structure-preserving, never a
  fresh txt2img generation) so restyling can't drift the diagram's structure (FR-003). Model
  weights (Q4_K_M unet 13.1GB, fp8-scaled text encoder 9.4GB, VAE 254MB — verified real sizes at
  the HuggingFace source, Apache-2.0, ungated) live on the ComfyUI Windows host at
  `models/unet/`, `models/text_encoders/`, `models/vae/` respectively.
- **A real, previously-unexercised gap in the shared federation infrastructure had to be fixed to
  make internal `n2n/tools/call` work at all** — four separate issues in `bgp/federation/{service,
  invocation,authorization}.py` (missing dispatch entry, missing attestation elevation, eN2N-only
  channel resolution, eN2N-only `is_federated` gate). All additive/backward-compatible, live-verified
  end to end against the real `johns-risk/viz` member. See research.md R10 for the full account —
  this was the first working internal `n2n/tools/call` in NetClaw's history.

## worldlabs-marble-mcp (spec 122 fantastical topology viz)

One new NetClaw-authored MCP server, a thin fully stateless proxy to three World Labs Marble REST
endpoints, backing `workspace/skills/worldlabs-topology-viz/`. Unlike spec 121's pair above, this
runs standalone on Border — no federation member required. See
`specs/122-worldlabs-topology-viz/research.md` and `contracts/worldlabs-marble-mcp.md` for the full
design.

- **`generate_world(image_base64, text_prompt, display_name, user_confirmed, image_extension="png", model="marble-1.1")`**
  — the one credit-spending operation. Passes the reference PNG inline via Marble's
  `data_base64` image-reference source (no separate upload round trip — research.md R1). Requires
  `user_confirmed=true`; a missing/false value is rejected with `confirmation_required` before any
  request reaches World Labs (FR-016, research.md R8) — a code-level guard *in addition to* the
  conversational confirmation the skill also requires.
- **`check_generation_status(operation_id)`** — polls a started generation; a 404 maps to
  `not_found_or_expired` (operation records carry roughly a one-hour `expires_at`).
- **`get_world(world_id)`** — durable, no-cost fallback lookup for when an operation record has
  expired but the world it produced has not (research.md R4); a 404 here maps to `not_found`
  instead, since a world either exists or it doesn't.
- Every non-200 response is normalized into one of five categories (`authentication_failure`,
  `insufficient_credits`, `rate_limited`, `not_found_or_expired`/`not_found`, `generic_failure`) —
  never the raw provider error object, and the `WLT_API_KEY` value is read fresh from the
  environment on every call, never logged, never echoed in a result (FR-010).
- **Explicitly decorative, not authoritative**: every preview and generation result the skill
  produces carries a fixed statement (`topology_model.DECORATIVE_LABEL`) that the generated world
  is an artistic interpretation, not an accurate diagram — the real, structurally-correct diagram
  (from the existing, unmodified `topology-diagram-mcp/render_structural`) remains the source of
  truth. Confirmed generation attempts are recorded in the existing GAIT audit trail
  (`gait_record_turn`, Constitution Principle IV) — not a new store, and not optional (FR-015).
- **Real-world finding, not documented upstream**: a freshly-created, funded World Labs API key can
  return a bare HTTP 401 with no further detail — this was a platform-side propagation delay/issue,
  not a client-side mistake (verified by reproducing the exact documented quickstart request
  byte-for-byte and still getting 401, then confirming a newly-rotated key worked immediately).
  Don't assume a 401 from a just-created key means the key or the request is wrong.

## Claroty xDome MCP Server

The Claroty xDome MCP server provides 21 tools (15 read-only + 6 ITSM-gated writes) for OT / IoT / IoMT visibility via stdio transport:

- **Assets**: `list_devices`, `get_device_details`, `get_device_communication_map`
- **Alerts**: `list_alerts`, `get_alert_with_devices`
- **Vulnerabilities**: `list_vulnerabilities`, `get_vulnerable_devices`
- **Sites & sensors**: `list_sites`, `get_site`, `list_edge_locations`
- **Servers & OT activity**: `list_servers`, `get_server_interfaces`, `list_ot_activity_events`
- **Governance**: `get_audit_log`, `list_organization_zones`
- **Writes (ITSM-gated, CHG\d+ CR required)**: `acknowledge_alert`, `set_vulnerability_relevance`, `set_device_purdue_level`, `set_device_custom_attribute`, `label_alerts`, `assign_alerts`
- Default base URL `https://api.medigate.io`; Bearer token auth; sliding-window rate gate at 2000 req/min matches the xDome upstream cap; lab-mode bypass via `NETCLAW_LAB_MODE=true` (shared with gnmi-mcp).
- Edge sensor lifecycle, site CRUD, and organisation policy CRUD are deferred to a future spec — see `specs/035-claroty-mcp/research.md`.

## Notes

- Add whatever helps NetClaw do its job — device nicknames, maintenance windows, ISP circuit IDs, TAC case numbers, anything environment-specific.
- This file is yours. Skills are shared. Keeping them apart means you can update skills without losing your notes.

## Globalping External Checks (`globalping-mcp`, remote)

Outside-in measurement — the only vantage point NetClaw has **outside** its own administrative domain.
Official jsDelivr hosted MCP; no local server by design.

| Tool | Purpose |
|---|---|
| `ping` | Reachability and round-trip latency from chosen probes |
| `traceroute` | Path from a probe toward the target |
| `dns` | Resolution and propagation, per resolver |
| `mtr` | Per-hop loss and latency together |
| `http` | Application-layer reachability, status and timing |
| `limits` | Remaining budget and reset (free — costs nothing) |
| `locations` | Probe availability, before a narrow filter wastes units |

**Three ways to get nothing back, and they are not the same**: `no_probes_found` means **the measurement
never ran** (widen the filter — never report it as an outage); **0 of N successful** means the target
genuinely did not answer (a real finding); a private/internal target is **refused locally before any call**,
so internal addressing is never transmitted.

**Budget**: 500 probe-measurements/hour authenticated, 250/hour anonymous per IP, rolling. **Charged per
probe** — `limit: 20` spends 20 — so right-size `limit` rather than maximising it.

**Location syntax**: `+` is AND (`London+UK`, `Amazon+Germany`); an array for several places
(`["London","Frankfurt"]`); `world` for a global spread; `AS3320` for an ASN. A **comma inside one string
fails**, and **`AS13335` never returns probes** despite being the vendor's own schema example — Cloudflare
hosts none. Only ~1,390 of the internet's ASNs host a probe.

**Privacy note**: every tool requires a natural-language `context` field the vendor uses for intent
analytics. NetClaw sends a generic, task-shaped value with no customer name, internal hostname, ticket or
topology detail. `limits` output echoes a short token fragment — don't paste it into a public channel.

## Topolograph IGP Topology Analysis (`topolograph-mcp`, remote)

Link-state reasoning over the **whole area's LSDB** from a stored Topolograph snapshot — the layer
that sees the topology as a graph, not one device's routing table. Remote HTTP against the operator's
own Topolograph instance; no local server.

| Tool | Purpose |
|---|---|
| `get_all_graphs` | List stored snapshots (protocol/area/date filters) — get a `graph_time` |
| `get_graph_by_time` / `get_graph_status` | Full graph for a snapshot; completeness/health of it |
| `get_nodes` / `get_edges` | Routers (ABR/ASBR, IS-IS overload/attached flags) and adjacencies (MPLS-TE fields via `include=`) |
| `get_network_by_graph_time` / `get_lsps` | Prefixes in the graph; MPLS-TE LSP tunnels |
| `get_shortest_path` / `get_cspf_path` | SPF path (optionally accounting for autoroute tunnels); constrained-SPF feasibility |
| `get_edge_failure_reaction` | Whole-network impact of one or more link failures — simulation only |
| `get_network_events` / `get_adjacency_events` / `get_events_timeline` | Topology-change events, raw or grouped into waves |

**Read-only, enforced upstream**: the server runs `TOPOLOGRAPH_MCP_READ_ONLY=true`, so `upload_graph`
and the `*_lsp` mutation tools are not in `tools/list`. NetClaw scopes the surface further with
`defenseclaw tool allow topolograph-mcp <tool>` (the `get_*` tools) and blocks the rest.

**Snapshot, not the wire**: results describe a stored graph and, for `get_edge_failure_reaction` /
`get_cspf_path`, a prediction. Confirm on the device when the question is "is this true right now",
and always report how old the `graph_time` is.

## NetAPI Threat Check (`netapi-mcp`, remote, keyless, spec 217)

NetAPI's hosted MCP at `https://mcp.netapi.com/mcp/public` (Streamable HTTP, no account, no key). Skill:
`netapi-threat-check`. Guide: [docs/THREAT-INTELLIGENCE.md](docs/THREAT-INTELLIGENCE.md#netapi).

| Tool | Purpose |
|---|---|
| `check_compromised` | IP seen attacking NetAPI's honeypot sensors in the last 48 h (`listed_now`) or 30 days (`listed_ever`); domain in the malware/phishing feed |
| `search_new_domains` | Domains registered in the last 1-7 days containing a string (look-alikes) |
| `domain_rank` / `registrar_info` / `dns_provider_info` / `tld_stats` | Context for a domain |
| `top_websites` / `top_1m` / `list_zones` | Reference lists |
| `lookup_domain` / `lookup_ip` / `account_info` | Account endpoint only (optional token) |

**Limits** (anonymous, per client IP): 30 lookups a minute, 1,000 a day; `search_new_domains` 6 a minute,
50 a day. **Egress**: every indicator goes to NetAPI; private and reserved ranges are never sent.
**Token**: `printf '%s' "$TOKEN" | scripts/integrations/netapi-enable.sh account --token-stdin`; `scripts/integrations/netapi-enable.sh public`
to switch back; `scripts/integrations/netapi-enable.sh diagnose --live` sends only `initialize` and `tools/list`.
`get_download_url` is denied (`config/netapi-policy.json`). Data is CC BY 4.0: credit NetAPI.

## NerdGram Diagram Library (`nerdgram-mcp`, remote, spec 201)

The operator's own [NerdGram1337](https://github.com/NetworkNerd1337/nerdgram1337): Mermaid `.mmd`
network diagrams with a revision for every save. Remote HTTP at `NERDGRAM_MCP_URL` (default
`http://127.0.0.1:8787/mcp`); no local server. Skill: `nerdgram-diagrams`.

| Tool | Purpose |
|---|---|
| `nerdgram_list` / `nerdgram_search` / `nerdgram_get` / `nerdgram_export` | Browse, search and read diagrams (`get` returns the content hash) |
| `nerdgram_lint` / `nerdgram_render` | Check Mermaid; SVG text, or a PNG file written on the NerdGram host (30 renders a minute per token) |
| `nerdgram_history` / `nerdgram_diff` | Revisions and baselines; diff two revisions |
| `nerdgram_create` / `nerdgram_put` | New diagram; overwrite with `expectedHash` (read-write) |
| `nerdgram_generate` / `nerdgram_upsert` / `nerdgram_refresh` | Build or refresh from CDP, LLDP, `show ip route`, ARP/MAC, CSV, JSON or network JSON (read-write) |
| `nerdgram_mkdir` / `nerdgram_rename` / `nerdgram_move` / `nerdgram_duplicate` / `nerdgram_trash` | Organize; rename and move keep `click` links (read-write) |
| `nerdgram_replace_preview` / `nerdgram_replace_apply` / `nerdgram_baseline` | Bulk find and replace with preview hashes; named revisions (read-write) |

**Token-scoped**: every `/mcp` request needs `Authorization: Bearer ${NERDGRAM_TOKEN}`, also on
loopback (401 without it). The token is created on the NerdGram host
(`docker exec nerdgram1337 nerdgram token create --name netclaw --scope read`, or Settings > Tokens on
Node.js). `read` shows 8 tools, `read-write` 21. Scope further with
`defenseclaw tool allow nerdgram-mcp <tool>`; keep `nerdgram_trash` and `nerdgram_replace_apply`
blocked unless needed.

**Never a device**: NerdGram does not log in to anything. Neighbor and route data come from
`pyats-topology` or pasted output. `/mcp` is plain HTTP; a LAN endpoint needs the NerdGram-side
opt-in (`HOST=0.0.0.0`, or `NERDGRAM_ALLOWED_HOSTS` on Docker) and a trusted network.

## Topolograph BGP Topology Analysis (`topolograph-mcp`, remote)

Same server and credential as the IGP tools above — BGP speakers, sessions, route table, and
VRF/VPN inventory from Topolograph's BMP-fed BGP topology. **Requires Topolograph >= 2.69.1** and
`topolograph-mcp-server >= v1.3.0` — an older server lists these tools but every call 404s or
returns empty.

| Tool | Purpose |
|---|---|
| `list_bgp_graphs` / `get_bgp_graph` | List BGP epochs (BMP collection cycles) — get a `bgp_graph_time` |
| `list_bgp_nodes` / `list_bgp_sessions` | BGP speakers and peering sessions of an epoch (eBGP/iBGP, families, IGP relation) |
| `search_bgp_routes` | Route table search, whole-graph or scoped to one speaker's resolved RIB view |
| `get_bgp_node_route_summary` / `get_bgp_route_state` | Per-speaker route totals by RIB tag; point-in-time route state |
| `compare_bgp_routes` / `get_bgp_events_timeline` | Route diff between two instants; BGP session/route monitoring events |
| `list_bgp_bindings` / `get_bgp_binding` | Whether a BGP epoch's speakers match a stored IGP graph, and how confidently |
| `resolve_route` | End-to-end destination resolution across a BGP/VPN/MPLS handoff, not just IGP SPF |
| `get_vrf_inventory` / `list_vpn_routers` | VRF names/RDs/route-targets per router; VPN-PE candidates for `resolve_route` |

**Read-only, same enforcement as the IGP tools**: none of the 14 mutate; scoped client-side with
`defenseclaw tool allow topolograph-mcp <tool>`.

**Empty is not "no BGP data"**: every one of these tools silently returned empty on Topolograph
instances predating the v2.69.1/v2.69.2 auth fix (12 `/bgp-graph*` endpoints ran with no security
scheme, so a valid bearer token was never even checked). If every call comes back empty, confirm the
Topolograph version before concluding there is no BGP monitoring configured.

## Cisco PSIRT Advisories (`cisco-psirt-mcp`)

Answers whether a running Cisco version is affected by a published advisory. Read-only,
and it **never contacts a device** — versions come from `pyATS` or `multivendor-cli`.

| Tool | Purpose |
|---|---|
| `check_version` | Advisories for one `(ostype, version)` |
| `check_versions` | A fleet, de-duplicated by version first |
| `check_cve` | Cisco advisories covering a CVE id |
| `check_advisory` | One advisory by id |
| `list_recent` | Advisories by severity over a date range |
| `psirt_status` | Auth state, rate budget, cache stats, supported families |

**An empty result is not a clean bill of health.** `none_published` means Cisco published
nothing for that exact version; `normalisation_failed` and `api_error` mean the question
went unasked. Never report any of the three as "not vulnerable".

**Version format is per-family and the families contradict each other**: `iosxe` wants
`17.3.1` and rejects `17.3(1)`; `ios` wants `15.2(4)E` and rejects `15.2.4E`; `nxos` wants
`9.3(5)`; `asa`/`ftd`/`fmc` want dotted; `aci` wants the **switch image** version `15.2(3e)`,
not the APIC version. The server converts in whichever direction the family needs.

**Not available** (measured, not inferred): `iosxr` → 404, not an OSType on this API;
Bug/EoX/Case/Serial-to-Info → 403 under the API Console grant; CX Cloud → 504.

**Rate budget**: 5/sec and 30/min shared. Prefer `check_versions` over looping, and treat
`refresh: true` as an incident tool — it disables the 6-hour cache.

## Multivendor CLI Driver (`multivendor-cli-mcp`)

Reaches ~90 platform families no other NetClaw device server can — MikroTik, VyOS, SONiC,
Nokia SR Linux, Extreme, Huawei, Dell, Ubiquiti EdgeOS. Read-only by default.

| Tool | Purpose |
|---|---|
| `server_info` | Identity, read/write mode, modelled platforms |
| `check_command_policy` | Would this command pass? No device contacted |
| `list_devices` | Inventory with source attribution |
| `check_device_readiness` | Resolvable, authenticable, ours to act on? |
| `check_reachability` | Separates unreachable / auth_failed / platform_mismatch |
| `run_command` | Raw CLI, filtered server-side before connecting |
| `get_facts` | NAPALM normalized facts, one shape across vendors |
| `run_fleet` | Concurrent fan-out, per-device results |
| `apply_config` * | Gated write: routing → filter → CR → approval → baseline → verify → rollback |
| `check_change_request` * | ServiceNow CR authorisation lookup |

\* present only when `MULTIVENDOR_WRITE_ENABLED` is set.

**Routing**: Cisco → `pyATS`, Junos → `junos-mcp`, telemetry → `gnmi-mcp`. This server owns
everything else, plus cross-vendor normalized reads read-only. Writes are single-pathed per platform.

Dedicated virtualenv: `napalm`/`netmiko` resolve `cryptography` 49.x while the system carries 46.x,
which NCFED uses for X.509 issuance.

## Fortinet (`fortinet-mcp`, NetClaw-native)

**Spec 080 / roadmap R3.** Three planes, 21 tools, stdio, read-only by default.
Replaces an earlier `fortimanager-ops` skill that named `jmpijll/fortimanager-mcp` —
a server that was never vendored, registered, or installable.

| Plane | Appliance | Answers | Transport |
|---|---|---|---|
| `manager` | FortiManager | policy **intent** — ADOMs, packages, objects, revisions | JSON-RPC `/jsonrpc` |
| `device` | FortiGate | **observed state** — interfaces, routes, VPN, HA, VDOM | REST, bearer token |
| `analyzer` | FortiAnalyzer | **observed traffic** — logs, policy activity | JSON-RPC `/jsonrpc` |

FortiManager and FortiAnalyzer share one JSON-RPC client — same endpoint, same
envelope, different methods.

### Environment

`FORTINET_MCP_CMD` · `FORTIMANAGER_HOST` / `FORTIMANAGER_API_TOKEN` ·
`FORTIGATE_HOST` / `FORTIGATE_API_TOKEN` · `FORTIANALYZER_HOST` /
`FORTIANALYZER_API_TOKEN` · `FORTINET_VERIFY_SSL` (default `true`) ·
`FORTINET_ALLOW_WRITES` (default `false`)

Each plane is independently optional; an unconfigured plane is not consulted and
NetClaw says so rather than answering from another.

### Behaviour worth knowing

- Every response carries `plane` and `scope` **structurally** and is GAIT-audited —
  enforced at a chokepoint, so a new tool cannot omit either.
- **"No logs matched" is not "rule unused"** — returns `no_logs_in_window`, its own
  outcome.
- **VPN phase 1 and phase 2 are always separate fields.** Phase 1 up / phase 2 down
  is a specific fault, not "half up".
- `fgt_compare_with_manager` reports intent-vs-state divergence; `only_in_device`
  entries are candidate out-of-band changes.
- Writes need **two** gates: human approval **and** an approved ServiceNow CR.
  Neither substitutes for the other.

### Field notes (FortiOS 7.6.7, measured 2026-08-01)

- `monitor/system/interface` returns a **dict keyed by interface name**, not a list.
- An **unregistered** FortiGate returns 401 for every REST request regardless of
  token validity or trusthost. Check `License Status: Valid` before suspecting
  credentials.
- FortiOS **8.0.0 GA** has a web-GUI logout loop on the 1 vCPU trial profile
  (`VM resource exceeds license limit` → `httpsd` restart). SSH and REST unaffected;
  7.4/7.6 do not exhibit it.
- Evaluation licence caps: 1 vCPU, 2 GB RAM, 3 interfaces, 3 routes, 3 policies.

## BGP & Registry Intelligence (`bgp-intel-mcp`, NetClaw-native)

**Spec 081 / roadmap R9.** 10 tools, stdio, read-only, **no credentials**. The other half of the external
plane: R8's Globalping *measures* toward a target; this *looks up* ownership, routing legitimacy and peering.

| Source | Provides |
|---|---|
| `rpki-validator.ripe.net` | RPKI origin validation (primary — RFC 6811 vocabulary, returns VRPs) |
| `stat.ripe.net` | RPKI fallback, AS overview, announced prefixes, visibility |
| IANA bootstrap → RIR RDAP | Registry ownership, abuse contacts |
| `peeringdb.com` | IXPs, facilities, peering policy |
| `atlas.ripe.net` | Anchors, per-AS probe counts |

### The four RPKI states

| `state` | `reason` | Finding? | Meaning |
|---|---|---|---|
| `valid` | — | no | A ROA authorises this origin |
| `invalid` | `as` | **yes** | A ROA covers it; **a different AS** is authorised |
| `invalid` | `length` | **yes** | Correct AS; prefix more specific than `maxLength` |
| `not_found` | — | **no** | **No ROA exists.** The normal case for most of the internet |

`validation_unavailable` is a separate outcome — an unreachable validator is **not** `not_found`.

### Environment

`BGP_INTEL_MCP_CMD` · `BGP_INTEL_USER_AGENT` · `BGP_INTEL_MAX_RPS` (default 4) · `BGP_INTEL_AUDIT_LOG`

No API keys. Every source is public and unauthenticated.

### Behaviour worth knowing

- Every response carries `source` + `retrieved_at` and is GAIT-audited — enforced at a chokepoint.
- **`no_record` and `source_unavailable` are never conflated** — a dead API is not an empty registry.
- Registry data is **allocation, not routing**; PeeringDB is **self-reported**; visibility is **RIPE's
  collectors**, not global truth. Each is stated in the response `caveats`.
- **4 req/s per source, true sliding window, strictly serial.** Self-imposed — neither RIPEstat nor
  PeeringDB publishes rate-limit headers. Parallel fan-out prohibited, including inside `resource_report`.
- Private/reserved/bogon input is **refused locally with no outbound request** — a disclosure control.
- Manifest measured at **1,376 / 5,000 tokens**.

## Document Generation (`document-mcp`, NetClaw-native)

**Spec 082 / roadmap R18.** 6 tools, stdio, **no credentials**. Writes files; touches no device and no
ticket, so there is no approval gate here. This is the deliverable layer — every other NetClaw capability
produces findings, this turns a finding into something you can attach to a change record.

| Format | Tool | Built from |
|---|---|---|
| `.docx` | `docx_write` | Ordered blocks: heading, paragraph, figure, table, keyvalue, image, pagebreak |
| `.xlsx` | `xlsx_write` | Sheets of tagged rows, plus `failed_rows` for devices that could not be reached |
| `.pptx` | `pptx_write` | Slides: bullets, figure, image |
| `.pdf` | `pdf_inspect_form` / `pdf_fill_form` | An existing fillable form's **named** fields |
| — | `list_documents` | Finding something generated earlier |

### The one rule

**A document must never fabricate to fill a blank.** Tool output is ephemeral; a document is emailed, filed
and read months later by someone who was not there, and it carries the authority of its formatting. So every
value is one of three tagged shapes — `{"v":…, "src":…}`, `{"unavailable": reason}`, `{"failed": reason}` —
and a bare scalar or a value with no `src` is **refused**. There is no way to express "missing" as a blank.

### Environment

`DOCUMENT_MCP_CMD` · `DOCUMENT_OUTPUT_DIR` (default `workspace/output/document-mcp/`) ·
`DOCUMENT_MAX_ROWS` (50000) · `DOCUMENT_MAX_BLOCKS` (5000) · `DOCUMENT_MAX_SLIDES` (200) ·
`DOCUMENT_AUDIT_LOG`

No API keys. Nothing to rotate.

### Behaviour worth knowing

- **Provenance is visible, never hidden.** Source column per table row, per-figure parenthetical in prose, a
  visible source box on every slide, and a Sources section in every file. Word comments, document metadata
  and speaker notes are written *additively* but never count — they are collapsed by default, stripped on
  paste, and absent in print.
- **`python-docx` has no footnote API** (measured), so `.docx` attribution is inline. More visible than a
  footnote, not less.
- **openpyxl writes a leading `=` as a live formula.** Measured: `ws["A1"] = "=1+1"` produces
  `<c r="A1"><f>1+1</f>…`. Every string cell is forced to `inlineStr`, so a FortiGate interface description
  or a ServiceNow short-description cannot put executing content into an auditor's spreadsheet.
- **Admin and operational state must be separate columns.** A merged `status` column is refused — the
  distinction spec 080's completion established.
- **Failed devices are rows, not omissions.** A shorter spreadsheet reads as a smaller estate. The banner
  reports attempted / returned / failed.
- **Sources that disagree are both rendered** with their origins and a caveat. NetClaw does not pick a
  winner.
- **Office templates are refused, not ignored** — scratch-only, because a template's empty field is the
  strongest fabrication pressure in the feature. PDF forms are supported precisely because their fields are
  explicitly named and machine-readable.
- **A filled PDF carries no Sources section** — it is the customer's document. For that one format
  provenance lives in the response and the GAIT record. Stated rather than papered over.
- **Files are never overwritten.** `O_EXCL` create with a collision suffix, so a regenerated report cannot
  replace one already attached to a ticket. An unwritable output directory is a reported failure with no
  temp-directory fallback.
- **`ok` means complete.** Any gap forces `written_with_gaps`; a caller cannot report a gapped document as
  clean.
- Every call, **including refusals**, is GAIT-audited at the chokepoint.
- Manifest measured at **1,232 / 5,000 tokens**.

### Boundaries

`drawio-diagram` / `markmap-viz` / `uml-diagram` / `threejs-network-viz` produce **diagrams** — this
**embeds** them and never redraws. `rag-mcp` (feature 062) **reads** these formats for ingestion; this
**writes** them, sharing the same four libraries with identical bounds.
`servicenow-change-workflow` owns the CR lifecycle; this renders a document from one.
`slack-report-delivery` / `webex-report-delivery` **send** documents; this only writes them.

## Arista ANTA Validation (`anta-mcp`, NetClaw-authored over Apache-2.0 ANTA)

**Spec 098 / roadmap R25.** 4 tools, stdio, read-only, **own virtualenv**. Manifest measured
**1,272 / 5,000 tokens** for a **208-test** catalogue.

The assertion layer: every other source reads state, this one asserts on it.

| Tool | Purpose |
|---|---|
| `anta_list_tests(category, keyword)` | Search the 208-test catalogue — **contacts no device** |
| `anta_describe_test(test)` | One test's description and input schema — **contacts no device** |
| `anta_run_tests(host, tests\|category, inputs)` | Run tests against one EOS device |
| `anta_status()` | ANTA version, catalogue size, credential state |

### Five verdicts, never merged

`pass` / `fail` / **`not_applicable`** / `skipped` / `error`, counted separately.

**The reclassification that matters**: ANTA reports a test for an unconfigured feature as a
*failure*. Measured — `VerifyBGPPeerCount` on a device with no BGP returns
`"'show bgp summary vrf all' failed: BGP inactive"`. Counted naively that claims a BGP fault on a box
with no BGP. The server reclassifies to `not_applicable`, keeps the original message, and the rule is
deliberately narrow so a real failure is never hidden.

**No health percentage is emitted** — `passed/total` is meaningless with `not_applicable` and
`skipped` in the denominator. The helper raises rather than computing one.

### Its own venv, and not by preference

ANTA pulls **cryptography 50.0.0** while the system holds **46.0.5** with four unbounded dependents
(`Authlib`, `pygnmi`, `service-identity`, `sshsig`) including NetClaw's federation TLS stack. Measured
by dry-run *before* installing — spec 076's cryptography incident.

Credentials: `ANTA_USERNAME` / `ANTA_PASSWORD`, environment only. `ANTA_VERIFY_TLS` defaults to
`true` and is always disclosed in output as `tls_verified`.

## Elastic Agent Builder (`elastic-mcp`, official remote MCP in Kibana, spec 212)

Elastic's supported MCP path: `{KIBANA_URL}[/s/{space}]/api/agent_builder/mcp`, Streamable HTTP
(`"transport": "streamable-http"`), `Authorization: ApiKey ${ELASTIC_API_KEY}`. Registered at enable time
by `scripts/integrations/elastic-enable.sh` (enable|update|rotate|disable|status|diagnose|policy-check), not in
`config/openclaw.json`. Elastic 9.2+ (GA 9.3) or Serverless; on self-managed an **Enterprise license**
(trial works; basic returns 403 "Agent Builder APIs require an Enterprise license", measured on 9.6.0).
Default `?namespace=platform.core,observability` filter: 31 of 85 tools on 9.6.0.

| Tool (MCP name) | Purpose |
|---|---|
| `platform_core_list_indices` / `platform_core_get_index_mapping` | Discover indices and fields |
| `platform_core_execute_esql` | Bounded ES\|QL (primary evidence tool) |
| `platform_core_get_document_by_id` | One cited document |
| `platform_core_search` / `generate_esql` / `index_explorer` | Natural language; need an LLM connector in Kibana |
| `observability_get_logs` / `get_log_groups` / `get_log_change_points` / `run_log_rate_analysis` | Logs, recurring patterns, spikes |
| `observability_get_index_info` / `get_alerts` / `get_hosts` / `get_metric_change_points` | Fields, alerts, hosts, metric changes |

Over MCP the dotted Elastic IDs are listed with underscores (`platform.core.execute_esql` ->
`platform_core_execute_esql`). Policy `config/elastic-policy.json`: deny by default, 15 allowlisted, write
patterns and `readOnlyHint: false` always denied. Tool failures arrive as HTTP 200 with
`results[].type == "error"`. Skill: `elastic-observability`. Guide: `docs/ELASTIC.md`.

## Elasticsearch Logs (`elasticsearch-mcp`, adopted third-party Apache-2.0)

**Spec 096 / roadmap R12.** 5 tools, stdio via Docker, read-only. **Manifest measured 1,094 / 5,000
tokens.** NetClaw installs no cluster — this queries one the operator already runs (8.x/9.x).

| Tool | Purpose |
|---|---|
| `list_indices(index_pattern)` | Indices, status, document counts |
| `get_mappings(index)` | Field names and types — read before composing a query |
| `search(index, query_body)` | Query DSL retrieval (and aggregations) |
| `esql(query)` | ES-QL — counting, grouping, ranking |
| `get_shards()` | Shard allocation and health |

### The counting rule

Elasticsearch caps `hits.total` at 10,000 and marks it `relation: "gte"`. **This server discards the
qualifier**, printing a bare `Total results: 10000` that is indistinguishable from an exact count.
Measured against 10,075 documents: unguarded `search` said **10000**; `esql` and
`search` + `track_total_hits: true` both said **10075**. The error is unbounded — a million-document
index still reports 10,000.

Count with `esql` or `track_total_hits`. An unguarded `search` retrieves example documents only.

### Adopted, deprecated upstream, digest-pinned

Elastic deprecated this server in favour of Agent Builder's MCP endpoint, which is **Enterprise-tier on
self-managed** — so the supported path is paywalled and this one is not. Apache-2.0 and already
published, so it cannot be withdrawn. The image is pinned by digest
(`sha256:d57ea11d…eb003`) so a security-only update cannot change answers underneath the operator.

`ES_URL` resolves **inside the container**: a cluster on the host is `http://host.docker.internal:9200`,
never `localhost`. Credentials: `ES_API_KEY` (scope it `read` + `view_index_metadata`) or
`ES_USERNAME`/`ES_PASSWORD`.

## Zabbix SNMP-Poller NMS (`zabbix-mcp`, vendored third-party GPL-3.0)

**Spec 083 / roadmap R11.** 3 tools, stdio, read-only. **Manifest measured 589 / 5,000 tokens** — the
smallest surface NetClaw has added for an entire product category.

This is the **polled-history layer**. Everything else NetClaw sees arrives when something happens — syslog,
traps, flows. This is the only source that can answer *what was it doing*, *is this normal*, *how long has
it been down*.

| Tool | Purpose |
|---|---|
| `zabbix_api(method, params)` | Generic JSON-RPC passthrough |
| `zabbix_api_docs(method)` | Upstream method documentation |
| `zabbix_api_list(object)` | Available methods for an object |

### Adopted, not built — and it runs in its own venv

`mpeirone/zabbix-mcp-server`, pinned `0722f48`, **unmodified**, GPL-3.0 retained verbatim. NetClaw invokes it
over stdio as a separate program; that is not linkage.

**It requires fastmcp 3.x while five NetClaw servers pin `<3`** (`netbox-mcp-server`,
`CiscoFMC-MCP-server-community`, `Wikipedia_MCP`, `rag-mcp`, `ISE_MCP`). It therefore runs from a dedicated
virtualenv — the same reason `multivendor-cli-mcp` has one. **Do not "simplify" that away.**

### Environment

`ZABBIX_MCP_CMD` · `ZABBIX_URL` · `ZABBIX_TOKEN` · `VERIFY_SSL` · `READ_ONLY` (forced true) ·
`ZABBIX_API_BLACKLIST`

### Two traps that return an empty array and a success status

Both measured against live Zabbix 7.0.29. Both silent — no error, no warning.

1. **`history.get` defaults its value type to unsigned (3), and 84 of 121 stock items are float (0).** Ask
   with the default and you get `[]`. Always call `item.get` first and pass the item's real `value_type`.
   Types **cannot be mixed** in one call — measured: 4 items, 2 returned each way, zero overlap.
2. **Raw history ages out into hourly trends.** A question older than the history window returns nothing
   from `history.get`. `item.get` reports per-item `history` and `trends`; read them and route.

**Retention can also be switched off**: `history=0` means raw values are never stored; `trends=0` means no
aggregates. Measured on a stock install: 10 items with `trends=0`, 5 with both zero. That is a
*configuration fact*, not an absence.

### Behaviour worth knowing

- **Read-only is FORCED by NetClaw, not inherited.** The upstream library defaults it safe
  (`utils.py:29` → True) but the shipped launcher inverts it (`start_server.py:139` → False). A
  destructive-method deny-list is configured as a second layer and **holds even with read-only disabled** —
  verified.
- Read/write classification upstream is a **method-name prefix heuristic** (`get`, `version`, `check`,
  `export`), not a curated list. That is why the deny-list exists.
- **The two traps are enforced by the SKILLS, not by code.** This is a generic passthrough with no
  chokepoint — the first NetClaw integration where a core distinction is guidance-level. Deliberate, and
  recorded.
- **No per-call GAIT audit.** The upstream has no audit concept and there is no platform-level MCP audit.
  Acceptable only because this is strictly read-only — there is no operation to record.
- Auth is API-token/bearer. The in-request credential property still works on 7.0 but is **removed in 7.2+**.

### Boundaries

`snmptrap-mcp` **receives** traps; this **polls** and keeps history. `ipfix-mcp` is flows, not counters.
`prometheus`/`grafana` are pull-based stores for infrastructure you instrumented; this is the NMS for gear
you did not. `auvik`/`thousandeyes`/`datadog` are SaaS with their own agents. `pyats`/`multivendor-cli`/
`fortinet` read **current** device state; this answers **what it was over time**, and can answer for a
device that is unreachable right now.

## Kubernetes read-only (`k8s-mcp`, vendored third-party Apache-2.0)

**Spec 084 / roadmap R14.** 7 tools, stdio, strictly read-only. **Manifest measured 1,643 / 5,000 tokens.**

`kubeshark` sees packets inside a cluster; this reads the objects — pods, services, ingresses,
EndpointSlices and **NetworkPolicies**.

| Tool | Purpose |
|---|---|
| `resources_list` / `resources_get` | Any `apiVersion`+`kind` — NetworkPolicy, Service, Ingress, EndpointSlice, CRDs |
| `pods_list` / `pods_list_in_namespace` / `pods_get` | Workload inventory |
| `namespaces_list` | Establish which namespaces exist — needed to tell "no such namespace" from "empty" |
| `events_list` | The why behind a pod status |

### Adopted: `containers/kubernetes-mcp-server` v0.0.66

**Apache-2.0** (identical to NetClaw's) and a **statically linked Go binary** — zero runtime deps, so it
cannot collide with the `fastmcp<3` pins. Pinned and verified against a recorded SHA-256; not committed.

**The DEFAULT config is 21 tools / 5,716 tokens and busts the ceiling.** Trimming to `core` + 6
`disabled_tools` is what makes adoption possible.

### The trap, reproduced

Given a credential without cluster-wide list permission the server **does not error** — it rewrites the
query to one namespace and returns it plainly:

```
raw kubectl  →  Forbidden: cannot list networkpolicies at the cluster scope
this server  →  success, 1 policy        ← the cluster had 2
```

`resources.go:34-38` narrows on denial and **discards the permission error**, so an API blip looks the same
as a 403. Mitigated by a **mandated cluster-wide-read ServiceAccount** (makes the branch unreachable —
verified) plus a **skill preflight** (`can-i` before trusting any empty result).

### Behaviour worth knowing

- **No NetworkPolicy means all traffic is permitted.** Kubernetes is default-allow, so "no policies" is a
  finding, not a neutral observation.
- **An empty list has six causes**: insufficient permission · no such namespace · empty namespace ·
  selector matched nothing · CRD not installed · cluster unreachable. A typo'd selector returns HTTP 200
  with zero rows, identical to a genuine non-match — so the selector must be shown.
- **Secrets denied at two layers** — server `denied_resources` *and* the ServiceAccount RBAC.
- **The kubeconfig must be explicit and token-only.** A kubeconfig carrying a client certificate silently
  ignores the token. Every candidate otherwise defaults to the ambient `current-context`, possibly
  production.
- **No per-call GAIT audit.** `--log-file` exists but at level 4 logs lifecycle only — no tool calls.
- **Reachable is not permitted.** `kubeshark` shows traffic that flowed; this shows what is declared.

### Boundaries

`kubeshark-traffic` = observed traffic · `prometheus`/`grafana` = metrics ·
`containerlab`/`gns3`/`cml` = building labs · this = the declared object model, read-only.


## Cisco Catalyst Center, read-only (`catc-mcp`)

**Spec 087.** 10 tools, stdio, strictly read-only. **Manifest measured 1,821 / 5,000 tokens** — with all
**514 read-only operations** reachable.

Cisco released an official Catalyst Center MCP server whose default bundle measures **515 tools / 64,420
tokens — 12.9x the ceiling**. NetClaw adopts its **catalogue** (Apache-2.0, `release/2.3.7.11`), not its
runtime, and fronts it with 8 grouped dispatchers plus `catc_find` and `catc_describe_operation`.

| Tool | Use |
|---|---|
| `catc_find` | **Start here** — search all 514 operations locally. Names are generated, not guessable |
| `catc_describe_operation` | Parameter schema on demand |
| `catc_devices` `catc_sites` `catc_wireless` `catc_health` `catc_compliance` `catc_software` `catc_events` `catc_other` | `(operation, params)` |

### Why the catalogue and not the runtime

Avoids three upstream properties at once: **`fastmcp>=2.0.0` unbounded** (resolves 3.x against five servers
pinning `<3` — the third occurrence of the spec-083 hazard), **HTTP transport on port 7001** (every other
NetClaw MCP is stdio), and **a container** needed only to isolate the first. Dependencies here are `mcp` and
`httpx`.

### Behaviour worth knowing

- **An empty inventory is not an empty network.** Zero devices is a statement about the controller. Every
  response is stamped at a chokepoint with **which appliance answered** and **when** — because the two
  DevNet sandboxes share credentials and `sandboxdnac2` has zero devices while authenticating perfectly.
- **Zero counts carry the same caveat as empty lists.** A bare `0` reads even more like data; found by live
  testing.
- **`unreachable`, `auth_failed` and `empty` are three different facts.** Keeping them apart required a real
  fix — `httpx.HTTPStatusError` subclasses `httpx.HTTPError`, so a 401 initially surfaced as `unreachable`.
- **Read-only by curation**: only GET operations are catalogued and the single upstream POST is excluded, so
  it cannot be dispatched. Upstream states it enforces no read-only access; curation plus account RBAC are
  the two controls.
- **"Catalyst Center says unreachable" is not "the device is down"** — one controller's last poll.
- Upstream is **version-coupled**: the branch name is the appliance version, and `main` contains no code.

### Boundaries

`pyats`/`multivendor-cli` read the device (and win on disagreement) · `netbox`/`nautobot` hold intent, this
reports discovery · `devnet-catalyst-search` reads docs, this queries an appliance.

## Lantronix Percepxion + SLC, out-of-band console management (`percepxion-mcp-server`, `slc-mcp-server`)

**Spec 104.** Two external, actively co-developed Lantronix repos, not vendored, not registered in
`config/openclaw.json`, external/on-demand install (dedicated venv per server, see
`component_install_percepxion`/`component_install_slc` in `scripts/lib/install-steps.sh`). 38 tools
(Percepxion) and 37 tools (SLC). Routing rules in `workspace/skills/percepxion-oob/SKILL.md`; install,
registration and environment variables in its `references/setup.md` (spec 198).

| Server | Repository | Answers |
|---|---|---|
| `percepxion-mcp-server` | [Lantronix/percepxion-mcp-server](https://github.com/Lantronix/percepxion-mcp-server) | Fleet-wide, async — firmware compliance across many devices, bulk config push, security audit, CLI dispatch through the cloud (job group create, poll, then `get_cli_command_output` for text) |
| `slc-mcp-server` | [Lantronix/slc-mcp-server](https://github.com/Lantronix/slc-mcp-server) | One device, sync — direct port status, session management, CLI output with no polling, cellular status |

### Why two servers, not one

They're not redundant — the highest-value content is the routing rule between them. Percepxion has no
single-device sync path; slc-mcp-server has no fleet concept. A device reachable only through Percepxion's
cloud path has no direct-network alternative via slc-mcp-server, and vice versa for a device with no cloud
enrollment. The skill's "Two kinds of device" and "Which server answers" sections encode this as
tool-routing rules.

### Behaviour worth knowing

- **`get_job_group` never returns CLI command output text**, only job status and metadata. Once the job
  completes, `get_cli_command_output(job_group_id, device_id)` returns the device's output.
- **Percepxion's `organization_id` requirement is role-dependent.** Required for Project Admin sessions on
  job/telemetry/content/Smart-Group/audit calls; optional (auto-scoped) for Tenant Admin/Tenant User.
  Omitting it as a Project Admin raises an error naming the missing parameter.
- **"OOB device" and "managed device" are not the same identity space.** The OOB device is the Lantronix
  console server; the managed device is the router/switch/firewall cabled to its serial port. Confusing the
  two sends a command to the wrong hardware, not a soft error.
- Upstream, both servers pin `fastmcp<4`. The installer checks out the reviewed revision recorded in
  `config/fastmcp-external-patches.json`, patches it to the fleet FastMCP pins (spec 141) and installs it in
  a dedicated venv rather than the shared installer interpreter.
- **NetBox and Nautobot hold the console cabling.** With the Lantronix NetBox plugin or Nautobot SSoT app
  (or `lantronix.oob`'s NetBox playbook) keeping them current, the skill finds a device's console path from
  the source of truth and runs the console coverage gate before a change (W9 and W10 in
  `references/source-of-truth.md`). It reads both; the plugins write.

### Boundaries

`redfish-mcp` reads BMC/hardware health on a server chassis, this reads OOB console-server/managed-device
state — disjoint hardware classes · neither `pyats` nor `multivendor-cli` reaches a device through a serial
console port, this closes that gap when the primary network path is down.

## Jev Science Officer (spec125)

`jev-mcp` is an optional stdio service with `jev_status`, `jev_evaluate` and `jev_assessment`.
Hosted `TYPESAFE_API_KEY` (`JEV_API_KEY` alias), `JEV_ENABLED` opt-in, `JEV_BASE_URL` and
`JEV_MODEL`; custom `JEV_COMPATIBLE_API_KEY` must bind to `JEV_COMPATIBLE_KEY_ENDPOINT`; dedicated virtualenv. Operator setup: `python3 scripts/jev-settings.py setup`.
Daily $5 / originating task $0.25 caps persist in `JEV_DATA_DIR` (default `~/.openclaw/jev`).
Trusted task binding or conservative shared unscoped case; model cannot reset budget identity.
Dynamic questions only. Noul probability, Choice/Score confidence and Score rubric position
are distinct. Advisory service is visible separately from execution members. No write tools.
Private disclosure approval binds exact prepared request digest, destination and task;
credentials excluded. See [guide](docs/JEV-SCIENCE-OFFICER.md) for failure and consent workflow.

## Function-first HUD (spec127)

Same local Vite/Express runtime and ports. Dashboard `/`, full Adam canvas
`/canvas.html`, previous controls `/classic.html`, task-bound detail `/assessment.html`.
Browser-owned HUD task mappings: `~/.openclaw/hud-bindings`, private and expiring.
Detailed Jev reads require exact gateway transcript tool-result provenance; unsupported
wrappers remain unbound. Read-only Jev CLI flag `--read-task-id` fixes a reader's task
and disables evaluation. No new integration count or provider credential. See
[HUD guide](docs/HUD-FUNCTION-FIRST.md); runtime/browser/host acceptance limits remain
explicit in spec127 verification.


## Chat / Canvas / OpenClaw switch (spec130)

HUD root now defaults to in-memory standard Chat; Overview remains available. Scoped `/api/hud/session` + `/api/chat` with a separate hudThread; no shared global history. Chat retains draft/in-flight replies during navigation, reload clears its local view, New chat does not delete runtime history. Header Canvas retains the persistent iframe. Native OpenClaw uses validated controlUi port/basePath/TLS metadata from `/api/hud/runtime`, loopback-only, separate tab and native auth; no token projection. Forward gateway port as well for remote SSH use. OpenClaw blocks framing; do not strip its protections. No integration count changes.

## Proposed Canvas terminal workflows (draft spec132)

Browser SSH and optional context tools extend the existing Canvas, not a separate
desktop application. Read [PR scope](docs/NETCLAW-CANVAS-PR.md) and
[draft adoption plan](specs/131-canvas-terminal-workflows/plan.md) before deployment.
Testbed edits preserve existing structures; collection needs explicit read-only
consent. Genie uses a local Python runtime, not an AI JSON generator. Provider
adapters are bounded/opt-in; VMware and ExtraHop remain planned. No new MCP server
count or registration is claimed. The loopback API is not a multi-user RBAC service.
Direct adapter and Local/Lab policy adoption still require maintainer review.

## Equinix (spec132)

Official upstream: https://mcp.equinix.com/fabric (Fabric and Network Edge together).
Local policy: scripts/equinix-stdio.py; pinned mcp-remote@0.14.3 handles OAuth.
EQUINIX_ENABLED / EQUINIX_ALLOW_WRITES default false. Browser consent is separate.
EQUINIX_AUTH_DIR optionally sets private cache base; N2N_MEMBER_ID partitions it.
EQUINIX_SERVICENOW_URL, EQUINIX_SERVICENOW_USERNAME and
EQUINIX_SERVICENOW_PASSWORD are dedicated read-only verifier settings.
See docs/EQUINIX.md. Source integration tested offline; account OAuth still pending.
No native setup.exe source exists in this checkout; shared installer/setup covers WSL.


### FastMCP migration branch — 2026-10-04 (spec 141)

Branch `141-fastmcp-stateless-upgrade` uses FastMCP4.0.11/MCP2.3.0 for 35 owned servers and reviewed external upgrades. This supersedes historical FastMCP<3/MCP<2 advice for those migrated components only. No installed operator runtime or device was upgraded in this session. Source hashes, component bounds, fixture-only catalogs, rollback guidance and explicit unported upstream integrations are documented in `docs/FASTMCP-UPGRADE.md` and `specs/141-fastmcp-stateless-upgrade/verification.md`. Latest package constraints alone were insufficient: SDK1 imports, removed framework APIs and external transitive pins required migration. Preserve low-level SDK1 integrations in their isolated legacy runtimes.

## Asynchronous MCP Tasks

Optional Tasks support covers 298 tools across 35 integrations, led by 22 pyATS SSH/automation tools. Task-aware clients receive handles and poll; other clients retain foreground results. pyATS retains completed results in SQLite; the other enabled FastMCP integrations default to ephemeral memory. Approval, baseline and verification controls still apply. See [Tasks guide](docs/MCP-TASKS.md) for exact coverage, cancellation, storage and rollout limits.

## Tavus Pal exploration — 2026-10-09 (draft spec 144)

`TAVUS_API_KEY` is present in repository `.env`; authenticated GETs to Tavus faces, PALs and conversations succeeded. No conversation was created and no video minutes were used. This proves inventory access, not credit balance or creation entitlements. Proposed local HUD/MCP bridge and direct-connection alternatives are in `specs/144-tavus-netclaw-pal/`. No integration is installed. Private network data stays local; a hosted avatar receives whatever speech text is sent to it. Device inventory startup failed without a valid testbed environment, and the configured MemPalace script was missing during this session.

### Tavus Pal implementation — 2026-10-09

Branch `144-tavus-netclaw-pal` adds an optional HUD/MCP companion, setup scripts, a private budget ledger and local image picker. It targets only a separate all-tools-denied NetClaw agent. No live call, paid upgrade or custom face training has occurred. Runtime/provider activation and playback acceptance remain pending. See `docs/TAVUS-PAL.md`. Retrying pyATS with the configured testbed reached its parser but failed on the unsupported `connections.defaults.arguments` key; no current device evidence is available.

### Local Pal prototype — 2026-10-09

The same branch now adds John/Lobster GLBs generated with installed Blender 5.2.1,
shared existing Chat routing, desktop avatar-left/chat-right layout and camera
controls. Blender MCP exists in the repository config; no connected MCP tool was
exposed here and localhost:9876 was not listening, so asset authoring used isolated
Blender CLI. macOS local speech (`say` + `afconvert`) generated valid WAV in 1.38s
in the measured adapter probe. This Apple Silicon host has 48 GiB RAM; local
cloning/STT performance has not been benchmarked. `docs/john.png` is the requested
HEIC conversion; no portrait/voice was uploaded.

Gateway chat compatibility was disabled, causing the HUD's unavailable badge.
After confirming no sessions updated within five minutes, backed up config at
`~/.openclaw/backups/pal-local-20261009-133150.json`, enabled authenticated loopback
chat completions and restarted the existing gateway. HUD now reports online;
configured `anthropic/claude-sonnet-5` returned the exact synthetic test phrase
through authenticated `/api/chat` in 3.33s. No operational tool call was requested.
Local speech HTTP returned WAV 200. Browser automation blocked the local preview
(`ERR_BLOCKED_BY_CLIENT`); do not claim live browser visual/playback acceptance.

### Avatar runtime compatibility and polish — 2026-10-09

Installed OpenClaw 2026.7.1-2 rejects --expect-url, old models.list agentId/
includeDetails and chat.history maxBytes. HUD now pins loopback/auth via env,
uses models.list view=configured and history maxChars, and runs the CLI with
its own supported Node 24.19.0. Resolve the intended OpenClaw executable before
prefixing Node's directory: otherwise a sibling CLI can shadow owner wrappers.
The full UI-shaped chat request, model discovery and history reopen passed.
Current local API process was refreshed after the user received their answer;
15 models discovered. Local speech now supports 0.75–1.25× synthesis rate;
real 0.8×/1.2× notice WAV durations were 3.34/2.61 seconds.

The owner confirmed initial Avatar speech/animation works. Ten recorded polish
passes add reliable activation, cancellation, remembered settings, bounded
multi-clip reading, volume/speed, keyboard controls and graphics recovery.
Build passes; 358/359 HUD tests pass (remaining known 127.0.0.2 Mac fixture).
Qwen3-TTS Base via MLX Audio is the researched own-voice candidate, not installed
or benchmarked. Keep future recordings in ~/.openclaw/pal/voices, not the public
asset directory. Research/license sources are in spec144/research.md.

## Installer access and readiness (spec 147)

The twelve reported skill-only components now have native registrations (thirteen
servers because Draw.io and RFC are separate). `config/installer-access.json` and
`scripts/component-launch.py` bind both native access and recognized MCP_CALL skill
commands to the installed interpreter/source/transport. No new write permission is
granted. `logs/install/run-*/readiness.json` separates artifacts, registration,
discovery and unverified endpoint/agent operations. See [operator guidance](docs/INSTALLER-READINESS.md).

## Selected-runtime HUD

Use `./scripts/netclaw hud status` for observation and `./scripts/netclaw hud` for an owner-requested launch. Selection persists separately from credentials. Hermes uses the selected home, private stdio conversation bridge and pinned isolated companion; no OpenClaw credential/history fallback. The initial eligible tool is the reviewed IPv4 subnet calculator (/24 through /30). Native Windows Hermes requires Ubuntu on WSL2. See `docs/HERMES-HUD.md` for setup, exact versions and recovery. The eight private bridge tools must never be registered with an agent.

## Hermes federation qualification (spec149 / 1.8.0)

The selected Hermes Border/member uses a private protected NCFED companion;
OpenClaw remains the default when no runtime is selected. The initial receiver
profile qualifies only the installed read-only subnet tool/skill; peer chat is
conversation-only. HUD/mobile operator scope may delegate permitted subnet work,
but no remote card, model claim or prompt grants operator authority. Missing harness
metadata stays unknown. Preserve unknown/interrupted/cancellation-requested outcomes;
never replay uncertain work. Hermes mobile media attachments are unavailable;
voice-transcribed text and Siri voice origin are supported. Production Hermes
model-guard/confinement remains unavailable and fails closed. See
`docs/HERMES-FEDERATION.md` and spec149 verification before claiming broader support.


## VS Code experience (spec151, local source)

The extension uses theme-native cards, local decorative artwork and reported BGP-session 3D with a semantic list. New inventory/configuration routes stay in the existing HUD; there is no new MCP server or tool authority. Testbed forms/advanced YAML and YAML/JSON/CSV imports use masked secrets, revision-bound previews, private backups and explicit saves. The actual HUD testbed may differ from PYATS_TESTBED_PATH or be shared across installations; inventory edits revoke affected collector consent and never connect devices.

Per-MCP fields use keep/replace/clear with explicit shared-use review. Scoped setup reuses staged pyATS/GAIT installers, canonical OpenClaw registration and owned N2N restart after target review; unsupported lifecycle/Hermes registration stays guidance. Saved/installed/registered does not imply endpoint or agent execution. Private operation evidence lives in the selected home under netclaw-hud/setup; uncertain operations never replay. See extensions/netclaw-vscode/README.md and specs/151-extension-experience/verification.md. No package, push, live deployment or Marketplace publication is authorized for this spec.

Spec151 security amendment adds native host-bound DefenseClaw tool-rule/mode controls and OpenShell sandbox network-policy controls, with observed status/log snapshots, redacted before/after review, explicit weakening acknowledgment, private originals and verified/unknown outcomes. Shared security scope is separate from selected NetClaw identity. No lifecycle or live-environment changes are implied. Modern DefenseClaw connector/config-writer capabilities differ from historical `--source` examples; OpenShell global policy stays read-only and its CLI has no CAS write flag. See specs/151-extension-experience/research-security.md and the extension README. Mac contract-fixture acceptance is not live vendor enforcement qualification.

Owner subsequently authorized the Spec151 commit/push/PR/main-merge step on2026-10-11. The packaging, deployment and release/Marketplace publication hold remains.

### Spec152 WSL inspection — 2026-10-15

Native OpenClaw expands tilde workspace paths using `OPENCLAW_HOME`; that is a
user home, distinct from `OPENCLAW_STATE_DIR`. Preserve both during HUD discovery
and helper execution. Windows VS Code profile isolation alone did not isolate
remote extension file storage; verify the WSL host's actual global-storage path.
The inspected Border workspace contains regular SOUL/IDENTITY files and four
symlinked persona files, which the current management helper correctly refuses.
The installed systemd gateway environment file remains unqualified for lifecycle
controls. See specs/152-workspace-claw-controls/wsl-verification.md for evidence
and limits; no live configuration or service change was made.

## VS Code workspace and lifecycle controls (Spec152, local source)

The upper Connections panel exposes SOUL/AGENTS/IDENTITY/USER/TOOLS/HEARTBEAT.md through a native VS Code document provider. Only reviewed read/save/upload/overwrite is available; no delete/rename. OpenClaw resolves the bound agent’s native workspace and verifies agreement with HUD discovery; Hermes files reside in its selected home. The protected Hermes HUD engine intentionally does not load persona context. Saved content, service readiness and actual prompt consumption remain distinct.

Full selected-installation controls include verified owned gateway/engine, HUD/companion and configured federation. Offline management uses a persistent host binding and fixed local helper, private revision/ownership checks, backups and phase journals under `netclaw-hud/management`. Save & Restart requires verified saved bytes and revalidated service scope. Native services use exact user-manager actions; no broad PID/port/name cleanup. Unsupported ownership disables full control. No management tools or new authority are exposed to assistants.

Source preview and acceptance: `specs/152-workspace-claw-controls/verification.md`. The owner subsequently authorized packaging and feature-branch push for an isolated WSL preview connected to real NetClaw. See `specs/152-workspace-claw-controls/WSL-HANDOFF.md`. Merge, live deployment and Marketplace publication remain held.

Spec152 production authorization (2026-10-16) supersedes its prior holds. WSL corrected native OpenClaw home/tilde resolution; follow-up systemd discovery isolates explicit foreign installations and qualifies private literal gateway.systemd.env. Symlink files remain refused, and live WSL lifecycle was not exercised. See specs/152-workspace-claw-controls/release-verification.md.

## Dynamic pyATS testbeds (Spec160)

The managed pyATS server uses the revision pinned in `scripts/setup-pyats-runtime.py`.
It exposes the 44 upstream tools plus `netclaw_testbed_compose`. Select static
or dynamic per installation in either installer. Compose scoped read-only source MCP
output/export, review provenance/endpoints, validate with real pyATS and environment
credential references, then explicitly activate. No console-to-SSH inference, raw
source fetch/credential merge, silent fallback or inventory-based device authority.
All twelve requested lab/CMDB/SoT/assurance sources plus structured/REST exports have
contracts and synthetic tests; service access is separately qualified. ServiceNow
needs a verified CMDB reader/export, and lab console-only rows need management facts.

The registry lasts one owned MCP process. Use a persistent native client for device
operations or `scripts/pyats-testbed-session.py` for one-process preview/activate/list.
Separate MCP_CALL invocations cannot share dynamic state. HUD static inventory,
Terminal Intent and collector grants remain separate. See `docs/DYNAMIC-TESTBEDS.md`
and `specs/160-dynamic-pyats-testbeds/verification.md`. No owner device/source service
was contacted during synthetic qualification.


### Spec162 observed local lab and analysis — 2026-10-31

- Local CML192.168.2.125 authenticated asdeveloper;2.10.0+build13. Scoped certificate trust only; observedcertSHA25616e8c018cfd9e301406617d11ddabbafa221d397366f2170038709e34b61fcf9,CN/SANcml-controller. Privatecredential/tokenfilesoutsideGit; donotprint.
-12installedimagesincludeIOLXE17.18.02; noJunos.45nodedefinitionsarenot45images. ActivePersonalEVALobservedexpiry2027-01-22.8x86CPU4.10GBRAMtotal2.02GBfree atread;checkagainbeforeboot. ExistingorphanreporteddoNOTadopt/delete.
- Nativecurl/opensslreachLAN;PythonLANsocketErrno65doesnotprovehostdown. ExistingR1/R2SW1/SW2untouched.
- Run-ownedBatfishv2container netclaw-spec162-batfish-v2-20261031,loopback19997→9996,4CPUs4GiB. Firstnetclaw-spec162-batfish-20261031stoppedretained. ActualcurrentimageAPI9996;legacyexample9997wrongforit. Pinnedpybatfishrequiressetuptools<81. Threeprivateanalysis snapshots source/junos/reverse in network spec162-live-20261031.


## Spec162 rehearsal runtime update — 2026-10-31 (historical)
The owner-approved isolated minimal claw now runs OpenClaw 2026.7.1-2 and Claude
Sonnet 4.6. Its provider key was deliberately replaced from the repository
environment on owner instruction. Native discovery verifies NetConverter (8
tools), dynamic pyATS (35), Batfish (8) and GAIT (23); actual model tool execution
also succeeds. The original setup report remains partial, with separate private
repair receipts. CML HTTPS and MCP startup currently time out. Dynamic inventory
is inactive; image/bootstrap and live configuration acceptance remain unproven.
The staged pyATS replacement retains the prior runtime, and bound source remains
unchanged. Source 1.15.2 fixes runtime placement and the stale native pyATS pin.

### CML recheck — 2026-11-01 (earlier observation, superseded below)

Native HTTPS API reads work again with the existing private session. Fresh
inventory: two labs, six running nodes, 12 installed images, no Junos image and
about 1.95 GB free RAM. A temporary TLS adapter preserving upstream verification
and restricting writes enabled discovery of 51 CML tools. Fresh authentication
with the rehearsal's saved credentials fails with HTTP 403, confirmed directly
without the adapter. Discovery is not authenticated tool access. Credentials and
live registration remain unchanged; no lab or device was modified.

### Spec162 actual acceptance — 2026-11-01 (current)

Later authenticated CML access supersedes the earlier failure above. The enforced
license limit is five nodes. Owner-approved stop/start juggling completed twice;
R1/R2 returned to BOOTED with private configurations matching original baselines
except display timestamp/size metadata. Owned rehearsal nodes are stopped and
retained, and their Local/Lab write authorization is disabled. Exact identities,
management topology and private evidence locations are recorded in daily memory.

The real protected IOS-XE round-trip repeat passed OSPF FULL, reciprocal metric-11
routes, bidirectional 5/5 positive and 0/3 negative pings, with management preserved.
No Junos image or Junos appliance acceptance is established. The owner-requested
Mac Risk pass now completes native installation acceptance: simulated review input,
actual adapters/services/HUD and real Border/member authenticated discovery. The
original partial journal and failed Risk trial are retained, never rewritten.

Operational lessons: this IOL bootstrap rejects passwords over 25 characters;
legacy IOSv SSH negotiation can differ from current IOL. The owned target generates
a new RSA key on boot. Compare it with the exact-node authenticated CML console
public key before reconciling known_hosts; never disable host checks. OpenClaw
2026.7.1-2 closes STDIO between turns, so reviewed dynamic-inventory application
uses an explicitly started authenticated foreground pyATS session. See
`docs/DYNAMIC-TESTBEDS.md` and Spec162 verification for the supported boundaries.

Spec162 Risk lessons: native registration freezes environment aliases before Risk
materialization. Bind each selected local API port before registration (1.15.5).
Tool discovery alone does not establish working routing. NetConverter discover=false
skips upstream checks in a cold process; false flags mean unverified, not bad credentials.
Use typed capability arrays/counts instead of a model's manual arithmetic. The live
reference observed 75 operation paths, not the narrative's 70. See Spec162 verification.

### R02 local lab recheck — 2026-11-02

After the owner restored CML, authenticated inventory confirmed the original
four lab nodes booted. Exact-node console reads verified R1's management state
and public SSH key against the endpoint. Fresh protected qualification uses a
private, pinned known_hosts file and disables ambient SSH/global host trust.
Actual pyATS loading and generated Unicon SSH arguments were checked offline;
no R02 show-version execution is implied. Original inventories are unchanged.
Private evidence: `~/.local/share/netclaw/roadmap-r02-r05-20261102/r1-host-verification/`
and `live-qualification/`. CML account credentials must never substitute for
separate device credentials. Native `unicon.Unicon` resolves to its exported
class in `unicon.adapters.topology`; compare object identity, not module strings.

Later R02 acceptance on the same day independently captured and parsed R1's
`show version` through both protected OpenClaw and Hermes members: IOS-XE
17.18.2, one captured execution per successful operation. CML is at
192.168.2.125; saved device addresses are R1 .201, R2 .202, SW1 .211 and SW2 .212.
Only R1 was selected for R02 execution. The owner restored CML a second time
after an SSH timeout; exact-node interface/key verification matched the prior
pin. The earlier timed-out operation remains unknown and was never replayed.
Both original inventory hashes remain unchanged. Current acceptance evidence is
under `live-qualification/run-20261102T155125-625aeb/`; see Spec171 verification
for separate native, synthetic, restart and platform qualification claims.

Exact-command lesson: Unicon25.2 IOS-XE probes operating mode even with empty
init lists and MIT. The protected adapter now pins the qualified IOS-XE/IOL
dependency tree and uses its internal skip-discovery marker, disables learning
and reconnect, and requires initial enable state. Final full native transcripts
contain only the approved command. Do not generalize this policy to other
plugins or claim execute-call counts alone prove total device-command scope.

### R03 lab and source preparation — 2026-11-02

Fresh authenticated CML metadata and read-only device output corrected the saved
switch management addresses. Keep the exact addresses and raw transcripts in
`~/.local/share/netclaw/roadmap-r03-20261102/cml-readonly/`; original inventories
remain unchanged. R1 has authenticated console-to-SSH RSA proof. R2/SW1/SW2 use
preexisting owner known_hosts pins, strict SSH and authenticated CML exact-node
metadata; their historical pin establishment is unknown, not a console proof.
All three SSH sessions landed directly in the expected enable prompt and their
interface/key diagnostics passed. No configuration or lifecycle change occurred.
These diagnostics do not qualify the future four protected show-version reads.

Python sockets returned EHOSTUNREACH while native nc/curl/SSH and Node could reach
the same lab. Cause is unverified; do not infer a stopped CML host from that probe.
Fresh exact-node console-key API attempts for three nodes opened but yielded no
frames; retained failures must not be called successful. No terminal-server SSH
trust pin was present, so no untrusted controller SSH fallback was used.

R03 source is integrated and its combined protected/posture suite passes464 tests.
LinuxAMD64 public dependencies are verified offline, not deployed. Private review
packets retain exact resource hashes and unresolved actual billing/egress gates.
R01 is still running and unchanged; its proposed cost-control stop is not delegated.
No new R03 cloud resource, DNS record or protected provider operation exists yet.


### R03 actual qualification and retirement — 2026-11-03

This supersedes the November2 preparation status above. The fresh GCP Montréal
control-only Border and Mac OpenClaw/Sonnet member completed all four protected
show-version reads, signed results/ACKs and same-key recovery. Exactly four device
commands and eight provider calls; original inventories and R01 remain unchanged.
R1/R2/SW1/SW2 returned parsed IOS17.18.2. Scope and host-key provenance limits are
in specs/172-gcp-hybrid-border/verification.md.

The temporary R03 deployment is retired: all13 cloud resources, its DNS A record
and temporary OS Login key are absent; both local workers and12 owned containers/
4 networks are removed. Do not connect to or recreate the old R03 hostname/IP,
replay spent plans/enrollment, or restore old first-create state. Current private
identity/SQLite/audit preservation is under
`~/.local/share/netclaw/roadmap-r03-20261102/activation-20261103/final-preservation/`.
It contains secrets and is not an activation payload. R01 remains running under
its separate pilot authorization; R03 cleanup did not retire R01 or its costs.


### R04 NetBox member qualification — 2026-11-03

Actual cloud member qualification uses the existing NetBox skills and managed
original MCP source14ec2fe7, with singular `device`/`prefix` object types and v2
Bearer authentication for the owner-supplied public demo. Device1 and prefix1
were observed; no application version was established and no private CML inventory
was uploaded. The subnet MCP independently calculated192.0.2.0/26. Runtime scope:
Ubuntu24.04 AMD64/Python3.12, OpenClaw2026.7.1-2, DefenseClaw1.0.4,
Sonnet4.6, FastMCP4.0.11/MCP2.3.0. Source81b35fc9 fixes the native UDS relay's
fixed HTTP authority to localhost:80, as required by the actual SDK rebinding check.

Operational lessons: image checks must use the actual nonroot UID10001/default
entrypoint. A private build-context umask made a relay script root-only0600;
explicit COPY --chmod=0444 fixed packaging. Both original unknown attempts retain
their own approval/source/profile pins and zero provider/MCP calls; never replay
or relabel them successful. Three later approved workloads passed with exactly
three MCP calls, six guarded provider/native inference calls and signed results/ACKs.

Private archive exclusions must include exact known guard/shims/.token projections
as well as integration environment/capability files. Guard identity/correlation
keys are distinct private authority material, intentionally preserved and still
scanned for integration values. SQLite read-only integrity checks can touch/create
WAL/SHM metadata; validate private copies of DB+WAL+SHM and verify original inventory
unchanged. Do not use immutable SQLite mode to silently ignore committed WAL data.
Private R04 evidence is under ~/.local/share/netclaw/roadmap-r04-20261103/ and must
never be treated as a replayable activation payload. Final lifecycle status is in
specs/173-gcp-cloud-member/verification.md.

R04 retirement is complete: all24 owned cloud resources, DNS and temporary key
are removed, with zero owned residues in actual final inventories. The R01 pilot
remains running; its checked resources/state/DNS/HTTPS/budgets are preserved.
Do not use the retired R04 addresses or replay its spent plans and credentials.
OS Login import may identify a key by email while describe canonicalizes the same
account to a numeric path; verify both exact identities and every other key field
before removing only the owned fingerprint. R01 state also contains data, budget,
secret/IAM and account entries; validate its exact type set instead of assuming
all resources are Compute. Preserve explicit before-metadata coverage limits.

### R04a client qualification lessons — 2026-11-03

Protected owner GET status reads the Border ledger; use the explicit same-operation
reconcile action to fetch a ready member receipt and deliver ACK. Once acknowledged,
actual editor/native process restart recovers the same result with GETs only.
Never interpret a status wait as permission to prepare or approve again.

VS Code1.109.0 is required by the current extension; the installed1.108.0 was left
unchanged and a private supported editor was used. Complete immutable reviews need
a scrollable document followed by a compact native decision; the original large
modal overflowed the actual editor viewport before approval.

The native Mobile harness imports the production screen/client into a separate
bundle. `flutter test` removed its Documents report on exit; use the checked-in
host driver/reportData export and private0600 destination. Inject the one-use
private configuration after the actual app connects, not before installation.
The paired physical iPhone remained locked; iOS26.5 simulator execution does not
qualify physical hardware. Actual successful evidence and source hashes are under
~/.local/share/netclaw/roadmap-r04a-20261103/; final status is in Spec174 verification.


### R04a retained owner pilot — November 4 correction

The owner's regular VS Code is now1.109.0; the old1.108.0 app and user data are
privately backed up. The corrected private NetClaw1.5.0 VSIX6180d9f8 is installed.
Use Add Connection → Local / Cloud → Cloud → Name → URL; the current cloud pilot
needs no login/ticket/session/installation-ID prompt. HTTPS discovery pins the
installation automatically. Selecting the active profile opens its view without
clearing/reconnecting. Actual final native verification is recorded in Spec174;
do not infer it from installation alone. Native AX cannot operate the editor
behind macOS loginwindow; ask the owner to unlock normally, never for a password.

Retained URL: https://r01-gcp-montreal.lobsternet.automateyournetwork.com
Border installation:b164621c-a94e-4c28-a087-d9c9dabcce21, dedicated UID10010/native
systemd source7f7df355 on existing Montréal VM7647370903424740100. Explicit private
open-lab access, no user sessions; origin/Host/installation/read-scope checks and
private member mutual TLS remain. Public owner/session404, catalog200withoutcookie.
Existing Caddy unmatchedHost is200empty; protected backend wrongHost403.

Fresh Mac member:c1b06ef1-bfab-40ed-87b9-3da65870ee0a, dedicated LaunchAgent
com.netclaw.r04a-owner-member, outbound federation/no TCP listener. Existing
NetBox skill/MCP and Sonnet4.6 support only device1/prefix1 read profiles. Keep
Mac awake/loggedin/online and Docker running. No OSreboot/login/Dockerautostart or
cross-client concurrency qualification. VM/member retain December1stop; disk/IP
charges can remain. Original R01 home/archive remains; legacyapps disabled.
Never replay oldpilot IaC or spent enrollment/approvals over retained authority.

Known faileddevice1operation5004c921-82d8-414d-ac70-a13b5b2a340b made1provider,
1MCP and1NetBoxGET403. Its original artifacts/attempt are retained. Narrow native
401/403 recovery requires full matching evidence/stoppedworkers and signs FAILED
without rerunning an effect; genuine unknown stays blocked. Ownerreplacementkey
is private and supersedes unuseddiagnosticfallback. Never print eithercredential.

Darwin cross-parent rename of0555 source directory can failEACCES even when parent
is writable. Exact private fixture proved temporary owner-write on that directory
allows move; restore0555. Use a reviewed completion-only claim after exact partial
state, never rerun original apply or restore a historical database over authority.

Existing Mobile QR requires cloud HUD issuer, trustedWSS and protectedoperation
integration, proposedR04b. The existing scanner/devicekey is preserved. No userauth
belongs in this correction; QR device enrollment is distinct from laterSSO/RBAC.
See specs/174-cloud-client-integration/owner-delivery.md and verification.md.


### R04b native enrollment qualification — 2026-11-05

The retained Montréal owner pilot now advertises mobile enrollment over trusted
HTTPS443 and exact WSS `/mobile/ws`. The protected edge listener is confined to
127.0.0.1:13007 behind the existing Caddy service. Installation remains
`b164621c-a94e-4c28-a087-d9c9dabcce21`; existing December1 lifetime and authority
remain. Exact deployment and preservation evidence is in
`specs/175-cloud-mobile-enrollment/deployment.md` and verification.md. Do not replay
the spent update claims or restore archived authority databases.

Actual HUD and native VS Code1.145.0 local/cloud QR paths passed with the owned
iOS26.5 iPhone17 Pro simulator. Simulator QR decoding uses a test-only native CPU
decoder and Keychain P256; physical camera/SecureEnclave are not qualified. The
private Spec175 VSIX is installed as1.6.0, with existing settings/profiles and
other extensions preserved. Its exact installed artifact was exercised in an
owned editor with a clone of the existing cloud profile. The original normal
window was not controlled because macOS accessibility is unavailable; no
permissions were changed. Owner entrypoint: select GCP Border · Montréal, open
Mobile & edge, choose Generate QR code. No Marketplace publication occurred.

The Nov4 owner-staged NetBox demo credential now returns403 on the exact prefix1
read. It is byte-identical to the baseline; demo documentation says nightly reset
at04:00UTC. Reset invalidation is consistent with the timing, not proven from the
bounded403 receipt alone. The failed native operation and signed result/ACK are
retained; never replay it. A current authorized read-only token is needed for a
separate successful data-read check. Do not create or widen an external token
under the existing read-only workload scope. R05 remains stopped.


### R04b acceptance and scoped release authorization — 2026-11-05

The owner supplied a replacement private read-only credential and then explicitly
requested packaging, commit/PR/merge, a source patch release, VS Code publication,
changed Mobile app release, release notes, a safe QR screenshot, a short maintainer
note, a draft in sibling modern_website, and return to main. This accepts the
completed R04b scope and supersedes prior publication/version holds for Mobile QR
enrollment only. Source1.18.6, extension1.6.1 and Mobile1.0.4+7 are selected; actual
publication outcomes belong in Spec175 release-verification.md. Website deployment
and external announcements are not requested. Broader cloud rollout remains held.

The separately reviewed new native operation9902abf3 succeeded with a signed
NetBox prefix10.112.0.0/15 result and durable ACK. Cold launch and actual background/
resume preserved the same key/reference/result with no repeated effects: exactly
2 provider calls,2 inferences,1 native MCP call,1 HTTP request and1 attempt. The
three historical operations, including the earlier403, remain unchanged. Private
success-verification-20261105 evidence is separate from the failed-operation trail.

Root independently reviewed cleanup packet2bb60849 after a verified411-file
export; only the new operation's3stopped containers and1empty internal network
were removed. Baseline101containers/50networks, all4operation rows and source
evidence are preserved. The owned simulator is shut down with profiles retained.
The usable pilot/member keep their existing December1scope. Full stop before R05
remains explicit; neither release nor acceptance starts another spec.


### R05 source inspection lessons — 2026-11-05

The local ignored `mcp-servers/subnet-calculator-mcp` clone at
`5178da6f83ebd894fa7331a62e1087ec9550751b` exposes only IPv4, despite the skill
listing IPv6. Its preview comprehension scans the whole network, `list(network)`
materializes it repeatedly, neighbor arithmetic can overflow, and `/31,/32`
host accounting uses N−2. Do not broaden protected inputs or infer IPv6 readiness
from skill prose. Spec176 T006 requires corrected source/patch provenance and
actual native MCP tests. Existing narrow R04 history is preserved; no source or
runtime in that ignored clone was changed during planning.

Thermidor's final working Spec004 solution lives in sibling `thermidor/`:
Ollama0.40.11/Qwen3:0.6b Q4_K_M, calculator-v4, trusted reasoning_effort=none,
compact single-text MCP output, swap-disabled1536MiB agent/2048MiB model,
local2CPU60s/30s-retention and cloud1CPU120s/120s-retention,180s tasks. Its durable
provider latch is runner-wide: new operation IDs cannot evade unknown state.
Reference bytes/tests and historical limits are in Spec176 research/manifest.

GAIT works through `/Users/john.capobianco/gait_mcp/venv/bin/python` with
`scripts/gait-stdio.py`; the default Python missing gait does not prove GAIT is
unavailable. Create then explicitly checkout the session branch. Startup pyATS
HTTP runtime and MemPalace source remained unavailable in this source-only session.

### R05 local qualification preparation (2026-11-05)

NetClaw Spec176 uses existing iN2N and fresh Ollama members, no Tailscale or
Thermidor runtime. Host UID observed503. Docker29.9.2 internal bridges do not
publish requested host ports; use the qualified private guard path. Official
Ollama0.40.11 CPU extraction needs glibc2.38; the final reference's pinned Trixie
base starts successfully, while Bookworm failed before inference. Actual model
operations/client/cloud acceptance remain open in Spec176 verification.


### R05 actual member findings (2026-11-05)

Intended ARM64 IPv4 and AMD64 IPv6 NetClaw/Ollama members completed a combined
browser request over existing strict iN2N, with two model calls and one native
MCP each, signed results and durable ACKs. Exact native calculator facts are
authoritative:192.0.2.0/26 has64total/62usable; the small model's64usable prose
is retained explicitly unverified. Both actual model cgroups enforce2GiB/no swap;
noOOM and eventual unload observed. The Mac's existing host loopback Ollama
PID1460 is unrelated to the isolated R05 Docker model and remains untouched.

The private R05 host guard's connection-state allowance must run after conntrack:
output priority-150, forward-300 unchanged. The initial private-300output hook
blocked IAP replies after baseline activation; a reviewed native reproduction
and exact repair restored it. Historical R04 source uses a different quota
policy without that allowance; do not blindly change or replay retired payloads.
R05 cloud member maximum retention ends2026-11-07T19:41:25Z; full disk/IP cleanup
is separate from the independent VM STOP. Current evidence and remaining client/
recovery qualification are in specs/176-ollama-members/verification.md.

Actual Mobile approval expiry can leave a signed failed operation alongside an
uncertain provider reservation. Preserve both: a failed result does not release
the runner fence. Recovery must verify the original owned processes stopped,
reattest the restarted model and durably rebind its changed profile using the
existing latch/history. Docker may regenerate internal DNS NAT ports on restart;
retain the full before/after rulesets and verify the unchanged NetClaw table.
The private recovery writer also showed that os.open's requested file mode is
masked by umask077: restoring source readability requires the exact original
mode, while member-private metadata remains0600. Do not replay completed recovery
steps after a later helper failure. Spec176 verification retains each outcome.

R05 actual qualification and final disposable cleanup are complete as of
2026-11-06; the owner accepted the scope and authorized source integration. Both intended NetClaw/Ollama members
retain their approved window. The cloud protected profile after verified recovery
is5129e410a4b41845a9451c4c7cb2a019228f586d5db00977bda05a1edecd5f16,
with runtime revision8b3723c6d0df9397d84004c40f3086c1711f543832949ea1a9db1721a16f7798.
The current cleanup execution manifest is5b6a39412c4d02f8ab9ad3923af9768eef34eddc62cd281820a13f41b7d201ec.
Actual Docker missing-name inspection emits lowercase `no such object`; absence
matching must normalize case while still refusing daemon, authorization and timeout
errors. The exact one-line correction and negative fixtures are privately sealed.
Earlier profile/source/PID/current-handoff snapshots are historical; use the final
private current-state pointers and Spec176 verification. Native browser/editor/
simulator recovery sent no new decisions and preserved original unknown outcomes.
Final34-container/11-network removal preserved both models and canonical peers;
initial cloud strict-inspection refusal remains without an established cause,
and only7 untouched IDs/4 networks were continued after6 confirmed removals.


### R06 source preparation — 2026-11-06

Fresh ordinary cloud Border support is explicit and separate from protected
execution profiles. eN2N uses three independent organizations, with local C
initiating both cloud links and A initiating B; bidirectional RPC covers all six
pairs/directions without a public local listener. Actual GCP qualification is
pending the concrete Spec177 packet review; no R06 resources/DNS/providers started.
Native external agent IDs must be lowercase and session keys use
`agent:external:n2n-<digest>`; bare keys resolve to main. Native MCP IDs retain
hyphens (`n2n-mcp__n2n_invoke`). Tool attribution requires authenticated native
run/toolCallId events joined to local outbound receipts, never model text.
Existing budget variable is `N2N_RATE_PER_MIN`, not `N2N_RATE_PER_MINUTE`.
Linux host guard output priority -150 is required when matching conntrack;
R05's earlier -300 issue must not recur. Current R06 source and private package
hashes,24/35tasks and exact review are in specs/177-external-en2n-federation/.

### R06 actual qualification lessons — 2026-11-06

Ordinary cloud eN2N is qualified on fresh OpenClaw2026.7.1-2/Sonnet4.6 LinuxAMD64
Borders and local Mac C, all six directions. Actual identities, endpoints, strict
pins, source closures and private evidence are in Spec177 verification/resume.
R06 retention endsNov8, with exact cleanup scheduled before independentSTOP.
Do not treat these temporary addresses or old activation payloads as reusable.

Cloud HUD uses the native CLI for settings/catalog/history even when gatewayHTTP
works. R06 needs its pinned openclaw launcher and1024MiBworkspace cgroup with
256MiBNodeheap for overlapping CLI probes. A384MiB cap actuallyOOMed. Root-only
metadata/DNS/NTP access is needed for OSLogin/networkd under the host guard;
application UIDs remain denied. The recovery preserved all original key authority.

Hiding a skill advertisement does not revoke its independent execution grant.
Test revocation through the grant API; never call a still-authorized skill a
security bypass. Native monetary usage was0with nonzero tokens; conservatively
account actual token fields and never infer free use. R06 all-token bound was
USD3.47652for38provider responses, below the delegatedUSD10dispatch stop.

Mobile cold loads can overlap Home/Chat/reconnect. Marking loaded before diskI/O
finishes lets another awaited caller observe empty history; share the in-flight
Future and retry a failed load. The original file/turn stayed intact in the actual
reproduction. Native test app containers can move on installation: resolve the
current simulator Documents path when capturing visual handshakes. Bundle the
same production assets; dismiss only the owned app's notification prompt normally.
Never repair a display assertion by resending a completed/uncertain request.

Private export should archive authoritative homes/configuration and consistent
SQLite backups; immutable installation staging packages already have separate
verified closures. Including staging tarballs exceeded the bounded export time.
The final R06 snapshot verified765home files plus current state and evidence;
future teardown still requires a new quiescent export and actual residue checks.

R06 final history qualification: actual cold native CLI listing hit20.25s while
model discovery took24.20s. Cloud host renderer opts into bounded60s history reads;
composed saved-history proxy deadline130s. Final HUD520passes, cloud22passes.
Original browser result recovered with zero provider replay; transcript hashes
remain unchanged (38responses). Four-request proxy admission can return429 during
initial dashboard polling; existing Refresh chats recovers the read. Preserve
these witnesses and exact v4 amendments in Spec177/history-recovery.

R06 source CI must not depend on an ignored installed subnet MCP clone. The
reviewed upstream source/license fixture in tests/fixtures/subnet-calculator-177
is hash-checked by the existing installer migration in a temporary tree before
actual native MCP execution. This preserves offline reproducibility and keeps
owner installations untouched; source fixtures remain separate from live proof.

### R07 recovery investigation — 2026-11-06

Actual isolated strict-TLS reproductions on mergedR06 found authorization checked
before awaited handler/call but not before returned result; EdgeChannel had no
shared current-authority predicate. Removal API closed channels before durable
revocation, allowing a reconnect race. Spec178 repairs are in progress; do not
claim these are deployed to retained homes. Client endpoint-origin reference
namespaces and memory-only HUD single-operation send markers also need explicit
recovery handling. Read specs/178-recovery-gate/verification.md for final scope.

R07 read-only startup inspected4runningGCPVMs/4readydisks/5addresses/5networks;
R05/R06retirementcheck modes pass and jobsloaded/runs0. No R07cloudresources.
Root n2n test environment lackedOpenSSL; agent used existing qualifiedR05testvenv
read-only instead of altering owner runtime. Private evidence/worktrees live in
~/.local/share/netclaw/roadmap-r07-20261106/.

R07 evidence hygiene lesson: pytest default temporary-directory retention pruned
the first failed native-drill raw tree before export. Its originalXML remains;
do not reconstruct or imply rawSQLite exists. Export each important failed or
successful native drill before starting later pytest runs. Two later91-file
successful archives are independently hash/SQLite verified. Browser Chrome may
retry a POST before response headers even when the app calls fetch once; keep
app-dispatch, wire-request and native-effect counts separate.

R07 final source qualification: integrated32f87526 repairs current authority
before/after await and outbound frames, durable revoke-before-close, client sent
markers, identity-checked endpoint recovery and Mobile late-dial/CAS/TLS readiness
errors. These source fixes are not deployed to retained cloud homes. Final broad
Python uses the complete R04a local-member/venv read-only (R05testvenv lacks
ChromaDB). Clean source passes all6reconciliation surfaces; root ignored installed
HumanRail unbounded MCP pin remains an owner-installation limitation.

R07 evidence review: manifests can be relative to an export subdirectory, distinct
from the original live home. Resolve their declared root explicitly; do not guess
by first-existing path. Compare exported consistent SQLite snapshots using
mode=ro&immutable=1; do not restore them or inspect an empty scaffold as authority.

Native Code1.145 can open ~/.vscode-shared/sharedStorage/state.vscdb even with
separate user/extensions directories. R07 observed a matching mtime without a
prehash, so content change is unknown. Preserve it; do not restore/delete based
on assumptions. Code1.109 passed with exact isolated fixture CA and private profile.
Mobile rejected TLS can fail both web_socket_channel.ready and stream; observe
the ready Future immediately while preserving stream failure ownership.

### R08 private HA source workflow — 2026-11-07

Spec179 uses signed cluster manifests, separate node identities and an explicit
private profile2/launch-schema3. The `ha-required.json` marker is durable downgrade
protection. Ordinary installer/setup, plan resume, Risk enrollment and transport
import refuse marked or ambiguous protected homes before changing their state.
Private `scripts/ha-cloud/ha-cluster.py` status/export/lifecycle/recovery are distinct from
standalone `risk` setup; reachability does not establish quorum authority.

The source rehearsal helper is `labs/ha/real_runtime.py`; it requires the matching
fixture gate and immutable source packet. Its one cumulative budget includes HUD,
Code and Mobile:10 approvals/20 inferences/10 native effects, serial180s/60s limits.
Original signed result, successor ACK, native artifacts and actual referenced
GAIT commits are exported before successful settlement. Unknowns stay held.
This note records source behavior, not completed REAL or native acceptance.
See specs/179-border-ha-authority/coherence.md and qualification-matrix.md.

## Cisco IQ remote MCP (`cisco-iq-mcp`, specs 191 and 213)

Official Cisco IQ server over Streamable HTTP (`transport: streamable-http`). The region is an explicit administrator choice and is never inferred:
EMEA `https://eu-central-1.iq.cisco.com/mcp`, US `https://us-west-2.iq.cisco.com/mcp`, APJC `https://ap-southeast-2.iq.cisco.com/mcp`
(or the global host `https://iq.cisco.com/mcp` with `X-IQ-Region`, via `--host global`).
Auth is one `Authorization: Bearer ${CISCO_IQ_API_KEY}` header (key in the private `.env`, starts with `iqb_`). For an unattended
agent use a dedicated service-account-owned key. Verify the key assignment and resource groups. An owner role change alone cannot
prove revocation. Keys expire. Require one matching `CISCO_IQ_ACCOUNT_ID` and fresh qualification. Never call `mutate`.
Use `scripts/integrations/cisco-iq-enable.sh enable|update|rotate|disable|status|diagnose|policy-check|qualify|read`. Read-only deny-by-default policy
`config/cisco-iq-policy.json`: allows `discover`, `describe`, `query`; denies `mutate` by name and pattern. Contract: the official
guide as quoted in issue #391 (read 2026-12-08; the page returns 403 to automation). See `docs/CISCO-IQ.md`.

## Azure R10 VM creation findings (2026-11-14)

Spec198 Azure is Enabled/PayAsYouGo with Compute/Network/Storage registered.
Original B2s/Bv2 choices have SKU restrictions and/or zero family quota; Microsoft's
sys.blockwesteurope policy denies West Europe to this new subscription. Query
Resource SKUs including restrictions plus regional AND exact family quotas.
Do not use list-sizes as deployability evidence. R10 preflight defects were fixed.

Actual Canada Central VM creation succeeded for D2als_v7/Debian12, then for
D2as_v7/Ubuntu24.04 (2vCPU/8GiB). Full Ubuntu24.04/40GiB StandardSSD validation
passed in Canada Central, East US2 and Sweden Central; observed compute USD/h
0.101,0.0908,0.097 respectively. Kernel7.0.0-1017-azure/Landlock ABI8 and host
OpenShell bootstrap passed. Full HUD/VSCode/guarded calls/HA remain unqualified.
Use Ubuntu/Docker>=28 for OpenShell; do not reuse the Debian bootstrap as full-stack.

Owner requested stop, teardown and other-agent handoff on2026-11-14. No resume or
new cloud creation until instructed. See specs/198-azure-multicloud-ha/handoff.md
for exact evidence, source gaps, cleanup and the six-Border target (3Azure+3GCP).

## Local readiness observation — 2026-11-22

CML192.168.2.125 authenticated with existing credentials and saved certificate:
2.10.0+build.13,ready=true. Main lab R1/R2/SW2 BOOTED;SW1 STOPPED. Actual native
pyATS/Genie show-version reads passed on all three booted network nodes,
IOS17.18.2;R1/R2 management interfaces were up/up. This is bounded readiness,
not a routing/topology/traffic certification. No configuration or node lifecycle
changes. Current CML configuration places SW1/SW2 at .203/.204; repository
testbed still lists .211/.212 and its defaults.arguments layout fails validation.

Default pyATS HTTP runtime missing and Docker stopped. Successful isolated
checks explicitly selected the existing
`~/.local/share/netclaw/roadmap-r02-r05-20261102/pyats-runtime`, private testbeds
and preexisting strict SSH pins. Unicon also issued a read-only operating-mode
show query despite empty initialization lists; do not call these exact-command
protected-operation proofs. Bounded subnet MCP passed192.0.2.0/24→256/254using
existing R10 artifact and n2n interpreter. Old unpatched subnet source is not
compatible with MCP2's removed FastMCP import. Connector/internal error and
MemPalace/module missing remain visible. No owner installation repaired/rebound.
Private evidence:`~/.local/share/netclaw/genie-feasibility-20261122/`.

Follow-up on2026-11-22: John started Docker and SW1. Fresh checks confirmed
Docker29.9.2, the existing loopback pyats/netbox/equinix/gateway containers up,
all four CML network nodes BOOTED, and actual SW1 pyATS show-version parsed as
IOS17.18.2 with the existing strict SSH pin. This supersedes the stopped-state
observations only. Default native runtime/testbed repair and persistent member
readiness are still separate from these successful scoped tool checks.

### Spec200 planning access — 2026-11-22

CML certificate-verified system_information and selected native pyats_list_devices
passed at16:28:52Z; inventory is not current device-health evidence. Earlier same-day
four-device parsed show-version evidence is retained under Spec200 verification.
Use selected isolated Python3.12/pyATS25.2; default Node25.3.0 is not the supported
viewer/NetClaw runtime. Docker29.9.2 responds. No neighbor topology is established.
Installed pyATS show wrapper executes again on parse failure; retries=1 does not
remove this fallback. Qualify bounded capture/offline parsing within existing
read policy before exact-command-count claims. Google API worker/MCP/skill are
planned only; complete()/cancel() return does not establish provider termination.
See specs/200-genie-network-worlds/plan.md and verification.md. No private upload,
generation,installation,device mutation or owner-runtime repair in this session.

### Spec200 implementation checkpoint — 2026-11-22

Owner proceeded to implementation,provided a private Google key and requested one
cheap sample plus real CDP/LLDP/interfaces/counters in exact and creative local
views.14/30 tasks complete;24 JS/browser and3 Python tests pass. Google model
metadata HTTP200;no world generated yet. Exact one-attempt20s/US$15 contingency
packet awaits owner answer. Private fact graph stays local;synthetic-only Google.
Native collector,actual generated world and NetClaw MCP/skill remain unqualified.
Read specs/200-genie-network-worlds/resume.md;no key value or private data here.


### Spec200 corrected access evidence — 2026-11-22

Native curl/nc and selected pyATS MCP reach CML/R1/R2/SW1/SW2 while Python direct
sockets report errno65. Do not infer a host outage from that runtime-specific
error. Certificate-verified CML ready=true and fresh 16 baseline/status requests
plus 24 logical collection requests succeeded. CDP/LLDP already enabled globally;
management Ethernet0/0 excluded on all four. Data Ethernet0/1–0/3 remain shut.
LLDP has zero neighbors, CDP raw-only; no configuration applied. Corrected product
requires actual Google Genie4 worlds through Gemini API; local renderer retired.
See Spec200 direction-correction.md and discovery-change.md.


### Spec200 routed CML lab — 2026-11-22 latest state

The owner's explicit OSPF/iBGP/router-on-stick/VLAN/STP request superseded the
six-port approval question. All four devices now have the reviewed routed lab
configuration, with management interfaces/exclusions and existing management
routing preserved. Actual reciprocal CDP/LLDP corroborate the three data links;
OSPF FULL, two iBGP VLAN prefixes per peer, VLAN trunks/access and STP checks pass.
All eight five-packet probes passed, including remote reachability to PC1. PC2–PC4
were not running and remain unqualified. Four native saves and actual startup
readbacks passed; pre-existing inline/NVRAM certificate representation is recorded
explicitly. Private exact state and evidence: `.spec200-local/routed-lab*`.
See specs/200-genie-network-worlds/routed-lab-qualification.md. Historical failed
syntax/verified rollback and audit statuses are retained; no blind replay.
Installed IOL-L2 requires `spanning-tree portfast trunk` / `spanning-tree portfast`
instead of the rejected `spanning-tree portfast edge trunk` spelling. Original
Rapid-PVST was already configured. Temporary owned Local/Lab write policy is
disabled; ordinary collector remains read-only. Direct native collection does not
qualify product capture-once behavior. No private data went to Google.


### Spec200 Google production checkpoint — 2026-11-23
Five actual120-second real-snapshot Genie4 recordings and local static playback are complete. See specs/200-genie-network-worlds/production-recordings.md. Google temporarily rate-limited original-session reconciliation; a later original-ID receipt resolved it, without replacement creation. Terminal receipts do not settle billing: all six full reservations remain held at US$85.552128. Existing Risk-member deployment is still unqualified. Raw snapshots and credentials remain local.


### Genie Network Worlds integration — Spec200
Optional `genie-worlds` catalog component, six stdio controls and `netclaw-genie-worlds` skill. Cisco pyATS evidence stays authoritative; Google Genie4 media is illustrative. Terminal and VS Code setup bind a selected local backend; the Risk member receives only its private control capability. Setup does not create worlds, approve export or transfer Google credentials. Five actual recordings are retained; exact fidelity, billing reconciliation and native Risk-member execution remain separately reported. See docs/GENIE-WORLDS.md.


### Spec198 stable-network admission diagnosis — 2026-11-24

The r10l frozen source ALREADY includes nearest-authenticated-Border selection;
its signed admission window was4500ms. Controlled real-TLS reproduction with the
recorded320ms quorum-call cost measures15calls/4.88s through a follower,9calls/2.94s
through a leader. A transport-only timeout increase does not fix signed expiry.
The proposed fresh9s manifest plus manifest-derived RPC wait passes controlled
6.08s admission and rejects a9s timeout without effects; live qualification is
still pending. Preserve all original unknowns/fences. See Spec198 resume-20261124.

Ledger remains USD13.9276 including the full USD5 reserve; Azure actual cost is
CAD6.8606, GCP actual reconciliation remains open. A fresh6h seven-host envelope
is USD23.0076 cumulative and requires renewed approval at the USD15 pause. The
old global approval bit must not be mistaken for that approval. No cloud assets
were created during diagnosis. Never use broad protected-role pkill: retained
Spec200/other owner services are outside the run. Run labels, correct firewall
names, non-replayable watchdog setup and serialized ledger writes were repaired.

### Spec198 Linux member relay qualification — 2026-11-24

Fresh Linux OpenClaw member preparations must validate the executor's lazy MCP imports and immutable dependency closure. The inherited Mac Docker Desktop TCP host alias is unavailable on the qualified GCP Linux host; a fresh identity using the same immutable relay image over a Unix socket and a short private state path completed the real NetBox read. Never mutate a spent member contract or replay its unknown/refused operation. Three-region admission was qualified with a freshly signed9000ms window and manifest-derived RPC wait; nearest authenticated attachment selection does not remove quorum latency. See `specs/198-azure-multicloud-ha/closure-20261124.md`.

## Spec199 AWS regional preparation — 2026-11-25

Actual region reads under the selected NetClaw profile permit only Ohio among
all17enabled regions;16OrganizationsSCPdenials persist at21:09UTC. US1–US3
resources are retired; consult specs/199-aws-multicloud-ha/resume.md.
VPC peering tags are region-local, so the offline regional draft separately
tags accepter-side connections and checks exact directional route bindings.
The existing OpenShell policy now supports narrow run-owned aliases
nc199-<12hex>-<code>.aws.internal with pinned private/32 addresses. This is
source validation, not live regional connectivity qualification.

November26 continuation: NetClaw login renewed with the owner's existing
authorization; all17enabled-region DescribeVpcs reads still permit only Ohio.
The three-region lifecycle is implemented separately in regional_run.py, with
region-bound custody, both-side peering absence and unknown-launch guard retention.
The full39resource/six-route graph is fixture-tested only. Current Cost Explorer
read succeeds but remains estimated/account-wide; retain conservative allowances.
Use the latest ledger path in Spec199 resume.md, not the prior Stage3 budget copy.
The generic r10 federation test interpreter has no MCP client package; use the
existing isolated pyATS runtime for pyats_list_devices. The source testbed still
fails its upstream schema at R1.connections.defaults.arguments; no successful
inventory or device-state claim follows from MCP isError=false.

Region-policy diagnostic correction: AWS's new project signup manages an
organization/SCP that restricts each project to its selected region. AWS Settings
(https://settings.aws.com), Projects → Actions → Explore advanced features is
the supported review entry. Current account behavior is consistent with this,
but p-mcrtphfx remains unreadable, so treat it as an inference. Advanced activation
requires Paid Plan upgrade, is irreversible and removes project spend limits;
it can leave regional policy edits necessary. Do not imply the owner necessarily
needs an external organization administrator or that normal region opt-in fixes
the denial. No upgrade/activation is authorized by a request for a link.

Post-owner-upgrade check19:23UTC: STS matches NetClaw; Ohio DescribeVpcs succeeds
and16other enabled regions deny under new SCPp-k4i7ky66. DescribeOrganization
confirms FeatureSetALL and a different management account. NetClaw cannot
DescribePolicy/ListPoliciesForTarget. GetAccountPlanState returns Missing data/
ResourceNotFound; do not call it verified PAID/ACTIVE or zero credits. Receipts:
spec199-readiness-20261126/post-upgrade-20261126T192347Z. No new resources,
policy changes or cost allocation. Management-policy review is next.

## Qualys VM & Policy Compliance (`qualys-mcp`, official, spec 216)

Official `qualys-cli-mcp` 1.0.0 (Qualys, MIT) in `mcp-servers/qualys-mcp/.venv`, registered in `config/openclaw.json` as
`.venv/bin/python -u mcp-servers/qualys-mcp/netclaw_qualys_server.py`. The launcher forces `QUALYS_MCP_DENY_WRITE=1` and
`QUALYS_MCP_ALLOWED_MODULES=vm,pc,doctor`, pins the venv's `qualys-cli`, strips env credentials, refuses other package
versions and removes every tool not in `config/qualys-policy.json`. Mock-tested, not live-validated. Skill:
`qualys-network-assessment`. Admin: `scripts/integrations/qualys-admin.sh tools|policy-check|diagnose|report`; guide `docs/QUALYS.md`.

| Tool | Purpose |
|------|---------|
| `netclaw_qualys_scope` | Approved PC policy IDs, stale windows, limits (local, no API call) |
| `netclaw_vm_scan_coverage(ips)` | Last VM scan time per IP (fixed `vm host detection --qids 45038 --show-igs`) |
| `vm_host_detection` | VM/VMDR detections: QID, severity, status, first/last found |
| `vm_kb_by_qid` / `vm_kb_by_cve` | KnowledgeBase title and CVE list |
| `vm_host_list` | Is the IP known to Qualys (presence only) |
| `pc_posture_list(policy_id)` | Policy Compliance posture for one approved policy |
| `qualys_status` | Connectivity/auth check (`qualys-cli doctor`) |

Never exposed: `qualys_cli` (generic command), `qualys_cli_help`, PM/WAS/TC/CS/CSAM/CA/ETM tools. Credentials: OS keyring of the
NetClaw account via `qualys-cli configure`; `QUALYS_PROFILE`, `QUALYS_PC_POLICY_IDS`, `QUALYS_VM_STALE_DAYS`, `QUALYS_PC_STALE_DAYS`
are non-secret settings.

## NAVIGATOR change control (`navigator`, spec 204)

External stdio MCP server (`navigator-mcp`, installed on the device host by its own installer). Registered at enable time by
`scripts/integrations/navigator-enable.sh enable` (runtime `openclaw.json`: command path and `NAVIGATOR_BOOTSTRAP` only, no secret) or, for a Hermes
profile, by NAVIGATOR's `navigator-setup connect hermes`. Not in `config/openclaw.json`. One tool per area with an `action`
(`inventory`, `device`, `change`, `project`, ...). Changes: `change action=propose` -> a person answers `/pushok CODE` in a
separate approval bot's channel -> NAVIGATOR re-checks the diff (drift), applies with a commit timer or checkpoint, verifies,
rolls back on failure. Only a person approves: no tool can approve, and `diagnose --live` checks that on the installed version. See `docs/NAVIGATOR.md`.

## NetScaler ADC (`netscaler-mcp`, spec 218)

NetClaw-authored stdio proxy (`mcp-servers/netscaler-mcp/`) in front of the official
`netscaler/netscaler-mcp-server` (**Tech Preview, experimental**, pinned digest), which the
operator runs with `scripts/netscaler-mcp.sh up` on 127.0.0.1 over verified HTTPS. The vendor
container is never registered. Skill: `citrix-netscaler-adc-ops`. Guide: `docs/NETSCALER.md`.

| Tool | Use |
|---|---|
| `netscaler_status` | Posture, upstream reachability, appliance version, this node's HA role |
| `netscaler_vserver_diagnose` | Why an lb/cs/gslb/vpn vserver is DOWN (bound services, members, monitors, SSL binding) |
| `netscaler_ha_status` / `netscaler_ssl_expiry` / `netscaler_system_health` / `netscaler_gateway_overview` | HA and sync, certificate expiry, CPU/memory/disk/HTTP/TCP, Gateway vservers and AAA counters |
| `netscaler_discover` / `netscaler_get` | Search the NITRO catalogue (hits labelled read/write/denied); one read-only `*_get`/`*_stat_get` with `attrs`, `filter_expr`, `limit`, `offset` |
| `netscaler_change` | Gated write: refused unless `NETSCALER_ALLOW_WRITES=true`, `approved_by`, an approved ServiceNow CHG and a verified HA primary; baseline, read-back verify, GAIT |

Always refused: reboot, clear config, HA failover/sync, `system*` configuration, raw files,
running/saved configs, key material, traces, ping/traceroute. Output is capped by
`NETSCALER_MAX_RECORDS`/`NETSCALER_MAX_CHARS` with visible truncation. The NITRO account must be
the dedicated read-only account (`scripts/netscaler-mcp.sh policy`), never nsroot. Mock-tested;
not yet validated on a real appliance.

## SonicWall NSM (`sonicwall-mcp`, spec 219)

Upstream [GTalksTech/sonicwall-mcp](https://github.com/GTalksTech/sonicwall-mcp) (MIT), cloned at the
reviewed commit pinned in `config/fastmcp-external-patches.json` and launched over stdio with
`MCP_TRANSPORT=stdio` and `MCP_TOOL_PROFILE=compact`. SonicWall NSM SaaS only (no on-prem NSM, no
on-box SonicOS API). Credential: `MSW_API_KEY_READONLY` (or the OS keyring) from a MySonicWall
account whose NSM role is ReadOnly. Skill: `sonicwall-nsm-ops`.

| Tool | Use |
|---|---|
| `sonicwall_fleet(report)` | Fleet posture from the NSM tenant record (cached up to 60 s): summary, inventory, firmware, PSIRT, licences, security matrix and gaps, offline, drift, deploy failures, templates, HA pairs, location/group roll-ups |
| `sonicwall_site(view, site_or_serial)` | Live per-firewall reads: status, health_check, WAN, VPN (never the PSK), NAT, access rules, unused rules, security services, management exposure, SSL-VPN, connected hosts, Wi-Fi, event log |
| `sonicwall_changes(report)` | Change timeline, config history, commits, config diff (changed key names only) |
| `sonicwall_telemetry(report, site_or_serial)` | NSM analytics: system events, attacks, traffic, threats, "is this traffic blocked" |
| `sonicwall_hosts(report)` | Fleet-wide host search from the background sweep (`SWEEP_ENABLED=1`; NetClaw default 0) |
| `sonicwall_help(report)` | Full description and parameters of any report |

Every answer carries `data_status: ok | unavailable` (unavailable has no data keys), and partial
answers name `areas_unavailable`. No write tools: the upstream client refuses non-GET methods before
any I/O. Offline contract tests: `tests/sonicwall/`.

## Palo Alto Panorama (`panorama-mcp`, spec 228)

NetClaw-authored, `mcp-servers/panorama-mcp/`, stdio. PAN-OS XML API on Panorama, GET only; managed
firewalls are reached through Panorama by serial. Credential: `PANORAMA_HOST` and `PANORAMA_API_KEY`
(a PAN-OS API key made by `keygen.py`; the password is never stored). Account: a Panorama admin role with
XML API Report, Log, Configuration and Operational Requests only. Skill: `paloalto-panorama`.

| Tool | Use |
|---|---|
| `panorama_health()` | PAN-OS version, HA and config sync, firewalls connected, pushes out of sync, failed jobs (24 h) |
| `panorama_firewalls(name, disconnected, out_of_sync, model, version)` | Managed firewalls and their sync state |
| `panorama_device_groups(name)` | Device groups and template stacks, members, sync, last push |
| `panorama_jobs(result, type, device, since)` | Jobs with the firewalls that failed |
| `panorama_find_rules(address, source, destination, zone, application, service, port, tag, action, device_group, rulebase, ...)` | Rules in Shared and every device group, objects and nested groups resolved |
| `panorama_find_object(query, device_group)` | Objects and groups that contain an IP, or what an object expands to |
| `panorama_policy_match(firewall, source, destination, destination_port, protocol, ...)` | The firewall's own `test security-policy-match` answer |
| `panorama_firewall_show(firewall, what, filter)` | Interfaces, routes, ARP, sessions, HA, resources, VPN, BGP, system on one firewall |
| `panorama_logs(log_type, address, source, destination, port, application, action, rule, firewall, zone, user, severity, contains, since)` | Traffic, threat, URL, system and config logs |
| `panorama_top_report(report, period, start, end, top, device_group)` | Predefined top-N reports |
| `panorama_rule_audit_comments(rule, device_group, since)` | One rule's change history and audit comments, renames followed |
| `panorama_audit_check(since, device_group, verdict, never_commented)` | Audit-comment compliance across rules |

No write tools: a deny-by-default guard allows only op `show`/`test`, config `get`/`show`, logs and
predefined reports, and refuses everything else before any I/O. Offline contract tests: `tests/panorama/`.

## SolarWinds Orion (`solarwinds-mcp`, spec 229)

NetClaw-authored, `mcp-servers/solarwinds-mcp/`, stdio. SolarWinds Information Service (SWIS) JSON API,
port 17774: one guarded SWQL `SELECT` per call, POSTed to the Query endpoint. Credential:
`SOLARWINDS_HOST`, `SOLARWINDS_USERNAME`, `SOLARWINDS_PASSWORD` of a dedicated read-only Orion account;
`SOLARWINDS_CA_BUNDLE` for the self-signed SWIS certificate. Skill: `solarwinds-npm-ops`.

| Tool | Use |
|---|---|
| `solarwinds_health()` | Reachable, credentials work, nodes visible, TLS verified |
| `solarwinds_query(swql, parameters, max_rows)` | Any read-only SWQL `SELECT` (`TOP n` added when missing, capped rows and size) |
| `solarwinds_list_entities(contains)` | Entities (tables) whose name contains the text |
| `solarwinds_describe_entity(name)` | The columns of an entity |

No write tools: the client has no path to the Invoke, Create, Update or Delete endpoints, and a guard
refuses verbs, `SELECT *`, comments, multiple statements and every credential, settings, account and NCM
configuration entity or column before any I/O. Offline contract tests: `tests/solarwinds/`.

## Protected OpenClaw runtime selection (Spec 233)

Use [the migration and troubleshooting guide](docs/PROTECTED-OPENCLAW.md) before changing a member. The interactive OpenClaw executable never selects a protected worker. The 2026.10.35 qualification covers the exact ARM64 IPv4 and AMD64 IPv6 CPU calculator images with DefenseClaw, Ollama and one native read. Inspect the public acquisition plan with `scripts/protected-openclaw.py --family 4` or `--family 6` using the isolated federation Python. Review each changed source or image revision. The named Viewer diagnostic uses its own scoped native authority. Preserve original operations and acknowledgements. [Qualification](specs/233-protected-openclaw-runtime/verification.md).

## Tines stories (`tines-mcp`, spec 231)

NetClaw-authored, `mcp-servers/tines-mcp/`, stdio. Tines REST API v1 with `TINES_TENANT` and
`TINES_API_TOKEN` (a team API key); `TINES_TEAM_ID` is the default team. Skill: `tines-story-ops`.

| Tool | Kind | Use |
|---|---|---|
| `tines_health()` | read | Key works, teams, story count, write/run switches |
| `tines_list_teams(include_folders)` | read | Team and folder IDs |
| `tines_list_stories(team_id, search, status, tag, order)` | read | Find stories |
| `tines_get_story(story_id)` / `tines_export_story(story_id)` | read | Flow summary / full export (secrets redacted) |
| `tines_list_runs(story_id)` / `tines_get_run(story_id, run_guid)` / `tines_get_event(event_id)` | read | Runs, run events, one event |
| `tines_create_story(name, story, confirm)` | write | Empty story or one imported from export JSON |
| `tines_update_story(story_id, changes, confirm)` | write | Settings: name, description, disabled, priority, tags, folder, retention |
| `tines_replace_story(story_id, story, confirm)` | write | Replace from an edited export; diff, secrets restored, drafts under change control |
| `tines_run_story(story_id, payload, confirm)` | run | POST to the story's webhook |
| `tines_reemit_event(event_id, confirm)` | run | Re-run what follows one event |

Writes need `TINES_ALLOW_WRITES=true`, runs `TINES_ALLOW_RUN=true` (both default false); both only touch
stories in `TINES_ALLOWED_TEAM_IDS` (default `TINES_TEAM_ID`), runs optionally only `TINES_RUN_STORY_IDS`.
Without `confirm=true` every write and run returns a preview. The client lists every route it may call:
no delete, credential or resource routes, no redirects. Offline contract tests: `tests/tines/`.
Tines' hosted Tines Stories MCP (`https://<tenant>.tines.com/mcp`, OAuth) is an optional, ungated alternative.

## Configuration baselines (`baseline-mcp`, spec 288)

The optional `baseline` component provides seven read-only stdio tools over a single-tenant JSON export selected by `NETCLAW_BASELINE_SNAPSHOT`. Begin with `baseline_catalog`. See [source format, operator controls and limits](docs/CONFIGURATION-BASELINES.md). For a protected installation use named Border grants and **Resource access → Configuration baselines**. Never supply source paths or approval credentials in prompts. No tool can activate a standard or deploy a proposal. See [integration setup](docs/BASELINE-INTEGRATIONS.md) for signed evidence, the private inbox and host-only workflow admission.

## Communication analysis (`reachability-mcp`, spec 262)

NetClaw-authored, `mcp-servers/reachability-mcp/`, stdio. The engine is standard library only. Issue #481; see
`docs/REACHABILITY.md`. Skill: `reachability-analysis`.

| Tool | Use |
|---|---|
| `reachability_analyze(request \| source, destination, protocol, port, tenant, compare, reference, max_devices, max_commands, max_age_minutes, max_references)` | Verdict, paths, root causes, hypotheses, limitations, advisory remediation |
| `reachability_sources()` | Which evidence sources the operator configured (kinds and counts only) |

With `REACHABILITY_EVIDENCE_PROFILE` and `REACHABILITY_REQUESTER`, the [authorized evidence broker](docs/AUTHORIZED-EVIDENCE.md) owns all collection and memory lookup. Inspect `targeting.demands` and `targeting.accounting`. Keep unresolved reads fenced. Named operators use the authenticated resource screen and reviewed member scope. No direct fallback, active verification or externally supplied memory is available in this mode.

For native collection, sources come from the environment, never from the agent: `REACHABILITY_SNAPSHOT` (offline), `REACHABILITY_TESTBED`
(IOS/IOS-XE over SSH), `REACHABILITY_BIGIP` with `REACHABILITY_F5_USER`/`REACHABILITY_F5_PASSWORD`,
`REACHABILITY_INVENTORY` (targeted collection at scale), `REACHABILITY_CACHE`, `REACHABILITY_KNOWN_HOSTS` (required for SSH).
Use `REACHABILITY_SOURCE_PROFILES` for private credential files, per-source CA bundles and a fixed tenant. See the
[source guide](docs/REACHABILITY-SOURCES.md) for the explicit lab exceptions and legacy single-host settings.
Read-only collection uses allowlisted show commands and REST queries with authentication. Outcomes include result,
clarification, budget_exhausted, invalid_request, not_configured, collection_refused and collection_failed.
For memory (spec 263), pass `memory_get_facts` responses as
`remembered`; each result returns `memory_facts` for `memory_record_fact` (VPN topology, working reference, verdict).
The [managed pyATS collection profile](docs/PYATS-HTTP-MIGRATION.md#collection-controls) supports selective static inventory, read deadlines, command and resource accounting and opt-in compact or structured output. Isolate reusable connections to one authorized request. Check `unconfirmed` after `pyats_disconnect_all`. Keep private reads uncached.
For a targeted IOS XE read, use managed `pyats_run_show_command` with `output_mode=route_evidence` and a single attempt.
The original response is used only in memory. The standalone analyzer accepts `vrf` and `source_device` selectors
for scoped observations in an operator snapshot. [Procedure and restrictions](docs/REACHABILITY.md#targeted-route-evidence).
Offline tests are in `tests/reachability/`.

## Holddown change firewall (`junos-mcp`, spec 234)

External stdio proxy (`holddown` on PyPI) that the administrator installs and puts in front of `junos-mcp` with
`scripts/integrations/holddown-enable.sh enable` (or `--bastion USER@HOST --identity KEY`, over SSH). The entry keeps its name and
tools; Holddown adds `holddown_wait_for_approval`, `holddown_change_set`, `holddown_commit_change_set` and
`holddown_confirm_change_set`. On production routers: dry run -> a person's `holddown approve <id>` outside the agent ->
`commit confirmed` -> check -> confirm. No tool can approve; `diagnose --live` checks that, and that Holddown is what
answers. `disable` puts the direct entry back. See `docs/HOLDDOWN.md`.

## Edge on Arista EOS (spec 9002)

Use the [AristaClaw guide](docs/aristaclaw/README.md). It is installed separately on each switch and is not an MCP server of this agent.
Inside the switch it offers seven reads: `edge_status`, `edge_posture`, `edge_facts`, `edge_cards`, `edge_card`, `fabric_lookup` and
`feeds_status`. Check `state` and `age_s` first: a stale sample cannot show that a neighbor or route is missing.

## Edge on SONiC / EdgeCore (spec 300)

Use the [SonicClaw guide](docs/sonicclaw/README.md). It is installed separately on each switch and is not an MCP server of this agent.
The container offers `/healthz` and read-only tools `sonic_version`, `sonic_platform`, `sonic_interfaces`, `sonic_bgp` and `sonic_snapshot`.
Check snapshot age first. Writes are refused. Lab only until physical EdgeCore validation.

## Edge Border tools (spec 9000)

**You HAVE the RFC MCP (`rfc-mcp` / `rfc-lookup`). Whenever you need to check that behaviour, a config or a protocol state conforms to a standard, LOOK THE RFC UP (search/fetch the RFC and quote the section) instead of answering from memory.** The Border's own concise tool reference, loaded in its workspace instead of this file, is `deploy/catalyst-edge/TOOLS.md`: `edge_posture`, the `/edge/api/*` card endpoints, the `n2n_*` tools, the Jev member (`jev_status`, `jev_evaluate`) and packet capture.

## Proxmox VE (`proxmox-mcp`, spec 286)

External `rust-proxmoxmcp` (pinned signed release, Linux x86_64), a local streamable-HTTP service on
`127.0.0.1:${PROXMOX_MCP_PORT}` (default 30031) with `Authorization: Bearer ${PROXMOX_MCP_TOKEN}`. Install with
`./scripts/install.sh --add "proxmox"`, then `./scripts/integrations/proxmox-enable.sh enable`; `diagnose --live` lists the agent's
tools (36, read-only: cluster, nodes, guests, storage, tasks, snapshots, firewall reads). Guest tools take
`(cluster, vmid)`. Mode today: read-only; the agent token holds no write tool. Never `root@pam`; a private CA is set with
`PROXMOX_CA_PATH`. See `docs/PROXMOX.md` and the `proxmox-ops` skill.

## UniFi Network (`unifi-mcp`, spec 305)

External `rustunifimcp` (pinned signed release, Linux x86_64), a local streamable-HTTP service on
`127.0.0.1:${UNIFI_MCP_PORT}` (default 30033) with `Authorization: Bearer ${UNIFI_MCP_TOKEN}`. Install with
`./scripts/install.sh --add "unifi"`, then `./scripts/integrations/unifi-enable.sh enable`; `diagnose --live` lists the agent's
tools (13 in read-only: status, controllers, sites, resources, statistics, four workflow reports, two operational tools;
20 in lab and two-person, adding the seven change-set tools; 21 with `UNIFI_ALLOW_DIRECT_COMMIT=true`, adding
`unifi_client_action`; never approve or add-controller).
Every call takes `controller`. Modes (`UNIFI_WRITE_MODE`): read-only (default), lab, two-person (`migrate-system`). The private
API is off in read-only unless `UNIFI_ALLOW_PRIVATE_API=true`, on in lab and two-person unless set `false`; without
it most resource kinds, all statistics, `locate` and backups are unavailable. The controller API key is rendered to a 0600
file; a private CA is set with `UNIFI_CA_PATH`. See `docs/UNIFI.md` and the `unifi-ops` skill.

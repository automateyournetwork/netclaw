<p align="center">
  <img src="netclaw.jpg" alt="NetClaw — A CCIE-level AI agent that claws through your network" width="600">
</p>

# NetClaw

A CCIE-level AI network engineering coworker that runs on [OpenClaw](https://github.com/openclaw/openclaw) or [Hermes](https://github.com/NousResearch/hermes-agent), with **277 skills and 199 MCP integrations** (142 registered MCP servers plus 57 optional external integrations in its catalog). Investigate live networks, learn from your own documentation, coordinate specialist agents, and carry out approved changes with baselines, verification and an immutable audit trail. Available tools and HUD controls depend on the selected runtime and installed components.

Work from chat, the visual HUD, your phone, or a Zoom meeting. Start with one NetClaw, or build [a risk of specialist NetClaws](#a-risk-of-netclaws-in2n) behind a single Border.

**[NexusClaw for NX-OS](docs/nexusclaw/README.md)** runs NetClaw Edge on both Nexus leaves. Trace a MAC or IP through a tenant, inspect sampled IPFIX and NetFlow v9, and compare the local answer with the other leaf and the Itential Gateway. [2.2.8 notes](docs/releases/2.2.8.md) · [Card and Viz comparison](specs/9001-nexusclaw/card-parity.md)

**[AristaClaw preview](docs/aristaclaw/README.md)** brings NetClaw Edge to Arista EOS. It runs in containers on the switch, shows live OSPF, EVPN and VXLAN state, and can add a read-only AI agent to chat. Qualified on two virtual switches (vEOS-lab) only. [What was tested](specs/9002-aristaclaw/verification.md)

**[SonicClaw lab packaging](docs/sonicclaw/README.md)** runs a read-only NetClaw edge agent as a Docker container on SONiC, initially for EdgeCore switches. The model stays off the switch. Lab only until validated on physical hardware. Install: `scripts/sonic-edge/install.sh`.

**NEW in NetClaw 2.2 — CatClaw, an AI agent that lives inside your Catalyst 9300.** CatClaw (the NetClaw **Edge Border**) runs as an IOx app on the switch, reads what the switch sees,
explains it in plain words and proposes changes that a human approves. Talk to it from the dashboard, VS Code, your phone, or [Slack](docs/EDGE-SLACK.md).
**[Read the story](https://automateyournetwork.com/netclaw/catclaw/)** · **Start here: [the CatClaw guide](docs/catclaw/README.md)** · [The trailer and 35 short episodes](docs/catclaw/VIDEOS.md) · [The story and the numbers](https://automateyournetwork.github.io/netclaw/catclaw-2-2/) · One-command install: `scripts/catclaw-install.sh` (Cisco DevNet sandbox or your own C9300; the FRR lab router is optional).
Lab-mode release, one platform tested; not yet qualified for production.

**Start here:** [Choose a runtime](#hermes-or-openclaw) · [Install](#quick-install) · [Capabilities](#what-it-does) · [RAG](#rag--answers-grounded-in-your-documents) · [GCF](#gcf--compact-network-evidence) · [Mobile](#netclaw-mobile--your-network-in-your-pocket) · [Zoom](#zoom--network-investigations-in-the-meeting) · [VS Code](#vs-code-extension) · [HUD](#visual-hud) · [Jev](#optional-jev-science-officer)

**Project:** [Source version 2.21.0 = NetClaw 2.2](VERSION) · [Release notes](docs/releases/2.21.0.md) · [Contributing — numbered specs + Spec Kit](CONTRIBUTING.md) · [Changelog](CHANGELOG.md)

**Authorized reachability evidence.** [Replay a flow offline or connect approved MCP reads](docs/AUTHORIZED-EVIDENCE.md). Follow the forward and return decisions, compare a verified working connection and see which facts are missing. Named operators can use reviewed profiles in the HUD.

**Managed pyATS performance.** Parse a single read, [set collection limits](docs/PYATS-HTTP-MIGRATION.md#collection-controls) and choose compact or structured answers. Large static inventories can opt into selective loading.

**Targeted route evidence.** The managed pyATS tool can recover missing next hops and interfaces from one IOS XE response. [Check field provenance and replay a lookup](docs/REACHABILITY.md#targeted-route-evidence) without collecting a full routing table.

**New in 2.0.0 — one NetClaw for the whole team, with security hardening:** named sign-in and SSO, private workspaces and memory, reviewed team knowledge, roles, approvals and full audit ([below](#netclaw-20--one-netclaw-for-the-whole-team)), plus the spec 211 security remediation, which changes several defaults. [Release notes](docs/releases/2.0.0.md) · [Upgrading to 2.0](docs/UPGRADE-2.0.md).

**VS Code:** [Install NetClaw](https://marketplace.visualstudio.com/items?itemName=NetClaw.netclaw) or [explore the VS Code Extension](#vs-code-extension): set up a separate NetClaw or mixed Risk from empty homes, or connect your existing installation for Chat, Canvas, RAG, Testbed management, per-MCP configuration and reviewed security controls.

**Comms setup (source development):** select multiple runtime-specific channels,
including the distinct WhatsApp paths, or choose None. Twilio tools/voice and Zoom
appear with their eligible owners and separate prerequisites. See the
[setup guide](docs/COMMS-SETUP.md) and [current installer evidence](specs/155-border-channel-setup/verification.md).
Discovery, saved configuration, authentication, connection and delivery are separate results.

**Reference:** [Architecture](#architecture) · [MCP servers](#mcp-servers-199) · [Skills](#skills-277) · [Workflow Studio](#workflow-studio-pilot) · [Workflows](#standard-workflows) · [Safety](#safety)

## NetClaw 2.0 — one NetClaw for the whole team

NetClaw 2.0 answers [issue #310](https://github.com/automateyournetwork/netclaw/issues/310): many engineers share one NetClaw, each with their own sign-in, private workspace and memory, team knowledge, role-based permissions, approvals and a complete audit trail.

| Deployment | For | Guide |
|---|---|---|
| **Single-user** | One engineer (also Claude Code / Codex running skills and MCPs directly). Unchanged from 1.x except the spec 211 security defaults: see [Upgrading](docs/UPGRADE-2.0.md#security-defaults-spec-211) | [Quick Install](#quick-install) · [Raw harness](docs/RAW-HARNESS.md) |
| **Standalone Border** | A team on one host | [Admin guide](docs/ADMIN-GUIDE.md) |
| **HA Border group** | Survive host or region loss | [Admin guide §11](docs/ADMIN-GUIDE.md#11-high-availability) |

**Enterprise features:** sign-in with local accounts or Entra ID, Google, GitHub, Apple and any OIDC provider (Keycloak) · private Chat, Canvas, terminals and personal memory · reviewed team knowledge · roles from provider groups, enforced on the Border · approvals for high-impact changes by a different person · full audit exported to GAIT and your SIEM · 90-day retention by default · host-only break-glass recovery. The cross-user isolation suite runs on every pull request.

**Guides:** [Admin guide](docs/ADMIN-GUIDE.md) · [User guide](docs/USER-GUIDE.md) · [Upgrading to 2.0](docs/UPGRADE-2.0.md) · [Mobile platform limits](docs/MOBILE-PLATFORM-LIMITS.md)

<details>
<summary><b>Issue #310 traceability</b>: every requirement linked to its verification evidence</summary>

| Requirement (issue or comment) | Roadmap | Evidence |
|---|---|---|
| Entra ID via OIDC; extensible to other providers; BYO (owner comment) | R16 | [spec 205](specs/205-enterprise-sso/verification.md) · Entra live T1–T5 [receipt](specs/209-r20a-audit-enterprise-gaps/receipts/T5__entra__entra-groups.json) |
| Google, GitHub and generic OIDC providers | R16 | [spec 205](specs/205-enterprise-sso/verification.md) · GitHub [receipt](specs/209-r20a-audit-enterprise-gaps/receipts/T1__github__github-org.json) · Keycloak [receipt](specs/209-r20a-audit-enterprise-gaps/receipts/T4b__keycloak__oidc-groups.json) · Google: deterministic only ([waiver](specs/209-r20a-audit-enterprise-gaps/verification.md)) |
| Server-side identity; isolated, persistent, resumable sessions; Chat and Canvas | R15 | [spec 202](specs/202-border-local-login/verification.md) · [spec 203](specs/203-multi-user-isolation/verification.md) |
| No reliance on browser storage or client-supplied session IDs | R15 | [spec 203](specs/203-multi-user-isolation/verification.md) · [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) |
| Shared agent with per-user runtime state, files, terminals, background tasks | R15 | [spec 203](specs/203-multi-user-isolation/verification.md) · [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) (temp files and terminals) |
| Personal memory: retrieve, inspect, correct, delete | R18 | [spec 207](specs/207-personal-memory/verification.md) · [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) (cross-user retrieval) |
| Shared KB: publish with confirmation, review, provenance, freshness, dedup, search | R19 | [spec 208](specs/208-shared-knowledge/verification.md) |
| Validate current environment before reusing a past solution | R19 | [spec 208](specs/208-shared-knowledge/verification.md) |
| RBAC from IdP groups, enforced server-side for MCP, SSH, API, workflows | R17 | [spec 206](specs/206-rbac-delegation-audit/verification.md) · [R20A matrix](specs/209-r20a-audit-enterprise-gaps/matrix.md) |
| Approval requirements for high-impact operations | R17 | [spec 206](specs/206-rbac-delegation-audit/verification.md) |
| Audit: who, devices, tools, commands, approvals, outcome; secrets excluded | R15, R17 | [spec 202](specs/202-border-local-login/verification.md) · [spec 206](specs/206-rbac-delegation-audit/verification.md) · [HUD audit journey](specs/210-r20b-closure-2-0/evidence/hud-admin.md) |
| Carry user authority through every delegation (byrn-baker) | R17 | [spec 206](specs/206-rbac-delegation-audit/verification.md) · [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) (delegation authority) |
| Integration credentials stay at the executing member (byrn-baker) | G4, R02 | [spec 171](specs/171-execution-parity/verification.md) · [Integration credentials](docs/INTEGRATION-CREDENTIALS.md) · [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) (credentials and tokens) |
| Classify remote claws: iN2N internal, eN2N independent (byrn-baker) | G1, R06, R08 | [spec 177](specs/177-external-en2n-federation/verification.md) · [spec 179](specs/179-border-ha-authority/verification.md) · [spec 201](specs/201-enterprise-border-authority/verification.md) |
| Border access never implies administrator access (byrn-baker) | R15, R17 | [spec 202](specs/202-border-local-login/verification.md) · [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) (border-not-admin) · [HUD admin journey](specs/210-r20b-closure-2-0/evidence/hud-admin.md) |
| Authorization and audit in phase one, not later (byrn-baker) | R15, R17 | [spec 202](specs/202-border-local-login/verification.md) · [spec 206](specs/206-rbac-delegation-audit/verification.md) |
| Security considerations list (WebSocket, cross-user retrieval, indirect tool access, retention) | R15–R20 | [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md): all 12 considerations, gated on every PR · [Retention](docs/RETENTION.md) |
| UX: sign-in, current user, personal vs shared, role-aware visibility | R15–R20 | [HUD journey](specs/210-r20b-closure-2-0/evidence/hud-admin.md) · [User guide](docs/USER-GUIDE.md) · [spec 209](specs/209-r20a-audit-enterprise-gaps/verification.md) |
| Actual VS Code cloud Border connectivity and affected client workflows (owner amendment) | R04a, G12 | [spec 174](specs/174-cloud-client-integration/verification.md) · [spec 210 evidence](specs/210-r20b-closure-2-0/evidence/) |
| Mobile cloud-contract impact assessment and affected-flow qualification (owner amendment) | R04a, G13 | [spec 175](specs/175-cloud-mobile-enrollment/verification.md) · [spec 209](specs/209-r20a-audit-enterprise-gaps/verification.md) (physical iPhone) · [Mobile limits](docs/MOBILE-PLATFORM-LIMITS.md) |
| Answers to the maintainers' questions; closing the issue | R20 | [closing comment draft](specs/210-r20b-closure-2-0/release/closing-comment-draft.md) |

</details>

## Hermes or OpenClaw?

Choose the agent runtime during installation. Both can use the shared NetClaw HUD for
Chat, branching Canvas investigations, local Avatar and browser-owned conversation history.
Your choice persists across launches; an existing OpenClaw installation keeps its default.

| Choose | Why use it? | Current shared HUD behavior |
|---|---|---|
| **OpenClaw** (default) | You want NetClaw's established gateway workflows and its broader existing HUD controls, or already run OpenClaw. | Uses your configured gateway, with model/effort controls and installed tools subject to existing permissions and change control. |
| **Hermes** | You prefer the Hermes agent, CLI and skill ecosystem, or already deploy Hermes and want the same NetClaw workspace. | Uses your selected Hermes home and configured provider/model through a dedicated protected companion. The first qualified HUD tool is the read-only subnet calculator and its installed skill. |

Hermes runtime installation includes the selected NetClaw MCP servers and skills. The
protected HUD companion admits only reviewed tools: installing another MCP does not
automatically enable it in HUD conversations. Attachments, configuration APPLY,
per-conversation model/effort overrides and hosted Avatar are unavailable in this first
Hermes HUD release. Local Avatar is supported. See the [Hermes setup and capability guide](docs/HERMES-HUD.md).

**Connection:** the browser on `:3000` talks to the HUD API on `:3001`. For Hermes, the
API uses a private MCP bridge and an authenticated companion on loopback `:8643`;
it does not connect directly to or restart your ordinary Hermes gateway. Hermes HUD
acceptance passed on Mac and Ubuntu under Windows WSL2; native Windows uses WSL.

Spec 148 delivers the shared HUD connection. **NetClaw 1.8.0 / spec149 adds Hermes
iN2N/eN2N and Mobile Ask Border** through protected execution. The initial qualified
profile is subnet calculation; media attachments and production Hermes confinement
remain unavailable. See [setup, mobile versions and tested scope](docs/HERMES-FEDERATION.md).
[Runtime installation details](#agent-runtime--openclaw-or-hermes) · [Acceptance and exact tested platforms](specs/148-hermes-hud-integration/closure.md)

The function-first HUD opens on standard Chat, with a Chat / Canvas interface switch,
selected-runtime operations panels, Basic/Advanced presentation and detailed Jev views.
OpenClaw also offers its native interface in a separate tab. Saved conversations survive
refresh; runtime and usage indicators show available evidence rather than assumed values.
See the [HUD guide](docs/HUD-FUNCTION-FIRST.md) for the broader workspace.

## RAG — answers grounded in your documents

Teach NetClaw your vendor guides, standards, customer designs and runbooks. Upload through Slack or the HUD RAG panel, ingest a local file, or preview a URL crawl before importing it. PDF, Markdown, HTML, text, JSON (including OpenAPI and Swagger), and modern Office formats are supported; legacy Office conversion uses optional LibreOffice.

Hybrid semantic and keyword search, local reranking and structure-aware chunks return **cited passages with document, section and page context**. Retrieval runs locally after the models are installed. NetClaw can refine a search within a bounded budget and report when the corpus cannot answer. Uploaded knowledge stays separate from the agent's experiential memory; captured network snapshots are opt-in and carry their age.

Try: *“Using our uploaded design guide, explain the intended BGP policy and cite the relevant sections.”* Then ask for a live device check to compare intent with current state.

[Setup, formats and retrieval pipeline](mcp-servers/rag-mcp/README.md) · [Consented knowledge sharing between peers](N2N-PEERING-NETCLAWS.md)

On the R18 feature branch, named users on protected Borders can carry personal findings into a fresh conversation. Owners can inspect, correct, export and erase those memories in HUD, VS Code and Mobile. The default retention is 90 days from capture, set by the shared retention policy ([docs/RETENTION.md](docs/RETENTION.md)). [Personal memory setup and qualification](specs/207-personal-memory/quickstart.md)

## GCF — compact network evidence

GCF gives participating MCP integrations a compact representation of structured tool results: tabular encoding for repeated records, graph encoding for topology, and optional session references and deltas for repeated queries. This reduces repetitive payload text so more useful network evidence can fit into a model's context. The serializer retains source data and falls back to JSON when encoding fails.

Choose `NETCLAW_GCF_MODE=full`, `graph`, `generic` or `off`; session/delta behavior also requires the caller to enable it. Savings depend on the payload and model. The recorded 1,000-node fixture used **98,859 graph-output characters versus 139,881 compact-JSON characters** (about 29% less); serializer token counts use a characters/4 estimate, not a model tokenizer or a guaranteed billing reduction.

Optional: `NETCLAW_TABULAR_FORMAT=bpp` encodes flat, non-graph results (the payloads that would otherwise use the GCF generic profile) with [bpp](https://github.com/E7lektronXF/bpp) instead. It requires `pip install bpp-format`, is off by default, never affects graph, session or delta encoding, and falls back to GCF generic if bpp is missing or its round trip is not lossless.

[Serializer and mode reference](src/netclaw_tokens/gcf_serializer.py) · [Recorded benchmark](specs/124-flagship-audit/evidence/gcf-cost-cached.json) · [Reproduce the benchmark](benchmarks/audit124/gcf_cost.py)

## NetClaw Mobile — your network in your pocket

The Flutter client brings the Border to **iOS and Android**. Enroll with a single-use QR token, ask by text or voice, scan a device QR/deep link, and receive answers with the responding claw identified. A dashboard, conversation history, feed and approvals view keep the operator connected away from the desk.

Resolve approval requests with device biometrics and attach camera/microphone captures to an investigation. The phone is an NCFED edge member with device-native capabilities; the Border handles agent reasoning. Explicit notifications can reach a connected phone, with platform push fallback when configured. Existing authorization and audit rules still apply.

Generate your enrollment code in the **HUD Mobile** panel or the **VS Code Mobile & edge** view. The QR is single-use, expires automatically, and disappears when consumed. Your phone retains its identity for reconnects. [Step-by-step enrollment](docs/MOBILE-ENROLLMENT.md).

[Build, enroll and use Mobile](mobile/netclaw-mobile/README.md) · [iOS release checklist](mobile/netclaw-mobile/APP-STORE-ROADMAP.md) · [Android release checklist](mobile/netclaw-mobile/PLAY-STORE-ROADMAP.md)

## Zoom — network investigations in the meeting

Bring NetClaw into an incident call through **Zoom Realtime Media Streams**. With listening enabled, transcript and chat context can trigger network investigations through the existing Border and specialist routing. The Zoom App side panel shows status and returned evidence, with an optional camera overlay.

Live meeting context and historical meeting search serve different purposes: RTMS supplies the current conversation; the official Zoom Meetings MCP can supply prior meeting context where configured. Historical connectivity is environment-dependent. Meeting requests retain the same device-write approval gates as other channels.

[RTMS setup, tools and deployment boundaries](mcp-servers/zoom-rtms-mcp/README.md) · [Meeting intelligence specification](specs/118-zoom-meeting-intelligence/spec.md)

## Function-first HUD

Start with standard Chat, switch to Canvas for branching investigations, or open the native
OpenClaw interface in a separate tab. The local operations workspace also provides Claw/MCP drill-downs,
reported LLMs, Jev assessments, RAG uploads and retrieval, Tokenomics, service Logs,
masked Configuration, Security mode/enforcement panels, and Documentation. Basic/Advanced presentation and optional
Three.js views keep evidence accessible. See the [HUD guide](docs/HUD-FUNCTION-FIRST.md).
The service remains local to the host; the new UI does not change its access controls.

## VS Code Extension

Bring your existing NetClaw into **Visual Studio Code**. The [NetClaw extension](https://marketplace.visualstudio.com/items?itemName=NetClaw.netclaw) gives you a themed operations workbench alongside your code, configuration and documentation. It connects to the NetClaw you already run on OpenClaw or Hermes; available actions follow that runtime's capabilities.

**Install:** search Extensions for **NetClaw** by publisher **NetClaw**, or use:

```bash
code --install-extension NetClaw.netclaw
```

Use VS Code **1.102 or later** on macOS or Linux. On Windows, open your intended WSL distribution and install the extension **in WSL**. Existing Remote SSH workspaces are supported; loopback addresses refer to the extension host. Browser VS Code and native Windows runtime hosting are not supported.

Start your NetClaw HUD, open the NetClaw Activity Bar, and choose **Add existing NetClaw**. Give the connection a friendly nickname such as `My Mac lab`, enter its HUD **API** address—normally `http://127.0.0.1:3001`—and review the returned installation identity. Start the updated HUD to enable full Testbed and scoped MCP editing; updating the extension alone cannot add those API routes.

| Work in the editor | What you can do |
| --- | --- |
| **Chat, Canvas and Avatar** | Talk to the selected runtime, branch investigations and use bundled local characters beside the same Chat. Select file/context content explicitly. |
| **RAG knowledge** | Browse collections, upload selected documents and search cited passages with source and staleness context. |
| **Testbed inventory** | Add, edit and remove devices through cards or advanced YAML. Import YAML, JSON or basic CSV, preview changes, review saves, export and inspect recovery copies. |
| **MCP configuration** | Open integration-specific fields, keep/replace/clear values, inspect shared settings and review supported setup actions. Existing secret values stay private. |
| **DefenseClaw and OpenShell** | Inspect status, permissions, redacted policy YAML and logs. Review supported connector tool rules or sandbox network-policy changes, with explicit acknowledgment when protection may weaken. |
| **Operations and federation** | Inspect reported Risk/peer state, BGP relationships, tokenomics, logs, audit evidence, mobile/edge and Science Officer observations. |
| **Copilot, Claude Code and Codex** | Opt into the scoped assistant interface for inspection/proposals and separately enable delegated NetClaw requests. Existing runtime authorization still applies. |

Cards, labeled forms, search and filters follow light, dark and high-contrast editor themes. The interactive 3D BGP view uses reported sessions and includes an accessible list. It does not infer physical cabling or health.

Changes retain their review boundaries: Testbed saves do not connect devices, saved MCP configuration does not prove endpoint access, and stored security policy does not prove traffic enforcement. Supported actions depend on the installed runtime and native CLI capabilities.

**VS Code 1.1.0 (Spec152):** the upper Connections panel now opens the six runtime workspace Markdown files for reading, reviewed edits and upload/overwrite, with no delete. It also provides reviewed Start/Stop/Restart for the selected installation’s verified owned services, offline Start and Save & Restart. This is not in Marketplace 1.0.1. See [workspace controls and prerequisites](extensions/netclaw-vscode/README.md#workspace-files-and-claw-controls) and [verification](specs/152-workspace-claw-controls/verification.md). Source 1.11.0 supplies the required HUD discovery and native helper. See [release verification and platform limits](specs/152-workspace-claw-controls/release-verification.md), including WSL regular-file acceptance and intentional symlink refusal.

[Extension guide and setup](extensions/netclaw-vscode/README.md) · [Privacy](extensions/netclaw-vscode/PRIVACY.md) · [Exact 0.1.1 qualification and platform scope](specs/151-extension-experience/production-readiness.md)

## Resources

- [NetClaw Overview](https://www.seanmahoney.ai/guides/netclaw-overview/) — community guide

---

## Quick Install

**New in source 1.13.0 / extension 1.3.0 (Spec155):** [Guided Comms setup](docs/COMMS-SETUP.md) covers the complete documented OpenClaw/Hermes inventory, independent channel selection, private settings and access, plus eligible Twilio/Zoom tools. Configuration and provider readiness remain separate. See [release qualification and open WSL gates](specs/155-border-channel-setup/release-verification.md).

**Underlying separate-claw setup (Spec153):** [VS Code wizard](docs/GETTING-STARTED-VSCODE.md), [CLI Claw Plans](docs/CLAW-PLAN.md) and [assistant guidance](docs/ASSISTANT-INSTALL.md) now share a separate-home setup engine. A [deployment Spec Kit preset](docs/SPEC-KIT-CLAWS.md) stages the same native review. Existing claws are detected and preserved; each new claw has independent identity, credentials, services and connection. Extension 1.2.0 requires VS Code 1.109+. See [verification and open acceptance work](specs/153-ide-installer/verification.md) before real installation; the historical installer below retains its existing behavior.

```bash
git clone https://github.com/automateyournetwork/netclaw.git
cd netclaw
./scripts/install.sh          # interactive installer — pick exactly what you want
```

> **Run it as your normal user — not with `sudo`.** Under sudo, OpenClaw's config, your API keys, and all skills land in `/root/.openclaw` where your own `openclaw` can't see them. The installer refuses to run under sudo and instead asks before each specific command that needs root.

**On a VPS with Docker:** the [Hostinger template](docs/HOSTINGER.md) runs a single-user NetClaw from one Compose file, without the installer.

The installer opens an interactive TUI (pure bash — no dialog/whiptail needed): pick an install profile, then optionally fine-tune the exact MCP server list in an arrow-key checklist (Space to toggle, `a` all, `n` none). Only what you select gets installed.

**Install profiles:**

| Profile | What you get |
|---------|--------------|
| **Recommended** | Curated starter set: pyATS, NetBox, ServiceNow, GAIT audit trail, Chrome DevTools, nmap, diagrams, utilities |
| **Custom** | Hand-pick from every component in a categorized checklist |
| **Everything** | The classic full install — every component |
| **Cisco** | pyATS, ACI, ISE, Catalyst Center, Meraki, SD-WAN, CML, FMC, RADKit, ThousandEyes |
| **Multivendor** | Cisco + Juniper, Arista, Aruba, F5, NetBox, Nautobot |
| **Cloud** | AWS, Azure, GCP, Cloudflare, Terraform, Vault, GitHub |
| **Security** | ISE, FMC, Panorama, FortiManager, Check Point, Zscaler, Claroty, nmap, CVE |
| **Labs** | CML, ContainerLab, Batfish, protocol peering, N2N federation, SuzieQ |
| **Observability** | Grafana, Prometheus, Datadog, Splunk, PagerDuty, ThousandEyes, Kubeshark |
| **Minimal** | pyATS + audit trail + core utilities |

Scripted / non-interactive installs:

```bash
./scripts/install.sh --profile recommended        # any profile, no TUI
./scripts/install.sh --components "pyats netbox"  # exact component list
./scripts/install.sh --all                        # everything
./scripts/install.sh --list                       # see all components & profiles
```

The installer reports the host OS, version, architecture and component Python,
then checks the selected components before installing packages or changing runtime
configuration. Known unsupported components are disabled in the custom checklist;
explicit selections and profiles fail with all detected blockers rather than
silently dropping components. A full selection can therefore be blocked on macOS.

```bash
./scripts/install.sh --runtime hermes --preflight --components "panorama zabbix zoom-rtms"
./scripts/install.sh --preflight --all             # report all declared prerequisites; no installation
```

Preflight checks declared Python bounds, native SDK platforms, external commands
and Docker daemon availability. It does not prove package
resolution or vendor connectivity. Existing Python 3.12 is preferred for component
runtimes unless `NETCLAW_PY` is explicitly set; `python3` on PATH must still be 3.10+.
See [Python compatibility and prerequisites](docs/PYTHON-RUNTIME-MIGRATION.md).
### Filled `.env` and first-time setup

You can fill credentials before installing: copy `.env.example` to `.env` in the
NetClaw checkout, then edit and uncomment the settings you need. The installer
imports supported settings into `~/.openclaw/.env` **before onboarding starts**
(`~/.hermes/.env` for Hermes). It resolves the checkout path regardless of where
you run the installer. Existing runtime assignments, including empty ones, win;
conflicts are listed by variable name without printing values.

Onboarding still chooses your provider, model, gateway and channels. Reuse
detected credentials when the runtime offers that choice. Filling an API key
does not supply those other choices. Onboarding failure now stops installation
with an error instead of reporting completion.

For an existing installation, import without reinstalling components:

```bash
python3 scripts/import-env.py             # preview; writes nothing
python3 scripts/import-env.py --apply     # add missing runtime settings
# Hermes: add --runtime hermes to both commands
```

If OpenClaw has not been configured, continue with `openclaw onboard --install-daemon`.
For an already-running gateway, run `openclaw gateway restart` to load newly
imported settings. `./scripts/setup.sh` also imports before its platform questions;
skip platforms that are already configured. To replace an existing runtime value,
edit the runtime `.env` deliberately; import never overwrites it.

The importer accepts single-line dotenv assignments declared in `.env.example`,
keeps their literal syntax, skips blank values and obvious placeholders such as
`changeme`/`sk-ant-...`, and never executes or expands them. Quote values containing
`#`. Unknown names are reported for manual runtime configuration; malformed or
multiline records fail before any write. Destination writes are atomic with mode
`0600`; symlinks are refused. Generated MCP launcher paths remain installer-managed.
An inherited process variable can still take precedence over either dotenv file.

For a custom OpenClaw state directory, export `OPENCLAW_STATE_DIR` before import,
installation and later OpenClaw commands; `OPENCLAW_CONFIG_PATH` can select its
config file. For Hermes use `HERMES_HOME`. NetClaw retains its historical
`OPENCLAW_HOME` state-directory fallback in the installer/importer; prefer
`OPENCLAW_STATE_DIR` for consistency with upstream OpenClaw.

Current OpenClaw intentionally filters provider keys from a working-directory
`.env`; the durable runtime file is the appropriate location for them. See
[OpenClaw environment precedence](https://docs.openclaw.ai/help/environment).

### Agent runtime — OpenClaw or Hermes

NetClaw runs on top of an agent runtime. **OpenClaw** is the default. You can also run NetClaw on
**[Hermes](https://github.com/NousResearch/hermes-agent)** (Nous Research's
self-improving agent). The interactive installer asks which runtime to use;
scripted installs pick it explicitly:

```bash
./scripts/install.sh --runtime hermes --profile recommended
NETCLAW_RUNTIME=hermes ./scripts/install.sh --all
```

| | OpenClaw (default) | Hermes |
|---|---|---|
| Install | `npm install -g openclaw@2026.7.1-2` | [Pinned Hermes installation](docs/INSTALLER-TRUST.md) |
| Binary | `openclaw` | `hermes` (`~/.local/bin`) |
| State dir | `~/.openclaw/` | `~/.hermes/` (override with `$HERMES_HOME`) |
| Config | `openclaw.json` | `config.yaml` (`mcp_servers:`) |
| Skills | `workspace/skills/` | `skills/` |
| Onboard | `openclaw onboard --install-daemon` | `hermes setup` + `hermes gateway install` |
| Talk to it | `openclaw tui` | `hermes --tui` / `hermes chat` |

**Using an existing OpenClaw installation with a protected member?** Keep the interactive binary and workspace. A separate member can use the pinned OpenClaw 2026.10.35 CPU calculator images for ARM64 IPv4 or AMD64 IPv6. The [protected runtime guide](docs/PROTECTED-OPENCLAW.md) covers version checks, preview, enrollment, HUD approval and the separate named-user diagnostic path.

On a Hermes install the installer still deploys the same **MCP servers, skills,
SOUL, and platform credentials** — NetClaw's MCP registrations
(`config/openclaw.json` → `mcpServers`) are translated into Hermes'
`mcp_servers:` block by `scripts/openclaw-to-hermes-mcp.py` (paths made
absolute, `${VAR}` resolved from the shared `.env`, merged non-destructively).
Inspect the result with `hermes mcp list`.

> **Scope:** the runtime choice covers install, onboarding, gateway, MCP
> registration, skills, credentials and the shared HUD. Hermes HUD conversations
> use the protected companion's qualified tools. **Spec149 / 1.8.0** adds protected Hermes iN2N/eN2N execution and Mobile Ask Border.
> See [qualification and compatibility](docs/HERMES-FEDERATION.md); installed does not mean qualified.

For the shared HUD, install `--runtime hermes --add "subnet-calc hermes-hud"`,
then run `./scripts/netclaw hud select hermes "$HOME/.hermes"` and
`./scripts/netclaw hud`. See [Hermes HUD setup and limits](docs/HERMES-HUD.md).
The eight-tool conversation bridge is HUD-private and excluded from agent-native
registrations. Windows uses the Linux launcher inside Ubuntu on WSL2.

## A Risk of NetClaws (iN2N)

A **risk** is the (real) collective noun for a group of lobsters — and NetClaw is
a lobster. You can now run **a risk of NetClaws**: instead of one monolith
carrying every skill, run a group of **focused, specialized claws** coordinated by
a single **Border Claw**. You talk only to the Border; it routes each request to
the member that owns the capability (a CML claw, a pyATS claw, an Azure claw…) and
returns the result.

- **Focus & token economy** — each member carries only the skills it needs.
- **Least privilege** — each member gets *only* its integration's secrets.
- **One door** — the Border is the single interface, single external identity, and
  single audit trail; members dial it outbound (no ngrok, no mesh, no inbound
  ports — co-located or across clouds). Any provider/model per claw (incl. local
  Ollama). Cold/on-demand members spin up on first use.

At install you pick **standalone**, **Border**, or **Member**. This is the
*internal* counterpart to N2N federation between different operators (eN2N). A
classic standalone NetClaw is just "a risk of one, its own Border."

> **NCFED is documented as an IETF Internet-Draft** — `draft-capobianco-ncfed-00`
> (Experimental), specifying the wire protocol (BGP-multiplexed discrimination,
> 13-octet handshake, framing, eN2N consent + iN2N TOFU trust models) for the IETF
> `agentproto` effort: [`docs/ietf/draft-capobianco-ncfed-00.md`](docs/ietf/draft-capobianco-ncfed-00.md).

> **Claw Certification (feature 060)** closes the eN2N crypto gap: federation
> channels are TLS-encrypted and certificate-authenticated — **domain-verified**
> (ACME/Let's Encrypt via DNS-01, identity bound to a DNS name you own, not the
> tunnel) or **pinned** self-signed TOFU. The Border is its risk's CA so members
> verify the hub (mutual auth); credentials auto-rotate before expiry. Enable with
> `N2N_CERT_MODE=on|enforce`; existing claws upgrade in one command
> (`scripts/patch-claw-certs.sh`). New to peering? See
> [docs/N2N-FEDERATION-GUIDE.md](docs/N2N-FEDERATION-GUIDE.md).

### No open ports with OpenZiti (spec 291)

Optional. The Border binds an [OpenZiti](https://openziti.io) service by name instead of opening TCP ports 11790,
11791 or 1179, and members and peers dial that service. Only identities the OpenZiti admin authorizes can reach it.
NetClaw's TLS, pinning, enrollment tokens and consent are unchanged. Works for a classic Border, a registry Border and
classic eN2N between Borders. Guide: **[N2N over OpenZiti](docs/N2N-OVER-OPENZITI.md)**; what changes for an operator:
[before and after](docs/N2N-OPENZITI-BEFORE-AFTER.md).

### Production mode — enforced, honest, and durable (feature 057)

`N2N_RISK_MODE=production` **enforces**, fail-closed, rather than merely flagging.
Layered, production-grade security — and posture that never lies:

- **Member sandbox — host-level kernel confinement.** Each member runs as a
  hardened `systemd` unit (`NoNewPrivileges`, `ProtectSystem=strict`, the operator's
  master `.env` made inaccessible, private `/tmp`, and syscall/namespace limits on
  native Linux); on-demand members cold-start in a transient hardened `systemd-run`
  unit. The member keeps its real tools/network but is kernel-confined. *(OpenShell
  containers were evaluated and rejected for live-infra members — empty,
  egress-denied sandboxes; host confinement is what actually works.)*
- **Model-guard — DefenseClaw LLM guardrail proxy.** Model I/O routes through the
  DefenseClaw Go proxy (`:4000`) for prompt/response inspection; member skill/MCP
  sets are DefenseClaw **component-scanned** before they run. If the guard is
  unavailable, delegations fail closed (no silent bypass to a direct provider).
- **Audit — GAIT immutable git trail.** Every delegation/enrollment/removal/
  quarantine is committed to `~/.openclaw/n2n/gait/` (append-only) on both Border
  and member sides, cross-referenced to the SQLite audit.
- **Least-privilege secrets** by construction — each member gets only its
  integration's `.env` slice; the sandbox hides the master `.env`.
- **Honest posture** — `testing` / `production — enforced` / `production — DEGRADED
  (<controls> missing)`; **never** a false enforced claim. Per-control policy:
  containment gap (sandbox / model-guard) **blocks**; audit-only gap (GAIT) **runs
  flagged `audit-degraded`**; `N2N_STRICT_ALL=1` blocks on any gap.
- **Durable runtime** — mesh daemon + always-on members as `systemd --user`
  services (`Restart=always`), generated by `scripts/in2n-services.py`; fault
  isolation distinguishes daemon vs member vs backend.
- **A2A cards** advertise the risk's **posture** and **LLM capability** (model +
  guarded flag) so federated peers see a neighbour's security + reasoning tier.

**Token/context economy:** the monolith loaded ~194 skills + ~37–52 MCP servers
(hundreds–thousands of tool schemas) into *every* turn. A risk runs a lean Border
(**0 domain skills**, ~32 broker tools) that routes to members carrying **~3
specialty skills + 1 vendor MCP** each — roughly a **15–30× reduction in per-claw
tool-schema context**, plus tiered models (Opus Border, Sonnet/Haiku/Ollama
members). See [docs/N2N-RISK.md](docs/N2N-RISK.md#token--context-economy--the-whole-point)
and [specs/057-in2n-production-enforcement](specs/057-in2n-production-enforcement/).

**→ Full guide: [docs/N2N-RISK.md](docs/N2N-RISK.md)** · external peering:
[N2N-PEERING-NETCLAWS.md](N2N-PEERING-NETCLAWS.md) · already federated with a peer?
[docs/N2N-RISK-MIGRATION-FOR-PEERS.md](docs/N2N-RISK-MIGRATION-FOR-PEERS.md)

Whatever you pick, the installer then runs a two-phase setup:

**Phase 1: `openclaw onboard`** (OpenClaw's built-in wizard)
- Pick your AI provider (Anthropic, OpenAI, Bedrock, Vertex, 30+ options)
- Set up the gateway (local mode, auth, port)
- Connect channels (Slack, Discord, Telegram, WhatsApp, etc.)
- Install the daemon service

**Phase 2: `./scripts/setup.sh`** (NetClaw platform credentials)
- Network devices (testbed.yaml editor)
- Platform credentials — **only for the components you installed** (your selection is remembered in `~/.openclaw/netclaw-components.conf`)
- Your identity (name, role, timezone for USER.md)

After setup, start NetClaw:

```bash
openclaw gateway              # terminal 1
openclaw tui                  # terminal 2
```

Reconfigure anytime:
- `openclaw configure` — AI provider, gateway, channels
- `./scripts/setup.sh` — network platform credentials
- `./scripts/install.sh` — add or remove MCP servers (re-run keeps your current selection preselected)

---

## NetClaw on a Nexus switch

During a virtual data center test one leaf reported 98% CPU. Its neighbor independently saw a capacity problem when it compared the two switches. Both sent their observations to the existing Itential Gateway. The traffic probes still passed. After two distinct clean samples, both agents recorded recovery and kept the unrelated clock and control-plane warnings open.

**NexusClaw** runs a Border and four Risk members on each leaf for NetBox, Cisco PSIRT, CVE and pyATS. Sign in with switch AAA at `/edge`. Follow a MAC, ARP or EVPN binding, inspect QoS and on-box header samples, or request an independent read from a pinned peer. The existing Itential Gateway receives bounded incident reports and offers Jev advice. Use `/viz` for the flow river and fabric views, `/chat` for local questions and `/chat/canvas` for the workspace. Reviewed changes follow a separate proposal, approval, apply and verification workflow.

The [parent health card](docs/nexusclaw/README.md#interpret-the-40-checks) separates fabric incidents from specialist findings. Its 40 checks include switch gauges, routing, telemetry, member availability and evidence from Cisco PSIRT, NVD, NetBox and pyATS. The [CVE result](docs/nexusclaw/README.md#interpret-security-results) includes dated CISA KEV coverage when available. A successful lookup leaves device applicability open. The operator can open the named switch over HTTPS. Expired reports display as stale. In the [two-leaf verification](specs/9001-nexusclaw/verification.md#live-parent-verification-on-december-31) both cards stayed yellow with no open fabric incidents because each had four specialist results to review.

The CML lab used two Nexus 9300v switches, an IOS core and four logical endpoints. Software on the switches exported sampled records from explicitly selected fabric ports. Private HTTPS transport, external credentials and full Genie parsing ran off the switches. The [measured comparison](specs/9001-nexusclaw/card-parity.md) identifies unsupported hardware signals, direct Slack delivery and browser enrollment limits.

[Install and operate NexusClaw](docs/nexusclaw/README.md) · [MCP tools](mcp-servers/catalyst-edge-mcp/README.md) · [Compare with CatClaw](specs/9001-nexusclaw/parity.md) · [Review the evidence](specs/9001-nexusclaw/verification.md)

## NetClaw on a Catalyst 9300 (Edge Border, under development)

A NetClaw Border can run **on the switch itself** as an IOx app: it speaks BGP, OSPF and IS-IS, takes syslog, SNMP traps, NetFlow and gNMI, and a small set of read-only members
(CVE, PSIRT, NetBox, pyATS) do the checks, one at a time, in the switch's 2 GB app pool. The gateway sleeps when idle and wakes on the first message.
It federates (NCFED) with your other claws, so capabilities such as Jev can live on a claw elsewhere and be used from the switch.

- **[CatClaw: the full guide to NetClaw on a Catalyst 9300](docs/catclaw/README.md)** (what it is, a step-by-step DevNet sandbox walkthrough, quick start, dashboard tour, safety model, troubleshooting)
- Hand-off and replication guide (sandbox or your own switch): [docs/NETCLAW-ON-CATALYST.md](docs/NETCLAW-ON-CATALYST.md)
- **Setting up your host: DNS, proxy and the path to the Internet** (including Cisco's `name-server0`, `--dns` and `-e http_proxy` app-hosting settings): [docs/EDGE-HOST-NETWORKING.md](docs/EDGE-HOST-NETWORKING.md)
- Members: core, remote over NCFED, standalone, the cold gateway and shared memory: [docs/EDGE-MEMBERS.md](docs/EDGE-MEMBERS.md)
- The parent switch: the full reference configuration (paste-ready, with undo blocks) and things to try: [docs/EDGE-PARENT-SWITCH-CONFIG.md](docs/EDGE-PARENT-SWITCH-CONFIG.md) and [deploy/catalyst-edge/parent-switch-reference.cfg](deploy/catalyst-edge/parent-switch-reference.cfg)
- Local routing peers: [docs/EDGE-LOCAL-PEERING.md](docs/EDGE-LOCAL-PEERING.md)
- NetClaw Mobile on the Edge Border (QR enrollment with the switch login, CatClaw area): [docs/EDGE-MOBILE.md](docs/EDGE-MOBILE.md)
- CatClaw in VS Code (Edge profile: connect with the switch login, native findings/timeline/cards/members views, Problems, status bar, `@catclaw` chat; unpublished candidate): [docs/EDGE-VSCODE.md](docs/EDGE-VSCODE.md)

## NetClaw in GCP

Run Borders and Members in Google Cloud, on-prem, or a mix, and build an HA or distributed Risk. Start from
`./scripts/install.sh` (answer yes to *Deploy ... to Google Cloud*), the VS Code command **NetClaw: Deploy a Border or
Member to GCP**, or `python3 scripts/netclaw-gcp.py`. Full guide: **[NetClaw in GCP](docs/NETCLAW-IN-GCP.md)**.

> !! NOT BEHIND ANY AUTHENTICATION !!
> A NetClaw deployment in GCP has NO sign-in, NO users and NO access control today.
> Anyone who can reach a Border or Member endpoint URL can use it.
> Keep every URL and IP address private. Do not publish, paste or share them.
> The scripted GCP deployment still runs open-lab. For NetClaw 2.0 sign-in, SSO and roles, use the guided multi-user setup in docs/ADMIN-GUIDE.md.
> Protected Borders on cloud topologies are qualified in the [R20A matrix](specs/209-r20a-audit-enterprise-gaps/matrix.md), not by this guide.
> Experiment freely (GCP, on-prem or a mix, HA Risk, distributed Risk) with this limit in mind.

## NetClaw in Azure

Run Borders in Microsoft Azure, alone or as a three-region HA group, attach hosted-Sonnet Members, and pair the group with a GCP group
(see [multi-cloud mesh](docs/NETCLAW-MULTICLOUD-MESH.md)). Azure is a cost-capped **operator path** (USD 25 cap, pause at USD 15, ledger
and watchdog) built on the same sandboxed Border (OpenShell + DefenseClaw) proven on GCP. Start from `./scripts/install.sh` (answer yes to
*Plan a NetClaw Border or HA group in Microsoft Azure*, which runs only a read-only preflight and prints the commands), or follow
**[NetClaw in Azure](docs/NETCLAW-IN-AZURE.md)**. Connect from VS Code with **NetClaw: Add Connection → Cloud Border**.

> !! NOT BEHIND ANY AUTHENTICATION !!
> A NetClaw deployment in Azure has NO sign-in, NO users and NO access control today.
> Anyone who can reach a Border endpoint URL can use it.
> Keep every URL and IP address private. Do not publish, paste or share them.
> The scripted Azure deployment still runs open-lab. For NetClaw 2.0 sign-in, SSO and roles, use the guided multi-user setup in docs/ADMIN-GUIDE.md.
> Protected Borders on cloud topologies are qualified in the [R20A matrix](specs/209-r20a-audit-enterprise-gaps/matrix.md), not by this guide.
> Experiment freely (Azure, GCP, on-prem or a mix, HA Risk) with this limit in mind.

## Enterprise Security (DefenseClaw + OpenShell)

NetClaw includes enterprise-grade security via **Cisco DefenseClaw** and **NVIDIA OpenShell**:

| Layer | Technology | Protection |
|-------|------------|------------|
| **Container** | NVIDIA OpenShell | Docker-based sandbox with YAML policies |
| **Guardrails** | Cisco DefenseClaw | LLM inspection, tool call filtering |
| **Scanning** | CodeGuard | Credential detection, injection prevention |
| **Audit** | SQLite + SIEM | Full compliance logging |

### Enable Security

```bash
# During install (recommended)
./scripts/install.sh
# Answer 'y' to "Enable DefenseClaw + OpenShell?"

# Or enable later
./scripts/integrations/defenseclaw-enable.sh
```

### Run NetClaw Securely

```bash
# One-command secure startup (recommended)
./scripts/netclaw-secure-start.sh

# Then connect to sandbox:
openshell sandbox connect netclaw
export HOME=/sandbox
openclaw gateway run &
openclaw tui
```

```bash
# Or guardrails only (no container)
defenseclaw setup guardrail --mode action
claw
```

**[Full security guide >>>](docs/DEFENSECLAW.md)**

---

## Visual HUD

<p align="center">
  <img src="ui/netclaw-visual/logos/netclawvisualhud.png" alt="NetClaw Visual HUD — operations workspace" width="800">
</p>

The capability catalogue covers currently 199 MCP integrations and 277 skills; configured entries are not proof of live connectivity.

The function-first HUD opens on standard Chat, with an operations dashboard and a preserved, branching
**Canvas** workspace. Inspect internal Claws, mobile edges and external neighbours;
drill into reported MCPs and LLM identities; compare Jev evidence; upload/search RAG;
review token usage, estimates and budgets; inspect LAB/production mode, DefenseClaw and OpenShell; filter service logs; and browse guides,
CLI declarations, MCP signatures and the HUD OpenAPI reference. Three.js views are
optional companions to the panels and tables. Configured capabilities, recorded
usage and estimates stay distinct from verified live state.

On Windows, start the gateway and Visual HUD together by double-clicking
`Start-NetClaw.cmd`, or from PowerShell:

```powershell
.\Start-NetClaw.ps1
```

The launcher verifies Node.js, npm, and OpenClaw; installs Visual HUD
dependencies on the first run; avoids starting duplicate services; waits for
the configured gateway port plus ports 3000 and 3001; and opens Canvas Chat. Use
`.\Start-NetClaw.ps1 -Interface HUD` to open the main dashboard instead,
or add `-NoBrowser` when you only want to start the services.

```bash
cd ui/netclaw-visual
npm install
npm run dev                   # then open http://localhost:3000
```

Requires the OpenClaw gateway to be running for live chat (`openclaw gateway run`).
After updating your checkout, run `scripts/upgrade-hud.sh --check` from the repository
root, then `scripts/upgrade-hud.sh --apply` to rebuild. Add `--install-deps` only when
the lockfile dependencies need installation. This helper preserves configuration,
security modes and Canvas storage; it does not pull Git or restart services.

[HUD guide](docs/HUD-FUNCTION-FIRST.md) · [Logging guide](docs/LOGGING-GUIDE.md) · [Security modes](docs/SECURITY-MODES.md) ·
[CLI/interface reference](docs/reference/CLI-REFERENCE.md) · [HUD OpenAPI](docs/reference/hud-openapi.json) ·
[Setup and legacy utilities](ui/netclaw-visual/README.md) ·
[Identity lifecycle](docs/IDENTITY-LIFECYCLE.md) · [Local access keys](docs/LOCAL-ACCESS-KEYS.md) · [Integration credentials](docs/INTEGRATION-CREDENTIALS.md) · [Retention](docs/RETENTION.md) · [Dependency policy](docs/DEPENDENCY-POLICY.md)

---

## What It Does

<details>
<summary>Full platform capability overview</summary>

A CCIE-level AI network engineering coworker. Built on [OpenClaw](https://github.com/openclaw/openclaw) with Anthropic Claude, 277 skills, and 199 MCP integrations for complete network automation with ITSM gating, source-of-truth reconciliation, immutable audit trails, gNMI streaming telemetry, NetFlow/IPFIX flow telemetry, Canvas/A2UI inline network visualizations, packet capture analysis, GitHub config-as-code, GitLab DevOps (issues, merge requests, pipelines, repositories, wikis), Jenkins CI/CD (job monitoring, build triggering, log analysis, SCM tracking), Chrome DevTools browser automation (visualization render QA, controller GUI gap-filling, undocumented API discovery, headless or watchable-headed), Computer Use full-desktop automation (legacy desktop-only tools with no browser or API path, virtual XFCE desktop with VNC/noVNC Watch Mode), Cisco CML lab simulation, ContainerLab containerized network labs, Cisco NSO orchestration, Cisco SD-WAN vManage monitoring, Grafana observability (dashboards, Prometheus, Loki, alerting, incidents), Prometheus direct PromQL monitoring, Kubeshark Kubernetes traffic analysis, Cisco Meraki Dashboard management, Cisco ThousandEyes network intelligence, AWS and Azure cloud networking, Cisco Secure Firewall policy auditing, Check Point Security (15 MCPs: policy, threat intel, gateway, SASE, malware), Itential network orchestration, Juniper JunOS device automation, Arista CloudVision Portal monitoring, F5 BIG-IP pyATS iControl REST coverage, Infoblox DDI, Palo Alto Panorama, FortiManager, Batfish offline configuration analysis, UML diagram generation, EVPN/VXLAN fabric workflows, live BGP/OSPF control-plane participation, OSPF/IS-IS link-state and BGP topology analysis over stored Topolograph snapshots, nmap network scanning, gtrace path analysis and IP enrichment, Slack-native operations, Cisco WebEx-native operations, Microsoft 365 integration, Twilio voice/SMS, Twitter/X integration, Claroty OT/IoT asset management, Forward Networks digital twin, Ollama local LLM routing, an offline agentic RAG document knowledge base (cited answers from user-uploaded vendor guides and standards), layered Memory MCP, MemPalace persistent AI memory, and Lantronix Percepxion/SLC out-of-band console-server management (fleet-wide and direct single-device), and Tines automation stories (read, build, change and run, gated and confirmed).

</details>

NetClaw is an autonomous network engineering agent powered by Claude that can:

- **Monitor** device health — CPU, memory, interfaces, hardware, NTP, logs — fleet-wide in parallel
- **Troubleshoot** connectivity, routing adjacencies, performance, and flapping using OSI-layer methodology with multi-hop parallel state collection
- **Analyze** routing protocols — OSPF (LSDB, LSA types, area design), BGP (11-step path selection, NOTIFICATION codes), EIGRP (DUAL states)
- **Audit** security posture — ACLs, AAA, CoPP, management plane hardening, CIS benchmarks, ISE NAD verification, NVD CVE scanning
- **Discover** topology via CDP/LLDP, ARP, routing peers — reconcile against NetBox cables
- **Configure** devices with full ITSM-gated change management — ServiceNow CR, baseline, apply, verify, rollback
- **Reconcile** NetBox or Nautobot source of truth against live device state — flag IP drift, undocumented links, missing interfaces; query Nautobot IPAM for IP addresses, prefixes, VRF/tenant/site filtering when the org uses Nautobot instead of NetBox
- **Manage** ACI fabric — health audits, policy analysis, safe tenant/VRF/BD/EPG changes with fault delta rollback
- **Investigate** endpoints via ISE — auth history, posture, profiling, human-authorized quarantine
- **Audit** Cisco Secure Firewall policies via FMC — search access rules by IP/FQDN, resolve FTD device policies, cross-FMC consistency checks, and SGT-based policy review
- **Operate** Infoblox DDI — inspect DNS zones and records, DHCP scopes and leases, and IPAM utilization before address-related changes
- **Inspect** Proxmox VE clusters via [rustproxmoxmcp](https://github.com/mechubsec/rustproxmoxmcp) — cluster health, nodes, VMs and LXC guests, storage, snapshots, tasks and firewall rules, addressed by cluster and VMID; read-only agent token, protected guests refused ([docs/PROXMOX.md](docs/PROXMOX.md))
- **Inspect** Cisco Meraki infrastructure via Cisco's official remote MCP — 494 **read-only** Dashboard capabilities behind 2 tools: org inventory, networks, devices, wireless SSIDs, RF profiles, Air Marshal, switch ports and ACLs, MX L3/L7 firewall rules, site-to-site VPN, content filtering, security events, loss/latency history, and the configuration change audit. Writes are structurally absent upstream — changes are made in the dashboard
- **Inspect** UniFi Network controllers via [rustunifimcp](https://github.com/mechubsec/rustunifimcp) — sites, devices, clients, networks, firewall policy, statistics, and site health, topology and traffic-flow reports, addressed by controller name; read-only by default, with opt-in lab and two-person change sets the agent cannot approve ([docs/UNIFI.md](docs/UNIFI.md))
- **Audit** Palo Alto Panorama and FortiManager estates — policy search, device-group/ADOM/package review, NAT validation, push-sync state, and rule audit-comment compliance
- **Monitor** network paths via Cisco ThousandEyes — synthetic test results, agent health, hop-by-hop path visualization (latency, loss, MPLS labels per hop), BGP route analysis (AS path, reachability, origin validation), outage investigation, anomaly detection, instant on-demand tests, endpoint VPN diagnostics, and AI-powered views explanations — via both community (9 tools, local stdio) and official (~20 tools, remote HTTP) MCP servers
- **Access** remote devices via Cisco RADKit cloud relay — discover device inventory, inspect device attributes and capabilities, execute CLI commands with timeout/truncation controls, and perform SNMP GET operations on air-gapped or cloud-unreachable devices without direct SSH/SNMP connectivity
- **Automate** Juniper JunOS devices via PyEZ/NETCONF — CLI command execution, configuration management, Jinja2 template rendering, device facts collection, and batch operations across router fleets
- **Monitor** Arista fabric via CloudVision Portal REST API — device inventory, event stream, connectivity monitor status, and device tag management for fleet-wide health assessment
- **Monitor** Cisco SD-WAN fabric via vManage API (read-only) — device inventory (vManage, vSmart, vBond, vEdge), WAN Edge serial/chassis details, device and feature templates, centralized policies, active alarms, audit events, interface statistics, BFD session health, OMP route analysis, DTLS/TLS control connections, and running config retrieval
- **Observe** infrastructure via Grafana (75+ tools) — search/view/modify dashboards, query Prometheus metrics with PromQL (interface traffic, CPU, BGP state, error rates, histogram percentiles), query Loki logs with LogQL (syslog, SNMP traps, application logs), manage alerting rules and contact points, track incidents with timeline activities, view OnCall schedules and current responders, annotate dashboards, render panel images, and generate deep links
- **Query** Prometheus directly (6 tools) — execute instant and range PromQL queries, browse available metrics with pagination, retrieve metric metadata (type, help, unit), inspect scrape target health and status, and verify Prometheus server availability. Supports basic auth, bearer tokens (Grafana Cloud, Thanos, Cortex), and multi-tenant org IDs
- **Inspect** Kubernetes traffic with Kubeshark (6 tools) — capture L4/L7 traffic across cluster pods, export pcaps for Wireshark analysis, create point-in-time snapshots, filter with KFL expressions, list TCP/UDP flows with RTT metrics, and get top-talker summaries. Automatic TLS decryption via eBPF. Dissects HTTP, gRPC, GraphQL, Redis, Kafka, DNS
- **Observe** network state with SuzieQ (5 tools) — query current and historical network state across 20+ tables, run BGP/OSPF/interface/EVPN assertions, get aggregated summaries, trace forwarding paths hop-by-hop, and discover value distributions. Time-travel queries for historical analysis
- **Troubleshoot** EVPN/VXLAN fabrics — VTEP reachability, VNI mapping, EVPN route-type inspection, multihoming state, and underlay/overlay correlation
- **Participate** in BGP and OSPF as a live routing peer — inject/withdraw routes, query RIB/LSDB, adjust LOCAL_PREF and OSPF cost, peer with real routers over GRE tunnels via native protocol speakers (RFC 4271/5340)
- **Trace** network paths with gtrace — advanced traceroute with MPLS label detection, ECMP path discovery, and NAT detection; continuous MTR monitoring with per-hop loss and jitter; distributed GlobalPing probes from 500+ worldwide locations; ASN ownership lookup, geolocation, and reverse DNS for IP enrichment
- **Scan** for CVE vulnerabilities against the NVD database with CVSS severity correlation and exposure confirmation
- **Manage** F5 BIG-IP load balancers — virtual servers, pools, iRules, stats, and change management
- **Audit** F5 BIG-IP via iControl REST API — LTM virtual servers, pools, nodes, 40+ monitor types, 60+ profile types, iRules, GTM wide IPs, system health (CPU, memory, disk), HA sync-status, certificates, analytics (HTTP, TCP, DNS, DoS), live-update signature freshness
- **Operate** Catalyst Center — device inventory, client monitoring, site management, and troubleshooting
- **Calculate** IPv4 and IPv6 subnets — VLSM planning, wildcard masks, allocation standards
- **Alert** via Slack — severity-formatted notifications, incident workflows, and user-aware routing
- **Alert** via Cisco WebEx — Adaptive Card-formatted notifications with interactive incident management buttons, threaded investigation, user-aware escalation via People API, and voice responses
- **Diagram** your network with Draw.io topology maps (color-coded by reconciliation status)
- **Visualize** protocol hierarchies as interactive Markmap mind maps
- **Render** inline Canvas/A2UI visualizations in chat — topology maps with health-colored nodes, real-time dashboards (CPU, memory, BGP, OSPF), severity-sorted alert cards, ServiceNow change request timelines, config/routing/ACL diffs, hop-by-hop path traces with ECMP and black hole detection, and aggregated health scorecards with drill-down
- **Generate** UML and infrastructure diagrams via Kroki — 27+ types including network topology (nwdiag), rack layouts (rackdiag), packet headers (packetdiag), protocol state machines, sequence diagrams, C4 architecture, Mermaid, D2, Graphviz, ERD — output as SVG, PNG, PDF
- **Reference** IETF RFCs and Wikipedia for standards-compliant configuration
- **Store** reports, config backups, and diagrams on SharePoint via Microsoft Graph
- **Generate** Visio topology diagrams from CDP/LLDP discovery and upload to SharePoint
- **Notify** via Microsoft Teams — health alerts, change updates, and report delivery to Teams channels
- **Analyze** packet captures — upload a pcap to Slack and NetClaw runs deep tshark analysis: protocol hierarchy, conversations, endpoints, DNS/HTTP extraction, expert info, and filtered inspection
- **Track** network changes in GitHub — create issues from findings, commit config backups, open PRs for changes, link to ServiceNow CRs
- **Manage** Jenkins CI/CD pipelines (16 tools via remote HTTP) — monitor job and build status, trigger parameterized builds with human-in-the-loop confirmation, analyze build logs with regex search, track SCM changes and correlate commits with builds, verify Jenkins health and authentication — via the official Jenkins MCP Server plugin (Streamable HTTP transport)
- **Track** Jira issues and Confluence pages (72 tools via stdio) — search issues with JQL, create and update issues with human-in-the-loop, transition through workflows, link issues, manage Confluence pages with CQL search, create postmortems and runbooks, cross-product incident-to-documentation workflows — via the community mcp-atlassian server (Cloud + Server/DC support)
- **Orchestrate** network services via Cisco NSO — retrieve device configs from NSO's CDB, check sync status, inspect operational state, discover service types and deployed instances, platform inventory, and NED management — all via RESTCONF from Slack
- **Simulate** network topologies in Cisco CML — create labs, add nodes, wire links, start/stop labs, execute CLI commands, capture packets on lab links, and manage CML users — all from natural language via Slack
- **Deploy** containerized network labs via ContainerLab — deploy multi-vendor topologies (SR Linux, cEOS, IOS XR, NX-OS, FRR, cRPD), inspect running labs, execute commands on nodes, and destroy labs when done — all through the ContainerLab API
- **Inspect** AWS cloud networking — VPCs, Transit Gateways, Cloud WAN, VPN tunnels, Network Firewalls, flow logs, ENI details, and route tables via 27 read-only AWS Network tools
- **Monitor** AWS CloudWatch — query metrics (VPN tunnel state, NAT GW drops, TGW traffic), check alarms, run Logs Insights queries, analyze VPC flow logs
- **Audit** AWS security — IAM users/roles/policies (read-only), CloudTrail API event history, credential rotation compliance, MFA enforcement
- **Analyze** AWS costs — service breakdowns, network cost drivers (NAT GW, TGW, VPN, data transfer), monthly trends, forecasts, anomaly investigation
- **Diagram** AWS architecture — render approved resource labels and connections as local SVG
- **Stream** gNMI telemetry from Cisco IOS-XE, IOS-XR, Juniper, Arista, and Nokia SR OS devices — structured YANG model queries, SAMPLE/ON_CHANGE subscriptions, ITSM-gated configuration changes, YANG capability browsing, and gNMI-vs-CLI state comparison
- **Audit** every action in an immutable Git-based trail (GAIT) — there is always an answer to "what did the AI do and why"
- **Track** token consumption and cost in real-time — every interaction displays input/output tokens, USD cost, and GCF savings. Session-level tracking with per-tool breakdown. Powered by Anthropic's `count_tokens()` API with local estimation fallback
- **Encode** tool responses with [GCF](https://gcformat.com) (Graph Compact Format), with JSON fallback. Generic encoding is checked for a lossless round trip. Graph summaries and deltas retain a complete authoritative source snapshot so metrics, errors, timestamps, and other fields are never silently dropped. Savings depend on the payload and mode; earlier 91–99% figures described reduced graph projections, not complete operational evidence. Configure `NETCLAW_GCF_MODE` as `full` (default), `graph`, `generic`, or `off`.
- **Remember** across sessions with [MemPalace](https://github.com/milla-jovovich/mempalace) — semantic search across all past sessions, temporal knowledge graph for network facts (upgrades, peer changes, maintenance windows) with validity windows, cross-domain navigation between wings, and per-agent diaries. Complements OpenClaw's file-based daily logs (`memory/YYYY-MM-DD.md`) with structured, searchable long-term memory — *"GAIT records what happened. MemPalace remembers why."*
- **Secure** production deployments with [DefenseClaw](https://github.com/cisco-ai-defense/defenseclaw) — Cisco AI Defense enterprise security: OpenShell kernel-level sandbox (Landlock, seccomp, namespaces), component scanning before execution, CodeGuard static analysis, LLM prompt/completion inspection, runtime guardrails, SQLite audit logging with SIEM export (Splunk HEC, OTLP) for SOC2/PCI-DSS/HIPAA compliance

---


## Check Point Security Integration

NetClaw integrates with Check Point's enterprise security platform through **15 official MCP servers**, providing AI-powered automation for firewall policies, threat intelligence, gateway diagnostics, SASE management, and malware analysis.

| Domain | MCP Servers | Capabilities |
|--------|-------------|--------------|
| **Policy Management** | management, policy-insights | Audit rules, suggest optimizations, NAT review |
| **Threat Intelligence** | reputation-service | IP/URL/file reputation lookups |
| **Gateway Diagnostics** | quantum-gw-cli, gw-connection-analysis | Health, ClusterXL, connection debug |
| **Threat Prevention** | threat-prevention | IPS signatures, IOC feeds, profiles |
| **SASE** | harmony-sase | Cloud-delivered security regions and apps |
| **Malware Analysis** | threat-emulation | File sandboxing and verdicts |
| **HTTPS Inspection** | https-inspection | SSL/TLS decryption policies |
| **More** | gaia, docs, spark, cpinfo, argos, logs | OS mgmt, docs search, MSP, diagnostics, ERM |

### Enable Check Point Integration

```bash
# During installation
./scripts/install.sh
# Answer "y" to "Enable Check Point Security Integration?"

# Or enable for existing installation
./scripts/integrations/checkpoint-enable.sh
```

### Example Queries

```
/checkpoint show me all firewall policies
/checkpoint check reputation of IP 185.220.101.1
/checkpoint show gateway health status
/checkpoint what IPS protections are available for CVE-2024-1234
/checkpoint cross-reference firewall rules with my CML lab topology
```

**Full documentation:** [docs/CHECKPOINT.md](docs/CHECKPOINT.md) | [Skill Definition](workspace/skills/checkpoint/SKILL.md)

---

## Optional Jev Science Officer

Border can consult Jev for evidence review, specialist selection, answer review,
diagnostic advice, change-plan review and incident triage. It invents typed questions
from the current human request and member evidence, then explains whether Jev's
assessment supported, challenged or changed the recommendation. Jev remains advisory;
existing device and change-approval gates retain authority.

Enable the **Jev Science Officer** installer component and configure a TypeSafe key or
compatible endpoint. Defaults are **$5/day** and **$0.25/use case**, with operator setup
and settings overrides. Sanitized evidence is the default; additional private hosted
disclosure needs exact scoped approval. See [setup, privacy and interpretation](docs/JEV-SCIENCE-OFFICER.md).
The RISK view shows the dedicated advisor separately from execution members.

## Architecture

```
Human (Slack / WebEx / WebChat / Mobile / Zoom) --> NetClaw (CCIE Agent on OpenClaw)
                                |
                                |-- KNOWLEDGE & CONTEXT:
                                |     MCP: RAG             --> Local document retrieval with citations
                                |     GCF serializer       --> Compact table/graph evidence for participating MCPs
                                |
                                |-- EDGE & MEETINGS:
                                |     NCFED Mobile         --> Phone chat, notifications, biometrics, capture
                                |     Zoom RTMS + App      --> Meeting context, investigations, evidence panel
                                |
                                |-- SCIENCE OFFICER (optional):
                                |     MCP: Jev --> typed advisory probabilities / compatible endpoint
                                |                  dynamic questions; no execution authority
                                |
                                |-- DEVICE AUTOMATION:
                                |     MCP: pyATS           --> IOS-XE / NX-OS / IOS-XR devices
                                |     MCP: Juniper JunOS   --> PyEZ / NETCONF (CLI, config, templates)
                                |     MCP: F5 BIG-IP       --> iControl REST (virtuals, pools, iRules)
                                |     MCP: Catalyst Center --> DNA-C API (devices, clients, sites)
                                |     MCP: Arista CVP      --> CloudVision REST API (inventory, events, tags)
                                |
                                |-- gNMI TELEMETRY:
                                |     MCP: gNMI MCP        --> gNMI Get/Set/Subscribe/Capabilities (10 tools)
                                |                              IOS-XR, Juniper, Arista, Nokia via pygnmi
                                |
                                |-- INFRASTRUCTURE:
                                |     MCP: Cisco ACI       --> APIC / ACI fabric
                                |     MCP: Cisco ISE       --> Identity, posture, TrustSec
                                |     MCP: NetBox          --> DCIM/IPAM source of truth (read-write)
                                |     MCP: Nautobot        --> IPAM source of truth (5 tools, alternative to NetBox)
                                |     MCP: Infrahub        --> Schema-driven SoT, GraphQL, branches (10 tools)
                                |     MCP: ServiceNow      --> Incidents, Changes, CMDB
                                |     MCP: Proxmox VE      --> Clusters, guests, storage, snapshots (read-only, 36 tools)
                                |
                                |-- MICROSOFT 365:
                                |     MCP: Microsoft Graph  --> OneDrive, SharePoint, Visio, Teams
                                |
                                |-- SECURITY & COMPLIANCE:
                                |     MCP: NVD CVE         --> NIST vulnerability database
                                |
                                |-- VERSION CONTROL:
                                |     MCP: GitHub           --> Issues, PRs, code search, Actions (Docker)
                                |
                                |-- PACKET ANALYSIS:
                                |     MCP: Packet Buddy     --> pcap/pcapng deep analysis via tshark
                                |
                                |-- NETWORK ORCHESTRATION:
                                |     MCP: Cisco NSO          --> Device config, sync, services via RESTCONF
                                |     MCP: Itential IAP       --> Config mgmt, compliance, workflows, lifecycle (65+ tools)
                                |
                                |-- FIREWALL SECURITY:
                                |     MCP: Cisco FMC          --> Access policy search, FTD targeting, multi-FMC
                                |     MCP: Check Point (15)   --> Policy, threat intel, gateway, SASE, malware (40+ tools)
                                |
                                |-- CLOUD-MANAGED NETWORKING:
                                |     MCP: Cisco Meraki       --> official remote MCP, 494 read-only capabilities via 2 tools
                                |     MCP: UniFi Network      --> Controllers, sites, devices, clients, health (13 read-only tools)
                                |
                                |-- NETWORK INTELLIGENCE:
                                |     MCP: ThousandEyes (community) --> Tests, agents, path vis, dashboards (9 tools, stdio)
                                |     MCP: ThousandEyes (official)  --> Alerts, outages, BGP, instant tests, endpoints (~20 tools, remote HTTP)
                                |
                                |-- REMOTE DEVICE ACCESS:
                                |     MCP: Cisco RADKit  --> Cloud-relayed CLI, SNMP, device inventory (5 tools, stdio)
                                |
                                |-- SD-WAN:
                                |     MCP: Cisco SD-WAN      --> vManage API (12 read-only tools: devices, templates, policies, alarms)
                                |
                                |-- OBSERVABILITY:
                                |     MCP: Grafana            --> Dashboards, Prometheus, Loki, alerting, incidents, OnCall (75+ tools via uvx)
                                |     MCP: Prometheus         --> Direct PromQL queries, metric discovery, target health (6 tools via pip)
                                |     MCP: Kubeshark          --> K8s L4/L7 traffic capture, TLS decryption, pcap export, flow analysis (6 tools, remote HTTP)
                                |     MCP: SuzieQ             --> Network state queries, assertions, summaries, path tracing (5 tools, stdio)
                                |
                                |-- PROTOCOL PARTICIPATION:
                                |     MCP: Protocol MCP      --> BGP/OSPF/GRE speakers (10 tools, scapy)
                                |
                                |-- LAB & SIMULATION:
                                |     MCP: Cisco CML         --> Lab lifecycle, topology, nodes, captures
                                |     MCP: ContainerLab      --> Containerized labs (SR Linux, cEOS, FRR) via API
                                |
                                |-- AWS CLOUD:
                                |     MCP: AWS Network        --> VPC, TGW, Cloud WAN, VPN, Firewall (27 tools)
                                |     MCP: AWS CloudWatch     --> Metrics, alarms, logs, flow log analysis
                                |     MCP: AWS IAM            --> Users, roles, policies (read-only)
                                |     MCP: AWS CloudTrail     --> API event audit trail
                                |     MCP: AWS Cost Explorer  --> Spending analysis, forecasts
                                |     MCP: AWS Diagram        --> Local SVG rendering
                                |
                                |-- GCP CLOUD (remote HTTP):
                                |     MCP: Compute Engine     --> VMs, disks, templates (28 tools)
                                |     MCP: Cloud Monitoring   --> Metrics, alerts, time series (6 tools)
                                |     MCP: Cloud Logging      --> Log search, VPC flow logs, audit (6 tools)
                                |     MCP: Resource Manager   --> Project discovery (1 tool)
                                |
                                |-- INLINE VISUALIZATION:
                                |     Skill: Canvas A2UI   --> Topology maps, dashboards, alerts, timelines, diffs, paths, scorecards
                                |
                                |-- UTILITIES:
                                |     MCP: Subnet Calc     --> IPv4 + IPv6 CIDR calculator
                                |     MCP: GAIT            --> Git-based AI audit trail
                                |     MCP: Wikipedia       --> Technology context
                                |     MCP: Markmap         --> Mind map visualizations
                                |     MCP: Draw.io         --> Network topology diagrams
                                |     MCP: UML MCP         --> 27+ diagram types via Kroki
                                |
                                |-- COLLABORATION:
                                |     Channel: Slack         --> Bidirectional via WebSocket (OpenClaw built-in)
                                |     Channel: Cisco WebEx   --> Bidirectional via webhooks (@jimiford/webex plugin)
                                |     MCP: Microsoft Graph   --> Teams, SharePoint, OneDrive, Visio
                                |
                                '     MCP: RFC Lookup      --> IETF standards reference
```

---

## OpenClaw Workspace Files

NetClaw ships with the full set of OpenClaw workspace markdown files. These are injected into the agent's system prompt at session start to define its identity, behavior, and operating procedures.

| File | Purpose | Loaded When |
|------|---------|-------------|
| **[SOUL.md](SOUL.md)** | Core personality, CCIE expertise, 12 non-negotiable rules, protocol knowledge base | Every session |
| **[AGENTS.md](AGENTS.md)** | Operating instructions: memory system, safety rules, change management workflow, Slack behavior, escalation matrix | Every session |
| **[IDENTITY.md](IDENTITY.md)** | Name, creature type, vibe, emoji — NetClaw's identity card | Every session |
| **[USER.md](USER.md)** | Your preferences, timezone, role, network details — personalization layer (edit this) | Every session |
| **[TOOLS.md](TOOLS.md)** | Local infrastructure notes: device IPs, SSH hosts, Slack channels, site info (edit this) | Every session |
| **[HEARTBEAT.md](HEARTBEAT.md)** | Periodic health checks: device reachability, OSPF/BGP state, CPU/memory, syslog scan | Every heartbeat cycle |

**How they work:** OpenClaw reads these files at session start and injects them under "Project Context" in the system prompt. Each file is capped at 20,000 characters. Sub-agents only receive AGENTS.md and TOOLS.md.

**What to customize:** Edit `USER.md` with your name, timezone, and preferences. Edit `TOOLS.md` with your device IPs, Slack channels, and site information. The rest define NetClaw's behavior and expertise — modify only if you want to change how the agent operates.

---

### NetClaw Pal

The HUD's fourth Chat interface, **Avatar**, offers selectable local John and Lobster 3D characters beside the existing Chat, preserving its configured model, conversation and approvals. Rotate, pan and zoom the character; enable the Mac system voice for local audio-reactive animation. Cloned voice, dedicated microphone input and custom-avatar import are follow-on work. Tavus remains an experimental, disabled-by-default stock-video foundation with its own key, bounded Free allowance and restricted agent; live hosted acceptance is pending. See [setup, recording guidance and limitations](docs/TAVUS-PAL.md) and [spec 144](specs/144-tavus-netclaw-pal/spec.md).

## MCP Servers (199)

Optional [Convergence](docs/CONVERGENCE.md) connects a separately operated observability service through three read-only tools: retained flow evidence and advisory VM Security findings. Its HUD hands bounded, same-window evidence to Canvas for investigation by the NetClaw Border. The `convergence-setup` skill installs the service itself from a pinned release, as a Docker trial, on K3s, or on a new K3s cluster on Proxmox. Standalone use remains supported; an OpenClaw Risk can use a focused Convergence member.

**Existing voice installations:** complete the [voice authentication migration](docs/VOICE-SECURITY.md) before restarting the upgraded Twilio webhook service. Callbacks now require valid signatures; alert triggers require a separate bearer token.

**FastMCP modernization:** see the [upgrade, rollback and compatibility guide](docs/FASTMCP-UPGRADE.md) for spec 141 and the remaining external exceptions.

> Adding one? Follow **[docs/ADDING-AN-MCP.md](docs/ADDING-AN-MCP.md)** and run
> `python3 scripts/dev/reconcile-mcp.py` before pushing — CI enforces it.

> Adding a new MCP server or skill? Run `python3 scripts/dev/verify-inventory-counts.py` before opening your PR — it computes the true skill/MCP counts from the codebase and flags any documentation that has drifted out of sync, so these numbers don't need to be manually recounted (see [spec 047](specs/047-docs-inventory-reconciliation/quickstart.md) for details).

| # | MCP Server | Repository | Transport | Function |
|---|------------|------------|-----------|----------|
| 1 | pyATS | [automateyournetwork/pyATS_MCP](https://github.com/automateyournetwork/pyATS_MCP) | stdio (Python) | Device CLI, Genie parsers, config push, dynamic test execution |
| 2 | F5 BIG-IP | [czirakim/F5.MCP.server](https://github.com/czirakim/F5.MCP.server) | stdio (Python) | iControl REST API — virtuals, pools, iRules, profiles, stats |
| 3 | Catalyst Center | [richbibby/catalyst-center-mcp](https://github.com/richbibby/catalyst-center-mcp) | stdio (Python) | DNA-C API — devices, clients, sites, interfaces |
| 4 | Cisco ACI | [automateyournetwork/ACI_MCP](https://github.com/automateyournetwork/ACI_MCP) | stdio (Python) | APIC interaction, policy management, fabric health |
| 5 | Cisco ISE | [automateyournetwork/ISE_MCP](https://github.com/automateyournetwork/ISE_MCP) | stdio (Python) | Identity policy, posture, TrustSec, endpoint control |
| 6 | NetBox | [netboxlabs/netbox-mcp-server](https://github.com/netboxlabs/netbox-mcp-server) | stdio (Python) | Read-write DCIM/IPAM source of truth |
| 7 | Nautobot | [aiopnet/mcp-nautobot](https://github.com/aiopnet/mcp-nautobot) | stdio (Python) | IPAM source of truth — IP addresses, prefixes, VRF/tenant/site filtering (5 tools, alternative to NetBox) |
| 8 | OpsMill Infrahub | [opsmill/infrahub-mcp](https://github.com/opsmill/infrahub-mcp) | stdio (Python) | Schema-driven SoT: nodes, search, GraphQL queries, and branch-isolated writes via Proposed Changes (10 tools + resources/prompts). Setup: `INFRAHUB_ADDRESS`, `INFRAHUB_API_TOKEN` |
| 9 | Itential IAP | [itential/itential-mcp](https://github.com/itential/itential-mcp) | stdio (Python) | Network automation orchestration: config mgmt, compliance, workflows, golden config, lifecycle (65+ tools). Setup: `ITENTIAL_MCP_PLATFORM_HOST`, `ITENTIAL_MCP_PLATFORM_USER`, `ITENTIAL_MCP_PLATFORM_PASSWORD` |
| 10 | ServiceNow | [echelon-ai-labs/servicenow-mcp](https://github.com/echelon-ai-labs/servicenow-mcp) | stdio (Python) | Incidents, change requests, CMDB |
| 11 | Microsoft Graph | [@anthropic-ai/microsoft-graph-mcp](https://www.npmjs.com/package/@anthropic-ai/microsoft-graph-mcp) | npx | OneDrive, SharePoint, Visio, Teams, Exchange via Graph API |
| 12 | GitHub | [github/github-mcp-server](https://github.com/github/github-mcp-server) | Docker (Go) | Issues, PRs, code search, Actions, config-as-code workflows |
| 13 | Packet Buddy | Built-in | stdio (Python) | pcap/pcapng deep analysis via tshark — upload pcaps to Slack |
| 14 | Cisco CML | [xorrkaz/cml-mcp](https://github.com/xorrkaz/cml-mcp) | stdio (Python) | Lab lifecycle, topology, nodes, links, captures, CLI exec, admin |
| 15 | Cisco NSO | [NSO-developer/cisco-nso-mcp-server](https://github.com/NSO-developer/cisco-nso-mcp-server) | stdio (Python) | Device config, state, sync, services, NED IDs via RESTCONF |
| 16 | Cisco FMC | [CiscoDevNet/CiscoFMC-MCP-server-community](https://github.com/CiscoDevNet/CiscoFMC-MCP-server-community) | HTTP (Python) | Secure Firewall access policy search, FTD targeting, multi-FMC (4 tools) |
| 17 | Cisco Meraki | [official remote MCP](https://developer.cisco.com/meraki/api-v1/mcp-server/) ([Apache-2.0 self-host](https://github.com/CiscoDevNet/cisco-meraki-mcp-official)) | remote HTTP | Cisco's official server — 494 read-only Dashboard capabilities behind 2 tools (`semantic_search` + `execute_api`). Writes are structurally absent upstream |
| 18 | ThousandEyes (community) | [CiscoDevNet/thousandeyes-mcp-community](https://github.com/CiscoDevNet/thousandeyes-mcp-community) | stdio (Python) | Tests, agents, path visualization, dashboards, users, account groups (9 read-only tools) |
| 19 | ThousandEyes (official) | [CiscoDevNet/ThousandEyes-MCP-Server-official](https://github.com/CiscoDevNet/ThousandEyes-MCP-Server-official) | Remote HTTP | Alerts, outages, BGP routes, instant tests, endpoint agents, anomalies, AI views (~20 tools) |
| 20 | Cisco RADKit | [CiscoDevNet/radkit-mcp-server-community](https://github.com/CiscoDevNet/radkit-mcp-server-community) | stdio (Python) | Cloud-relayed remote device access — CLI exec, SNMP GET, device inventory, attribute inspection (5 tools) |
| 21 | AWS Network | [awslabs/aws-network-mcp-server](https://github.com/awslabs/mcp) | Locked Python 3.12 | VPC, TGW, Cloud WAN, VPN, Network Firewall, flow logs (27 tools) |
| 22 | AWS CloudWatch | [awslabs/cloudwatch-mcp-server](https://github.com/awslabs/mcp) | Locked Python 3.12 | CloudWatch metrics, alarms, Logs Insights queries |
| 23 | AWS IAM | [awslabs/iam-mcp-server](https://github.com/awslabs/mcp) | Locked Python 3.12 | IAM users, roles, policies (read-only mode) |
| 24 | AWS CloudTrail | [awslabs/cloudtrail-mcp-server](https://github.com/awslabs/mcp) | Locked Python 3.12 | API event audit trail, security investigation |
| 25 | AWS Cost Explorer | [awslabs/billing-cost-management-mcp-server](https://github.com/awslabs/mcp) | Locked Python 3.12 | Spending analysis, forecasts, anomaly detection |
| 26 | AWS Diagram | [Local renderer](scripts/aws-mcp.py) | Locked Python 3.12 | SVG from structured resource data |
| 27 | GCP Compute Engine | [Google Cloud](https://docs.cloud.google.com/compute/docs/reference/mcp) | Remote HTTP | VMs, disks, templates, instance groups, snapshots (28 tools) |
| 28 | GCP Cloud Monitoring | [Google Cloud](https://docs.cloud.google.com/monitoring/api/ref_v3/mcp) | Remote HTTP | Time series metrics, alert policies, active alerts (6 tools) |
| 29 | GCP Cloud Logging | [Google Cloud](https://docs.cloud.google.com/logging/docs/reference/v2/mcp) | Remote HTTP | Log search, VPC flow logs, firewall logs, audit logs (6 tools) |
| 30 | GCP Resource Manager | [Google Cloud](https://docs.cloud.google.com/mcp/supported-products) | Remote HTTP | Project discovery (1 tool) |
| 31 | NVD CVE | [marcoeg/mcp-nvd](https://github.com/marcoeg/mcp-nvd) | stdio (Python) | NIST NVD vulnerability database with CVSS scoring |
| 32 | Subnet Calculator | [automateyournetwork/GeminiCLI_SubnetCalculator_Extension](https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension) | stdio (Python) | IPv4 + IPv6 CIDR subnet calculator |
| 33 | GAIT | [automateyournetwork/gait_mcp](https://github.com/automateyournetwork/gait_mcp) | stdio (Python) | Git-based AI tracking and audit |
| 34 | Wikipedia | [automateyournetwork/Wikipedia_MCP](https://github.com/automateyournetwork/Wikipedia_MCP) | stdio (Python) | Standards and technology context |
| 35 | Markmap | [automateyournetwork/markmap_mcp](https://github.com/automateyournetwork/markmap_mcp) | stdio (Node) | Hierarchical mind map generation |
| 36 | Draw.io | [@drawio/mcp](https://github.com/jgraph/drawio-mcp) | npx | Network topology diagram generation |
| 37 | RFC Lookup | [@mjpitz/mcp-rfc](https://github.com/mjpitz/mcp-rfc) | npx | IETF RFC search and retrieval |
| 38 | Juniper JunOS | [Juniper/junos-mcp-server](https://github.com/Juniper/junos-mcp-server) | stdio (Python) | PyEZ/NETCONF — CLI execution, config management, Jinja2 templates, device facts, batch operations (10 tools) |
| 39 | Arista CVP | [noredistribution/mcp-cvp-fun](https://github.com/noredistribution/mcp-cvp-fun) | stdio (Python/uv) | CloudVision Portal REST API — device inventory, events, connectivity monitor, tag management (4 tools) |
| 40 | UML MCP | [antoinebou12/uml-mcp](https://github.com/antoinebou12/uml-mcp) | stdio (Python) | 27+ UML/diagram types via Kroki — class, sequence, nwdiag, rackdiag, packetdiag, C4, Mermaid, D2, Graphviz, ERD, BPMN (2 tools) |
| 41 | Protocol MCP | [automateyournetwork/WontYouBeMyNeighbour](https://github.com/automateyournetwork/WontYouBeMyNeighbour) | stdio (Python) | Live BGP/OSPF/GRE control-plane participation — peer with routers, inject/withdraw routes, query RIB/LSDB, adjust metrics (10 tools) |
| 42 | ContainerLab | [seanerama/clab-mcp-server](https://github.com/seanerama/clab-mcp-server) | stdio (Python) | Containerized network lab lifecycle — deploy, inspect, exec, destroy labs (SR Linux, cEOS, FRR, IOS-XR, NX-OS) via ContainerLab API (6 tools) |
| 43 | Cisco SD-WAN | [siddhartha2303/cisco-sdwan-mcp](https://github.com/siddhartha2303/cisco-sdwan-mcp) | stdio (Python) | vManage read-only monitoring — fabric devices, WAN Edge inventory, templates, policies, alarms, BFD, OMP routes, control connections (12 tools) |
| 44 | Grafana | [grafana/mcp-grafana](https://github.com/grafana/mcp-grafana) | uvx (Go) | Observability platform — dashboards, Prometheus PromQL, Loki LogQL, alerting, incidents, OnCall, annotations, panel rendering (75+ tools) |
| 45 | Prometheus | [pab1it0/prometheus-mcp-server](https://github.com/pab1it0/prometheus-mcp-server) | stdio (Python) | Direct PromQL monitoring — instant/range queries, metric discovery with pagination, metric metadata, scrape target health, system health check (6 tools) |
| 46 | Kubeshark | [kubeshark/kubeshark](https://github.com/kubeshark/kubeshark) | remote HTTP (Go) | Kubernetes L4/L7 traffic analysis — capture, pcap export, snapshots, KFL filtering, TCP/UDP flow stats, TLS decryption via eBPF (6 tools) |
| 47 | nmap | [sbmilburn/nmap-mcp](https://github.com/sbmilburn/nmap-mcp) | stdio (Python) | Network scanning — host discovery, SYN/TCP/UDP port scanning, service/OS detection, NSE scripts, vuln scanning with CIDR allowlist + audit logging (14 tools) |
| 48 | gtrace | [hervehildenbrand/gtrace](https://github.com/hervehildenbrand/gtrace) | stdio (Go binary) | Advanced traceroute (MPLS/ECMP/NAT detection), MTR continuous monitoring, GlobalPing distributed probes (500+ locations), ASN lookup, geolocation, reverse DNS (6 tools) |
| 49 | AAP Controller | [sibilleb/AAP-Enterprise-MCP-Server](https://github.com/sibilleb/AAP-Enterprise-MCP-Server) | stdio (Python) | Red Hat Ansible Automation Platform — inventories, job templates, projects, ad-hoc commands, host management, Galaxy content discovery (45 tools) |
| 50 | AAP EDA | [sibilleb/AAP-Enterprise-MCP-Server](https://github.com/sibilleb/AAP-Enterprise-MCP-Server) | stdio (Python) | Event-Driven Ansible — activation lifecycle, rulebooks, decision environments, event streams (12 tools) |
| 51 | AAP Lint | [sibilleb/AAP-Enterprise-MCP-Server](https://github.com/sibilleb/AAP-Enterprise-MCP-Server) | stdio (Python) | ansible-lint playbook/role validation, syntax checking, best practices, project analysis (9 tools) |
| 52 | Red Hat Docs | [sibilleb/AAP-Enterprise-MCP-Server](https://github.com/sibilleb/AAP-Enterprise-MCP-Server) | stdio (Python) | Red Hat documentation access — PDF-first content, domain-validated 50+ official sites, telco/edge recommendations |
| 53 | fwrule | [AutomateIP/fwrule-mcp](https://github.com/AutomateIP/fwrule-mcp) | stdio (Python) | Multi-vendor firewall rule analysis — overlap detection, shadowing, conflicts, duplication across 9 vendors: PAN-OS, ASA, FTD, IOS/IOS-XE, IOS-XR, Check Point, SRX, Junos, Nokia SR OS (3 tools) |
| 54 | SuzieQ | Built-in | stdio (Python) | Network observability — query 20+ tables (show/summarize/assert/unique), time-travel queries, path tracing, BGP/OSPF/interface/EVPN assertions (5 tools) |
| 55 | gNMI MCP | Built-in | stdio (Python) | gNMI streaming telemetry — Get, Set (ITSM-gated), Subscribe (SAMPLE/ON_CHANGE), Capabilities, YANG path browsing, CLI comparison. Cisco IOS-XR, Juniper, Arista, Nokia SR OS via pygnmi (10 tools) |
| 56 | GNS3 | Built-in | stdio (Python) | Network lab management — projects (create/clone/export/import), nodes (create from templates, start/stop/suspend/reload, console), links, packet capture, snapshots (26 tools) |
| 57 | Prisma SD-WAN | [iamdheerajdubey/prisma-sdwan-mcp](https://github.com/iamdheerajdubey/prisma-sdwan-mcp) | stdio (Python) | Palo Alto Networks Prisma SD-WAN read-only visibility — sites, elements, topology, status, alarms, events, interfaces, BGP, routes, policies, security zones, applications (15+ tools) |
| 58 | Datadog | [Datadog MCP](https://mcp://datadog.com/mcp) | Remote HTTP | Full observability stack — logs, metrics, incidents, APM, dashboards with optional toolsets: error_tracking, feature_flags, dbm, security, llm_observability (16+ tools) |
| 59 | PagerDuty | [pagerduty-mcp](https://pypi.org/project/pagerduty-mcp/) | uvx (Python) | Incident management — incidents, on-call schedules, services, escalation policies, event orchestration with read/write capabilities (70 tools) |
| 60 | Splunk | [Operator-provisioned splunk-mcp](docs/MCP-RUNTIME-PINS.md) | Local stdio | Log analytics and SIEM — SPL search, indexes, saved searches, alerts, dashboards for security and operations (30 tools) |
| 61 | Terraform Cloud | [Terraform MCP](https://mcp://terraform.io/mcp) | Remote HTTP | Infrastructure as Code — workspaces, runs, state management, variables, and policy compliance (40+ tools) |
| 62 | HashiCorp Vault | [Vault MCP](https://mcp://vault.hashicorp.com/mcp) | Remote HTTP | Secrets management — KV secrets, PKI certificates, transit encryption, authentication methods, audit logging (35+ tools) |
| 63 | Zscaler | [Zscaler MCP](https://mcp://zscaler.com/mcp) | Remote HTTP | Zero Trust security — ZIA (SWG), ZPA (ZTNA), ZDX (DEM), identity management, and security insights (300+ tools) |
| 64-68 | Cloudflare | [Cloudflare MCP](https://mcp://cloudflare.com/*) | Remote HTTP | Edge platform (5 servers) — DNS analytics, WAF/DDoS security, Zero Trust access, traffic analytics, Workers compute (50+ tools) |
| 69 | Blender | [Bundled NetClaw Blender MCP](workspace/skills/blender-3d-viz/quickstart.md) | Local Python stdio | Same-user Blender 4.2+ on macOS/Linux. Create a labeled topology, update status and export PNG (5 tools). |
| 70 | Unreal Engine 5 | Built-in UE5.8 MCP | Remote HTTP | 3D network digital twin — enterprise-grade rendering with Lumen lighting; interface-level actors, universal labeling, a live color legend, traffic/health/SNMP-trap-driven state, ping/traceroute animation, on-demand config/metrics panels, PagerDuty incident correlation, historical playback, and NetBox/Infrahub-sourced hierarchical zoom, all conversational (tool search mode) |
| 71 | Aruba CX | [slientnight/aruba-cx-mcp-server](https://github.com/slientnight/aruba-cx-mcp-server) | stdio (Python) | HPE Aruba CX switch management — system info, interfaces, VLANs, configs, routing, LLDP, MAC table, DOM diagnostics, ISSU, VSF topology. 11 read-only + 5 ITSM-gated write tools (16 tools) |
| 72 | DevNet Content Search | [CiscoDevNet/devnet-content-search-mcp](https://github.com/CiscoDevNet/devnet-content-search-mcp) | Remote HTTP | Cisco DevNet documentation search — Meraki API doc search, Catalyst Center API doc search, Meraki operation ID lookup. No auth required (3 tools) |
| 73 | HumanRail | [prime001/humanrail-mcp-server](https://github.com/prime001/humanrail-mcp-server) | Streamable HTTP (Python) | Human-in-the-loop escalation — route low-confidence decisions, pre-destructive operation approvals, and ambiguous incident tickets to human engineers; workers paid via Lightning Network. Free while in beta. (7 tools) |
| 74 | Sketchfab | [gregkop/sketchfab-mcp-server](https://github.com/gregkop/sketchfab-mcp-server) | stdio (Node.js) | Real 3D model search/download for the Three.js network visualization skill's optional real-stencil mode — search, model-details (license verification), and download, filtered to CC0-licensed models only (3 tools) |
| 75 | Azure Networking | Built-in (`azure-network-mcp`) | stdio (Python) | Read-only Azure networking — VNet topology, NSG rules/compliance auditing, ExpressRoute/VPN Gateway health, Azure Firewall policies, Load Balancer/App Gateway health, Route Tables, Network Watcher, Private Link, DNS |
| 76 | Batfish | Built-in (`batfish-mcp`), wraps [Batfish](https://www.batfish.org/) via pybatfish | stdio (Python) | Offline network configuration analysis — reachability, ACL/routing verification, blast-radius analysis, pre-change proof (8 tools, read-only) |
| 77 | GitLab | [zereight/mcp-gitlab](https://github.com/zereight/mcp-gitlab) | stdio (Node, npx) | GitLab DevOps — issues, merge requests, pipelines, repositories, wikis (98+ tools across 9 categories) |
| 78 | Atlassian | [sooperset/mcp-atlassian](https://github.com/sooperset/mcp-atlassian) | stdio (Python, uvx) | Jira and Confluence — issues, projects, pages, spaces (72 tools) |
| 79 | Jenkins | Jenkins MCP Server Plugin (official) | Streamable HTTP (Java, in-JVM) | CI/CD — job monitoring, build triggering, log analysis, SCM tracking (16 tools across 5 categories) |
| 80 | Claroty xDome | Built-in (`claroty-mcp`), wraps [Claroty xDome](https://claroty.com/industrial-cybersecurity/xdome) | stdio (Python) | OT/IoT/IoMT asset visibility and threat detection — device inventory, communication maps, alerts, Purdue-level classification (21 tools: 15 read-only + 6 ITSM-gated writes) |
| 81 | Forward Networks | Forward's official MCP (served at `/api/mcp`) | Streamable HTTP (remote) | Digital twin, **read-only** — path search, device/interface/VLAN/VRF/host and subnet lookups, CVE exposure, network complexity, NQE generation and docs search (up to 14 tools, depending on license and AI). API token as HTTP Basic; every call needs a `networkId`. See [docs/FORWARD.md](docs/FORWARD.md) |
| 82 | Twilio | [@twilio-alpha/mcp](https://www.npmjs.com/package/@twilio-alpha/mcp) | stdio (Node) | Core Twilio API access — messaging, phone numbers, account resources |
| 83 | Twilio Voice | Built-in (`twilio-voice-mcp`) | stdio/HTTP (Node + Python) | Universal voice interface — inbound/outbound calls, proactive PagerDuty/Datadog alerts, per-caller context via Memory MCP, natural speech formatting |
| 84 | Twitter/X | Built-in (`twitter-mcp`), via tweepy | stdio (Python) | Post tweets/threads/media, monitor and reply to mentions, content guardrails (blocks IPs/credentials/customer names) |
| 85 | IPFIX/NetFlow | Built-in (`ipfix-mcp`) | stdio (Python) | Flow telemetry — receives and queries NetFlow v5, NetFlow v9, and IPFIX (RFC 7011) records via UDP, template caching, deduplication, rate limiting |
| 86 | SNMP Trap Receiver | Built-in (`snmptrap-mcp`) | stdio (Python) | Receives and queries SNMP traps (v1/v2c/v3) over UDP, deduplication, rate limiting, GAIT audit logging |
| 87 | Syslog Receiver | Built-in (`syslog-mcp`) | stdio (Python) | Receives and queries syslog messages (RFC 5424 and RFC 3164) over UDP, deduplication, rate limiting, GAIT audit logging |
| 88 | Text-to-Speech (TTS) | Built-in (`tts-mcp`), Microsoft Edge TTS | stdio (Python) | Converts NetClaw text responses into MP3 audio for Slack delivery — no API key, no GPU required |
| 89 | Ollama Domain Experts | Built-in (`ollama-mcp`) | stdio (Python) | Delegates structured, domain-specific tasks (config generation, show-output parsing, API query building, SoT validation) to local Ollama models running on your own GPU (10 tools) |
| 90 | Memory MCP | Built-in (`memory-mcp`) | stdio (Python) | Hybrid persistent memory — structured facts (SQLite), semantic search (ChromaDB), decision log, entity relationship graph |
| 91 | Nautobot v2 | Built-in (`nautobot-mcp-v2`, registered as `nautobot-mcp`) | stdio (Python) | Enhanced Nautobot 3.1.0 integration — GraphQL reads, REST writes, ITSM-gated changes, live-vs-SoT reconciliation (13 tools) |
| 92 | Nautobot Golden Config | Built-in (`nautobot-golden-config-mcp`) | stdio (Python) | Golden-config compliance job runner for Nautobot |
| 93 | Nautobot Routing | Built-in (`nautobot-routing-mcp`) | stdio (Python) | BGP/routing data queries against Nautobot |
| 94-108 | Check Point Security Suite | Check Point MCP suite (`chkp-*`, 15 servers) | stdio/HTTP (Node) | Quantum, Harmony SASE, gateway management, threat intelligence, and policy insights — 15 individually-registered servers (policy, threat intel, gateway, SASE, malware; see [Check Point Security Integration](#check-point-security-integration)) (60+ tools) |
| 109 | Chrome DevTools | [ChromeDevTools/chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) | stdio (Node, npx) | Controlled browser automation/inspection — visualization render QA (screenshot + console check), controller GUI gap-filling, undocumented vendor API discovery via network-request capture, general web-GUI automation. No credentials; auth via one-time manual sign-in into a persistent Chrome profile (~20 tools used across 2 skills) |
| 110 | Chrome DevTools (Watch Mode) | [ChromeDevTools/chrome-devtools-mcp](https://github.com/ChromeDevTools/chrome-devtools-mcp) | stdio (Node, npx) | Same server, headed (`--headless=false`) instead of headless — a real Chrome window opens wherever NetClaw runs, so an operator can watch it navigate/click/read live (e.g. via Slack: "watch it log into the NetBox demo and create a site"). Works on any host with a display (Mac, Linux desktop, WSL2 with WSLg); no OS-specific code |
| 111 | Computer Use | OpenClaw ClawHub skill (`computer-use`, operator-provisioned and checked by the installer) | Script-based (bash + xdotool, `DISPLAY=:99`) | Full-desktop automation for legacy tools with no browser or API path — virtual Xvfb+XFCE desktop, 17 mouse/keyboard/screenshot actions, VNC/noVNC live-viewing (loopback-only) for Watch Mode. No credentials (used by 1 skill) |
| 112 | N2N Federation | Built-in (`n2n-mcp`) | stdio (Python) | NetClaw-to-NetClaw federation over the BGP mesh via the new **NCFED** protocol (JSON-RPC 2.0, MCP + A2A semantics) — mutual-consent capability exchange, default-deny remote tool/skill invocation with approvals/budgets/audit, claw-to-claw chat, plus **async task delegation, channel auto-reconnect, endpoint auto-re-announce, and version negotiation** for self-healing reliability. Plus **iN2N — "a risk of NetClaws"**: one operator's group of focused member claws behind a single Border Claw (routing, least-privilege per-member secrets, cold/on-demand members, any provider/model incl. local Ollama), plus **feature 057 production enforcement** (host-level member confinement + DefenseClaw guard + GAIT git audit, durable systemd services, honest `n2n_posture`/`n2n_faults`). Federated knowledge (feature 064): peers advertise RAG collections as content-free capability-card entries; `n2n_knowledge_query`/`n2n_knowledge_route` get a cited answer from the authoritative peer with no document content leaving its owner. Chroma-to-chroma vector replication (feature 065): with a separate, explicit `knowledge_replica` grant, `n2n_replicate`/`n2n_replicate_resync`/`n2n_replicate_delete` copy a consenting peer's already-embedded collection directly into your own local Chroma store (async job, no re-embedding, refused up front on an embedding-model mismatch or an oversized collection). NetClaw Mobile edge nodes (feature 066): a Border can enroll a phone (Flutter, iOS+Android) via QR-coded single-use token over a new WebSocket-over-TLS transport, reusing the same domain-verified/self-signed credential and pinned-key trust model as every other member — the phone carries no agent runtime, satisfying the base health-monitoring floor via built-in heartbeat/self-status instead of a delivered skill. `n2n_notify_phone` explicitly pushes a text/voice/image message to a connected device (never a blanket mirror of channel traffic); a disconnected device falls back to a platform push notification (FCM/APNs). NetClaw Mobile command channel (feature 067): the reverse direction — a phone's typed, spoken, or QR/deep-link-triggered request is bridged into a real agent turn (the same mechanism claw-to-claw chat already uses) with the operator's own local trust, no new MCP tool, and answered/delegated/routed exactly as a Slack or CLI request would be, with clear attribution of whichever claw actually answered. NetClaw Mobile biometrics and capture (feature 068): also no new MCP tool — approval requests you already trigger now also push to a connected phone for device-biometric approve/deny (`resolve_approval` with `via="biometric"`, same grant/audit semantics), and a phone can both attach a camera/mic capture to its own request and be selected as the target of a Border-initiated `n2n_delegate` when it's the only member advertising that capture capability, via the same capability-routing every other member uses (39 tools). See [N2N-PEERING-NETCLAWS.md](N2N-PEERING-NETCLAWS.md) (external) and [docs/N2N-RISK.md](docs/N2N-RISK.md) (internal/risk) |
| 113 | RAG Knowledge Base | Built-in (`rag-mcp`) | stdio (Python) | Offline agentic document knowledge base — user-uploaded vendor guides/standards/customer docs, hybrid dense+BM25 retrieval with reciprocal rank fusion and local cross-encoder reranking, mandatory citations, structure-aware chunking, opt-in secret-scrubbed snapshots with always-visible staleness. Strictly separate from Memory MCP (10 tools) |
| 114 | Auvik | Built-in | stdio (Python) | Read-only Auvik network monitoring — device and network inventory, alerts, lifecycle/warranty tracking, and performance statistics across MSP tenants, plus alert triage and configuration-change roll-ups (22 tools) |
| 115 | HaloPSA / HaloITSM | Built-in (`halo-mcp`) | stdio (Python) | HaloPSA/HaloITSM (one API): open change requests via a single gated confirm-before-submit write, and review assets and their related tickets, ticket types/fields, clients/sites/users/contracts, and KB for context. OAuth2 client-credentials (18 tools: 17 read + 1 gated write) |
| 116 | Multivendor CLI Driver | Built-in (`multivendor-cli-mcp`) | stdio (Python, dedicated venv) | Nornir/NAPALM/Netmiko reach to ~90 platform families no other NetClaw server covers — MikroTik RouterOS, VyOS, SONiC, Nokia SR Linux, Extreme, Huawei, Dell, Ubiquiti EdgeOS. Read-only by default; writes are single-pathed per platform (refuses config change on Cisco/Junos and names the owning server). Runs from its own virtualenv because napalm/netmiko resolve cryptography 49.x while NCFED's X.509 stack needs the system 46.x (10 tools: 8 read + 2 gated writes) |
| 117 | Cisco PSIRT Advisories | Built-in (`cisco-psirt-mcp`) | stdio (Python) | Cisco PSIRT openVuln API via OAuth2 — is the version a device is actually running affected by a published advisory? Covers IOS, IOS-XE, NX-OS, ASA, FTD, FMC, ACI, with severity/CVSS/CVE per advisory. Read-only and device-free (versions come from pyATS or multivendor-cli). Five typed outcomes keep "Cisco published nothing" distinct from "the question was never asked" — an empty list is never reported as *not vulnerable*. De-duplicates by version and caches 6h to live inside the 5/sec + 30/min budget. IOS-XR is not an OSType on this API (404) and is refused rather than attempted (6 tools) |
| 118 | Globalping | [jsDelivr Globalping](https://www.globalping.io) | Remote HTTP (official MCP) | Outside-in network measurement from ~4,800 probes across ~1,390 autonomous systems — ping, traceroute, DNS, MTR and HTTP run *toward* a public target. NetClaw's only vantage point outside its own administrative domain, so it can finally answer "is it us or the internet?". Zero install (hosted endpoint, bearer token). Public endpoints only — private/internal targets are refused locally before any call goes out. Budget 500 probe-measurements/hour, charged per probe (5 measurement tools + budget/probe-availability queries) |
| 119 | Fortinet | Built-in (`fortinet-mcp`) | stdio (Python) | Three planes behind one server — FortiManager policy *intent* (ADOMs, packages, objects, revisions, install preview), FortiGate observed *state* (interfaces, routes, policies, VPN), FortiAnalyzer observed *traffic* (logs, policy activity). Every response carries which plane answered and its scope, so "no logs in the window" is never reported as "the rule is unused". Read-only unless `FORTINET_ALLOW_WRITES=true`, and a write still needs human approval AND an approved change record — two independent gates (21 tools) |
| 120 | BGP & Registry Intelligence | Built-in (`bgp-intel-mcp`) | stdio (Python) | RPKI origin validation, RDAP registry ownership and abuse contacts, PeeringDB interconnection, RIPEstat routing visibility, RIPE Atlas anchors. Five public unauthenticated sources — **no credentials anywhere**. The other half of the external plane: Globalping *measures* toward a target, this *looks up* who owns it and whether an announcement is authorised. RPKI `not-found` means no ROA exists and is **not** a finding — most of the internet is unsigned. Self-imposed 4 req/s sliding window against volunteer-funded infrastructure (10 tools) |
| 121 | Document Generation | Built-in (`document-mcp`) | stdio (Python) | The deliverable layer: change-record `.docx`, interface-audit `.xlsx`, executive `.pptx`, and filling existing PDF forms — from real NetClaw data, not typed by hand. No credentials; writes files and touches no device and no ticket. Every value must arrive tagged with its source, so a missing figure renders as `NOT AVAILABLE — <reason>` and never as a blank cell; a value without a source is refused. Per-element provenance and a Sources section in every file, stamped at one chokepoint and GAIT-audited. Office templates are refused (scratch-only); output is timestamped and never overwritten (6 tools) |
| 122 | Zabbix SNMP-Poller NMS | Built-in (`zabbix-mcp`, vendored [mpeirone/zabbix-mcp-server](https://github.com/mpeirone/zabbix-mcp-server), GPL-3.0) | stdio (Python, dedicated venv) | The **polled-history layer** — everything else NetClaw sees arrives when something happens (syslog, traps, flows); this is the only source that answers *what was it doing over time*. Metric history with automatic routing between raw values and hourly trends, current and historical problems with duration, device availability with transitions, and monitored inventory. Read-only, enforced twice: NetClaw forces `READ_ONLY=true` because the upstream launcher inverts that default, plus a destructive-method deny-list that holds even with read-only disabled. Runs from its own virtualenv — it needs fastmcp 3.x while five other servers pin `<3`. Two silent-wrong-answer traps (the value-type default; raw history ageing into trends) are documented as a procedure in the skills, because a generic passthrough has no chokepoint (3 tools) |
| 123 | Kubernetes (read-only) | Built-in (`k8s-mcp`, vendored [containers/kubernetes-mcp-server](https://github.com/containers/kubernetes-mcp-server), Apache-2.0) | stdio (pinned Go binary) | Reads the Kubernetes **object model** where `kubeshark` reads packets — pods, services, ingresses, EndpointSlices and **NetworkPolicies**. Strictly read-only; Secrets denied at two layers; no mutation reachable. Trimmed to 7 tools / 1,643 tokens because the upstream default is 21 / 5,716 and busts the manifest ceiling. A pinned, checksummed static Go binary, so it cannot collide with the `fastmcp<3` pins. Carries a discipline the API forces: **an empty list is not evidence of absence** — and on insufficient RBAC the upstream silently narrows a cluster-wide query to one namespace with no error, which for NetworkPolicy review is an audit lie. Mitigated by a mandated cluster-wide-read ServiceAccount plus a skill preflight (7 tools) |
| 124 | Zeek + Suricata NSM | NetClaw-authored (`mcp-servers/nsm-mcp`) | stdio (Python) | **Offline PCAP network-security monitoring, read-only** — Zeek 8.2.1 session/protocol metadata and Suricata 8.0.6 signature alerting, both from digest-pinned containers. 6 tools / 934 tokens. Every response carries detection posture: Suricata reporting 0 alerts with 0 signatures loaded is reported as an inert detector, never as clean traffic |
| 125 | DuckDB Analysis | NetClaw-authored (`mcp-servers/analysis-mcp`) | stdio (Python) | **Read-only SQL over exported network data** — Zeek logs, Suricata `eve.json`, generated reports. 3 tools. Sandboxed by DuckDB itself: datasets are materialised, then `enable_external_access=false` + `lock_configuration=true` close every filesystem and network path irreversibly, so the memory, RAG, federation and GAIT stores are unreachable by construction rather than by pattern matching |
| 126 | Redfish BMC | NetClaw-authored (`mcp-servers/redfish-mcp`) | stdio (Python) | **Out-of-band hardware visibility, read-only** — power state, component health, thermal and power, BMC firmware, SEL logs across iDRAC/iLO/XClarity/Supermicro. 6 tools / 728 tokens. Answers "is the box dead or is it the network": every response carries a verdict stating what the reading establishes, and an unreachable BMC can never be reported as a downed host. No power control — `#ComputerSystem.Reset` is deliberately unimplemented |
| 127 | Lantronix Percepxion | [Lantronix/percepxion-mcp-server](https://github.com/Lantronix/percepxion-mcp-server) | stdio (Python, dedicated venv) | **Fleet-wide OOB console-server management, external/on-demand** — device inventory, firmware compliance/rollout, config mgmt, Smart Groups, security audit, async CLI dispatch with output retrieval across the Percepxion SaaS platform (38 tools). Actively co-developed by Lantronix, not vendored — see [spec 104](specs/104-percepxion-oob-integration/spec.md) |
| 128 | Lantronix SLC direct | [Lantronix/slc-mcp-server](https://github.com/Lantronix/slc-mcp-server) | stdio (Python, dedicated venv) | **Direct, synchronous single-device OOB console-server access, external/on-demand** — port status, session management, synchronous CLI output, cellular status against individual SLC9000/SLC8000 console servers (37 tools). Same repo family and venv reasoning as Percepxion above — see [spec 104](specs/104-percepxion-oob-integration/spec.md) |
| 129 | ComfyUI | [shawnrushefsky/comfyui-mcp](https://github.com/shawnrushefsky/comfyui-mcp) | stdio (Node.js) | AI image generation backend for the `comfyui-topology-viz` skill — model discovery, built-in text-to-image template selection, async workflow submission and polling against a self-hosted ComfyUI instance (41 tools; this skill uses a subset: `get_status`, `list_models`, `search_templates`, `get_template`, `run_workflow`, `get_task_result`) |
| 130 | Topology Diagram | NetClaw-authored (`mcp-servers/topology-diagram-mcp`) | stdio (Python) | **Federated topology viz, Stage A** (spec 121) — deterministic, correct-by-construction network diagram rendering (real role icons, real labels, real connections; networkx + Pillow, no diffusion model) from a topology snapshot. One tool: `render_structural`. Runs on the `johns-risk/viz` federation member, invoked from Border via `n2n/tools/call` — never in-process on Border |
| 131 | Image Style | NetClaw-authored (`mcp-servers/image-style-mcp`) | stdio (Python) | **Federated topology viz, Stage B** (spec 121) — applies an image-edit diffusion model (Qwen-Image-Edit-2509 GGUF, pending the FR-015 fidelity spike) to restyle Stage A's already-correct diagram without altering structure. One tool: `style_image`. Talks to ComfyUI directly via REST (not through `comfyui-mcp`'s known-broken task tracker). Same member as Stage A |
| 132 | World Labs Marble | NetClaw-authored (`mcp-servers/worldlabs-marble-mcp`) | stdio (Python) | **AI-augmented fantastical topology viz** (spec 122) — thin, fully stateless proxy to World Labs' Marble world-generation API. Three tools: `generate_world` (the one credit-spending operation, guarded by a required `user_confirmed` argument), `check_generation_status`, `get_world` (durable fallback for an expired operation record). Runs standalone on Border, no federation member required. Explicitly decorative — reuses `topology-diagram-mcp`'s accurate diagram as the authoritative artifact, never a replacement for it |
| 134 | Topolograph | [Vadims06/topolograph-mcp-server](https://github.com/Vadims06/topolograph-mcp-server) | HTTP (remote) | **OSPF/IS-IS link-state and BGP topology analysis, read-only** — reasons over the whole area's LSDB from a stored Topolograph snapshot: shortest/backup path, per-area nodes/edges with role flags, edge and node failure simulation, MPLS-TE/CSPF feasibility, a topology-change event timeline, plus BGP speakers/sessions/route search, VRF/VPN inventory, and BGP-to-IGP graph binding (27 read tools). Remote HTTP against the operator's own Topolograph instance (`TOPOLOGRAPH_MCP_URL`), bearer `TOPOLOGRAPH_API_TOKEN`. Not vendored — fronts an operator-run API developed upstream. The server runs `TOPOLOGRAPH_MCP_READ_ONLY=true`, so mutation tools (`upload_graph`, `*_lsp`) are absent from `tools/list`; NetClaw scopes further with `defenseclaw tool allow`. See [spec 119](specs/119-topolograph-mcp-onboarding/spec.md) (IGP) and [spec 120](specs/120-topolograph-bgp-mcp-onboarding/spec.md) (BGP) |
| 135 | Jev Science Officer | Built-in (`jev-mcp`) | stdio (Python, isolated venv) | Optional dynamic Noul/Choice/Score advisor; status, evaluate and assessment tools; persistent budgets and scoped disclosure approval (3 tools) |

| 136 | Equinix Fabric + Network Edge | [Official MCP](https://mcp.equinix.com/fabric) | stdio policy/OAuth bridge to HTTP | Provider inventory and gated create/update/actions. No delete tools. [Guide](docs/EQUINIX.md) |
| 137 | Tavus Pal | Built-in (`tavus-pal-mcp`) | stdio (Python, isolated venv; HUD-invoked) | Optional stock-face voice companion; one `pal_query` tool targets an all-tools-denied NetClaw agent. No main-agent registration or device access. [Guide](docs/TAVUS-PAL.md) |

| 138 | NetConverter | [Official Terminal](https://github.com/valeronlabs/netconverter_terminals) + built-in guard | stdio guard to selected upstream mode | Exact-file approval, private job evidence/downloads and governed rehearsal composition (8 guarded tools). [Guide](docs/NETCONVERTER.md) |
| 139 | Large Result Analysis | NetClaw-authored (`mcp-servers/result-analysis-mcp`) | stdio (Python) | **Complete, read-only analysis of results too large to return inline** (spec 187, issue #322) — producers retain the full result and return a handle; 7 tools count, group, filter, page, line-page and literal-search it, with a coverage block on every answer (scanned, matched, complete or not, retention truncation, stream drops/gaps, source sha256). No code execution, SQL, regex, device access or re-run |
| 140 | Cisco IQ | [Official remote MCP](https://iq.cisco.com/apidocs/mcp-server) | Remote Streamable HTTP | Cisco's official Cisco IQ server for assets, lifecycle/coverage and bug information, read-only by NetClaw policy. Administrator-selected region (EMEA/US/APJC), `Authorization: Bearer` key from the private env file, admin scripts `scripts/integrations/cisco-iq-enable.sh` (enable/diagnose/qualify/read/rotate/update/disable). Documented tools `discover`, `describe`, `query` are allowlisted and `mutate` is denied; use a service-account-owned key for unattended agents. Mock-tested, not live-validated (see `docs/CISCO-IQ.md`) |
| 141 | NerdGram | [NetworkNerd1337/nerdgram1337](https://github.com/NetworkNerd1337/nerdgram1337) | HTTP (remote) | **Your own Mermaid network diagram library** (spec 201) — list, search, read, lint, render (SVG/PNG), history and diff; with a `read-write` token, create diagrams and refresh them from CDP, LLDP, `show ip route`, ARP/MAC, CSV or JSON data, link site diagrams and tag L1/L2/L3/VLAN/VRF layers. Bearer `NERDGRAM_TOKEN` on every request: 8 tools with a `read` token, 21 with `read-write`. Never touches devices |
| 142 | NAVIGATOR change control | [navigator-mcp](https://github.com/sriatom/navigator-mcp) (external, Apache-2.0) | stdio (Python, its own install) | Optional change control (spec 204): inventory with encrypted credentials, allowlisted reads, and changes applied **only after a person answers `/pushok` in a separate approval channel** for the exact diff and baseline; drift check, commit timer or checkpoint, verify and rollback. Only a person approves; no tool can approve. Registered by `scripts/integrations/navigator-enable.sh`; NAVIGATOR is installed by its own installer (see `docs/NAVIGATOR.md`) |
| 143 | Elastic Agent Builder | [Official Kibana MCP endpoint](https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/mcp-server) | Remote Streamable HTTP | **Read-only network log investigation over the logs you already keep in Elastic** (spec 212, issue #358): `{KIBANA_URL}[/s/{space}]/api/agent_builder/mcp`, `Authorization: ApiKey` key from the private env file, server-side namespace filter (31 of 85 tools on 9.6.0) and a deny-by-default policy allowlisting 15 read-only tools (`config/elastic-policy.json`). Needs Elastic 9.2+ (GA 9.3) or Serverless and, on self-managed, an Enterprise license (trial works; basic returns 403). Admin script `scripts/integrations/elastic-enable.sh` (enable/diagnose/policy-check/rotate/update/disable). Supersedes the deprecated standalone server behind `elasticsearch-logs`. Live-validated on 9.6.0 trial (see `docs/ELASTIC.md`) |
| 144 | Qualys VM & Policy Compliance | [qualys-cli-mcp](https://pypi.org/project/qualys-cli-mcp/) (official Qualys, MIT, pinned 1.0.0) | stdio (Python, dedicated venv) | **Vulnerability and configuration-compliance findings for network devices** (spec 216): VM/VMDR detections (QID, CVE, severity, status, observation time), Policy Compliance failed controls for administrator-approved policies, and per-device assessment coverage (assessed / stale / not assessed / unmatched / not visible). Started through a NetClaw launcher that forces the package's write guard, removes the generic `qualys_cli` command tool and every non-allowlisted tool, and refuses to start unless exactly 8 read tools remain. Credentials in the OS keyring only (`docs/QUALYS.md`). Mock-tested, not live-validated |
| 145 | NetAPI Threat Check | [coderockers/netapi-mcp](https://github.com/coderockers/netapi-mcp) (hosted by NetAPI) | Remote Streamable HTTP, keyless | **Is this public IP or domain a known attacker right now?** (spec 217, issue #397) — `check_compromised` against NetAPI's own honeypot sensors (last 48 hours) and malware/phishing domain feed, `search_new_domains` for look-alike domains, plus domain context tools; 9 read-only tools, free, no account. Indicators leave the network (private ranges never do); the issue author operates NetAPI. Optional free token via `scripts/integrations/netapi-enable.sh`. Data CC BY 4.0. [Guide](docs/THREAT-INTELLIGENCE.md#netapi) |
| 146 | NetScaler ADC | NetClaw proxy (`mcp-servers/netscaler-mcp`) in front of the official [netscaler-mcp-server](https://hub.docker.com/r/netscaler/netscaler-mcp-server) (**Tech Preview, experimental**, pinned digest) | stdio proxy; HTTPS to a 127.0.0.1 container | **Read-only NetScaler/Citrix ADC troubleshooting** (spec 218, issue #399): why a vserver is DOWN, service/service-group state, HA role and sync, SSL expiry, system health, Gateway/AAA overview (9 tools). Allow-list of NITRO GET/stat only, refusal on the HA secondary, bounded output, dedicated read-only NITRO account (never nsroot), verified TLS on both legs. Writes only with `NETSCALER_ALLOW_WRITES=true` plus approval, an approved ServiceNow change, baseline and verify. Mock-tested; not yet validated on a real appliance (see `docs/NETSCALER.md`) |
| 147 | SonicWall NSM | [GTalksTech/sonicwall-mcp](https://github.com/GTalksTech/sonicwall-mcp) (external, MIT, reviewed commit pinned) | stdio (Python, isolated runtime) | **Read-only SonicWall firewall fleet through Network Security Manager (NSM SaaS)** (spec 219): site status and composed health checks, firmware and PSIRT exposure, licences, security services, HA, drift, access-rule and management-plane exposure, change timelines and config diffs (key names only), NSM analytics and fleet-wide host search. Compact profile: 6 tools over 46 upstream reads. Every answer carries `data_status` (unavailable is never reported as healthy) and provenance (live, cached, collected). No write tools; non-GET refused before any I/O; MySonicWall key from a ReadOnly NSM account. Skill `sonicwall-nsm-ops` |
| 148 | Palo Alto Panorama | NetClaw-authored (`mcp-servers/panorama-mcp`) | stdio (Python) | **Read-only Panorama and its managed firewalls** (spec 228): health and push-sync state, managed firewalls, device groups and template stacks, jobs, rule and object search across Shared and every device group (objects and nested groups resolved), `test security-policy-match` on the firewall itself, live firewall state, logs with validated filters, predefined top-N reports, and rule audit-comment compliance. GET-only client behind a deny-by-default guard (no commit, push, config write, import, export or user-id); PAN-OS API key only, made by `keygen.py`. Replaces the earlier unregistered pip package. Skill `paloalto-panorama` (12 tools) |
| 149 | SolarWinds Orion (NPM) | NetClaw-authored (`mcp-servers/solarwinds-mcp`) | stdio (Python, isolated runtime) | **Read-only SolarWinds Orion through the SWIS API** (spec 229): SWQL queries for node status, active alerts, interface utilisation and errors, traffic and response-time history, events and inventory; 4 tools (`solarwinds_health`, `solarwinds_query`, `solarwinds_list_entities`, `solarwinds_describe_entity`). The client only POSTs guarded `SELECT` statements to the Query endpoint (no Invoke/Create/Update/Delete path); `SELECT *`, verbs and credential, settings and NCM configuration entities are refused before any I/O. Dedicated read-only Orion account, TLS verified (`SOLARWINDS_CA_BUNDLE` for the self-signed SWIS certificate). [Contributor validation on SolarWinds Platform 2026.2.3](specs/229-solarwinds-readonly-mcp/live-results.md) |
| 150 | Tines Stories | NetClaw-authored (`mcp-servers/tines-mcp`); Tines' hosted [Tines Stories MCP](https://www.tines.com/docs/mcp-server/) listed as an optional remote/OAuth alternative | stdio (Python, isolated runtime) | **Tines automation stories, read, write and run** (spec 231): list, read and export stories (literal secrets redacted, `<<CREDENTIAL>>` references kept), runs and events; create a story (empty or from export JSON), update its settings (enable/disable, rename, tags), replace it from an edited export (diff by action, secrets restored, change control → draft); run it through its webhook and re-emit events. 13 tools (8 read, 3 write, 2 run). Fixed-route client with no delete, credential or resource routes; writes need `TINES_ALLOW_WRITES=true` and runs `TINES_ALLOW_RUN=true` (both off by default), limited to the allowed teams, and every write or run is a preview until `confirm=true`. Mock-tested; not yet validated against a live tenant. Skill `tines-story-ops` |
| 151 | Tines Stories MCP (hosted) | [Tines](https://www.tines.com/docs/mcp-server/) (official, hosted at `https://<tenant>.tines.com/mcp`) | Remote, OAuth | Tines' own server for building, changing and running stories with Workbench capabilities; connected from an MCP client with OAuth, not pre-registered and not gated by NetClaw (spec 231) |
| 152 | Holddown change firewall | [Jitter00/holddown](https://github.com/Jitter00/holddown) (external, MIT) | stdio (Python, its own install), or over SSH to a bastion | Optional change firewall **in front of `junos-mcp`** (spec 234). On routers labelled production: dry run first, a person's signed approval of the diff the router reports, `commit confirmed`, BGP checks before the confirm; changes that could cut management access are refused. Keeps the Junos tools and adds 4; no tool can approve. Advisory on one machine, enforced on a bastion. `scripts/integrations/holddown-enable.sh` changes the `junos-mcp` entry and puts it back (see `docs/HOLDDOWN.md`) |
| 153 | Communication analysis | NetClaw-authored (`mcp-servers/reachability-mcp`) | stdio (Python, isolated runtime) | **Can A reach B on port P, and why not** (issue #481): verdict, forward and return paths, root cause and advisory remediation across IOS/IOS-XE routing, ACLs, NAT, site-to-site IPsec and F5 BIG-IP. Read-only: allowlisted show commands and REST GETs. 2 tools; the same engine runs inside protected analyses (spec 261). See [docs/REACHABILITY.md](docs/REACHABILITY.md) |
| 154 | Configuration baselines | NetClaw-authored (`mcp-servers/baseline-mcp`) | stdio (isolated Python) | Seven [read-only tools](docs/CONFIGURATION-BASELINES.md) for single-tenant standards, compliance, discovery and service preparation. Approval, exceptions and activation require separate named Border access. |
| 155 | Proxmox VE | [mechubsec/rustproxmoxmcp](https://github.com/mechubsec/rustproxmoxmcp) (external, MIT, pinned signed release 1.2.1) | Streamable HTTP, loopback only (`127.0.0.1:30031`) | **Proxmox VE clusters** (spec 286): cluster health, nodes, guests (VMs and LXC), storage, snapshots, tasks and firewall rules, addressed by cluster and VMID so a migrated guest is still found. Optional, off by default, Linux x86_64 only; the agent token is read-only (36 tools) and the server refuses protected guests. Setup: [docs/PROXMOX.md](docs/PROXMOX.md) |
| 156 | UniFi Network | [mechubsec/rustunifimcp](https://github.com/mechubsec/rustunifimcp) (external, MIT, pinned signed release 0.10.1) | Streamable HTTP, loopback only (`127.0.0.1:30033`) | **UniFi Network controllers** (spec 305): sites, devices, clients, networks, firewall policy, statistics, and site health, topology and traffic-flow reports, addressed by controller name so several controllers stay apart. Optional, off by default, Linux x86_64 only; read-only by default (13 tools); lab and two-person change-set writes (20 tools) and direct-commit device and client actions (21) are opt-in, two-person with an operator-run approval helper the agent cannot use. Setup: [docs/UNIFI.md](docs/UNIFI.md) |

### Additional Server Notes

All MCP servers communicate via stdio (JSON-RPC 2.0) through `scripts/mcp-call.py`, except where noted below (HTTP/remote endpoints).

- **HumanRail** — FastMCP streamable HTTP (Python) on port 8100 (`git clone` + `pip install "mcp[cli]>=1.0.0" httpx` + `python3 server.py`); auth via `HUMANRAIL_API_KEY` Bearer token. Public hosted endpoint also available at `https://humanrail.dev/mcp` — set `HUMANRAIL_MCP_URL=https://humanrail.dev/mcp` to skip local install. Get a free API key at [humanrail.dev](https://humanrail.dev)
- **GitHub** — runs via Docker
- **CML** — pip-installed (`cml-mcp`)
- **NSO** — pip-installed (`cisco-nso-mcp-server`)
- **FMC** — runs as an HTTP server on port 8000
- **Cisco Meraki (official)** — remote HTTP, 494 read-only Dashboard capabilities via `semantic_search` + `execute_api`
- **ThousandEyes** — community MCP via stdio (9 read-only tools); official MCP is a remote HTTP endpoint hosted by Cisco at `https://api.thousandeyes.com/mcp` (~20 tools via `npx mcp-remote`)
- **RADKit** — FastMCP stdio with certificate-based cloud relay auth (5 tools for remote device access)
- **Nautobot** — MCP SDK stdio (5 IPAM tools, alternative to NetBox)
- **Infrahub** — stdio (10 tools for schema-driven SoT, GraphQL queries, and versioned branches)
- **Itential** — pip-installed (`itential-mcp`), stdio (65+ tools for network automation orchestration). An opted-in Gateway Border can also [request a read-only Network Ops report from Slack](docs/NETCLAW-ON-ITENTIAL-GATEWAY.md#request-netclaw-network-ops-from-slack) and return the human review link in the original thread.
- **JunOS** — stdio (10 tools for PyEZ/NETCONF device automation)
- **Arista CVP** — uv/stdio (4 tools for CloudVision Portal device inventory, events, connectivity monitoring, and tag management)
- **UML** — stdio (2 tools for 27+ diagram types via Kroki multi-engine rendering)
- **Protocol** — stdio (10 tools for live BGP/OSPF/GRE control-plane participation using scapy-based protocol speakers)
- **ContainerLab** — stdio (6 tools for containerized network lab lifecycle management via ContainerLab API)
- **SD-WAN** — stdio (12 read-only tools for Cisco SD-WAN vManage fabric monitoring)
- **Grafana** — `GRAFANA_USAGE_STATS=disabled uvx mcp-grafana==2.10.0` (75+ tools for dashboards, Prometheus, Loki, alerting, incidents, OnCall)
- **Prometheus** — pip-installed (`prometheus-mcp-server`), stdio (6 tools for direct PromQL queries, metric discovery, and scrape target health)
- **Kubeshark** — remote HTTP endpoint running inside a Kubernetes cluster (6 tools for L4/L7 traffic capture, pcap export, flow analysis, and TLS decryption via eBPF; access via `kubectl port-forward svc/kubeshark-hub 8898:8898`)
- **nmap** — FastMCP stdio (14 tools for host discovery, port scanning, service/OS detection, NSE scripts, and vulnerability scanning with CIDR scope enforcement and audit logging)
- **gtrace** — `gtrace mcp` stdio (6 tools for advanced traceroute with MPLS/ECMP/NAT detection, MTR continuous monitoring, GlobalPing distributed probes, ASN lookup, geolocation, and reverse DNS)
- **AWS** — `uvx` (uv tool runner)
- **GCP** — remote HTTP endpoints hosted by Google (OAuth 2.0 auth)
- **AAP Enterprise** — 4 independent servers via `uv run` stdio: Controller (45 tools for inventories, jobs, projects, ad-hoc commands, Galaxy), EDA (12 tools for event-driven activations, rulebooks, decision environments), ansible-lint (9 tools for playbook/role validation and best practices), and Red Hat Docs (documentation search with domain validation)
- **fwrule** — `uv run fwrule-mcp` stdio (3 tools for multi-vendor firewall rule overlap, shadowing, conflict, and duplication analysis across 9 vendors using 6-dimensional set intersection)
- **SuzieQ** — stdio (5 read-only tools for network state queries, assertions, summaries, unique value discovery, and path tracing across 20+ network tables via the SuzieQ REST API)
- **GNS3** — FastMCP stdio (26 tools for GNS3 network lab management — projects, nodes, links, packet capture, and snapshots via REST API v3). No persistent connections, no port management
- **RAG Knowledge Base** — FastMCP stdio (10 tools for the offline document knowledge base: multi-format ingestion via Slack/HUD/URL, hybrid dense+BM25 retrieval with local reranking and mandatory citations, HIIL-gated corpus management, opt-in secret-scrubbed snapshots). Data at `~/.openclaw/rag/`, fully offline after install, strictly separate from Memory MCP
- **Topolograph** (`topolograph-mcp`) — remote HTTP endpoint against the operator's own Topolograph instance (`TOPOLOGRAPH_MCP_URL`, default `https://topolograph.com/mcp`), bearer `TOPOLOGRAPH_API_TOKEN`. 27 read-only tools: 13 for OSPF/IS-IS link-state topology analysis over stored snapshots — path computation, failure simulation, MPLS-TE/CSPF, event timeline — plus 14 for BGP topology (speakers, sessions, route search, VRF/VPN inventory, BGP-to-IGP graph binding; requires Topolograph >= 2.69). Mutation tools are hidden server-side (`TOPOLOGRAPH_MCP_READ_ONLY=true`); the client allowlist is set with `defenseclaw tool allow` (see [spec 119](specs/119-topolograph-mcp-onboarding/spec.md), [spec 120](specs/120-topolograph-bgp-mcp-onboarding/spec.md))
- **NerdGram** (`nerdgram-mcp`) — remote HTTP endpoint against the operator's own [NerdGram1337](https://github.com/NetworkNerd1337/nerdgram1337) (`NERDGRAM_MCP_URL`, default `http://127.0.0.1:8787/mcp`), bearer `NERDGRAM_TOKEN`, required on every `/mcp` request including loopback (401 without it). The token is created on the NerdGram host; its scope sets `tools/list`: `read` = 8 tools (`nerdgram_list`/`search`/`get`/`export`/`lint`/`render`/`history`/`diff`), `read-write` = 21. Not vendored — fronts an operator-run app developed upstream. The client allowlist is set with `defenseclaw tool allow nerdgram-mcp <tool>`; `nerdgram_trash` and `nerdgram_replace_apply` stay blocked unless the operator allows them, and the skill asks before either. Plain HTTP: keep a LAN endpoint on a trusted network. See [spec 201](specs/201-nerdgram-skill/spec.md).
- **Qualys** (`qualys-mcp`) — official `qualys-cli-mcp` 1.0.0 in `mcp-servers/qualys-mcp/.venv`, started by `netclaw_qualys_server.py`, which forces `QUALYS_MCP_DENY_WRITE=1` and modules `vm,pc,doctor`, pins the venv's `qualys-cli`, strips `QUALYS_PASSWORD`/`QUALYS_TOKEN`, removes `qualys_cli` and every non-allowlisted tool (`config/qualys-policy.json`) and refuses to start otherwise. 8 tools: 6 upstream reads plus `netclaw_vm_scan_coverage` (last VM scan time, so a clean device is provably assessed) and `netclaw_qualys_scope`. Password in the OS keyring of the NetClaw account (`qualys-cli configure`), never in `.env`. Admin without AI: `scripts/integrations/qualys-admin.sh diagnose|report`. Mock-tested, not live-validated. See [spec 216](specs/216-qualys-vm-compliance/spec.md) and [docs/QUALYS.md](docs/QUALYS.md).
- **NetAPI** (`netapi-mcp`) — keyless remote Streamable HTTP at `https://mcp.netapi.com/mcp/public` (registered with `transport: "streamable-http"`; OpenClaw would otherwise try legacy SSE). 9 read-only tools; anonymous limits per client IP: 30 lookups a minute and 1,000 a day, `search_new_domains` 6 a minute and 50 a day. `scripts/integrations/netapi-enable.sh account --token-stdin` switches the runtime registration to the account endpoint (`https://mcp.netapi.com/mcp`, `Bearer ${NETAPI_TOKEN}`) for higher limits and `lookup_domain`/`lookup_ip`; `public` switches back. `config/netapi-policy.json` denies `get_download_url`. Every lookup sends the indicator to NetAPI; the `netapi-threat-check` skill never sends private or reserved ranges, and the operator decides about their own and customer public addresses. NetAPI is run by the issue author (disclosed). See [spec 217](specs/217-netapi-threat-mcp/spec.md).
- **Zoom RTMS** (`zoom-rtms-mcp`) — FastMCP stdio, 9 tools (see [spec 118](specs/118-zoom-meeting-intelligence/spec.md)). Ingests live meeting transcript/chat/active-speaker/screen-share signals via Zoom's Realtime Media Streams (no Meeting SDK bot — Zoom reserves that for human participants), recognizes network-investigation questions with a deterministic extractor, and routes them into the existing Border/NCFED routing path via a new loopback-only `bgp/federation/zoom_channel.py` channel. Feeds a Zoom App side panel (avatar + live status + evidence) with an optional Layers API camera overlay. Pairs with the official Zoom Meetings MCP (remote/OAuth, historical meeting search) via the `zoom-meeting-context` skill. No new device-write approval mechanism — reuses NetClaw's existing gate unchanged for anything a meeting participant asks that would change configuration.

---

### Genie-to-Genie architecture

```mermaid
flowchart LR
  A[Cisco pyATS Genie] --> B[Private frozen evidence]
  B --> C[Reviewed minimized projection]
  M[Scoped MCP and workflow skill] --> D[Local lifecycle backend]
  C --> D
  D --> E[Google Genie 4 API]
  E --> F[Loopback navigation and recording]
  F --> G[Static MP4 playback]
  B --> H[Authoritative local facts]
```

The six controls prepare, start, inspect, request one fictional event, stop and retrieve evidence. Google credentials, budget reservations and termination stay backend-owned. Recording playback needs no provider API. [Genie setup](docs/GENIE-WORLDS.md).

## Skills (277)

### Migration conversion and rehearsal (1)

| Skill | Purpose |
| --- | --- |
| netconverter | Supported conversion/validation/optimization, exact-file disclosure approval, actual eligible virtual targets, private candidate application and evidence-linked review packages |

### Jev Science Officer (6)

| Skill | Advisory purpose |
| --- | --- |
| jev-evidence-review | Judge support for current claims using source observations |
| jev-specialist-advice | Compare eligible capabilities for the current request |
| jev-answer-review | Review a draft against the human request and evidence |
| jev-diagnostic-advice | Compare hypotheses and read-only next observations |
| jev-change-review | Identify gaps in proposed impact, rollback and verification |
| jev-incident-triage | Advise on observed impact and escalation need |

Questions are authored dynamically; none of these skills executes a network change.

### pyATS Device Skills (9)

| Skill | What the Agent Knows |
|-------|---------------------|
| **pyats-network** | Managed static/dynamic inventory and selected pyATS device tools: `show commands` with Genie structured parsing (100+ IOS-XE parsers), `ping` from device, `configure`, `running-config`, `logging`, `device list`, copper cable tests (TDR), Genie parser search, diagnostic bundles, `Linux commands`, `dynamic AEtest scripts`. Direct Python pyATS with Genie Learn (34 features) and Genie Diff for state comparison. |
| **pyats-cable-diagnostics** | Copper cable faults on Cisco IOS and IOS XE switch ports: find the port, read evidence and the stored TDR result, ask before a disruptive test, explain the bad pairs and distance, confirm the link recovered. |
| **pyats-platform-health** | Catalyst power supplies, fans, temperature, CPU and memory, plus reset and temperature history. Compares power sources so a dead or missing supply is not overlooked, and lists evidence it could not read. |
| **pyats-stack-health** | Catalyst stack members, roles, stack ports, ring and redundancy, StackPower budget and StackWise Virtual. Tells a standalone switch from a degraded stack, and says what the next failure would do. |
| **pyats-license-status** | Smart Licensing on Catalyst switches: licenses in use, enforcement, transport and usage reporting deadlines. Finds overdue reporting that an IN USE status hides. Changes nothing. |
| **pyats-eem** | Embedded Event Manager on IOS XE: list event policies, check whether they ran, and add an approved applet that captures evidence when an intermittent fault happens. Applets only collect evidence. |
| **pyats-restconf** | RESTCONF and YANG on IOS XE: find the right model on the device, read selected structured state when no parser covers it, and make one small approved change with read-back and undo. |
| **pyats-hardware-forwarding** | Hardware forwarding on Catalyst 9000: whether routes reached the ASIC, stuck programming, full tables, and ASIC or CPU queue drops. For traffic that fails although routing and interfaces look right. |
| **pyats-upgrade-readiness** | Upgrade readiness for Catalyst switches: boot settings, unfinished installs, free space, redundancy and rollback points. Lists blockers, risks and what a person must confirm. Never installs or reloads. |
| **pyats-netconf** | NETCONF changes on IOS XE that undo themselves: preview on the device, apply with a time limit, check, then keep or undo. The device restores the earlier configuration if contact is lost. |
| **pyats-state-compare** | Before and after checks: save learned state before a change, then list exactly what is different. Ignores traffic counters and always reports rising error counters and failed reads. |
| **pyats-packet-capture** | Small packet captures on a Cisco IOS XE port or its control plane, saved as a pcap. Time and packet limits, approval first, and nothing left on the device. |
| **pyats-guest-shell** | Run a short, approved Python script on an IOS XE device itself, in Guest Shell. Checks first which apps are running, and returns output, errors and exit status. |
| **pyats-health-check** | 8-step health procedure with threshold tables and severity ratings. Cross-references NetBox for expected vs actual interface state. Fleet-wide parallel execution via pCall. GAIT audit trail. |
| **[workflow-studio](docs/WORKFLOW-STUDIO.md)** | Create, save and rerun a Daily BGP Health report in chat. Local demo or allowlisted IOS XE lab reads, GAIT receipts and optional Swamp checks. |
| **pyats-routing** | Full routing table analysis with route source codes and ECMP. OSPF: neighbor states, LSA types 1-7, LSDB analysis, SPF runs. BGP: 11-step best path selection, NOTIFICATION error codes, policy verification. EIGRP: DUAL states, SIA detection. Redistribution audit. |
| **pyats-security** | 9-step CIS-style audit: management plane, AAA, ACLs, CoPP, routing auth, infrastructure security, encryption, SNMP. Integrates ISE NAD verification and NVD CVE vulnerability scanning (CVSS >= 7.0). Fleet-wide pCall. GAIT audit trail. |
| **pyats-topology** | 7-step discovery via CDP/LLDP/ARP/routing peers/interface mapping/VRF/FHRP. Reconciles against NetBox cables (DOCUMENTED/UNDOCUMENTED/MISSING/MISMATCH). Color-coded Draw.io diagrams. Fleet-wide pCall. GAIT audit trail. |
| **pyats-config-mgmt** | 5-phase change workflow: Baseline, Plan, Apply, Verify, Document. ServiceNow CR gating (create, approve, close/escalate). GAIT audit at every phase. Compliance templates for security baseline and VTY hardening. |
| **pyats-troubleshoot** | Structured OSI-layer methodology for 4 symptom types: connectivity loss, adjacency down, slow performance, interface flapping. Multi-hop parallel state collection via pCall. NetBox cross-reference for expected state. GAIT audit trail. |
| **pyats-dynamic-test** | Generates and executes deterministic pyATS aetest scripts with embedded TEST_DATA. Sandboxed execution: no filesystem, network, or subprocess access. 300-second timeout. |
| **pyats-parallel-ops** | Fleet-wide parallel operations. pCall grouping by role/site. Failure isolation (one device timeout doesn't block others). Result aggregation with severity sorting. Scaling guidelines from 1 to 50+ devices. |

### pyATS Linux Host Skills (3)

| Skill | Source | Description |
|-------|--------|-------------|
| **pyats-linux-system** | [pyATS MCP](https://github.com/automateyournetwork/pyATS_MCP) | Linux host system ops — process monitoring (ps -ef), Docker container stats (docker stats --no-stream), filesystem inspection (ls -l), tool verification (curl -V) |
| **pyats-linux-network** | [pyATS MCP](https://github.com/automateyournetwork/pyATS_MCP) | Linux host network ops — interfaces (ifconfig), routing tables (ip route show table all), network connections (netstat -rn, route) |
| **pyats-linux-vmware** | [pyATS MCP](https://github.com/automateyournetwork/pyATS_MCP) | VMware ESXi host ops — VM inventory (vim-cmd vmsvc/getallvms), snapshot inspection (vim-cmd vmsvc/snapshot.get) |

### pyATS JunOS Skills (3)

| Skill | MCP Server | Description |
|-------|------------|-------------|
| **pyats-junos-system** | [pyATS MCP](https://github.com/automateyournetwork/pyats_mcp) (stdio) | JunOS chassis health, hardware inventory, version, NTP, SNMP, files/logs, firewall counters, DDoS, services accounting |
| **pyats-junos-interfaces** | [pyATS MCP](https://github.com/automateyournetwork/pyats_mcp) (stdio) | JunOS interfaces (terse/extensive/optics), LACP, CoS, LLDP, ARP, IPv6 NDP, BFD sessions, traffic monitoring |
| **pyats-junos-routing** | [pyATS MCP](https://github.com/automateyournetwork/pyats_mcp) (stdio) | JunOS OSPF/v3, BGP, route table (by protocol/table/instance), MPLS/LDP/RSVP, TED, PFE, ping, traceroute |

### pyATS ASA Firewall Skills (1)

| Skill | MCP Server | Description |
|-------|------------|-------------|
| **pyats-asa-firewall** | [pyATS MCP](https://github.com/automateyournetwork/pyats_mcp) (stdio) | Cisco ASA firewalls — VPN sessions (AnyConnect, WebVPN, IKEv2), failover, interfaces, routing, ASP drops, service policies, resource usage |

### pyATS F5 BIG-IP Skills (2)

| Skill | MCP Server | Description |
|-------|------------|-------------|
| **pyats-f5-ltm** | [pyATS MCP](https://github.com/automateyournetwork/pyats_mcp) (stdio) | F5 BIG-IP LTM/GTM operations via pyATS iControl REST — virtual servers, pools, nodes, monitors, profiles, iRules, persistence, GTM wide IPs, DNS, data groups |
| **pyats-f5-platform** | [pyATS MCP](https://github.com/automateyournetwork/pyats_mcp) (stdio) | F5 BIG-IP platform operations via pyATS iControl REST — system, networking, HA/CM, auth, analytics, security, APM, live-update, ADC certs, file management |

### Domain Skills (10)

| Skill | What It Does |
|-------|-------------|
| **netbox-reconcile** | Diffs NetBox intent vs device reality. Detects 7 discrepancy types: IP_DRIFT, MISSING_INTERFACE, UNDOCUMENTED_LINK, CABLE_MISMATCH, VLAN_MISMATCH, STATUS_MISMATCH, MTU_MISMATCH. Opens ServiceNow incidents for CRITICAL findings. Generates Markmap drift summary. GAIT audit. |
| **nautobot-sot** | Nautobot IPAM source of truth (5 tools, alternative to NetBox): query IP addresses with filtering by status (active/reserved/deprecated), role (loopback/secondary/anycast), VRF, tenant; look up network prefixes by site and role; full-text search across all IP data; retrieve IP details by Nautobot UUID; verify API connectivity. Supports pagination (up to 1000 results). Integrates with pyATS topology for intended-vs-actual reconciliation. |
| **infrahub-sot** | OpsMill Infrahub schema-driven source of truth (10 tools). Read: `get_schema` (kind catalog + per-kind schema), `get_nodes` (typed/filtered/paged reads of InfraDevice, InfraInterface, InfraIPAddress, InfraPrefix…), `search_nodes` (fuzzy substring), `query_graphql` (read-only), `get_session_info`. Write (branch-isolated): `node_upsert`, `node_delete`, `mutate_graphql`, `propose_changes`, `reset_session_branch`. Writes never touch the default branch — they land on an auto-created `mcp/session-*` branch and are submitted as a **Proposed Change** for human review. Also exposes MCP resources (`infrahub://schema`, `graphql-schema`, `branches`) and prompts. Pairs with the [infrahub-skills](https://github.com/opsmill/infrahub-skills) plugin for authoring schemas, checks, transforms, and generators. |
| **aci-fabric-audit** | ACI fabric health: node status, firmware, policy tree walk (Tenant/VRF/BD/EPG), contract analysis, fault analysis with health scores, endpoint learning verification. Severity-rated consolidated report. GAIT audit. |
| **aci-change-deploy** | Safe ACI policy changes: ServiceNow CR gating, pre-change fault baseline, dependency-ordered deployment (Tenant > VRF > BD > AP > EPG), post-change fault delta, automatic rollback on fault increase. GAIT audit. |
| **ise-posture-audit** | ISE audit: authorization policy review (default-allow detection), posture compliance assessment, profiling coverage analysis, TrustSec SGT matrix analysis (permit-all detection), active session health. |
| **ise-incident-response** | Endpoint investigation: lookup by MAC/IP/username, auth history, posture/profile review, risk assessment. **Human decision point required** before any quarantine action. ServiceNow Security Incident creation. GAIT audit. |
| **servicenow-change-workflow** | Full ITSM lifecycle: pre-change incident check, CR creation, approval gate, execution coordination, post-change verification, rollback procedure, CR closure/escalation. Supports Normal, Standard, and Emergency change types. |
| **gait-session-tracking** | Mandatory Git-based audit trail. Session branch creation, turn recording (prompt/response/artifacts), session log display. 9 GAIT tools: status, init, branch, checkout, record_turn, log, show, pin, summarize_and_squash. |
| **humanrail-escalation** | Human-in-the-loop escalation via HumanRail (7 tools): create tasks for human review (low-confidence decisions, pre-destructive approvals, incident triage), wait for verified output, cancel pending tasks, list tasks, and check usage. Workers are paid via Lightning Network. Free API while in beta — sign up at [humanrail.dev](https://humanrail.dev). Complements ServiceNow CR gating and ISE incident response. |

### F5 BIG-IP Skills (3)

| Skill | What It Does |
|-------|-------------|
| **f5-health-check** | Monitor F5 virtual server stats, pool member health, log analysis. Systematic health assessment with severity ratings. GAIT audit. |
| **f5-config-mgmt** | Safe F5 object lifecycle: create/update/delete pools, virtuals, iRules with baseline/plan/apply/verify workflow. ServiceNow CR gating. GAIT audit. |
| **f5-troubleshoot** | F5 troubleshooting: virtual server not responding, pool members down, persistence issues, iRule errors, SSL problems, performance degradation. |

### Catalyst Center Skills (3)

| Skill | What It Does |
|-------|-------------|
| **catc-inventory** | Device inventory via Catalyst Center: filter by hostname/IP/platform/role/reachability, site hierarchy, interface details. Cross-reference with pyATS. |
| **catc-client-ops** | Client monitoring: wired/wireless clients, filter by SSID/band/site/OS, client details by MAC, count analytics, time-based trending. |
| **catc-troubleshoot** | CatC troubleshooting: device unreachable, client connectivity, interface down, site-wide outage triage. Integration with pyATS for CLI-level follow-up. |

### Microsoft 365 Skills (3)

| Skill | What It Does |
|-------|-------------|
| **msgraph-files** | OneDrive/SharePoint file operations: upload, download, search, organize network documentation, config backups, audit reports, and diagram artifacts |
| **msgraph-visio** | Visio diagram generation from CDP/LLDP discovery data. Upload .vsdx files to SharePoint, create sharing links. Physical, logical, reconciliation, and ACI fabric diagram types. |

### GitHub Skills (1)

| Skill | What It Does |
|-------|-------------|
| **github-ops** | Config-as-code workflows: create issues from network findings, commit config backups to repos, open PRs for changes with ServiceNow CR references, search code for configuration patterns, trigger Actions workflows. |

### Packet Analysis Skills (1)

| Skill | What It Does |
|-------|-------------|
| **packet-analysis** | Deep pcap analysis via tshark. Upload a `.pcap` or `.pcapng` file to Slack and NetClaw analyzes it: protocol hierarchy, IP/TCP/UDP conversations, top endpoints, DNS queries, HTTP requests, expert info (retransmissions, errors), filtered packet inspection, and full JSON decode. 12 MCP tools for comprehensive L2-L7 packet investigation. |

### nmap Network Scanning Skills (3)

| Skill | What It Does |
|-------|-------------|
| **nmap-network-scan** | Host discovery and port scanning — ICMP/ARP host discovery, SYN/TCP/UDP port scanning on authorized networks. CIDR scope enforcement and audit logging. 6 tools for subnet discovery and targeted port scanning. |
| **nmap-service-detection** | Service fingerprinting, OS detection, NSE scripts, and vulnerability scanning. Full recon sweeps combining SYN scan + service detection + OS fingerprinting + default NSE scripts. 5 tools for security assessment. |
| **nmap-scan-management** | Custom nmap scans with arbitrary flags (scope-enforced), scan history listing, and result retrieval by ID. Before/after comparison workflows for change validation. 3 tools. |

### gtrace Path Analysis & IP Enrichment Skills (2)

| Skill | What It Does |
|-------|-------------|
| **gtrace-path-analysis** | Advanced traceroute with MPLS label detection, ECMP path discovery, and NAT translation detection. Continuous MTR monitoring with per-hop loss%, jitter, and latency stats. Distributed GlobalPing probes from 500+ worldwide locations for global path comparison. 3 tools for comprehensive network path troubleshooting. |
| **gtrace-ip-enrichment** | IP address enrichment: ASN ownership lookup (AS number, organization, network CIDR, RIR), geolocation (city, region, country, coordinates, timezone), and reverse DNS resolution (PTR records). Use to enrich traceroute hops, investigate unknown IPs, or verify BGP peer identity. 3 tools. |

### Cisco CML Skills (5)

| Skill | What It Does |
|-------|-------------|
| **cml-lab-lifecycle** | Full lab lifecycle: create, start, stop, wipe, delete, clone, import/export CML labs. Build labs from natural language descriptions ("build me a 3-router OSPF lab"). Export topologies as YAML for sharing or GitHub commits. |
| **cml-topology-builder** | Build topologies: add nodes (IOSv, NX-OS, IOS-XR, ASAv, servers), create interfaces, wire links, set link conditioning (bandwidth, latency, jitter, loss for WAN simulation), control link states (up/down for failure simulation), add visual annotations (text, rectangles, ellipses, lines). Grid-based layout. |
| **cml-node-operations** | Node operations: start/stop individual nodes, set startup configs (IOS, NX-OS, IOS-XR templates), execute CLI commands via pyATS, retrieve console logs for troubleshooting, download running configs, wipe and reconfigure nodes. |
| **cml-packet-capture** | Capture packets on CML lab links: start/stop captures with BPF filters, download pcap files, and hand off to Packet Buddy for deep tshark analysis. Protocol-specific capture workflows for BGP, OSPF, STP, ICMP troubleshooting. |
| **cml-admin** | CML server administration: user/group management, system info (CPU, RAM, disk), licensing status, resource usage monitoring, capacity planning for new labs. |

### ContainerLab Skills (1)

| Skill | What It Does |
|-------|-------------|
| **clab-lab-management** | Containerized network lab lifecycle via ContainerLab API (6 tools): authenticate with clab-api-server, list running labs, deploy multi-vendor topologies (SR Linux, cEOS, IOS XR/XE, NX-OS, FTDv, FRR, cRPD, generic Linux), inspect lab details with management IPs, execute commands on individual or all nodes, and graceful lab destruction with cleanup. Supports spine-leaf fabrics, multi-vendor interop labs, and protocol testing topologies. Auto-authentication on every tool call with a PAM-authenticated Linux user. Requires ContainerLab API server running (Docker or native). GAIT audit trail. |

### GNS3 Skills (5)

| Skill | What It Does |
|-------|-------------|
| **gns3-project-lifecycle** | GNS3 project management (9 tools): list, create, get, open, close, delete, clone, export, and import projects. Build and manage network lab environments via GNS3 REST API v3. |
| **gns3-node-operations** | GNS3 node operations (8 tools): list nodes, create from templates with fuzzy matching, start/stop/suspend/reload individual or bulk nodes, get console connection info. Supports IOSv, NX-OSv, IOS-XR, Arista, Juniper, and appliance templates. |
| **gns3-link-management** | GNS3 link and topology building (4 tools): list links, create links between node interfaces with natural interface naming (eth0, Gi0/0, etc.), delete links, isolate/unisolate nodes for fault injection testing. |
| **gns3-packet-capture** | GNS3 packet capture (3 tools): start/stop captures on links, retrieve capture file paths and stream URLs for live Wireshark analysis. PCAP format compatible with Packet Buddy deep analysis. |
| **gns3-snapshot-ops** | GNS3 snapshot management (4 tools): list, create, restore, and delete project snapshots. Save checkpoints before risky changes and restore to known-good states for safe experimentation. |

### Prisma SD-WAN Skills (4)

| Skill | What It Does |
|-------|-------------|
| **prisma-sdwan-topology** | Prisma SD-WAN topology discovery (4 tools): list sites with element counts, list ION devices (elements) by site, retrieve hardware inventory (machines with serial numbers), get full network topology graph showing site-to-site VPN connections. |
| **prisma-sdwan-status** | Prisma SD-WAN health monitoring (4 tools): get element operational status (online/offline/degraded, CPU/memory), check software versions and upgrade state, list recent events with configurable limit, view active critical/major alarms. |
| **prisma-sdwan-config** | Prisma SD-WAN configuration inspection (7 tools): list LAN/WAN interfaces per element, view BGP peer configurations, retrieve static route tables, list policy sets, view security zones, generate validated YAML site config for offline review. |
| **prisma-sdwan-apps** | Prisma SD-WAN application visibility (1 tool): list application definitions with classification details (category, risk level, app type). Understand application awareness rules driving SD-WAN policy decisions. |

### Aruba CX Switching Skills (4)

| Skill | What It Does |
|-------|-------------|
| **aruba-cx-system** | Aruba CX system discovery (3 tools): get system info (hostname, model, serial, version, uptime), firmware versions (primary/secondary images, ISSU capability), VSF topology (cluster members, roles, serial numbers). Read-only operations for switch inventory and audit. |
| **aruba-cx-interfaces** | Aruba CX interface monitoring (3 tools): interface status (admin/oper state, speed, description), LLDP neighbors (remote device, port, capabilities), DOM diagnostics (TX/RX power, temperature with threshold violation alerts). Read-only operations for connectivity troubleshooting. |
| **aruba-cx-switching** | Aruba CX Layer 2 operations (5 tools): VLAN discovery (IDs, names, port assignments), MAC address table queries (with VLAN/MAC filtering), VLAN management (create/configure/delete with ITSM gating). Write operations require ServiceNow CR when ITSM_ENABLED. |
| **aruba-cx-config** | Aruba CX configuration management (8 tools): running/startup config viewing, routing table queries, config save (ITSM-gated), ISSU status/upgrade (ITSM-gated), firmware upload/download (ITSM-gated). Write operations require ServiceNow CR for production environments. |

### Cisco NSO Skills (2)

| Skill | What It Does |
|-------|-------------|
| **nso-device-ops** | NSO device operations: retrieve full config from NSO's CDB, inspect operational state, check device sync status, sync-from-device to pull live config into NSO, get platform info (model, serial, OS), list NED IDs and device groups. RESTCONF API. |
| **nso-service-mgmt** | NSO service management: discover available service types (L3VPN, ACL, QoS, etc.), list deployed service instances, service health checks via sync verification, pre-change impact analysis (which services touch a device), service inventory reporting. |

### Itential IAP Skills (1)

| Skill | What It Does |
|-------|-------------|
| **itential-automation** | Itential Automation Platform network orchestration (65+ tools): platform health monitoring (get_health for adapters, applications, system status), device management (get_devices, get_device_configuration, backup_device_configuration, apply_device_configuration), compliance operations (get_compliance_plans, run_compliance_plan, describe_compliance_report), golden config management (get_golden_config_trees, render_template), workflow orchestration (get_workflows, start_workflow, describe_job, get_job_metrics_for_workflow), and lifecycle automation. Integrates with ServiceNow for change management gating. GAIT audit trail. |

### Cisco FMC Skills (1)

| Skill | What It Does |
|-------|-------------|
| **fmc-firewall-ops** | Cisco Secure Firewall policy search via FMC REST API (4 tools): list FMC profiles for multi-FMC environments, search access rules by IP/FQDN within a policy, resolve FTD devices to their assigned policies and search, FMC-wide rule search with network indicators (IP, FQDN), identity indicators (SGT, realm users/groups), and policy name filters. Read-only firewall rule audit, connectivity verification ("can Host A reach Host B?"), SGT policy review, and cross-FMC consistency analysis. |

### Firewall Rule Analysis Skills (1)

| Skill | What It Does |
|-------|-------------|
| **fwrule-analyzer** | Multi-vendor firewall rule analysis (3 tools): overlap detection, shadowing identification, conflict analysis, and duplication checking across 9 vendors (PAN-OS, ASA, FTD, IOS/IOS-XE, IOS-XR, Check Point, SRX, Junos, Nokia SR OS). Uses 6-dimensional set intersection (zones, addresses, ports, protocols, actions, applications). Two input modes: vendor-native config via built-in parsers or pre-normalized JSON. Parse policies to standardized schema, analyze candidate rules against existing rulesets, enumerate supported vendors. Pre-change validation, cross-vendor policy audit, and ruleset hygiene workflows. No credentials required — pure offline analysis engine. |

### Ansible Automation Platform Skills (3)

| Skill | What It Does |
|-------|-------------|
| **aap-automation** | Red Hat Ansible Automation Platform operations (45 tools): inventory management (list, create, update, delete), host management (add, update, delete, facts, failed hosts), group management, job template execution with extra vars and monitoring, project SCM sync and update tracking, dynamic inventory sources, ad-hoc command execution, Ansible Galaxy collection and role discovery. Full automation lifecycle from inventory audit through playbook execution to result verification. |
| **aap-eda** | Event-Driven Ansible operations (12 tools): activation lifecycle management (list, create, enable, disable, restart, delete), rulebook listing and inspection, decision environment management, event stream monitoring. Reactive automation triggered by external events flowing into EDA rulebooks. |
| **aap-lint** | ansible-lint playbook and role validation (9 tools): lint playbook content with configurable profiles (min/basic/moderate/safety/shared/production), lint individual files and role directories, list available rules and tags, syntax validation, best practice checking with severity categorization, project-wide analysis with per-file issue reporting, version info. Quality gate for Ansible content before AAP deployment. |

### Enterprise Platform Skills (5)

| Skill | What It Does |
|-------|-------------|
| **infoblox-ddi** | Infoblox DNS, DHCP, and IPAM operations: zone and record lookup, DHCP scope and lease review, IP utilization checks, and pre-change address validation. |
| **paloalto-panorama** | Read-only Panorama through `panorama-mcp`: is a flow allowed (asked of the firewall itself), rules and objects that cover an IP across every device group, push and sync state, jobs, logs, top-N reports, live firewall state and rule audit-comment compliance. |
| **fortimanager-ops** | FortiManager policy operations: ADOM inventory, package and rule review, revision history, and install-preview checks. |
| **fortigate-ops** | FortiGate observed state: system status, interfaces (administrative vs operational state kept separate), routing table, policy list, and IPsec tunnel health with phase 1 and phase 2 reported independently. |
| **fortianalyzer-ops** | FortiAnalyzer traffic evidence: log queries over an explicit time window, per-policy activity, and managed-device inventory. An empty window is reported as "no logs in this window", never as "the rule is unused". |

### Cisco RADKit Skills (1)

| Skill | What It Does |
|-------|-------------|
| **radkit-remote-access** | Cloud-relayed remote device access via Cisco RADKit (5 tools): discover device inventory from RADKit service, inspect device attributes (type, platform, SNMP/NETCONF capabilities), execute CLI commands with timeout and line-limit controls through the cloud relay, perform SNMP GET operations for lightweight metric polling (uptime, interface counters, CPU), and structured command execution with status tracking. Bridges cloud-hosted agents to air-gapped or on-premises devices without direct SSH/SNMP connectivity — ideal for multi-site operations, secure environments requiring certificate-based auth, and hybrid cloud-to-on-prem workflows. |

### Data Center Fabric Skills (1)

| Skill | What It Does |
|-------|-------------|
| **evpn-vxlan-fabric** | Vendor-neutral EVPN/VXLAN fabric audit and troubleshooting: VTEP reachability, VNI mapping, EVPN route types, multihoming/ESI state, and underlay/overlay correlation. |

### Juniper JunOS Skills (1)

| Skill | What It Does |
|-------|-------------|
| **junos-network** | Juniper device automation via PyEZ/NETCONF — CLI execution, config management, Jinja2 templates, device facts, batch operations (10 tools) |

### Arista CloudVision Skills (1)

| Skill | What It Does |
|-------|-------------|
| **arista-cvp** | CloudVision Portal — device inventory, events, connectivity monitoring, device tags (4 tools) |

### Protocol Participation Skills (1)

| Skill | What It Does |
|-------|-------------|
| **protocol-participation** | Live BGP/OSPF/GRE control-plane participation (10 tools): BGP peer status, Loc-RIB query, route injection/withdrawal, LOCAL_PREF adjustment, OSPF neighbor listing, LSDB query, interface cost adjustment, GRE tunnel status, consolidated protocol summary. Peers with real routers over GRE tunnels using native BGP-4 (RFC 4271) and OSPFv3 (RFC 5340) speakers. Route mutations gated by ServiceNow CR (unless `NETCLAW_LAB_MODE=true`). Docker-based FRR lab testbed included for testing. GAIT audit trail. |

### Cisco SD-WAN Skills (1)

| Skill | What It Does |
|-------|-------------|
| **sdwan-ops** | Cisco SD-WAN vManage read-only operations (12 tools): fabric device inventory (vManage, vSmart, vBond, vEdge), WAN Edge details (serial, chassis ID), device and feature templates, centralized policy definitions, active alarms, audit events, interface statistics per device, BFD session status, OMP routes (received/advertised), DTLS/TLS control connections, running configuration retrieval. All operations are read-only — no configuration changes possible. Cross-reference with pyATS for CLI-level device verification. GAIT audit trail. |

### Grafana Observability Skills (1)

| Skill | What It Does |
|-------|-------------|
| **grafana-observability** | Grafana observability platform (75+ tools): dashboard search/summary/property extraction/modification, Prometheus PromQL queries (instant/range, metric discovery, histogram percentiles), Loki LogQL queries (log search, label discovery, patterns, stats), alerting rules (list/create/update/delete, contact points), incident management (list/create/update, activity timeline), OnCall schedules (rotations, current on-call, alert groups), annotations, panel image rendering, deep link generation, and Sift investigation (error patterns, slow requests). Runs via `GRAFANA_USAGE_STATS=disabled uvx mcp-grafana==2.10.0` (Go). Supports both self-hosted Grafana and Grafana Cloud. Read-only mode available (`--disable-write`). Dashboard and alert modifications gated by ServiceNow CR. GAIT audit trail. |

### Prometheus Monitoring Skills (1)

| Skill | What It Does |
|-------|-------------|
| **prometheus-monitoring** | Direct Prometheus access (6 tools): execute instant PromQL queries (`execute_query`), execute range queries with time intervals (`execute_range_query`), browse available metrics with pagination (`list_metrics`), retrieve metric type/help/unit metadata (`get_metric_metadata`), view scrape target details and health (`get_targets`), check Prometheus server availability (`health_check`). Supports basic auth, bearer token (Grafana Cloud, Thanos, Cortex), multi-tenant org ID, SSL control, and custom headers. Installed via `pip3 install prometheus-mcp-server`. Complementary to grafana-observability for direct PromQL access without dashboard overhead. GAIT audit trail. |

### Kubeshark Traffic Analysis Skills (1)

| Skill | What It Does |
|-------|-------------|
| **kubeshark-traffic** | Kubeshark Kubernetes L4/L7 traffic analysis (6 tools): capture traffic across cluster pods (`capture_traffic`), export pcaps for Wireshark/tshark analysis (`export_pcap`), create point-in-time traffic snapshots (`create_snapshot`), apply Kubeshark Filter Language expressions (`apply_filter`), list TCP/UDP flows with RTT metrics and byte counts (`list_l4_flows`), get top-talker summaries with protocol distribution (`get_l4_flow_summary`). Automatic TLS/HTTPS decryption via eBPF. Dissects HTTP, gRPC, GraphQL, Redis, Kafka, DNS with full request/response payloads. Remote HTTP MCP server running inside K8s cluster (port 8898). Integrates with packet-analysis for deeper pcap inspection. GAIT audit trail. |

### SuzieQ Network Observability Skills (1)

| Skill | What It Does |
|-------|-------------|
| **suzieq-observability** | SuzieQ network observability (5 read-only tools): query current and historical network state from 20+ tables (`suzieq_show`), get aggregated statistics and summary views (`suzieq_summarize`), run validation assertions for BGP/OSPF/interface/EVPN health (`suzieq_assert`), discover distinct values and distributions for any column (`suzieq_unique`), trace hop-by-hop forwarding paths between endpoints (`suzieq_path`). Supports time-travel queries via start_time/end_time for historical analysis. Wraps SuzieQ REST API via async httpx client with stdio transport. GAIT audit trail. |

### Zoom Meeting Intelligence Skills (1)

| Skill | What It Does |
|-------|-------------|
| **zoom-meeting-context** | Zoom meeting historical correlation (spec 118): searches the official Zoom Meetings MCP for a prior, real meeting referenced during a live call ("didn't we see this before?"), states plainly when nothing relevant is found, and compares what was discussed then against the network's current actual state via NetClaw's existing routing. Read-only — any configuration-change request, however it arrives, still goes through NetClaw's existing device-write approval gate unchanged. |

### Lantronix OOB Skills (1)

| Skill | What It Does |
|-------|-------------|
| **percepxion-oob** | Out-of-band console-server management via two external Lantronix MCP servers: fleet-wide operations through Percepxion SaaS (device inventory, firmware compliance/rollout, config mgmt, Smart Groups, security audit, async CLI dispatch with output retrieval) and direct, synchronous single-device access via slc-mcp-server (port status, session management, sync CLI output, cellular status). Disambiguates "OOB device" (the Lantronix console server) from "managed device" (the router/switch/firewall cabled to its serial port) before routing any tool call — the two device-identity spaces are not interchangeable. Read-only CLI policy default on both servers, `PERCEPXION_CLI_WRITE_ENABLED`/write-mode opt-in explicit. Finds a device's console path from NetBox or Nautobot (kept current by the Lantronix NetBox plugin or Nautobot SSoT app) and runs the console coverage gate before a change. See [spec 104](specs/104-percepxion-oob-integration/spec.md) and [spec 198](specs/198-percepxion-oob-skill-refresh/spec.md). |

### Cisco Meraki Skills (5)

| Skill | What It Does |
|-------|-------------|
| **meraki-network-ops** | Meraki organization and network **discovery** — the entry point for every Meraki skill. Via Cisco's official remote MCP: `getOrganizations` and `getOrganizationNetworks` are called directly, everything else is found with `semantic_search` across 494 read-only capabilities. Org inventory, licensing, device and client listing, group policies, admins, alert settings, config change audit. No writes exist upstream, so there is no CRUD and no lifecycle control. |
| **nsm-ids-triage** | Suricata IDS alert triage from a packet capture (read-only): signature alerts with severity filtering, ruleset age, and detection posture. Zero alerts is only a clean result when the signature count is non-zero — stock Suricata loads 0 signatures and alerts on nothing while exiting 0. |
| **nsm-session-pivot** | Zeek session and protocol pivot from a packet capture (read-only): connection table, service filtering, and following a connection `uid` into dns/http/ssl/weird logs. Zeek discards invalid-checksum packets by default, so a missing protocol log is never read as absent traffic. |
| **network-data-analysis** | Ad-hoc read-only SQL (DuckDB) over exported network data: cross-log joins on Zeek `uid`, top-talker and signature aggregation, counting questions a per-log view cannot answer. Capped results are reported as pages, never totals. |
| **result-analysis** | Count, group, filter, page and search a large result by handle with explicit coverage; never presents a page or truncated copy as complete. |
| **hardware-health-check** | Out-of-band hardware health via Redfish BMC (read-only): power state, component and thermal/PSU health, firmware inventory, SEL triage. Separates "the box is dead" from "the network to the box is dead" — a BMC timeout is never reported as a downed host, and an empty SEL is not a clean bill of health. |
| **meraki-wireless-ops** | Meraki wireless management: list/update SSIDs (auth, VLAN, band, splash), RF profile creation with band selection and power settings, channel utilization analysis per AP, signal quality (SNR) monitoring, connection statistics (auth/DHCP success rates), per-client connectivity event investigation (roaming, deauth, failures). Workflows for wireless health, client troubleshooting, and RF optimization. |
| **meraki-switch-ops** | Meraki MS switch operations: port configuration (VLAN, type, PoE, BPDU guard, RSTP), live port statuses (speed, duplex, CRC errors, traffic, PoE draw), VLAN management (list, create), switch ACLs, QoS rules, and port cycling for PoE resets. Workflows for port audit, VLAN provisioning, and port troubleshooting. |
| **meraki-security-appliance** | Meraki MX security appliance: L3 outbound firewall rules (audit and modify), site-to-site Auto VPN (status, hub/spoke config), content filtering (URL categories, blocked/allowed lists), traffic shaping (global and per-rule bandwidth limits), IDS/IPS security event investigation. Workflows for firewall audit, VPN troubleshooting, content filter review, and security incident response. |
| **meraki-monitoring** | Meraki live diagnostics and monitoring: ping from device (latency, loss, jitter), cable test on switch ports (OK/open/short/length), LED blink for physical identification, wake-on-LAN, MV camera analytics (live person/vehicle counts, zones, snapshots, Sense ML detection), config change tracking (who changed what, when), API request history, webhook delivery logs. |

### ThousandEyes Skills (2)

| Skill | What It Does |
|-------|-------------|
| **te-network-monitoring** | ThousandEyes network monitoring via two MCP servers — community (9 tools, local stdio) for core monitoring: list tests, agents, test results, path visualization, dashboards, dashboard widgets, users, account groups; and official (~20 tools, remote HTTP) for advanced analysis: alerts, events, outages, instant tests, anomalies, metrics, AI-powered views explanations, endpoint agents, BGP results, path visualization. Workflows for network performance assessment, path troubleshooting, outage investigation, endpoint experience, and BGP monitoring. |
| **te-path-analysis** | Deep network path analysis and active troubleshooting via ThousandEyes — hop-by-hop path visualization (IP, DNS name, latency, packet loss, MPLS labels, network owner per hop), BGP route analysis (AS path, origin AS, prefix reachability, route stability from 300+ global BGP monitors), outage investigation (scope, timeline, affected services), instant on-demand tests (use judiciously — consumes test units), endpoint VPN diagnostics (WiFi signal, DNS, VPN latency), and anomaly detection. Workflows for "Why is site X slow?", internet outage triage, endpoint VPN troubleshooting, and BGP hijack/leak detection. |

### AWS Cloud Skills (5)

| Skill | What It Does |
|-------|-------------|
| **aws-network-ops** | AWS cloud networking via 27 read-only tools: list VPCs, get VPC details (subnets, route tables, NACLs, gateways), Transit Gateway details/routes/flow logs/peering/inspection, Cloud WAN core networks/routes/attachments/peering/logs/route simulation, VPN connections with tunnel status, Network Firewall rules and flow logs, ENI details, IP address lookup. Connectivity troubleshooting and VPC audit workflows. |
| **aws-cloud-monitoring** | CloudWatch monitoring: query metrics for any AWS service (VPN TunnelState, NAT GW ActiveConnectionCount/PacketsDropCount, TGW BytesIn/Out, ELB HealthyHostCount/TargetResponseTime, EC2 NetworkIn/Out), check alarms in ALARM state, run Logs Insights queries across log groups, analyze VPC and TGW flow logs for traffic patterns and rejected connections. |
| **aws-security-audit** | AWS security posture via IAM MCP (read-only) + CloudTrail MCP: IAM users/access keys/MFA status, roles/trust policies, overly permissive policies (`ec2:*`, `*:*`), CloudTrail API event search by user/service/resource/time, incident investigation timeline, compliance checks (root access, key rotation, unused credentials). |
| **aws-cost-ops** | AWS spending analysis via Cost Explorer MCP: cost breakdown by service/account/region/tag, daily/monthly trends, forecasts, anomaly detection. Network cost focus: NAT GW data processing ($0.045/GB), TGW data processing ($0.02/GB), VPN hourly + data, ELB LCU, cross-AZ/cross-region/internet transfer. Optimization recommendations. |
| **aws-architecture-diagram** | Render supplied resource labels and links as local SVG without cloud credentials |

### GCP Cloud Skills (3)

| Skill | What It Does |
|-------|-------------|
| **gcp-compute-ops** | GCP Compute Engine (28 tools) + Resource Manager (1 tool): list/create/start/stop/delete VMs, inspect disks and templates, manage instance groups, discover machine types and images, check reservations and commitments, discover projects. Includes infrastructure audit, VM troubleshooting, and capacity planning workflows. |
| **gcp-cloud-monitoring** | Cloud Monitoring (6 tools): query time series data (CPU, network, disk, firewall, VPN, load balancer metrics), list alert policies and active violations, discover available metric types. Network monitoring, alert investigation, and resource health check workflows. |
| **gcp-cloud-logging** | Cloud Logging (6 tools): search log entries (VPC flow logs, firewall logs, admin activity audit, data access audit, DNS queries), discover available logs, inspect log buckets and views. VPC flow log analysis, firewall log investigation, audit trail, and troubleshooting workflows. |

### Datadog Observability Skills (4)

| Skill | What It Does |
|-------|-------------|
| **datadog-logs** | Log search and analysis (4 tools): search logs with query syntax, time range, and filters; get log details; list log indexes; get pipeline configuration. Security event hunting, network log correlation, and syslog analysis workflows. |
| **datadog-metrics** | Metric queries and dashboards (5 tools): execute metric queries with aggregations; list available metrics; get metric metadata; list and retrieve dashboards. Network performance monitoring, infrastructure health assessment, and capacity planning workflows. |
| **datadog-incidents** | Incident management (4 tools): list incidents with filters; get incident details; create and update incidents (read-only by default). Incident investigation, network outage tracking, and post-incident review workflows. |
| **datadog-apm** | APM trace analysis (4 tools): search traces with query syntax; get trace details; list services; get service performance summary. Latency analysis, error investigation, service health review, and root cause analysis workflows. |

### PagerDuty Incident Management Skills (4)

| Skill | What It Does |
|-------|-------------|
| **pagerduty-incidents** | Incident management (12 tools): list/get/create incidents, manage alerts, add notes and responders, find related and past incidents, identify outliers. Incident investigation, network outage response, and pattern analysis workflows. |
| **pagerduty-oncall** | On-call management (9 tools): list current on-calls, manage schedules and overrides, review escalation policies. Shift handoff, vacation coverage, and escalation review workflows. |
| **pagerduty-services** | Service catalog (4 tools): list/get/create/update services. Service catalog review, health assessment, and new service onboarding workflows. |
| **pagerduty-orchestration** | Event orchestration (7 tools): manage event routing rules, global orchestration, and service-specific routing. Event routing review, rule management, and routing audit workflows. |

### Splunk Log Analytics Skills (3)

| Skill | What It Does |
|-------|-------------|
| **splunk-search** | SPL search execution (8 tools): run SPL queries, get search results, manage search jobs, export results. Security event hunting, network log correlation, and incident investigation workflows. |
| **splunk-indexes** | Index management (6 tools): list indexes, get index details/stats, list sourcetypes. Index discovery before querying for efficient searches. |
| **splunk-saved** | Saved searches and alerts (6 tools): list/get/run saved searches, manage alert history. Compliance reporting, scheduled search execution, and alert management workflows. |

### HashiCorp Terraform Skills (3)

| Skill | What It Does |
|-------|-------------|
| **terraform-registry** | Registry module/provider discovery (6 tools): search modules, get versions, search providers, get documentation. Module discovery before writing infrastructure code. |
| **terraform-workspaces** | Workspace management (8 tools): list workspaces, get runs, view state, manage variables. Workspace review, run history analysis, and state inspection workflows. |
| **terraform-operations** | Run operations (6 tools): create runs, get status/logs, cancel runs. Plan/apply workflow with ServiceNow CR gating for production changes. |

### HashiCorp Vault Skills (3)

| Skill | What It Does |
|-------|-------------|
| **vault-secrets** | Secrets management (8 tools): list/read secrets, list secret engines, get metadata. Secrets audit, credential rotation, and secure retrieval workflows. |
| **vault-pki** | PKI certificates (6 tools): list certificates, get cert details, view CA chain, list roles. Certificate audit, expiration tracking, and PKI health workflows. |
| **vault-mounts** | Auth and secrets mounts (6 tools): list auth methods, list secret engines, get mount config, list audit devices. Vault health audit and mount configuration review. |

### Zscaler Zero Trust Skills (5)

| Skill | What It Does |
|-------|-------------|
| **zscaler-zia** | ZIA security (15 tools): URL categories, security policies, firewall rules, SSL inspection, DLP engines. ZIA policy audit, web security review, and threat protection workflows. |
| **zscaler-zpa** | ZPA private access (12 tools): application segments, server groups, access policies, posture profiles, connectors. ZPA audit, ZTNA configuration review, and connector health workflows. |
| **zscaler-zdx** | ZDX experience (10 tools): devices, user experience scores, applications, network metrics, alerts. ZDX troubleshooting, performance analysis, and user experience workflows. |
| **zscaler-identity** | Identity management (8 tools): users, groups, departments, IDP configuration. Identity audit, user provisioning review, and directory sync workflows. |
| **zscaler-insights** | Analytics and reporting (8 tools): traffic insights, threat insights, bandwidth reports, audit logs. Security review, traffic analysis, and compliance reporting workflows. |

### Cloudflare Edge Platform Skills (5)

| Skill | What It Does |
|-------|-------------|
| **cloudflare-dns** | DNS management (8 tools): list zones, get zone details, list DNS records, get DNS analytics, check DNSSEC status. DNS audit, record management, and analytics workflows. |
| **cloudflare-security** | WAF/DDoS security (10 tools): list firewall rules, get WAF packages, rate limits, DDoS analytics, IP access rules. Security audit, threat analysis, and protection workflows. |
| **cloudflare-zerotrust** | Zero Trust access (8 tools): list Access applications, get policies, view Gateway logs, list tunnels, check device posture. Zero Trust audit, access review, and tunnel health workflows. |
| **cloudflare-analytics** | Traffic analytics (6 tools): zone analytics, firewall events, origin analytics, cache analytics. Traffic analysis, performance review, and cache optimization workflows. |
| **cloudflare-workers** | Edge compute (6 tools): list Workers, get logs, list KV namespaces, view Durable Objects. Workers inventory, log analysis, and edge compute review workflows. |

### Reference & Utility Skills (10)

| Skill | Tool Backend | Purpose |
|-------|-------------|---------|
| **greynoise-community** | [GreyNoise Community](docs/THREAT-INTELLIGENCE.md) (Python) | Read-only public IPv4 reputation and scanning lookup |
| **threatintel** | [mcp-threatintel](docs/THREAT-INTELLIGENCE.md) (Node) | Indicator enrichment across the selected intelligence providers |
| **netapi-threat-check** | [NetAPI](docs/THREAT-INTELLIGENCE.md#netapi) (keyless remote MCP) | Top denied sources or NetFlow talkers against NetAPI's 48-hour attacker list, look-alike new domains; private ranges never sent, rate-limited batches, "not listed" is never "clean" |
| **nvd-cve** | [marcoeg/mcp-nvd](https://github.com/marcoeg/mcp-nvd) (Python) | NVD vulnerability database — search by keyword, get CVE details with CVSS v3.1/v2.0 scores, exposure correlation |
| **cisco-psirt-advisories** | Built-in (`cisco-psirt-mcp`) | Cisco PSIRT advisory checks for a running version — IOS, IOS-XE, NX-OS, ASA, FTD, FMC, ACI. Two-step chain: read the version with pyATS/multivendor-cli, then check it. Teaches the distinction that matters — "no advisories" is not "not vulnerable", and a parse failure means nothing was checked. Per-family version formats contradict each other; IOS-XR is unsupported by the API |
| **globalping-external-checks** | [Globalping](https://www.globalping.io) (remote MCP) | Measure a public endpoint from thousands of global probes — external reachability, regional latency comparison, DNS propagation. Teaches the three-way distinction that matters: "no probes matched" means nothing was tested, "0 of N successful" means genuinely unreachable, and internal targets are refused before anything leaves the building |
| **subnet-calculator** | [SubnetCalculator MCP](https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension) | IPv4 + IPv6 subnet calculator — VLSM planning, wildcard masks, address classification, RFC 6164 /127 links |
| **wikipedia-research** | [Wikipedia_MCP](https://github.com/automateyournetwork/Wikipedia_MCP) | Protocol history, standards evolution, technology context. 6 tools: search, summary, content, references, categories, exists check. |
| **markmap-viz** | [markmap-mcp](https://github.com/automateyournetwork/markmap_mcp) (Node) | Interactive mind maps from markdown — OSPF area hierarchies, BGP peer trees, drift summaries |
| **drawio-diagram** | [@drawio/mcp](https://github.com/jgraph/drawio-mcp) (npx + [official skill-cli](https://github.com/jgraph/drawio-mcp/tree/main/skill-cli)) | Network topology diagrams — native `.drawio` files with CLI export (PNG/SVG/PDF with embedded XML), plus browser-based Mermaid/XML/CSV via MCP server. Color-coded by reconciliation status. |
| **rfc-lookup** | [@mjpitz/mcp-rfc](https://github.com/mjpitz/mcp-rfc) (npx) | IETF RFC search, retrieval, and section extraction — BGP (4271), OSPF (2328), NTP (5905) |
| **uml-diagram** | [UML MCP](https://github.com/antoinebou12/uml-mcp) (stdio) | 27+ UML/diagram types via Kroki — class, sequence, nwdiag, rackdiag, packetdiag, C4, Mermaid, D2, Graphviz, ERD, BPMN |
| **blender-3d-viz** | [Bundled NetClaw Blender MCP](workspace/skills/blender-3d-viz/quickstart.md) | Same-user Blender 4.2+ on macOS/Linux. Create a labeled topology, update status and export PNG (5 tools). |
| **threejs-network-viz** | Vendored Three.js r147 + [gregkop/sketchfab-mcp-server](https://github.com/gregkop/sketchfab-mcp-server) (optional) | Browser-based 3D network topology visualization — the recommended alternative to `blender-3d-viz`/`ue5-network-viz` when you don't want a desktop engine: single self-contained HTML file, no build/server/GPU required. True interface-as-child-of-device scene graph, interface-to-interface link cables, role/state color legend, composes any of 8 topology-source integrations or a freeform description, optional CC0-verified real-3D-model stencils |
| **comfyui-topology-viz** | [shawnrushefsky/comfyui-mcp](https://github.com/shawnrushefsky/comfyui-mcp) (Node), `topology-diagram-mcp`, `image-style-mcp` | AI-generated stylized still images of a network topology — same request phrasing, now internally routed (spec 121) to a federated two-stage pipeline (deterministic structural diagram + diffusion restyle, on the `johns-risk/viz` member) with spec 120's original Flux+ControlNet pipeline as the automatic fallback for freeform requests or member unreachability. Response indicates which path (`federated`/`federated_partial`/`fallback`) produced the image. Checks installed checkpoints before generating and reports distinctly when none are usable; no NetClaw-imposed generation timeout; one job in flight at a time. Stills only in v1 — video/animation is a likely follow-on |
| **worldlabs-topology-viz** | `worldlabs-marble-mcp`, `topology-diagram-mcp` (reused unmodified) | AI-augmented, explorable 3D "world" visualization of a real network topology via World Labs Marble (spec 122) — free, instant, no-cost themed prompt preview (repeatable with a different theme) plus, only after explicit two-layer confirmation (conversational and code-level), a real credit-spending world generation. Explicitly decorative: every result carries a fixed statement that it is an artistic interpretation, never an accurate diagram, alongside the real structural diagram it was derived from. Confirmed generation attempts are GAIT-audited |

### Auvik Network Monitoring Skills (4)

| Skill | What It Does |
|-------|-------------|
| **auvik-inventory** | Auvik device and network inventory (read-only): list all managed devices with status, type, and site; list monitored networks with CIDR and device counts; retrieve detailed device info (interfaces, IP addresses, firmware version, make/model/serial); look up device by hostname, IP, or MAC address across all MSP tenants. |
| **auvik-network-alerts** | Auvik alert and event monitoring (read-only): summarise alerts into groups with counts and a flapping flag; list active alerts with severity and device context; retrieve alert details and history; filter alerts by severity (critical/warning/info), device, site, or network; correlate alerts with affected device inventory for triage. |
| **auvik-lifecycle** | Auvik device lifecycle and warranty tracking (read-only): retrieve hardware lifecycle status (EoS, EoL dates) for all managed devices; filter by lifecycle state (active/end-of-sale/end-of-life); generate warranty expiry reports; cross-reference device inventory for renewal planning. |
| **auvik-performance** | Auvik device performance statistics (read-only): retrieve CPU, memory, and interface throughput statistics for monitored devices; filter by device, interface, or time window; identify high-utilization devices; compare interface traffic across sites for capacity planning. |

### Slack Integration Skills (4)

| Skill | Purpose |
|-------|---------|
| **slack-network-alerts** | Severity-formatted alert delivery (CRITICAL/HIGH/WARNING/INFO), reaction-based acknowledgment, fleet summary posts |
| **slack-report-delivery** | Rich Slack formatting for health checks, security audits, topology maps, reconciliation results, change reports |
| **slack-incident-workflow** | Full incident lifecycle in Slack: declaration, triage, automated investigation, status updates, resolution, post-incident review |
| **slack-user-context** | User-aware interactions: DND-respecting escalation, timezone-aware scheduling, role-based response depth, shift handoff summaries |

### Cisco WebEx Integration Skills (5)

| Skill | Purpose |
|-------|---------|
| **webex-network-alerts** | Severity-formatted alert delivery to WebEx spaces using Adaptive Cards (attention/warning/good styles), markdown fallback, fleet summary ColumnSets |
| **webex-report-delivery** | Rich WebEx formatting for health checks, security audits, topology maps, reconciliation results — Adaptive Cards for structured data, markdown for narrative |
| **webex-incident-workflow** | Full incident lifecycle in WebEx: Adaptive Card declaration with interactive IC claim buttons, dedicated incident spaces via Rooms API, threaded investigation, resolution cards |
| **webex-user-context** | User-aware interactions: People API availability checks, activity-based escalation routing, timezone-aware scheduling, role-based response depth |
| **webex-voice-interface** | Voice responses for WebEx: OpenClaw transcribes voice clips, NetClaw processes with full skill set, edge-tts generates MP3, uploaded to WebEx space alongside text |

> WebEx setup is documented in the dedicated **[Cisco WebEx Integration](#cisco-webex-integration)** section below.

### Azure Skills (2)

| Skill | Purpose |
|-------|---------|
| **azure-network-ops** | Azure cloud networking — VNets, NSGs, ExpressRoute, VPN Gateways, Azure Firewalls, Load Balancers, Application Gateways, Route Tables, Network Watcher, Private Endpoints, DNS zones |
| **azure-security-audit** | Azure NSG compliance auditing and security posture assessment — CIS Azure Foundations Benchmark rules, effective security rule analysis, orphaned NSG detection |

### Batfish Skills (1)

| Skill | Purpose |
|-------|---------|
| **batfish-config-analysis** | Offline network configuration analysis — pre-deployment validation, reachability testing, ACL/firewall tracing, differential analysis, compliance checking (strictly read-only) |

### Check Point Skills (1)

| Skill | Purpose |
|-------|---------|
| **checkpoint** | Check Point enterprise security platform operations across the 15-server MCP suite — policy, threat intelligence, gateway management, SASE, malware |

### Claroty Skills (3)

| Skill | Purpose |
|-------|---------|
| **claroty-asset-inventory** | Discover and classify OT/IoT/IoMT assets via Claroty xDome — list devices by site, Purdue level, and purpose; cross-reference with Nautobot/NetBox SoT to surface drift |
| **claroty-ot-topology** | Render Claroty xDome OT/IoT communication maps and zone segmentation as inline Canvas/A2UI topology, draw.io diagrams, and timeline summaries |
| **claroty-risk-triage** | Triage Claroty xDome alerts and vulnerabilities, compute blast radius, correlate with NVD CVE data, and drive ITSM-gated workflow actions |

### EVE-NG Skills (8)

| Skill | Purpose |
|-------|---------|
| **eve-lab-topology-discovery** | Gather missing requirements for EVE-NG topology design — discovery questions, defaults, trade-off framing, image recommendations |
| **eve-lab-topology-design** | Design EVE-NG lab topology and coordinate the design workflow — architecture advice, topology planning, build plans |
| **eve-lab-topology-build** | Build or rewire EVE-NG lab topology — create/delete virtual networks, connect node interfaces, inspect topology links |
| **eve-lab-topology-validation** | Validate EVE-NG topology designs, check build readiness, produce final design output and implementation plans, run topology QA |
| **eve-ng-lab-management** | Manage EVE-NG labs and platform inventory — list/create/delete labs, import/export archives, check platform health |
| **eve-ng-node-operations** | Manage EVE-NG node lifecycle — create/delete/start/stop nodes, verify node details, wipe NVRAM to factory defaults |
| **eve-ng-config-ops** | Manage EVE-NG startup configurations stored in lab files — export, read, push, or clear startup configs |
| **eve-ng-console-ops** | Execute live CLI commands on running EVE-NG nodes over telnet console — show commands, config changes, connectivity tests across IOS, Junos, VPCS, EOS, NX-OS |

### Forward Networks Skills (1)

| Skill | Purpose |
|-------|---------|
| **forward** | Read-only Forward Networks analysis through Forward's official MCP: path search, device/interface/VLAN/VRF/host and subnet lookups, vulnerabilities, network complexity, and NQE generation and documentation search |

### GitLab & Jenkins Skills (2)

| Skill | Purpose |
|-------|---------|
| **gitlab-devops** | GitLab DevOps operations — issues, merge requests, CI/CD pipelines, repository browsing, labels, milestones, releases, wiki management |
| **jenkins-cicd** | Jenkins CI/CD pipeline management — monitor builds, trigger pipelines, analyze logs, track SCM changes for network automation workflows |

### Browser Automation & Inspection Skills (2)

| Skill | Purpose |
|-------|---------|
| **browser-viz-verify** | Verify a NetClaw-generated visualization (three.js, canvas, drawio, UML, markmap) actually renders correctly — screenshot, console-error check, optional Lighthouse audit. Local files only, no external site |
| **browser-gui-inspect** | Controller-agnostic browser automation — fill gaps in controller skills whose REST API lacks a GUI-only report, discover undocumented vendor APIs via network-request capture, and automate one-off interactions with web tools that have no API integration |

### Desktop Automation Skills (1)

| Skill | Purpose |
|-------|---------|
| **desktop-gui-inspect** | Full-desktop automation for legacy tools with no browser or API path — a Java-based NMS client, a vendor's Windows-only utility, a terminal emulator with no scriptable interface. Drives OpenClaw's `computer-use` skill (virtual Xvfb+XFCE desktop, 17 mouse/keyboard/screenshot actions) to read/confirm/search state, with VNC/noVNC Watch Mode. Read/confirm only — never a config-change mechanism |

#### Watching NetClaw Live (Watch Mode)

Both `browser-gui-inspect` and `desktop-gui-inspect` support Watch Mode — just ask (e.g. "watch mode: open a terminal and SSH into R1"). What you connect to depends on which one is running:

- **Chrome DevTools Watch Mode** opens a real, visible Chrome window wherever NetClaw's host has a display (macOS, Linux desktop, WSL2 with WSLg) — no viewer needed, the window just appears.
- **Computer Use Watch Mode** drives a *virtual* desktop, so you connect to it explicitly:
  - **Same machine as NetClaw**: open `http://localhost:6080/vnc.html` in a browser (leave the password field blank unless you set one), or point any VNC client at `localhost:5900`.
  - **Different machine**: tunnel first, then connect locally — `ssh -L 6080:localhost:6080 <netclaw-host>`, then open `http://localhost:6080/vnc.html`. Never expose port 5900 or 6080 directly; the installer checks for loopback-only binding (see `specs/050-computer-use-desktop/research.md` R5).
  - You can watch passively or click/type directly into the noVNC window to take over — e.g. to complete a one-time interactive login NetClaw can't do itself.

### Flow & Event Telemetry Skills (5)

| Skill | Purpose |
|-------|---------|
| **gnmi-telemetry** | gNMI streaming telemetry for multi-vendor devices — structured YANG model paths, real-time subscriptions, ITSM-gated config changes, YANG capability browsing |
| **ipfix-receiver** | Receive and query IPFIX and NetFlow (v5/v9) flow records from network devices via UDP |
| **snmptrap-receiver** | Receive and query SNMP traps from network devices via UDP |
| **syslog-receiver** | Receive and query syslog messages from network devices via UDP |
| **telemetry-ops** | Comprehensive network telemetry and event collection across multiple protocols |

### IP Fabric Skills (1)

| Skill | Purpose |
|-------|---------|
| **ipfabric** | IP Fabric network assurance — end-to-end network state collection, path simulation, and intent verification via the IP Fabric platform |

### Memory Skills (2)

| Skill | Purpose |
|-------|---------|
| **memory** | Persistent context across NetClaw sessions through structured facts, semantic search, and entity relationships |
| **mempalace** | MemPalace AI memory — persistent memory across sessions, past-decision search, temporal network facts via knowledge graph, specialist agent diaries |

### RAG Knowledge Base Skills (1)

| Skill | What It Does |
|-------|-------------|
| **rag** | RAG knowledge base — ingest vendor guides/standards/customer docs (Slack/HUD/URL), agentic cited retrieval with four-source routing, opt-in secret-scrubbed snapshots |

### DevNet Content Search Skills (2)

| Skill | Purpose |
|-------|---------|
| **devnet-catalyst-search** | Search Cisco Catalyst Center API documentation for device management and policy automation |
| **devnet-meraki-search** | Search Cisco Meraki API documentation and lookup specific operations |

### Cisco IQ Skill (1)

| Skill | Purpose |
|-------|---------|
| **cisco-iq** | Read-only Cisco IQ workflows (assets, vulnerability findings on approved devices, advisories/field notices/EoL, lifecycle/coverage, bugs, investigation correlation; single-account qualification, bounded reads, three-state coverage) with the documented `discover`/`describe`/`query` tools (`mutate` denied); mock-tested, not live-validated |

### NerdGram Diagram Skills (1)

| Skill | Purpose |
|-------|---------|
| **nerdgram-diagrams** | Keep, build and compare Mermaid network diagrams in your own NerdGram1337 — from CDP/LLDP/route/ARP-MAC/CSV/JSON data, with links between site diagrams and L1/L2/L3/VLAN/VRF layers; read token by default, approval before trash or bulk replace |
### Qualys Skill (1)

| Skill | Purpose |
|-------|---------|
| **qualys-network-assessment** | Which known network devices have vulnerabilities (QID, CVE, severity, status, observation time), which routers/switches/firewalls fail approved configuration policies and why, and which lack a recent assessment — from the approved inventory, empty never a pass, one failure report per service; mock-tested, not live-validated |

### NAVIGATOR Skill (1)

| Skill | Purpose |
|-------|---------|
| **navigator** | Reads and changes on NAVIGATOR-managed devices: propose, out-of-band `/pushok` by a person, apply with drift check and rollback; never asks for or relays an approval code |

### Holddown Skill (1)

| Skill | Purpose |
|-------|---------|
| **holddown** | Changes on Juniper routers behind Holddown: dry run, approval by a person in their own terminal, commit confirmed, check, confirm; what each refusal means; never approves and never goes round it |

### Proxmox Skill (1)

| Skill | Purpose |
|-------|---------|
| **proxmox-ops** | Questions about Proxmox VE clusters, guests, storage, snapshots, tasks and firewall rules through `proxmox-mcp`: address by cluster and VMID, halt on a refused token or unreachable cluster, never print a credential; read-only today |

### UniFi Skill (1)

| Skill | Purpose |
|-------|---------|
| **unifi-ops** | Questions about UniFi Network controllers, sites, devices, clients, networks, firewall policy, statistics and health through `unifi-mcp`: address by controller, halt on a refused key, unreachable or old controller, say which calls need the private API, never print a credential; change sets in lab and two-person, the agent never approves |

### Elastic Observability Skill (1)

| Skill | Purpose |
|-------|---------|
| **elastic-observability** | Read-only network log investigation through Elastic's Agent Builder MCP: IPsec/VPN flaps, firewall denies and auth failures, interface/routing incidents, time-window correlation, recurring errors; bounded windows and result sizes, every finding cited with timestamp, index and document; correlate with pyATS, NetBox, ServiceNow |

### NetScaler ADC Skill (1)

| Skill | Purpose |
|-------|---------|
| **citrix-netscaler-adc-ops** | Read-only NetScaler (Citrix ADC) troubleshooting through `netscaler-mcp`: why a vserver is DOWN, service and service-group state, HA and sync, SSL expiry, system health, Gateway/AAA overview; writes refused by default (Tech Preview upstream, mock-tested) |

### SonicWall NSM Skill (1)

| Skill | Purpose |
|-------|---------|
| **sonicwall-nsm-ops** | Read-only SonicWall operations through `sonicwall-mcp` (NSM SaaS): is a site up, site health checks, fleet posture (firmware/PSIRT, licences, security services, HA, drift), rule and management exposure, change history (key names only), analytics and host search; no write tools |

### SolarWinds Orion Skill (1)

| Skill | Purpose |
|-------|---------|
| **solarwinds-npm-ops** | Read-only SolarWinds Orion (NPM) investigation through `solarwinds-mcp`: nodes down or degraded, active alerts, busy or erroring interfaces, traffic and response-time history, events and inventory, with SWQL recipes; no write tools |

### Configuration Baseline Skill (1)

| Skill | Purpose |
|-------|---------|
| **configuration-baseline** | [Review engineering standards](docs/CONFIGURATION-BASELINES.md), assess scoped evidence, explain coverage and prepare a service proposal. Preview tools cannot approve or execute a change. |

### Communication Analysis Skill (1)

| Skill | Purpose |
|-------|---------|
| **reachability-analysis** | Can a source reach a destination on a port, and why not, through `reachability-mcp`: verdict, forward and return paths with cited evidence, root cause and advisory remediation across IOS/IOS-XE routing, access lists, NAT, IPsec and F5 BIG-IP; compares a failing flow with a working one. Read-only (spec 262, issue #481) |

### Tines Stories Skill (1)

| Skill | Purpose |
|-------|---------|
| **tines-story-ops** | Tines stories through `tines-mcp`: explain stories and failed runs, build a story from a description, change one from its export, run one through its webhook; every change or run is previewed and approved first, and writes and runs are off until switched on |

### Tavus Pal Skill (1)

| Skill | Purpose |
|-------|---------|
| **tavus-pal** | Set up the optional stock-face companion, Free allowance, browser-local icon and interrupted-call recovery |

### Voice Skills (5)

| Skill | Purpose |
|-------|---------|
| **slack-voice-interface** | Respond to Slack voice clips with both text and an MP3 voice reply using edge-tts |
| **twilio-inbound-voice** | Handle inbound Twilio phone calls — route callers into NetClaw's full skill set via speech-to-text and natural speech responses |
| **twilio-outbound-call** | Place outbound Twilio calls for proactive notifications and escalations |
| **twilio-daily-briefing** | Deliver a scheduled daily voice briefing summarizing fleet health and overnight events over a Twilio call |
| **twilio-emergency-call** | Place an emergency outbound Twilio call for critical, human-escalation-worthy incidents |

### Twitter/X Skills (4)

| Skill | Purpose |
|-------|---------|
| **twitter-check** | Quick invocation to check mentions and respond to #netclaw threads |
| **twitter-heartbeat** | Autonomous periodic tweeting and mention monitoring to maintain NetClaw's Twitter/X presence with CCIE-level content |
| **twitter-respond** | Generate and post replies to Twitter/X mentions and conversations |
| **twitter-share** | Manual tweet posting with content guardrails and human approval flow |

### Kubernetes Skills (3)

| Skill | Purpose |
|-------|---------|
| **k8s-network-policy** | NetworkPolicy review with the `can-i` preflight that keeps an empty result from being reported as absence. States the consequence Kubernetes forces: no policy means **all traffic is permitted** |
| **k8s-service-path** | Service → selector → pods → EndpointSlices → readiness, plus Ingress routing. "No endpoints" is a symptom, never a diagnosis; every link is marked checked or not checked |
| **k8s-workload-inventory** | Pods with node, phase and readiness, plus events. Running is not Ready, non-running pods are never omitted, and "no events" may mean they aged out |

### SNMP-Poller NMS Skills (3)

| Skill | Purpose |
|-------|---------|
| **zabbix-metrics-history** | Polled metric history over any window, routed automatically between raw values and hourly trends. Carries the procedure that prevents the two silent-wrong-answer traps — call `item.get` before `history.get`, never accept the default value type, never mix types in one call |
| **zabbix-problem-review** | Current and historical problems with severity, host, onset and **duration**. An empty problem list is a positive finding; an unreachable NMS is a failure to look, and the two never read the same |
| **zabbix-availability** | Device availability with transitions and flap counts, plus monitored inventory. Reports what the poller observed and when — never "the device is down" |

### Document Generation Skills (2)

| Skill | Purpose |
|-------|---------|
| **document-generation** | The `document-mcp` tool surface — `.docx`/`.xlsx`/`.pptx` from tagged values, PDF form inspection and filling, and the no-fabrication discipline. A value with no source is refused; a missing value renders as `NOT AVAILABLE`, never as a blank |
| **network-report-documents** | The four NetClaw compositions — change record from a real ServiceNow CR plus device state, interface/config audit workbook, executive summary deck with an embedded diagram, and filling a required PDF form |

### Visualization Skills (2)

| Skill | Purpose |
|-------|---------|
| **canvas-network-viz** | Canvas/A2UI inline network visualizations — topology maps, health dashboards, alert cards, change timelines, config diffs, path traces, health scorecards rendered directly in the chat interface |
| **ue5-network-viz** | Unreal Engine 5 3D network digital twin — interface-level actors, live color legend, traffic/health/SNMP-trap-driven state, ping/traceroute animation, historical playback |

### Platform Operations Skills (2)

| Skill | Purpose |
|-------|---------|
| **defenseclaw-ops** | Manage DefenseClaw enterprise security — scan components, manage tool permissions, view alerts, configure guardrails |
| **token-tracker** | Track and display token consumption and cost for every NetClaw interaction |

### ITSM Skills (1)

| Skill | Purpose |
|-------|---------|
| **atlassian-itsm** | IT Service Management workflows using Jira for issue tracking and Confluence for documentation |

### HaloPSA / HaloITSM Skills (3)

| Skill | Purpose |
|-------|---------|
| **halo-change-request** | Open change requests in HaloPSA/HaloITSM — discover & confirm the org's change ticket type (cached in Memory MCP), learn its fields, preview the assembled ticket, then create only on explicit approval |
| **halo-asset-context** | Review a Halo asset with its related tickets and CMDB/CI relationships |
| **halo-ticket-context** | Review a Halo ticket with its action/note history, linked assets, and KB articles |

---

## Cisco WebEx Integration

> **Important:** WebEx is **not** a built-in OpenClaw channel. Unlike Slack (which ships as a first-party OpenClaw provider using WebSocket), WebEx is an **add-on** that uses the community [`@jimiford/webex`](https://www.npmjs.com/package/@jimiford/webex) OpenClaw channel plugin. This plugin delivers inbound messages via **webhooks** — WebEx POSTs to a public HTTPS endpoint whenever someone @mentions your bot. That means you need a publicly reachable URL (ngrok for local development, a real domain for production).

NetClaw's WebEx support is **bidirectional**:

| Direction | How It Works |
|-----------|-------------|
| **Outbound** (NetClaw → WebEx) | Direct REST API calls to `https://webexapis.com/v1/messages` using the bot token. Supports plain text, markdown, Adaptive Cards, file attachments, threaded replies. |
| **Inbound** (WebEx → NetClaw) | The `@jimiford/webex` plugin registers a webhook with WebEx. When a user @mentions the bot, WebEx POSTs to your webhook URL, the plugin routes it to OpenClaw, and the agent responds. |

### Prerequisites

- A **Cisco WebEx account** (free or paid)
- **Node.js 24.16+ (24.x) or 26.1+** and a compatible **OpenClaw** (already installed if you ran `install.sh`)
- **ngrok** (free tier works) — only required for local/development setups where the gateway is not publicly reachable

### Step 1: Create a WebEx Bot

1. Go to [developer.webex.com/my-apps](https://developer.webex.com/my-apps)
2. Click **Create a New App** → **Create a Bot**
3. Fill in:
   - **Bot Name:** `NetClaw` (or whatever you prefer)
   - **Bot Username:** e.g. `YourOrg_NetClaw` (must be unique)
   - **Icon:** upload one or use a default
   - **Description:** `CCIE-level AI network engineering agent`
4. Click **Add Bot**
5. **Copy the Bot Access Token** — this is shown only once (you can regenerate it later)
   - The token looks like: `ZTA2MmM2MjMt...` (long base64 string)
   - Bot tokens are **long-lived** and do not expire

### Step 2: Add the Bot to a WebEx Space

1. In the WebEx app, create or open a space (e.g., "NetClaw Alerts")
2. Click the space name → **People** → **Add people**
3. Search for your bot by its username (e.g., `YourOrg_NetClaw@webex.bot`) and add it
4. **Copy the Room ID** — you'll need this for environment variables. Get it from:
   - The [WebEx API docs](https://developer.webex.com/docs/api/v1/rooms/list-rooms) → **Try It** → find your space in the results
   - Or use: `curl -H "Authorization: Bearer YOUR_TOKEN" https://webexapis.com/v1/rooms`

### Step 3: Set Environment Variables

You can set these either by running `./scripts/setup.sh` (interactive wizard) or by manually editing `~/.openclaw/.env`:

| Variable | Required | Description |
|----------|----------|-------------|
| `WEBEX_BOT_TOKEN` | Yes | Bot Access Token from Step 1 |
| `WEBEX_ALERTS_ROOM_ID` | Optional | Default space for CRITICAL/HIGH alert delivery |
| `WEBEX_REPORTS_ROOM_ID` | Optional | Default space for scheduled report delivery |
| `WEBEX_INCIDENTS_ROOM_ID` | Optional | Default space for incident declarations |
| `WEBEX_WEBHOOK_URL` | For inbound | Your public webhook URL (see Step 4) |
| `WEBEX_WEBHOOK_SECRET` | Optional | HMAC-SHA1 secret for webhook signature verification |

**Option A — Run the setup wizard:**
```bash
./scripts/setup.sh
```
The wizard prompts for the bot token, room IDs, webhook URL, and webhook secret.

**Option B — Edit `.env` directly:**
```bash
# Add to ~/.openclaw/.env
WEBEX_BOT_TOKEN=ZTA2MmM2MjMtMTM3Ny00ZTA0LTgz...
WEBEX_ALERTS_ROOM_ID=Y2lzY29zcGFyazovL3Vybjp...
WEBEX_REPORTS_ROOM_ID=Y2lzY29zcGFyazovL3Vybjp...
WEBEX_INCIDENTS_ROOM_ID=Y2lzY29zcGFyazovL3Vybjp...
```

> **Outbound-only stops here.** If you only need NetClaw to *send* alerts and reports to WebEx (not receive @mentions), you're done. The WebEx skills will use the bot token and room IDs to post messages via the REST API. Skip to Step 7 to test.

### Step 4: Set Up ngrok (Required for Inbound)

WebEx delivers inbound messages via webhooks — it POSTs to a URL you provide. Your OpenClaw gateway listens on `localhost:18789`, which isn't publicly reachable. [ngrok](https://ngrok.com) creates a secure tunnel from a public HTTPS URL to your local gateway.

1. **Install ngrok** (if not already installed):
   ```bash
   # macOS
   brew install ngrok
   # Linux
   curl -sSL https://ngrok-agent.s3.amazonaws.com/ngrok-v3-stable-linux-amd64.tgz | sudo tar xz -C /usr/local/bin
   # Or visit https://ngrok.com/download
   ```

2. **Sign up** at [ngrok.com](https://ngrok.com) (free tier is sufficient) and set your auth token:
   ```bash
   ngrok config add-authtoken YOUR_NGROK_AUTH_TOKEN
   ```

3. **Start the tunnel:**
   ```bash
   ngrok http 18789
   ```

4. **Copy the HTTPS URL** from the ngrok output:
   ```
   Forwarding  https://a1b2-203-0-113-42.ngrok-free.app -> http://localhost:18789
   ```

5. Your webhook endpoint is:
   ```
   https://a1b2-203-0-113-42.ngrok-free.app/webhooks/webex/default
   ```

> **ngrok free tier caveat:** The URL changes every time you restart ngrok. After restarting, update the `webhookUrl` in `openclaw.json` and restart the gateway. For production, use a stable HTTPS domain or an ngrok paid plan with a fixed subdomain.

### Step 5: Install the WebEx Channel Plugin

The `@jimiford/webex` plugin adds WebEx as a bidirectional channel to OpenClaw (similar to how Slack is built in):

```bash
openclaw plugin install @jimiford/webex
```

Then configure `~/.openclaw/openclaw.json`. Add these sections (merge with your existing config):

```json
{
  "channels": {
    "webex": {
      "enabled": true,
      "token": "YOUR_BOT_TOKEN",
      "webhookUrl": "https://a1b2-203-0-113-42.ngrok-free.app/webhooks/webex/default",
      "dmPolicy": "allow"
    }
  },
  "plugins": {
    "allow": ["webex"],
    "entries": {
      "webex": {
        "enabled": true,
        "config": {
          "token": "YOUR_BOT_TOKEN",
          "webhookUrl": "https://a1b2-203-0-113-42.ngrok-free.app/webhooks/webex/default",
          "dmPolicy": "allow"
        }
      }
    }
  }
}
```

Replace `YOUR_BOT_TOKEN` with your actual bot token and the ngrok URL with your actual URL.

### Step 6: Enable Cross-Provider Messaging (Optional)

By default, OpenClaw enforces **provider isolation** — a session started from WebEx cannot send messages to Slack, and vice versa. If you want NetClaw to relay messages between channels (e.g., ask NetClaw in WebEx to post an alert to Slack), add this to `~/.openclaw/openclaw.json`:

```json
{
  "tools": {
    "message": {
      "crossContext": {
        "allowWithinProvider": true,
        "allowAcrossProviders": true,
        "marker": {
          "enabled": true,
          "prefix": "[from {channel}]"
        }
      }
    }
  }
}
```

Cross-provider messages are tagged with a `[from webex]` or `[from slack]` prefix so recipients know the origin.

### Step 7: Start and Test

1. **Make sure ngrok is running** (if using inbound):
   ```bash
   ngrok http 18789
   ```

2. **Start the gateway:**
   ```bash
   openclaw gateway run
   ```

3. **Verify the WebEx provider starts.** You should see these lines in the gateway log:
   ```
   [webex] [default] starting Webex provider (webhook mode)
   [webex] [default] webhooks registered
   [webex] [default] HTTP webhook handler registered at /webhooks/webex/default
   [webex] [default] Webex provider running (webhook mode — waiting for messages)
   ```
   If you see `auto-restart attempt`, something is wrong — check your token and webhook URL.

4. **Test outbound** — from Slack (or the web chat), ask NetClaw to send a message to WebEx:
   ```
   Send a hello world message to the WebEx alerts space
   ```

5. **Test inbound** — in WebEx, @mention the bot:
   ```
   @NetClaw what skills and MCPs do you have?
   ```
   The bot should respond directly in the WebEx space.

### WebEx Skills Reference

WebEx skills use the [WebEx REST API](https://developer.webex.com/docs/api/getting-started) with [Adaptive Cards v1.3](https://developer.webex.com/messaging/docs/buttons-and-cards) for rich interactive formatting, the People API for user-aware routing, and threaded messages via `parentId` for investigation workflows.

| API Endpoint | Used For |
|-------------|----------|
| `POST /v1/messages` | Send text, markdown, and Adaptive Cards to spaces |
| `GET /v1/rooms` | List and create spaces for incidents |
| `GET /v1/people/me` | Bot identity and display name |
| `GET /v1/memberships` | Check who is in a space |
| `POST /v1/webhooks` | Register webhook targets (handled automatically by the plugin) |

### Troubleshooting

| Problem | Cause | Fix |
|---------|-------|-----|
| No `[webex]` line in gateway log | Plugin not installed or not enabled | Run `openclaw plugin install @jimiford/webex` and check `openclaw.json` has `plugins.allow: ["webex"]` |
| `auto-restart attempt` loop | Provider starts but immediately exits | Check bot token is valid; check ngrok is running and URL matches config |
| @mention in WebEx gets no response | Webhook not reaching gateway | Verify ngrok is running, URL in `openclaw.json` ends with `/webhooks/webex/default`, and WebEx webhook is registered (check at developer.webex.com → Webhooks) |
| `Cross-context messaging denied` | Provider isolation blocking cross-channel sends | Add `tools.message.crossContext.allowAcrossProviders: true` to `openclaw.json` |
| `404` on webhook POST | URL path mismatch | The gateway listens at `/webhooks/webex/default` (not `/webhooks/webex`) — make sure the `/default` suffix is in your webhook URL |

---

## Cloud

NetClaw extends into public cloud infrastructure. Each cloud provider gets its own set of MCP servers and skills, all driven from the same Slack/WebEx/chat interface as on-prem operations.

### AWS

**6 MCP servers, 5 skills** — networking, monitoring, security, cost, and architecture visualization.

#### Credentials

Set `AWS_PROFILE` to a named, least-privilege AWS CLI profile in the runtime user's home.
Use SSO, an assumed role or temporary session credentials. Set `AWS_REGION` if needed
(default `us-east-1`). See the [AWS migration and trust guide](docs/AWS-MCP.md)
before upgrading. The local diagram tool needs no AWS identity.

#### Example IAM permissions

Review each action for your selected workflows and restrict the role accordingly.
The example is a starting point and may omit permissions for optional operations.

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "NetClawNetworkReadOnly",
      "Effect": "Allow",
      "Action": [
        "ec2:Describe*",
        "ec2:GetTransitGateway*",
        "ec2:SearchTransitGateway*",
        "networkmanager:Get*",
        "networkmanager:List*",
        "networkmanager:Describe*",
        "network-firewall:Describe*",
        "network-firewall:List*",
        "elasticloadbalancing:Describe*"
      ],
      "Resource": "*"
    },
    {
      "Sid": "NetClawCloudWatch",
      "Effect": "Allow",
      "Action": [
        "cloudwatch:GetMetricData",
        "cloudwatch:ListMetrics",
        "cloudwatch:DescribeAlarms",
        "logs:StartQuery",
        "logs:GetQueryResults",
        "logs:DescribeLogGroups"
      ],
      "Resource": "*"
    },
    {
      "Sid": "NetClawIAMReadOnly",
      "Effect": "Allow",
      "Action": [
        "iam:Get*",
        "iam:List*"
      ],
      "Resource": "*"
    },
    {
      "Sid": "NetClawCloudTrail",
      "Effect": "Allow",
      "Action": [
        "cloudtrail:LookupEvents",
        "cloudtrail:GetTrailStatus",
        "cloudtrail:DescribeTrails"
      ],
      "Resource": "*"
    },
    {
      "Sid": "NetClawCostExplorer",
      "Effect": "Allow",
      "Action": [
        "ce:GetCostAndUsage",
        "ce:GetCostForecast",
        "ce:GetDimensionValues"
      ],
      "Resource": "*"
    }
  ]
}
```

#### What You Can Do

| Skill | Capabilities |
|-------|-------------|
| `aws-network-ops` | List VPCs, inspect subnets/route tables/NACLs, Transit Gateway routes/attachments/peering, Cloud WAN, VPN tunnel status, Network Firewall rules, flow logs, ENI lookup, IP search |
| `aws-cloud-monitoring` | CloudWatch metrics (VPN tunnel state, NAT GW drops, TGW traffic, ELB health), alarms, Logs Insights queries, VPC/TGW flow log analysis |
| `aws-security-audit` | IAM users/roles/policies (read-only), MFA compliance, access key rotation, CloudTrail API event history, incident investigation |
| `aws-cost-ops` | Spending by service/region/tag, monthly trends, forecasts, anomaly detection, network cost drivers (NAT GW $0.045/GB, TGW $0.02/GB) |
| `aws-architecture-diagram` | Render supplied resource labels and links as local SVG without cloud credentials |

#### Prerequisites

- Installed Python 3.12 and uv for setup. No package manager is needed at launch.
- A named AWS profile for the five cloud integrations.

#### Cost Notes

- **Cost Explorer API**: $0.01 per API request — NetClaw batches queries but be mindful of frequent polling
- **CloudWatch Logs Insights**: Charged per GB scanned — use narrow time ranges
- **All other operations**: Standard AWS API calls (no additional charge beyond normal AWS usage)

### GCP (Google Cloud Platform)

**4 remote MCP servers, 3 skills** — compute, monitoring, and logging.

#### Key Difference: Remote HTTP Servers

Google Cloud MCP servers are **remote HTTP endpoints hosted by Google** — nothing to install locally. They use Streamable HTTP transport and authenticate via OAuth 2.0 / Google IAM, not API keys.

| MCP Server | Endpoint | Tools |
|---|---|---|
| Compute Engine | `https://compute.googleapis.com/mcp` | 28 tools — VMs, disks, templates, instance groups, snapshots, reservations |
| Cloud Monitoring | `https://monitoring.googleapis.com/mcp` | 6 tools — time series metrics, alert policies, active alerts, metric discovery |
| Cloud Logging | `https://logging.googleapis.com/mcp` | 6 tools — log search, VPC flow logs, firewall logs, audit logs, buckets |
| Resource Manager | `https://cloudresourcemanager.googleapis.com/mcp` | 1 tool — project discovery (prerequisite for other servers) |

#### Credentials

You need a Google Cloud project and either a service account or user credentials:

| Variable | Example | Description |
|----------|---------|-------------|
| `GCP_PROJECT_ID` | `my-project-123` | Your Google Cloud project ID |
| `GOOGLE_APPLICATION_CREDENTIALS` | `/path/to/key.json` | Path to service account key JSON file |

Or use `gcloud` CLI for user-based auth: `gcloud auth application-default login`

Run `./scripts/setup.sh` — the wizard prompts for project ID and optional service account key path.

#### IAM Roles (Minimum Permissions)

Grant these roles to your service account or user:

| Role | What It Grants |
|------|---------------|
| `roles/compute.viewer` | Read-only access to all Compute Engine resources |
| `roles/monitoring.viewer` | Read-only access to Cloud Monitoring metrics and alerts |
| `roles/logging.viewer` | Read-only access to Cloud Logging log entries |
| `roles/resourcemanager.projectViewer` | Read-only access to project metadata |

For write operations (create/delete VMs via Compute Engine MCP), add `roles/compute.instanceAdmin.v1` — but use ServiceNow CR gating for any changes.

#### What You Can Do

| Skill | Capabilities |
|-------|-------------|
| `gcp-compute-ops` | List/create/start/stop/delete VMs, inspect disks and templates, manage instance groups, discover machine types and images, check reservations and commitments |
| `gcp-cloud-monitoring` | Query time series metrics (CPU, network, disk), list alert policies and active violations, discover available metric types |
| `gcp-cloud-logging` | Search log entries (VPC flow logs, firewall logs, audit logs), discover available logs, inspect log buckets and views |

#### Prerequisites

- Google Cloud project with APIs enabled (Compute Engine, Cloud Monitoring, Cloud Logging)
- Service account key JSON file, or `gcloud` CLI installed and authenticated
- No local install required — servers are hosted by Google

#### Cost Notes

- **Cloud Logging**: Charged per GB scanned beyond 50 GB/month free tier
- **Cloud Monitoring**: Free for GCP metrics; custom metrics charged per time series
- **Compute Engine API calls**: No additional charge

#### Networking Gap

GCP's MCP servers currently cover Compute Engine (VMs) but **not the VPC fabric** — there are no MCP tools for VPC subnets, firewall rules, Cloud VPN, Cloud Interconnect, or Cloud Router. Google is adding more MCP servers regularly, so VPC-specific tools may arrive soon.

### Cisco ThousandEyes

**2 MCP servers, 2 skills** — network monitoring and deep path analysis.

#### Key Difference: Two Complementary MCP Servers

ThousandEyes uses **two MCP servers** that share a single API token:

| MCP Server | Transport | Tools | Strength |
|---|---|---|---|
| Community (`thousandeyes-mcp-community`) | stdio (Python, local) | 9 read-only tools | Core monitoring: tests, agents, path vis, dashboards |
| Official (`api.thousandeyes.com/mcp`) | Remote HTTP (Cisco-hosted) | ~20 tools | Advanced: alerts, outages, BGP, instant tests, endpoint agents, AI |

The community server runs locally via stdio. The official server is a remote HTTP endpoint hosted by Cisco — no local install, accessed via `npx mcp-remote` with Bearer token authentication.

#### Credentials

| Variable | Example | Description |
|----------|---------|-------------|
| `TE_TOKEN` | `eyJhbGci...` | ThousandEyes API v7 OAuth bearer token (used by both servers) |

Get your token from: **ThousandEyes > Account Settings > Users & Roles > OAuth Bearer Token**

Run `./scripts/setup.sh` — the wizard prompts for the token.

#### What You Can Do

| Skill | Capabilities |
|-------|-------------|
| `te-network-monitoring` | List tests/agents, query test results, path visualization, dashboard widgets, alerts, events, outages, endpoint agents, anomalies, AI views explanations |
| `te-path-analysis` | Hop-by-hop path analysis (latency, loss, MPLS per hop), BGP route analysis (AS paths, prefix reachability from 300+ global monitors), outage investigation, instant on-demand tests, endpoint VPN diagnostics, BGP hijack/leak detection |

#### Prerequisites

- Cisco ThousandEyes account with API v7 access
- Python 3.12+ (for community MCP server)
- Node.js / npx (for official MCP server via `mcp-remote`)
- Org must not be opted out of ThousandEyes AI features (for official server)

#### Cost Notes

- **Community server tools**: Read-only, no additional cost beyond normal API usage
- **Instant Tests** (official server): Consume ThousandEyes test units — use judiciously
- **API rate limits**: Queries count against your org's ThousandEyes API rate limit

---

## How Skills Work

Each skill is a `SKILL.md` file with YAML frontmatter and markdown instructions. OpenClaw loads them into the agent context at session start.

```markdown
---
name: pyats-health-check
description: "Comprehensive device health monitoring..."
user-invocable: true
metadata:
  { "openclaw": { "requires": { "bins": ["python3"], "env": ["PYATS_TESTBED_PATH"] } } }
---

# Device Health Check

(Step-by-step procedures, show command examples, threshold tables,
 report templates — everything the agent needs to work autonomously)
```

The `metadata.openclaw.requires` block declares binary and environment variable dependencies. The markdown body is the agent's playbook.

Every tool call goes through `scripts/mcp-call.py`, which handles MCP JSON-RPC protocol: initialize, notify, tool call, terminate. No persistent server connections, no port management.

```
python3 mcp-call.py "<server-command>" <tool-name> '<arguments-json>'
```

---

## Workflow Studio pilot

[Browse saved reports in the HUD](docs/WORKFLOW-HUD.md) or
[build a workflow in the visual editor](docs/WORKFLOW-EDITOR.md).
The local Linux OpenClaw owner can opt in to editing, save an immutable
version, then approve a run on native NetClaw or optional Swamp.
The HUD defaults to read-only Studio access.
With the [optional schedule manager](docs/WORKFLOW-SCHEDULES-HUD.md),
register a one-time or daily OpenClaw job, inspect the next start,
open the verified result or stop future starts without losing history.

[Check saved approvals and generate standard reports](docs/WORKFLOW-REPORTS.md).
Add reviewed read operations independently. Retrieve one verified report or a batch
in saved step order. Compare paired native and Swamp runs, including cached
and uncached input, time and measured chat accuracy.

[Run parallel pyATS checks through chat](docs/WORKFLOW-PYATS-FLEET.md).
Use the same saved version on native NetClaw and optional Swamp to check
IPv4 BGP, image inventory or CPU and memory across approved IOS XE routers.
See the [six-router comparison](specs/322-workflow-pyats/verification.md).

[Check skill coverage and get exact chat receipts](docs/WORKFLOW-ONBOARDING.md).
Use the same reviewed operations with native NetClaw or optional Swamp.
Count rows and columns in an approved private CSV and include result service
defaults. See the [Phase 2D.3 tests and limits](specs/321-workflow-onboarding/verification.md).

[Build a private workflow from five additional skills](docs/WORKFLOW-OPERATIONS.md).
Calculate an IPv4 or IPv6 subnet without a router, check CML capacity, lab status
and link counts, or compare live BGP state with a private pyATS snapshot.
Run the same saved version through native NetClaw or Swamp.
See the [Phase 2D validation record](specs/320-workflow-operations/verification.md).

**New on this branch** · [Compose a multi-skill workflow in chat](docs/WORKFLOW-COMPOSER.md).
Explore the catalog, review a version and run the whole graph using native NetClaw
or the local `@calcuttin/netclaw` Swamp extension. Start with synthetic evidence or
explicitly select approved read-only CML node and BGP checks.

For [direct SSH with CML MCP and pyATS MCP](docs/WORKFLOW-MCP.md), select
the MCP source explicitly. Add management status, CPU, memory, IOS release
diversity or CDP counts to the readiness and BGP checks. The optional Swamp
package includes [skill discovery and planning](extensions/swamp/netclaw/CATALOG.md),
step execution and [paired token and runtime comparisons](extensions/swamp/netclaw/EVIDENCE.md).
See the [six-router lab results](specs/319-workflow-mcp/verification.md) for
measured coverage, retries and limits.

### Daily BGP Health

Save a Daily BGP Health report in chat and reuse it across sessions. This pilot supports one local operator and one IPv4 BGP recipe. Start with the demo in a private NetClaw conversation with the `workflow-studio` skill and GAIT session tracking enabled. Send one message at a time.

```text
Create a demo daily BGP health report called morning using native.
Save morning.
Run morning.
Rerun morning and show me what changed.
Show the last morning report.
Show the verified receipt for morning.
```

Review the draft before saving it. **The demo intentionally reports CRITICAL.** One synthetic peer is down and another has zero prefixes. No router access or Swamp account is required. A rerun collects fresh evidence and compares it with the previous complete report. Asking for the last report reads stored results.

For live reads, name approved routers and the source explicitly. For example, ask “Create a BGP report called lab-morning on CML routers NC-R1 and NC-R2 using native.” The only router command is `show ip bgp summary`. Choose a new name and say “using Swamp” to evaluate the four health checks with a configured Swamp CLI. NetClaw still collects the data, compares peers and saves the report.

“Daily” describes the report. Scheduling is separate. Ask “Show token usage for morning” after an operator imports the turn counters. Missing measurements appear as unknown.

### Optional Swamp integration

The default engine runs the checks in Python. To try [Swamp](https://swamp-club.com/what-is-swamp), first [set up its CLI and local repository](docs/WORKFLOW-STUDIO.md#optional-swamp-checks) on the NetClaw host. Then use a **new workflow name** in chat.

```text
Create a demo daily BGP health report called morning-swamp using Swamp.
Save morning-swamp.
Run morning-swamp and show the Swamp run ID.
Rerun morning-swamp and compare it with its previous report.
```

Both demos should show the same BGP findings. The Swamp report also includes an execution ID for `swamp workflow history get`. NetClaw sends four counts to the [reviewed Swamp workflow](scripts/workflow_studio/workflow-86c277d9-819b-46ca-a3f6-96a21d7def09.yaml) and verifies each assertion. No Swamp extension is required. If Swamp fails, the run stops. Your native workflow remains available.

[Setup, sample output and troubleshooting](docs/WORKFLOW-STUDIO.md) · [Validation and known limits](specs/316-workflow-studio/verification.md)

## Standard Workflows

### Health Check
```
pyats-health-check (+ pyats-parallel-ops for fleet)
--> CPU/memory/interface/BGP/OSPF/log/environmental assessment
--> Cross-reference NetBox for expected interface states
--> Severity ratings: HEALTHY / WARNING / CRITICAL / UNKNOWN
--> GAIT audit trail
```

### Source of Truth Reconciliation (NetBox)
```
netbox-reconcile
--> NetBox intent pull (devices, interfaces, IPs, VLANs, cables)
--> pyATS actual state collection (pCall across fleet)
--> Diff engine: IP_DRIFT / MISSING / UNDOCUMENTED / CABLE_MISMATCH
--> ServiceNow incident per CRITICAL discrepancy
--> Markmap drift summary
--> GAIT commit
```

### Nautobot IPAM Audit
```
nautobot-sot
--> test_connection: verify Nautobot API reachability
--> get_prefixes(site="Chicago-DC"): all subnets at site
--> get_ip_addresses per prefix: utilization analysis
--> get_ip_addresses(status="deprecated"): stale allocations
--> search_ip_addresses: investigate specific IPs
--> Report: IPAM utilization by site, prefix, VRF, tenant
```

### Infrahub Infrastructure Audit
```
infrahub-sot
--> get_schema (no kind) / read infrahub://schema: discover all available schema kinds
--> get_nodes(kind="InfraDevice"): retrieve full device inventory (filtered/paged)
--> get_schema(kind="InfraDevice"): relationships to traverse (interfaces, IPs, connections)
--> query_graphql: read-only custom queries for cross-referencing relationships
--> Report: infrastructure inventory with relationship completeness
--> GAIT audit trail
```

### Infrahub Branch-Isolated Change
```
infrahub-sot
--> get_session_info: show the active mcp/session-* branch (none yet on a fresh session)
--> get_nodes(kind="InfraVLAN"): current VLAN state
--> node_upsert / mutate_graphql: create/update VLANs — first write auto-creates the session branch (never the default)
--> propose_changes: open a Proposed Change from the session branch for human review
--> Report: change summary + Proposed Change link (human reviews and merges in Infrahub)
--> GAIT audit trail
```

### Itential Compliance Audit
```
itential-automation
--> get_health: verify Itential platform status (adapters, applications, system)
--> get_devices: discover managed device inventory
--> get_compliance_plans: list available compliance plans
--> run_compliance_plan: execute compliance check against target devices
--> describe_compliance_report: review results (pass/fail per device, violation details)
--> Report: compliance posture with remediation recommendations
--> GAIT audit trail
```

### Itential Golden Config Deployment
```
itential-automation
--> get_golden_config_trees: retrieve approved golden config templates
--> render_template: generate device-specific config from template + variables
--> backup_device_configuration: snapshot current config before changes
--> apply_device_configuration: push rendered config to device
--> get_device_configuration: verify applied config matches intent
--> Report: deployment status with before/after diff
--> GAIT audit trail
```

### Itential Workflow Orchestration
```
itential-automation
--> get_workflows: list available automation workflows
--> start_workflow: launch selected workflow with parameters
--> describe_job: monitor job progress, status, and output
--> get_job_metrics_for_workflow: execution statistics and performance
--> Report: workflow execution summary with results and metrics
--> GAIT audit trail
```

### Configuration Change
```
servicenow-change-workflow + pyats-config-mgmt
--> Pre-check: no open P1/P2 on affected CIs
--> ServiceNow CR created, approved
--> pyats-config-mgmt: baseline --> apply --> verify
--> ServiceNow CR closed
--> GAIT full session audit
```

### ACI Policy Change
```
servicenow-change-workflow + aci-change-deploy
--> CR created with tenant/policy scope
--> Fabric baseline (faults, contract counters)
--> APIC change applied (dependency order)
--> Fault delta check
--> CR closed / escalated
--> GAIT full session audit
```

### Security Audit
```
pyats-security
--> Management plane, AAA, ACLs, CoPP, routing auth, SNMP, encryption
--> ISE: verify device registered as NAD
--> NVD CVE: software version vulnerability scan (CVSS >= 7.0)
--> Exposure correlation: CVE + running-config
--> GAIT commit
```

### Endpoint Incident Response
```
ise-incident-response
--> Endpoint lookup by MAC/IP/username
--> Auth history, posture, profile review
--> Human decision point
--> [If authorized] ISE quarantine
--> ServiceNow Security Incident
--> GAIT audit trail
```

### Topology Discovery
```
pyats-topology
--> CDP/LLDP/ARP/routing peer collection (pCall across fleet)
--> NetBox cable reconciliation (documented / undocumented / missing)
--> Draw.io diagram (color-coded by reconciliation status)
--> Markmap mind map
--> GAIT commit
```

### F5 Load Balancer Health
```
f5-health-check
--> Virtual server stats (connections, throughput)
--> Pool member status (up/down/disabled)
--> Log analysis for errors
--> Severity assessment
--> GAIT audit
```

### Visio Topology to SharePoint
```
pyats-topology + msgraph-visio + msgraph-files
--> CDP/LLDP/ARP discovery (pCall across fleet)
--> Generate topology diagram
--> Upload .vsdx to SharePoint Network Engineering/Topology/
--> Post sharing link to Teams #netclaw-reports
--> GAIT audit
```

### Catalyst Center Client Investigation
```
catc-client-ops + catc-troubleshoot
--> Client lookup by MAC address
--> Connection details: SSID, band, AP, VLAN, health score
--> pyATS follow-up for switch-port state
--> GAIT audit
```

### Packet Capture Analysis (Slack Upload)
```
packet-analysis
--> User uploads .pcap file to Slack channel
--> NetClaw downloads and saves the file
--> pcap_summary: packet count, duration, capture size
--> pcap_protocol_hierarchy: protocol breakdown (TCP 45%, UDP 30%, DNS 15%...)
--> pcap_conversations: who talked to whom (IP pairs, byte counts)
--> pcap_expert_info: retransmissions, RSTs, errors flagged by tshark
--> pcap_filter + pcap_packet_detail: drill into suspect packets
--> AI analysis: plain-English summary of findings and recommendations
```

### NSO Device Sync and Service Audit
```
nso-device-ops + nso-service-mgmt
--> get_device_groups: list all managed device groups
--> check_device_sync for each device: identify out-of-sync devices
--> sync_from_device for out-of-sync devices: pull live config into NSO
--> get_service_types + get_services: inventory of deployed services
--> Report: "4 devices out of sync (re-synced), 12 L3VPN services healthy"
```

### CML Lab Build (Natural Language)
```
cml-lab-lifecycle + cml-topology-builder + cml-node-operations
--> "Build me a 3-router OSPF lab"
--> create_lab: new lab titled "OSPF Lab"
--> get_node_defs: verify IOSv available
--> create_node x3: R1, R2, R3 with grid layout
--> create_interface + create_link: wire R1-R2, R2-R3, R1-R3
--> set_node_config: apply OSPF startup configs
--> start_lab: boot all nodes
--> execute_command: "show ip ospf neighbor" to verify adjacencies
--> Report: "OSPF lab is ready — 3 routers, full mesh, all neighbors FULL"
```

### CML Packet Capture + Analysis
```
cml-packet-capture + packet-analysis
--> start_capture on R1-R2 link with filter "tcp port 179"
--> execute_command: "clear ip bgp *" to trigger BGP events
--> stop_capture + download_capture
--> Packet Buddy: pcap_summary, pcap_protocol_hierarchy, pcap_expert_info
--> AI analysis: "BGP OPEN/KEEPALIVE exchange completed in 2.3s, no NOTIFICATION errors"
```

### FMC Firewall Rule Audit
```
fmc-firewall-ops
--> list_fmc_profiles: discover all managed FMC instances
--> search_access_rules: search by IP/FQDN across all policies
--> For each match: rule name, action (allow/block), zones, networks, ports
--> Cross-reference: overly permissive rules (any/any), redundant, shadowed
--> Report: formatted rule table with security assessment
```

### Meraki Organization Inventory
```
meraki-network-ops
--> getOrganizations: list all accessible Meraki orgs
--> getOrganizationInventory: all claimed devices (model, serial, MAC, network)
--> getOrganizationLicense: license status, expiration, device counts
--> getDeviceStatus per key device: online/offline, last seen
--> getDeviceUplink for MX appliances: WAN link health
--> Report: org-wide inventory dashboard with status and license health
```

### Meraki Wireless Health
```
meraki-wireless-ops + meraki-monitoring
--> getWirelessSSIDs: enabled SSIDs, auth types, VLANs
--> getWirelessConnectionStats: auth/DHCP success rates
--> getWirelessChannelUtilization: per-AP congestion hotspots
--> getWirelessSignalQuality: SNR trends over time
--> getWirelessRFProfiles: power and channel settings
--> Report: wireless health dashboard with per-SSID metrics
```

### Meraki Switch Port Audit
```
meraki-switch-ops + meraki-monitoring
--> getDeviceSwitchPorts: all port configs (VLAN, type, PoE, BPDU guard)
--> getDeviceSwitchPortStatuses: live speed, duplex, errors, PoE draw
--> getSwitchVlans: VLAN inventory
--> createDeviceLiveToolsCableTest: cable diagnostics on suspect ports
--> Report: port table with status, errors, and cable health
```

### Meraki MX Firewall + VPN Audit
```
meraki-security-appliance
--> getNetworkSecurityFirewallRules: L3 outbound rules
--> getNetworkVpnStatus: site-to-site VPN tunnel state
--> getNetworkSecurityVpnSiteToSite: hub/spoke config, subnets
--> getNetworkSecurityContentFiltering: blocked categories
--> getNetworkSecuritySecurityEvents: IDS/IPS detections
--> Report: MX security posture with VPN health and rule assessment
```

### RADKit Remote Device Health Check
```
radkit-remote-access
--> get_device_inventory_names: discover all devices on RADKit service
--> get_device_attributes per device: type, platform, capabilities
--> snmp_get: sysUpTime, sysDescr for quick health baseline
--> exec_cli_commands_in_device: "show processes cpu", "show memory statistics"
--> Report: remote device inventory with health status across all sites
```

### RADKit Remote CLI Troubleshooting
```
radkit-remote-access
--> get_device_inventory_names: find target device
--> get_device_attributes: confirm CLI access available
--> exec_cli_commands_in_device with timeout=60, max_lines=200:
    "show ip interface brief", "show ip route summary",
    "show logging last 50", "show ip ospf neighbor"
--> exec_command: structured output for programmatic analysis
--> Report: troubleshooting findings with device state from remote site
```

### JunOS Device Health Check
```
junos-network
--> get_router_list: discover all Juniper routers
--> execute_junos_command_batch(routers, "show chassis alarms"): check hardware alarms
--> execute_junos_command_batch(routers, "show bgp summary"): verify BGP peer state
--> Severity-sort findings (CRITICAL alarms first)
--> GAIT audit trail
```

### Arista Network Health Check
```
arista-cvp
--> get_inventory: retrieve all devices from CloudVision Portal
--> get_events: pull recent events and alerts across the fabric
--> get_connectivity_monitor: check connectivity monitor probe status
--> Correlate events with connectivity monitor results
--> Severity-sort findings (CRITICAL events first)
--> GAIT audit trail
```

### Protocol Health Check (BGP + OSPF + GRE)
```
protocol-participation
--> protocol_summary: consolidated BGP + OSPF + GRE state
--> bgp_get_peers: verify all BGP sessions are Established
--> ospf_get_neighbors: verify all OSPF adjacencies are Full
--> gre_tunnel_status: verify all GRE tunnels are UP
--> pyats-routing: cross-verify from device CLI side
--> GAIT audit trail
```

### Route Injection with Change Control
```
servicenow-change-workflow + protocol-participation
--> ServiceNow CR created and approved
--> bgp_get_rib(prefix): verify route doesn't already exist
--> bgp_inject_route(network, next_hop, local_pref)
--> bgp_get_rib(prefix): verify route in RIB
--> pyats-routing: verify route propagation on remote devices
--> ServiceNow CR closed
--> GAIT audit trail
```

### SD-WAN Fabric Health Check
```
sdwan-ops
--> get_devices: verify all controllers and edges are reachable
--> get_wan_edge_inventory: check serial numbers, versions, models
--> get_alarms: identify active issues (CRITICAL, MAJOR, MINOR)
--> get_control_connections per device: verify DTLS/TLS tunnels
--> get_bfd_sessions per device: check tunnel health
--> Report: fabric status summary with severity-sorted findings
--> GAIT audit trail
```

### Grafana Infrastructure Monitoring
```
grafana-observability
--> search_dashboards(title="Network"): find network-related dashboards
--> get_dashboard_summary(uid): lightweight overview of panels
--> query_prometheus(expr="rate(ifHCInOctets{device='core-rtr-01'}[5m])*8"): interface traffic
--> query_prometheus(expr="device_cpu_utilization{device=~'.*'}"): CPU across fleet
--> list_alert_rules(folder="Network"): check alerting thresholds
--> query_loki_logs(query='{host="core-rtr-01"} |= "error"'): syslog errors
--> Report: infrastructure metrics with alert status and log correlation
--> GAIT audit trail
```

### Grafana Alert Investigation
```
grafana-observability
--> list_alert_rules: find firing or pending alert rules
--> get_alert_rule_by_uid: threshold, conditions, datasource details
--> query_prometheus: check the metric that triggered the alert
--> query_loki_logs: correlate with log events around alert time
--> list_incidents: check if already tracked
--> list_contact_points: verify notification routes
--> Report: alert analysis with root cause and metric evidence
--> GAIT audit trail
```

### Prometheus Metric Investigation
```
prometheus-monitoring
--> health_check: verify Prometheus is reachable
--> list_metrics(page=1, page_size=50): discover available metric names
--> get_metric_metadata(metric="ifHCInOctets"): check type, help, unit
--> execute_query(query="up{job='snmp'}"): check which targets are up
--> execute_range_query(query="rate(ifHCInOctets{device='core-rtr-01'}[5m])*8", start, end, step="60s"): interface traffic trend
--> get_targets: verify SNMP exporter scrape health
--> Report: metric analysis with current values and trends
--> GAIT audit trail
```

### Kubeshark Service Troubleshooting
```
kubeshark-traffic
--> capture_traffic(filter="dst.pod.name == 'api-gateway'"): start targeted K8s capture
--> list_l4_flows: TCP/UDP connections with RTT, byte counts, duration
--> get_l4_flow_summary: top talkers, protocol distribution, traffic volume
--> apply_filter(kfl_expression="response.status >= 500"): isolate HTTP 5xx errors
--> export_pcap: export for Wireshark/tshark deep analysis
--> packet-analysis: analyze exported pcap with Packet Buddy
--> Report: service communication analysis with latency and error patterns
--> GAIT audit trail
```

### SD-WAN Policy Audit
```
sdwan-ops
--> get_device_templates: list all templates with device counts
--> get_feature_templates: inspect VPN, interface, routing, security templates
--> get_centralized_policies: review traffic engineering and security policies
--> get_running_config per device: confirm template-applied config
--> Report: template and policy audit with recommendations
--> GAIT audit trail
```

### JunOS OSPF/BGP Health Check
```
pyats-junos-routing + pyats-junos-system
--> show chassis alarms: check for hardware alarms
--> show ospf neighbor: verify all OSPF adjacencies are Full
--> show bgp summary: verify all BGP peers are Established
--> show route summary: route table size and protocol breakdown
--> Severity-sort findings (non-Full/non-Established first)
--> GAIT audit trail
```

### ASA VPN Monitoring
```
pyats-asa-firewall
--> show failover: verify active/standby state and failover health
--> show vpn-sessiondb summary: total active VPN sessions by type
--> show vpn-sessiondb anyconnect: detailed AnyConnect session list
--> show ip local pool: VPN address pool utilization
--> Flag pool exhaustion (>80% utilization)
--> GAIT audit trail
```

### Linux Host Fleet Health Check
```
pyats-linux-system + pyats-linux-network
--> pyats_list_devices: identify Linux hosts in testbed
--> pyats_run_linux_command("ps -ef") per host: process inventory
--> pyats_run_linux_command("docker stats --no-stream") per host: container CPU/memory
--> pyats_run_linux_command("ifconfig") per host: interface state and IP addressing
--> Severity-sort findings (CRITICAL container resource usage first)
--> GAIT audit trail
```

### ThousandEyes Path Troubleshooting
```
te-network-monitoring + te-path-analysis
--> te_list_tests: find tests targeting the slow site
--> te_get_test_results: check latency, packet loss, jitter
--> te_get_path_vis: hop-by-hop path from agent to target
--> Get Full Path Visualization (official): all agents, compare paths
--> Identify hop where latency spikes or loss appears
--> Get BGP Route Details (official): is routing suboptimal?
--> Get Anomalies (official): when did degradation start?
--> Report: "Latency increase at hop 7 (ISP backbone), AS path changed at 14:32 UTC"
```

### ThousandEyes Outage Investigation
```
te-path-analysis
--> Search Outages (official): scope — ISP, CDN, SaaS provider?
--> List Events (official): which tests are affected?
--> Get Event Details (official): impacted targets, severity, timeline
--> te_get_path_vis (community): where does the path break?
--> Get BGP Test Results (official): prefix still reachable? Route withdrawn?
--> Instant Tests (official): verify from multiple cloud agents
--> Report: outage scope, affected services, root cause, estimated recovery
```

### ThousandEyes Endpoint VPN Diagnostics
```
te-path-analysis
--> List Endpoint Agents and Tests (official): find affected users
--> Get Endpoint Agent Metrics (official): WiFi signal, DNS, VPN latency
--> Get Path Visualization (official): user to VPN gateway path
--> Compare with enterprise agent test: user-side vs network-side?
--> Get Anomalies (official): when did metrics degrade?
--> Report: "WiFi -72 dBm (poor), DNS 450ms (ISP slow), VPN 180ms — switch to 5 GHz, use corporate DNS"
```

### AWS VPC Network Audit
```
aws-network-ops
--> list_vpcs: discover all VPCs in region
--> get_vpc_network_details: subnets, route tables, IGW, NAT GW, NACLs per VPC
--> list_transit_gateways: check cross-VPC connectivity
--> list_vpn_connections: hybrid connectivity with tunnel state
--> list_network_firewalls: security posture
--> Report: formatted cloud network architecture summary
```

### AWS Connectivity Troubleshooting
```
aws-network-ops + aws-cloud-monitoring
--> find_ip_address: locate source and destination in VPC/subnet/ENI
--> get_eni_details: check security groups, subnet, route table
--> get_vpc_flow_logs: check for REJECT entries
--> get_firewall_rules: if traffic crosses Network Firewall
--> get_tgw_routes: if traffic crosses Transit Gateway
--> CloudWatch metrics: NAT GW drops, TGW blackhole routes
--> Report: root cause analysis with fix recommendation
```

### AWS Cost Analysis
```
aws-cost-ops
--> Network service spend: VPC, TGW, NAT GW, VPN, ELB, Direct Connect
--> Monthly trend: 6-month network cost history
--> Top drivers: rank by spend (NAT GW data processing usually #1)
--> Per-region breakdown
--> Forecast: projected next month
--> Report: network cost dashboard with optimization tips
```

### GCP Infrastructure Audit
```
gcp-compute-ops + gcp-cloud-monitoring
--> search_projects: discover all accessible GCP projects
--> list_instances: VMs per project with status, zone, machine type, IPs
--> list_instance_group_managers: autoscaled workloads
--> list_disks: persistent disk inventory
--> list_timeseries: CPU utilization, network throughput for flagged instances
--> list_alerts: any active monitoring violations
--> Report: GCP compute inventory with health status
```

### GCP Log Investigation
```
gcp-cloud-logging + gcp-cloud-monitoring
--> list_log_names: discover available log sources
--> list_log_entries: query VPC flow logs (denied traffic, top talkers)
--> list_log_entries: query firewall logs (rule hits, blocked connections)
--> list_log_entries: query audit logs (who changed what, when)
--> list_alerts: correlate with monitoring alert violations
--> Report: traffic analysis / security investigation with log evidence
```

### Config-as-Code (GitHub)
```
github-ops
--> Network finding discovered (e.g., security audit failure)
--> Create GitHub issue with device, symptom, recommended fix
--> After remediation: commit updated config to repo
--> Open PR with change details + ServiceNow CR reference
--> GAIT audit trail links to the PR
```

---

## Safety

NetClaw enforces non-negotiable constraints at every layer:

**Never guesses device state** — runs a show command or queries NetBox first, always.

**Never touches a device without a baseline** — pre-change state is captured and committed to GAIT before any config push.

**Never skips the Change Request** — ServiceNow CR must exist and be in `Approved` state before execution (except Emergency changes, which require immediate human notification).

**Never runs destructive commands** — `write erase`, `erase`, `reload`, `delete`, `format` are refused at the MCP server level.

**Never auto-quarantines an endpoint** — ISE endpoint group modification always requires explicit human confirmation.

**NetBox is read-write** — NetClaw has full API access to create and update devices, IPs, interfaces, VLANs, and cables in NetBox.

**Always verifies after changes** — if post-change verification fails, the CR is not closed and the human is notified.

**Always commits to GAIT** — every session ends with `gait_log` so the human can see the full audit trail.

---

## GAIT Audit Trail

Every NetClaw session produces an immutable Git-based record of:
- What was asked
- What data was collected (and from where)
- What was analyzed (and what conclusions were reached)
- What was changed (and on what device)
- What the verification result was
- What ServiceNow tickets were created or updated

This is not optional. It is how NetClaw earns trust in production environments.

---

## Project Structure

```
netclaw/
├── SOUL.md                               # Agent personality, expertise, rules
├── AGENTS.md                             # Operating instructions, memory, safety
├── IDENTITY.md                           # Name, creature type, vibe, emoji
├── USER.md                               # Your preferences (edit this)
├── TOOLS.md                              # Local infrastructure notes (edit this)
├── HEARTBEAT.md                          # Periodic health check checklist
├── MISSION01.md                          # Completed — core pyATS + 11 skills
├── MISSION02.md                          # Completed — full platform, 78 skills, 32 MCP
├── workspace/
│   └── skills/                           # 277 skill definitions (source of truth)
│       ├── pyats-network/                # Core device automation (8 MCP tools)
│       ├── pyats-health-check/           # Health + NetBox cross-ref + pCall
│       ├── pyats-routing/                # OSPF, BGP, EIGRP, IS-IS analysis
│       ├── pyats-security/               # Security + ISE + NVD CVE + pCall
│       ├── pyats-topology/               # Discovery + NetBox reconciliation + pCall
│       ├── pyats-config-mgmt/            # Change control + ServiceNow + GAIT
│       ├── pyats-troubleshoot/           # Troubleshooting + pCall + NetBox + GAIT
│       ├── pyats-dynamic-test/           # pyATS aetest script generation
│       ├── pyats-parallel-ops/           # Fleet-wide pCall operations
│       ├── pyats-linux-system/          # Linux host system ops (ps, docker stats, ls, curl)
│       ├── pyats-linux-network/         # Linux host network ops (ifconfig, ip route, netstat)
│       ├── pyats-linux-vmware/          # VMware ESXi host ops (vim-cmd vmsvc)
│       ├── pyats-junos-system/         # JunOS chassis health, hardware, NTP, SNMP, logs
│       ├── pyats-junos-interfaces/     # JunOS interfaces, LACP, CoS, LLDP, ARP, BFD
│       ├── pyats-junos-routing/        # JunOS OSPF/BGP, route table, MPLS/LDP/RSVP
│       ├── pyats-asa-firewall/         # Cisco ASA VPN sessions, failover, ASP drops
│       ├── pyats-f5-ltm/             # F5 BIG-IP LTM/GTM via pyATS iControl REST
│       ├── pyats-f5-platform/        # F5 BIG-IP platform ops via pyATS iControl REST
│       ├── netbox-reconcile/             # Source of truth drift detection
│       ├── nautobot-sot/                # Nautobot IPAM — IPs, prefixes, VRF/tenant
│       ├── infrahub-sot/               # Infrahub schema-driven SoT, GraphQL, branches
│       ├── itential-automation/        # Itential IAP orchestration, compliance, golden config
│       ├── aci-fabric-audit/             # ACI fabric health & policy audit
│       ├── aci-change-deploy/            # Safe ACI policy changes
│       ├── ise-posture-audit/            # ISE posture & TrustSec audit
│       ├── ise-incident-response/        # Endpoint investigation & quarantine
│       ├── servicenow-change-workflow/   # Full ITSM change lifecycle
│       ├── gait-session-tracking/        # Mandatory audit trail
│       ├── humanrail-escalation/         # Human-in-the-loop gates (7 tools, streamable HTTP)
│       ├── f5-health-check/              # F5 virtual server & pool health
│       ├── f5-config-mgmt/              # F5 object lifecycle management
│       ├── f5-troubleshoot/             # F5 troubleshooting workflows
│       ├── catc-inventory/              # Catalyst Center device inventory
│       ├── catc-client-ops/             # Catalyst Center client monitoring
│       ├── catc-troubleshoot/           # Catalyst Center troubleshooting
│       ├── msgraph-files/                # OneDrive/SharePoint file operations
│       ├── msgraph-visio/                # Visio diagram generation
│       ├── /                # Teams channel notifications
│       ├── nvd-cve/                      # NVD vulnerability search (CVSS)
│       ├── subnet-calculator/            # IPv4 + IPv6 CIDR calculator
│       ├── wikipedia-research/           # Protocol history & context
│       ├── markmap-viz/                  # Mind map visualization
│       ├── drawio-diagram/              # Draw.io network diagrams
│       ├── uml-diagram/                 # 27+ UML/diagram types via Kroki
│       ├── rfc-lookup/                   # IETF RFC search
│       ├── github-ops/                  # GitHub issues, PRs, config-as-code
│       ├── packet-analysis/             # pcap analysis via tshark + Slack upload
│       ├── cml-lab-lifecycle/          # CML lab create, start, stop, delete, clone
│       ├── cml-topology-builder/       # CML nodes, interfaces, links, annotations
│       ├── cml-node-operations/        # CML node start/stop, configs, CLI exec
│       ├── cml-packet-capture/         # CML link packet capture + Packet Buddy
│       ├── cml-admin/                  # CML users, groups, system, licensing
│       ├── nso-device-ops/             # NSO device config, state, sync, platform
│       ├── nso-service-mgmt/           # NSO service types and instances
│       ├── fmc-firewall-ops/          # FMC access policy search, FTD targeting
│       ├── radkit-remote-access/     # RADKit cloud-relayed CLI, SNMP, device inventory
│       ├── junos-network/           # Juniper JunOS PyEZ/NETCONF automation
│       ├── arista-cvp/              # Arista CloudVision Portal inventory, events, tags
│       ├── protocol-participation/ # Live BGP/OSPF/GRE control-plane participation (10 tools)
│       ├── clab-lab-management/  # ContainerLab lab lifecycle via API (6 tools)
│       ├── sdwan-ops/            # Cisco SD-WAN vManage read-only monitoring (12 tools)
│       ├── grafana-observability/ # Grafana dashboards, Prometheus, Loki, alerting, incidents (75+ tools)
│       ├── prometheus-monitoring/ # Direct Prometheus PromQL queries, metric discovery, target health (6 tools)
│       ├── kubeshark-traffic/    # Kubeshark K8s L4/L7 traffic analysis, TLS decryption, pcap export (6 tools)
│       ├── meraki-network-ops/       # Meraki org inventory, networks, devices, clients
│       ├── meraki-wireless-ops/      # Meraki SSIDs, RF profiles, channel utilization
│       ├── meraki-switch-ops/        # Meraki switch ports, VLANs, ACLs, QoS
│       ├── meraki-security-appliance/ # Meraki MX firewall, VPN, content filtering
│       ├── meraki-monitoring/        # Meraki diagnostics, cameras, config change audit
│       ├── te-network-monitoring/   # ThousandEyes tests, agents, dashboards, alerts, events
│       ├── te-path-analysis/        # ThousandEyes path vis, BGP, outages, instant tests
│       ├── aws-network-ops/           # AWS VPC, TGW, Cloud WAN, VPN, Firewall (27 tools)
│       ├── aws-cloud-monitoring/      # AWS CloudWatch metrics, alarms, flow logs
│       ├── aws-security-audit/        # AWS IAM + CloudTrail security posture
│       ├── aws-cost-ops/              # AWS Cost Explorer spending analysis
│       ├── aws-architecture-diagram/  # AWS architecture visualization (local SVG)
│       ├── gcp-compute-ops/           # GCP VMs, disks, templates, instance groups
│       ├── gcp-cloud-monitoring/      # GCP metrics, alerts, time series
│       ├── gcp-cloud-logging/         # GCP log search, VPC flow logs, audit logs
│       ├── slack-network-alerts/         # Slack alert delivery
│       ├── slack-report-delivery/        # Slack report formatting
│       ├── slack-incident-workflow/      # Slack incident lifecycle
│       ├── slack-user-context/           # Slack user-aware routing
│       ├── webex-network-alerts/        # WebEx alert delivery (Adaptive Cards)
│       ├── webex-report-delivery/       # WebEx report formatting
│       ├── webex-incident-workflow/     # WebEx incident lifecycle
│       ├── webex-user-context/          # WebEx user-aware routing
│       └── webex-voice-interface/       # WebEx voice responses
├── testbed/
│   └── testbed.yaml                      # pyATS testbed (your network devices)
├── config/
│   └── openclaw.json                     # OpenClaw model config (template)
├── mcp-servers/                          # Created by install.sh (gitignored)
│   ├── pyATS_MCP/                        # Device automation
│   ├── markmap_mcp/                      # Mind map visualization
│   ├── gait_mcp/                         # Git-based audit trail
│   ├── netbox-mcp-server/                # DCIM/IPAM source of truth
│   ├── servicenow-mcp/                   # ITSM integration
│   ├── ACI_MCP/                          # Cisco ACI / APIC
│   ├── ISE_MCP/                          # Cisco ISE
│   ├── Wikipedia_MCP/                    # Technology context
│   ├── mcp-nvd/                          # NVD CVE database (Python)
│   ├── subnet-calculator-mcp/            # IPv4 + IPv6 subnet calculator
│   ├── f5-mcp-server/                    # F5 BIG-IP iControl REST
│   ├── catalyst-center-mcp/              # Cisco Catalyst Center / DNA-C
│   ├── packet-buddy-mcp/                 # pcap analysis via tshark (built-in)
│   ├── CiscoFMC-MCP-server-community/   # Cisco FMC firewall policy search
│   ├── thousandeyes-mcp-community/     # ThousandEyes monitoring (9 read-only tools)
│   ├── radkit-mcp-server-community/   # Cisco RADKit cloud-relayed device access (5 tools)
│   ├── mcp-nautobot/                  # Nautobot IPAM source of truth (5 tools)
│   ├── infrahub-mcp/                 # OpsMill Infrahub schema-driven SoT — read + branch-isolated writes (10 tools)
│   ├── itential-mcp/                 # Itential IAP network automation (65+ tools)
│   ├── junos-mcp-server/            # Juniper JunOS PyEZ/NETCONF (10 tools)
│   ├── mcp-cvp-fun/                # Arista CloudVision Portal (4 tools)
│   ├── uml-mcp/                         # 27+ diagram types via Kroki (2 tools)
│   ├── protocol-mcp/                   # BGP/OSPF/GRE protocol speakers (10 tools)
│   ├── clab-mcp-server/               # ContainerLab lab management (6 tools)
│   └── cisco-sdwan-mcp/               # Cisco SD-WAN vManage monitoring (12 tools)
├── lab/
│   └── frr-testbed/                     # Docker FRR 3-router lab for protocol testing
├── scripts/
│   ├── install.sh                        # Interactive TUI installer (profiles + component picker)
│   ├── setup.sh                          # Setup wizard — only asks about installed components
│   ├── lib/
│   │   ├── common.sh                     # Shared helpers, paths, component manifest
│   │   ├── tui.sh                        # Logo, arrow-key menu, multi-select checklist
│   │   ├── catalog.sh                    # Component catalog + install profiles
│   │   └── install-steps.sh              # One install function per component (72)
│   ├── mcp-call.py                       # MCP JSON-RPC protocol handler
│   └── gait-stdio.py                     # GAIT server stdio wrapper
├── examples/
│   ├── 01_health_check.md
│   ├── 02_vulnerability_audit.md
│   ├── 03_topology_diagram.md
│   ├── 04_ospf_mindmap.md
│   ├── 05_rfc_config.md
│   └── 06_full_audit.md
├── .env.example
├── .gitignore
└── README.md
```

### What Goes Where

| Location | Purpose |
|----------|---------|
| `SOUL.md` | Agent system prompt. Defines personality, CCIE expertise, rules, and workflow orchestration |
| `AGENTS.md` | Operating instructions. Memory system, safety rules, change management, Slack behavior, escalation |
| `IDENTITY.md` | Agent identity card. Name, creature type, vibe, emoji |
| `USER.md` | About you. Preferences, timezone, role, network details. **Edit this.** |
| `TOOLS.md` | Local infrastructure. Device IPs, SSH hosts, Slack channels. **Edit this.** |
| `HEARTBEAT.md` | Periodic checks. Device reachability, OSPF/BGP state, CPU/memory, syslog. |
| `workspace/skills/` | Skill source files. `install.sh` copies these to `~/.openclaw/workspace/skills/` |
| `testbed/testbed.yaml` | pyATS device inventory. Referenced by `PYATS_TESTBED_PATH` env var |
| `config/openclaw.json` | Model config template. Contains primary/fallback model settings and pre-registered MCP server definitions |
| `mcp-servers/` | Tool backends cloned by `install.sh`. Gitignored — rebuilt on install |
| `scripts/mcp-call.py` | Handles MCP JSON-RPC protocol: initialize, notify, tool call, terminate |
| `scripts/gait-stdio.py` | Wraps GAIT MCP server for stdio mode (default is SSE) |

---

## What install.sh Does

The installer is an interactive TUI (pure bash — works over SSH, degrades gracefully without a TTY). Install logic lives in `scripts/lib/` (`common.sh` helpers, `tui.sh` interface, `catalog.sh` component catalog + profiles, `install-steps.sh` one install function per component).

1. **Pick your components** — choose an install profile (Recommended, Cisco, Multivendor, Cloud, Security, Labs, Observability, Minimal, Everything) or hand-pick from all 72 components in a categorized multi-select checklist. Re-running the installer preselects what you already have.
2. **Checks prerequisites** — runtime-specific Node compatibility, Python/component bounds, npm, git and selected uv/Go/Docker/native tools before mutation. Python dependencies use isolated environments; system package protections remain enabled.
3. **Installs OpenClaw** — `npm install -g openclaw@2026.7.1-2`
4. **Imports filled `.env` settings, then runs OpenClaw onboard** — preserves existing runtime values; configures AI provider, gateway, channels and daemon service; stops on wizard failure, then verifies the gateway service actually started (systemd unit / LaunchAgent / port probe) and offers a retry with diagnostics if it didn't
5. **Installs the selected MCP servers** — each component clones/pip-installs/pulls exactly what it needs (`./scripts/install.sh --list` shows every component and what it provides)
6. **Deploys skills + workspace files** — copies all skills and the SOUL/AGENTS/IDENTITY/USER/TOOLS/HEARTBEAT files to `~/.openclaw/workspace/`
7. **Writes the component manifest** — your selection is saved to `~/.openclaw/netclaw-components.conf` so `setup.sh` only prompts for credentials that matter
8. **Verifies the installation** — checks each selected component's script/CLI/module actually landed
9. **Prints a summary** — the installed components grouped by category
10. **Offers DefenseClaw** — optional enterprise security layer (Cisco AI Defense + NVIDIA OpenShell)
11. **Launches setup.sh** — network platform credentials for the components you installed

---

## Testbed Configuration

Choose **Static** or **Dynamic** in VS Code’s **Testbed mode & sources**, the terminal new-claw plan, or `./scripts/setup.sh --testbed-only`. Dynamic mode composes scoped Itential, CML, containerlab, EVE-NG, GNS3, ServiceNow, Catalyst Center, NetBox, Nautobot, OpsMill Infrahub, IP Fabric and Forward inventory, plus structured/REST exports. The managed server exposes 38 tools (37 upstream + composition), requires review, actual schema/credential validation and explicit activation, and creates no placeholder YAML. Source selection is not live access. [Dynamic testbeds guide and source matrix](docs/DYNAMIC-TESTBEDS.md).

Dynamic inventory lives in one MCP process. Use a persistent client or the one-process preview/activate/list helper; separate `MCP_CALL` calls do not share it. The HUD static editor, collector grants and Terminal Intent inventory remain separate.

Edit `testbed/testbed.yaml` to define your network devices:

```yaml
devices:
  R1:
    alias: "Core Router"
    type: router
    os: iosxe
    platform: CSR1kv
    credentials:
      default:
        username: admin
        password: "%ENV{NETCLAW_PASSWORD}"
    connections:
      cli:
        protocol: ssh
        ip: your-device-hostname-or-ip
        port: 22
```

The `%ENV{NETCLAW_PASSWORD}` syntax pulls credentials from environment variables so they stay out of version control.

---

## Prerequisites

- OpenClaw: Node.js **>=24.16.0 <25 or >=26.1.0**; Node 26 is recommended. Use a Node version manager if your distro ships an older release. Hermes keeps a separate Node floor for its Node-based components. See [installer readiness](docs/INSTALLER-READINESS.md).
- Python 3.x with pip3
- git
- Network devices accessible via SSH (for pyATS)
- Anthropic API key

Optional (for full feature set):
- NetBox instance with API token (or Nautobot instance with API token — alternative source of truth)
- ServiceNow instance with credentials
- Cisco APIC with credentials (for ACI skills)
- Cisco ISE with ERS API enabled (for ISE skills)
- NVD API key (free from https://nvd.nist.gov/developers/request-an-api-key)
- F5 BIG-IP management access with iControl REST enabled
- Cisco Catalyst Center (DNA Center) with API credentials
- Docker (for GitHub MCP server)
- tshark / Wireshark (for Packet Buddy pcap analysis — `apt install tshark`)
- GitHub PAT with repo scope (for GitHub MCP — https://github.com/settings/tokens)
- Cisco CML 2.9+ with API access and Python 3.12+ (for CML lab management)
- Cisco NSO with RESTCONF API enabled and Python 3.12+ (for NSO orchestration)
- Cisco Secure Firewall Management Center (FMC) with API access (for firewall policy search)
- Cisco Meraki Dashboard with API key and Organization ID (for Meraki wireless, switching, security, camera, and diagnostics skills — Python 3.13+ recommended)
- Cisco ThousandEyes account with API v7 OAuth bearer token and Python 3.12+ (for network monitoring, path visualization, BGP analysis, and outage investigation skills)
- Cisco RADKit service instance with onboarded devices and certificate-based identity, Python 3.10+ (for cloud-relayed remote device CLI/SNMP access)
- Juniper devices with NETCONF enabled and Python 3.10+ with PyEZ (for JunOS device automation — CLI, config, templates, facts, batch ops)
- Arista CloudVision Portal with service account token, Python 3.12+ and `uv` (for CVP device inventory, events, connectivity monitoring, tag management)
- Named AWS profile with read-only cloud permissions
- OpsMill Infrahub instance + API token (optional — schema-driven source of truth alternative; Python 3.13+ for the MCP server)
- Itential Automation Platform instance + credentials (optional — network orchestration, compliance, golden config)
- Google Cloud project with service account or `gcloud` CLI (for GCP Compute, Monitoring, Logging skills)
- Microsoft 365 tenant with Azure AD app registration (for Graph/Visio/Teams skills)
- ContainerLab API server with PAM-authenticated Linux user (for containerized network lab management)
- Cisco SD-WAN vManage instance with API access (for SD-WAN fabric monitoring — read-only)
- Grafana 9.0+ with service account token (Editor role or granular RBAC) and `uvx` (for Grafana observability — dashboards, Prometheus, Loki, alerting, incidents, OnCall)
- Prometheus server with HTTP API access (for direct PromQL monitoring — instant/range queries, metric discovery, scrape target health)
- Kubernetes cluster with Kubeshark deployed via Helm and `kubectl` (for K8s L4/L7 traffic analysis — capture, pcap export, flow stats, TLS decryption)
- Docker for FRR lab testbed (optional — 3-router FRR topology for testing BGP/OSPF protocol participation)
- Root/sudo access for GRE tunnel creation (optional — required for BGP/OSPF peering over GRE tunnels)
- Kroki local instance (optional — public kroki.io used by default; local instance recommended for sensitive topology data)
- Slack workspace with NetClaw bot installed (for Slack skills)

---

## Example Conversations

Ask NetClaw anything you'd ask a senior network engineer:

```
"Run a health check on all devices"
--> pyats-health-check + pyats-parallel-ops: fleet-wide assessment, severity-sorted report

"Reconcile NetBox against the live network"
--> netbox-reconcile: drift detection, ServiceNow incidents for CRITICAL findings

"Is R1 vulnerable to any known CVEs?"
--> pyats-network (show version) + nvd-cve (search by IOS-XE version + CVSS scoring)

"Add a Loopback99 interface with IP 99.99.99.99/32"
--> servicenow-change-workflow (CR) + pyats-config-mgmt (baseline/apply/verify) + GAIT

"BGP peer 10.1.1.2 is down, help me fix it"
--> pyats-troubleshoot: parallel state from both peers, 9-item BGP checklist

"Audit the ACI fabric health"
--> aci-fabric-audit: nodes, policies, faults, endpoint learning

"Investigate endpoint 00:11:22:33:44:55"
--> ise-incident-response: auth history, posture, profile --> human decision point

"Check the F5 load balancer health"
--> f5-health-check: virtual server stats, pool member status, active connections

"What clients are connected to Site-A?"
--> catc-client-ops: client list filtered by site, SSID, band, health scores

"Calculate a /22 for the 10.50.0.0 network"
--> subnet-calculator: VLSM breakdown, usable hosts, wildcard mask, CIDR notation

"Generate a Visio topology diagram and upload it to SharePoint"
--> pyats-topology (CDP/LLDP discovery) + msgraph-visio (generate .vsdx) + msgraph-files (upload to SharePoint)

"Post the health report to Teams"
--> pyats-health-check +  (send HTML-formatted report to #netclaw-reports)

"Show me the OSPF topology as a mind map"
--> pyats-routing (OSPF neighbors/database) + markmap-viz (generate mind map)

"What does RFC 4271 say about BGP hold timers?"
--> rfc-lookup: fetch RFC 4271, extract relevant section

[upload capture.pcap to Slack] "What's in this capture?"
--> packet-analysis: summary, protocol hierarchy, conversations, expert info, AI findings

"Analyze the DNS traffic in that pcap"
--> packet-analysis: pcap_dns_queries, pcap_filter (dns), plain-English analysis

"Create a GitHub issue for the BGP flapping on R3"
--> github-ops: create issue with device details, symptoms, logs, recommended fix

"Commit R1's running config to the network-configs repo"
--> github-ops: create branch, commit config file, open PR with change summary

"Show me R1's config from NSO"
--> nso-device-ops: get_device_config("R1"), formatted configuration output

"Are all devices in sync with NSO?"
--> nso-device-ops: check_device_sync for each device, sync_from_device for any out-of-sync

"What services are deployed on NSO?"
--> nso-service-mgmt: get_service_types, get_services for each type, inventory report

"What platform is PE1 running?"
--> nso-device-ops: get_device_platform("PE1") — model, serial, OS version, hardware

"Build me a 4-router BGP lab with 2 ASes"
--> cml-lab-lifecycle + cml-topology-builder + cml-node-operations: create lab, add 4 IOSv nodes, wire topology, apply BGP configs, start lab

"Capture BGP traffic between R1 and R2 and analyze it"
--> cml-packet-capture: start capture with filter "tcp port 179", download pcap, Packet Buddy analysis

"Show me all running CML labs"
--> cml-lab-lifecycle: get_labs, list running labs with node counts and resource usage

"Export the OSPF lab topology and commit it to GitHub"
--> cml-lab-lifecycle: export_lab as YAML + github-ops: commit to repo

"What's the CML server capacity?"
--> cml-admin: get_system_info (CPU, RAM, disk), get_licensing (node count), resource planning report

"What firewall rules exist for 10.1.1.0/24?"
--> fmc-firewall-ops: list_fmc_profiles, search_access_rules with network indicator, formatted rule table

"Can 10.1.1.50 reach 10.2.1.100 on port 443 through the firewall?"
--> fmc-firewall-ops: find_rules_for_target (FTD device), find_rules_by_ip_or_fqdn (source + dest), port/action analysis

"Audit SGT policies across all FMCs"
--> fmc-firewall-ops: list_fmc_profiles, search_access_rules with SGT identity indicator per FMC, consistency report

"Show me all our Meraki devices"
--> meraki-network-ops: getOrganizations, getOrganizationInventory, device status summary

"How's the WiFi at the branch office?"
--> meraki-wireless-ops: getWirelessSSIDs, getWirelessConnectionStats, getWirelessChannelUtilization, signal quality report

"What's connected to port 12 on the lobby switch?"
--> meraki-switch-ops: getDeviceSwitchPorts (port 12 config), getDeviceSwitchPortStatuses (live state), getDeviceClients

"Show me the firewall rules on the HQ MX appliance"
--> meraki-security-appliance: getNetworkSecurityFirewallRules, rule analysis for overly permissive entries

"Is the VPN tunnel to the warehouse up?"
--> meraki-security-appliance: getNetworkVpnStatus, getNetworkSecurityVpnSiteToSite, tunnel state analysis

"Run a cable test on ports 1-4 of switch MS-Floor2"
--> meraki-monitoring: createDeviceLiveToolsCableTest, getDeviceLiveToolsCableTestResults (OK/open/short/length)

"Who changed the SSID config last week?"
--> meraki-monitoring: getOrganizationConfigurationChanges filtered by time/network, admin identity and change details

"What IPs are assigned in the 10.1.0.0/16 prefix in Nautobot?"
--> nautobot-sot: get_ip_addresses(prefix="10.1.0.0/16"), utilization summary with status and role breakdown

"Show me all deprecated IPs in the production VRF from Nautobot"
--> nautobot-sot: get_ip_addresses(status="deprecated", vrf="PROD-VRF"), stale allocation report

"Search Nautobot for anything related to core-rtr-01"
--> nautobot-sot: search_ip_addresses(query="core-rtr-01"), matching IPs with device assignment details

"What schema kinds are available in Infrahub?"
--> infrahub-sot: get_schema (no kind) / read infrahub://schema, list all available kinds with descriptions and relationships

"Show me all devices in Infrahub"
--> infrahub-sot: get_nodes(kind="InfraDevice"), device inventory with platform, role, site, and status

"Add a VLAN to Infrahub"
--> infrahub-sot: node_upsert stages the change on an auto-created mcp/session-* branch (never the default), then propose_changes opens a Proposed Change for human review, GAIT audit

"Check the health of our Itential platform"
--> itential-automation: get_health, status of adapters, applications, system components, GAIT audit

"Run a compliance check on all core routers"
--> itential-automation: get_compliance_plans, run_compliance_plan targeting core routers, describe_compliance_report with pass/fail details, GAIT audit

"Deploy the golden config to the new branch switch"
--> itential-automation: get_golden_config_trees, render_template for target device, backup_device_configuration, apply_device_configuration, get_device_configuration to verify, GAIT audit

"What devices are available on the RADKit service?"
--> radkit-remote-access: get_device_inventory_names, get_device_attributes for each, inventory report

"Run show commands on the remote branch router via RADKit"
--> radkit-remote-access: exec_cli_commands_in_device("branch-rtr-01", ["show ip route", "show ip ospf neighbor"], timeout=60)

"Check uptime on all RADKit devices via SNMP"
--> radkit-remote-access: get_device_inventory_names, snmp_get(sysUpTime OID) per device, uptime summary table

"Why is traffic to example.com slow from London?"
--> te-network-monitoring: te_list_tests (find test), te_get_test_results (check latency)
--> te-path-analysis: te_get_path_vis (hop-by-hop), Get BGP Route Details (AS path check)

"Are there any network outages right now?"
--> te-path-analysis: Search Outages (official), List Events, Get Event Details, scope and timeline report

"Show me the path visualization for test 12345"
--> te-path-analysis: te_get_path_vis (community) for hop-by-hop data, Get Full Path Visualization (official) for all agents

"What BGP routes does ThousandEyes see for our prefix?"
--> te-path-analysis: Get BGP Test Results, Get BGP Route Details — AS paths, reachability from 300+ global monitors

"Run an instant test to 8.8.8.8 from our enterprise agents"
--> te-path-analysis: Instant Tests (official) — on-demand test from selected agents (consumes test units)

"Our VPN users in NYC are complaining about latency"
--> te-path-analysis: List Endpoint Agents, Get Endpoint Agent Metrics (WiFi, DNS, VPN), path visualization to gateway

"Show me all our AWS VPCs"
--> aws-network-ops: list_vpcs, get_vpc_network_details for each, formatted architecture summary

"Why can't my EC2 instance reach the database?"
--> aws-network-ops: find_ip_address (both IPs), get_eni_details, get_vpc_flow_logs (REJECT filter), route table analysis

"Check the Transit Gateway health"
--> aws-network-ops: list_transit_gateways, get_tgw_details, get_all_tgw_routes, detect_tgw_inspection + aws-cloud-monitoring: TGW metrics

"Are any CloudWatch alarms firing?"
--> aws-cloud-monitoring: list alarms in ALARM state, get metrics for affected resources, correlate with flow logs

"How much is our AWS network costing?"
--> aws-cost-ops: network service breakdown (NAT GW, TGW, VPN, ELB), monthly trend, forecast, optimization recommendations

"Audit our AWS IAM security"
--> aws-security-audit: users without MFA, stale access keys, overly permissive policies, CloudTrail suspicious events

"Draw our AWS network architecture"
--> aws-architecture-diagram: render supplied VPC/TGW/subnet connections as SVG

"List all our GCP VMs"
--> gcp-compute-ops: search_projects, list_instances per project, formatted inventory with status and IPs

"Are any GCP alerts firing?"
--> gcp-cloud-monitoring: list_alerts for active violations, get_alert_policy for details, list_timeseries for affected metrics

"Show me the GCP firewall logs for denied traffic"
--> gcp-cloud-logging: list_log_entries filtered for firewall DENIED, source/dest IP analysis

"Who deleted VMs in GCP this week?"
--> gcp-cloud-logging: list_log_entries for cloudaudit activity logs, filter compute.instances.delete

"Run a health check on all Juniper routers"
--> junos-network: get_router_list, execute_junos_command_batch (show chassis alarms, show bgp summary), analyze alarms/BGP state, GAIT audit

"Check the health of our Arista fabric"
--> arista-cvp: get_inventory (all devices), get_events (recent alerts), get_connectivity_monitor (probe status), analyze and correlate events with connectivity, GAIT audit

"Generate a network topology diagram"
--> uml-diagram: generate_uml(type="nwdiag") with network zones, IP addressing, device placement

"Document the BGP state machine"
--> uml-diagram: generate_uml(type="state") with BGP FSM states and transitions

"Show me the BGP peers and OSPF neighbors"
--> protocol-participation: protocol_summary — consolidated BGP peer state, RIB size, OSPF neighbors, GRE tunnel status

"Inject route 192.168.50.0/24 with local-pref 200"
--> servicenow-change-workflow (CR) + protocol-participation: bgp_get_rib (pre-check), bgp_inject_route(network, local_pref=200), bgp_get_rib (verify), GAIT audit

"Withdraw the blackhole route for 10.99.0.0/16"
--> servicenow-change-workflow (CR) + protocol-participation: bgp_get_rib(prefix) (verify exists), bgp_withdraw_route(network), bgp_get_rib(prefix) (verify removed), GAIT audit

"Deploy a 2-node SR Linux lab in ContainerLab"
--> clab-lab-management: listLabs (check conflicts), deployLab (topology JSON), inspectLab (verify, get management IPs), execCommand ("show version")

"What ContainerLab labs are running?"
--> clab-lab-management: listLabs, inspectLab per lab for node status and management IPs

"Show me all SD-WAN fabric devices"
--> sdwan-ops: get_devices — vManage, vSmart, vBond, vEdge status summary

"Are there any SD-WAN alarms?"
--> sdwan-ops: get_alarms — active alarms with severity, device, and description

"Check BFD tunnel health on WAN edge 10.10.10.100"
--> sdwan-ops: get_bfd_sessions(device_ip="10.10.10.100"), tunnel status and latency report

"What OMP routes is the branch edge advertising?"
--> sdwan-ops: get_omp_routes(device_ip="10.10.10.200"), received and advertised route summary

"Show me the network dashboards in Grafana"
--> grafana-observability: search_dashboards(title="network"), get_dashboard_summary per result, panel list with datasource info

"What interface traffic is Prometheus seeing on core-rtr-01?"
--> grafana-observability: query_prometheus(expr="rate(ifHCInOctets{device='core-rtr-01'}[5m]) * 8"), query_prometheus(expr="rate(ifHCOutOctets{device='core-rtr-01'}[5m]) * 8"), utilization summary in bps

"Are any Grafana alerts firing right now?"
--> grafana-observability: list_alert_rules — firing/pending rules with severity, affected metric, threshold, and contact point summary

"Search Loki logs for BGP flaps on the spine switches"
--> grafana-observability: query_loki_logs(query='{host=~"spine.*"} |~ "BGP|Established|Idle"', limit=100), pattern analysis and timeline

"Who is on call for network incidents?"
--> grafana-observability: get_current_oncall_users, list_oncall_schedules — current responders and rotation details

"What metrics does Prometheus have for the core routers?"
--> prometheus-monitoring: health_check, list_metrics(page=1), get_metric_metadata — available metrics with type and description

"Show me the interface traffic trend on core-rtr-01 for the last hour"
--> prometheus-monitoring: execute_range_query(query="rate(ifHCInOctets{device='core-rtr-01'}[5m])*8", start, end, step="60s") — bps trend with peak and average

"Are all SNMP scrape targets up in Prometheus?"
--> prometheus-monitoring: get_targets — scrape target status (up/down), last scrape time, labels, error messages

"Capture traffic to the api-gateway pod and show me the top talkers"
--> kubeshark-traffic: capture_traffic(filter="dst.pod.name == 'api-gateway'"), get_l4_flow_summary — top talkers, protocol breakdown, traffic volume

"Export a pcap of all HTTP 500 errors in the production namespace"
--> kubeshark-traffic: apply_filter(kfl_expression="dst.namespace == 'production' and response.status >= 500"), export_pcap — pcap for Wireshark analysis

"Show me all TCP flows with high latency in the cluster"
--> kubeshark-traffic: list_l4_flows, apply_filter(kfl_expression="response.latency > 500ms") — slow connections with RTT and byte stats

"Check Docker container health across all Linux hosts"
--> pyats-linux-system: pyats_list_devices (identify Linux hosts), pyats_run_linux_command("docker stats --no-stream") per host, analyze CPU/memory per container, GAIT audit

"Check OSPF and BGP health on all Juniper routers"
--> pyats-junos-routing: show ospf neighbor, show bgp summary per device, flag non-Full/non-Established, GAIT audit

"How many AnyConnect sessions are active on the ASA?"
--> pyats-asa-firewall: show vpn-sessiondb anyconnect, show vpn-sessiondb summary, show ip local pool, GAIT audit
```

See `examples/` for detailed workflow walkthroughs.

---

## Missions for reference

| Mission | Status | Summary |
|---|---|---|
| MISSION01 | Complete | Core pyATS agent, 7 skills, Markmap, Draw.io, RFC, NVD CVE, SOUL v1 |
| MISSION02 | Complete | Full platform — 37 MCP servers, 82 skills (18 pyATS, 9 domain, 3 F5, 3 CatC, 3 M365, 1 GitHub, 1 packet analysis, 5 CML, 1 ContainerLab, 2 NSO, 1 Itential, 1 FMC, 1 SD-WAN, 1 Grafana, 1 Prometheus, 1 Kubeshark, 1 RADKit, 5 Meraki, 2 ThousandEyes, 5 AWS, 3 GCP, 1 JunOS, 1 Arista CVP, 1 UML, 1 protocol participation, 6 utility, 4 Slack), 6 workspace files, SOUL v2 |
| [038-docs-hud-refresh](specs/038-docs-hud-refresh/) | Superseded | First attempt at reconciling drifted skill/MCP counts (targeted 179 skills / 43 MCP servers as of 2026-06-23). Never re-run after 8 later feature branches merged, so counts drifted again — superseded by 047 below. |
| [047-docs-inventory-reconciliation](specs/047-docs-inventory-reconciliation/) | Complete | Reconciled all skill/MCP counts to ground truth (186 skills, 108 MCP integrations) across README/SOUL/SOUL-SKILLS/mcp-servers docs; added `scripts/dev/verify-inventory-counts.py` so this doesn't drift silently again; confirmed Azure, Batfish, GitLab, and NetFlow/IPFIX were already shipped but undocumented in the MCP Servers table. |
| [048-chrome-devtools-browser-inspection](specs/048-chrome-devtools-browser-inspection/) | Complete | Integrated the official `chrome-devtools-mcp` server (Chrome DevTools team) with two new skills — `browser-viz-verify` (screenshot/console QA on NetClaw's own generated visualizations) and `browser-gui-inspect` (controller-agnostic GUI gap-filling, undocumented vendor API discovery via network-request capture, general web-GUI automation, Watch Mode). Registered twice — `chrome-devtools-mcp` (headless, default) and `chrome-devtools-mcp-visible` (headed, per FR-015 — a real Chrome window an operator can watch live, platform-agnostic). Auth via one-time manual sign-in into a persistent Chrome profile — NetClaw never touches credentials. Counts now 188 skills, 110 MCP integrations (verified via `scripts/dev/verify-inventory-counts.py`). |
| [306-community-security-hardening](specs/306-community-security-hardening/) | Complete | Integrates Bobby G Roberts' ([@BobbyGR](https://github.com/BobbyGR)) eight reviewed security, runtime and installer hardening PRs: verified installer sources, locked AWS MCP runtimes, isolated MCP environments, multivendor command authorization, HUD session binding, reduced container privileges and a locked-down Blender MCP (sub-specs 307–312). Applied with `cherry-pick -x`, so Bobby is the Git author of every change. Thank you, Bobby. |
| [049-merge-modular-installer](specs/049-merge-modular-installer/) | Complete | Merged a community-contributed modular TUI installer (PR #96 by @calcuttin) — `scripts/lib/catalog.sh` (component catalog) + `scripts/lib/tui.sh` + `scripts/lib/install-steps.sh`, replacing the monolithic `install.sh` with a thin dispatcher. Retrofitted spec 048's Chrome DevTools component into the new catalog, backfilled 9 previously undocumented catalog gaps, added `scripts/verify-catalog-coverage.py`, and amended the constitution to 1.2.0 (Principle XI now references the modular installer files). Pushed directly to the contributor's fork branch to preserve attribution. |
| [050-computer-use-desktop](specs/050-computer-use-desktop/) | Complete | Integrated OpenClaw's own ClawHub `computer-use` skill (Xvfb+XFCE virtual desktop, 17 xdotool-driven actions) as a full-desktop automation capability for legacy tools with no browser or API path — new `desktop-gui-inspect` skill (read/confirm only, VNC/noVNC Watch Mode) plus a `computer-use` installer catalog entry. Live testing caught and fixed two real upstream/environment bugs: generated VNC/noVNC systemd units were not loopback-only by default (now patched and verified via `ss -tlnp` on every install, per FR-004) and the installed skill's action scripts were non-executable (`chmod +x` now applied automatically). Counts now 189 skills, 111 MCP integrations (verified via `scripts/dev/verify-inventory-counts.py`). |
| [062-rag-mcp](specs/062-rag-mcp/) | Complete | Added the Agentic RAG Knowledge Base: a fully offline `rag-mcp` FastMCP server (10 tools) where users teach NetClaw by uploading documents via Slack attachment, the new HUD Knowledge panel, or URL (confirmed depth-1 crawl). Structure-aware chunking with breadcrumbs, hybrid dense (bge-small) + BM25 retrieval fused by RRF and reranked by a local cross-encoder, mandatory citations on every retrieved claim, honest-miss behavior with a 3-rounds-per-sub-query budget, HIIL-gated delete/re-index, and opt-in secret-scrubbed snapshots with always-visible staleness. SOUL.md/TOOLS.md/memory-skill updates encode the four-source knowledge hierarchy (parametric / Memory / RAG / live MCP) — the RAG store at `~/.openclaw/rag/` is strictly separate from Memory MCP. 65 offline tests; golden-set evaluation harness ships with the format only (operator supplies real documents). Counts now 191 skills, 113 MCP integrations. |

## Asynchronous MCP Tasks

Optional Tasks support covers 298 tools across 35 integrations, led by 22 pyATS SSH/automation tools. Task-aware clients receive handles and poll; other clients retain foreground results. pyATS retains completed results in SQLite; the other enabled FastMCP integrations default to ephemeral memory. Approval, baseline and verification controls still apply. See [Tasks guide](docs/MCP-TASKS.md) for exact coverage, cancellation, storage and rollout limits.

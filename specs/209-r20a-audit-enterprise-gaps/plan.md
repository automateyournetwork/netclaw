# Implementation Plan: R20A — audit remediation and enterprise identity gaps

**Roadmap**: R20A · **Branch**: `209-r20a-audit-enterprise-gaps` · **Date**: 2026-12-06 · **Spec**: [spec.md](spec.md)
**Input**: [spec.md](spec.md), [audit.md](audit.md), [research.md](research.md) and the detailed designs [research-authz.md](research-authz.md), [research-retention.md](research-retention.md) and [research-cloud.md](research-cloud.md)

## Summary

R20A closes every CRITICAL and HIGH finding from the independent audit of R01–R19 (A-01 to A-18) and takes the selected MEDIUM items. It bounds how long access survives an identity-provider removal, and qualifies SSO plus R17 RBAC live across a matrix that covers every topology and every provider axis. The work splits into seven task groups (TG1 to TG7; distinct from roadmap invariants G1 to G13):

| Group | Scope |
|---|---|
| TG1 | Authorization on every surface: daemon API, local HUD, open-lab, the legacy R14 path, device keys |
| TG2 | Identity lifecycle: linked passwords, group denies, provider-refusal suspension, client revocation |
| TG3 | Bounded growth and availability: identity database, HA etcd, audit ring, GAIT segments, knowledge scale |
| TG4 | Retention and deletion: shared 90-day configuration, purges, export and forwarding, memory redaction |
| TG5 | Credentials and the MEDIUM fixes: integration reads at the member, throttles, device-code approval, untrusted references, cookie hashing, R17 policy fixes |
| TG6 | Live matrix: Keycloak fixture, cloud campaign tooling, load-balancer cells, owner sittings, physical iPhone |
| TG7 | Evidence corrections, client updates (G12/G13), verification and coherence |

## Technical Context

| | |
|---|---|
| **Languages / versions** | Python 3.10+ (federation; tests on the 3.12 `.contract-test-envs/n2n` venv); Node 24.19.0 (HUD, VS Code extension, scripts); Dart/Flutter (Mobile, SDK `^3.12.2`); Swift 5 (iOS runner, only if needed); Bash (cloud drivers) |
| **Primary dependencies** | Existing only: FastMCP, cryptography, etcd 3.6, rqlite 10.8.1, lego, Express, playwright-core (lab, already used privately), Keycloak 26 container image (fixture and lab). **No new runtime package** in the Border, HUD or clients. Keycloak and playwright-core are test and lab tooling only. |
| **Storage** | Existing: `protected-owner.sqlite` (standalone identity), HA etcd `identity/*`, the rqlite workspace cohort, GAIT. New: `retention.json`, `daemon-api.env`, `netclaw-hud/local-access.json`, GAIT `segments/`, `checkpoints.jsonl` and `index.sqlite`. Additive tables are listed in [data-model.md](data-model.md). |
| **Testing** | pytest (`tests/n2n/*_209.py`), `node --test` (HUD `*.test.js`, VS Code `*.test.mjs`), Flutter tests, an actual VS Code extension host, and the physical iPhone through `flutter run` |
| **Target platforms** | macOS and Ubuntu Borders (standalone, HA), GCP, Azure and AWS Linux VMs (cells), the VS Code desktop extension host, iOS on a physical device. Android is UNQUALIFIED. |
| **Performance goals** | Sign-in latency at most 1.2× day 0 after 3 simulated years. Knowledge search at 10,000 entries within the 30 s request limit, targeting under 3 s. Revocation bounds per FR-006: SSO sessions within 5 min 30 s; explicit provider refusal immediately; fallback password and bound-phone authority within 8 h of the last admission. |
| **Constraints** | G2 (TLS only in NetClaw), G4 (no integration secret on a Border), G7 (honest labels), G8 (backwards compatibility: single-user, Hermes, cloudflared, LAN), at most $25 per cloud (stop at $20 projected), owner sittings batched |
| **Scale / scope** | 18 audit findings, 34 FRs, about 40 new test files, about 19 live matrix cells, 3 clouds |

## Constitution Check

| Principle | Status |
|---|---|
| I Safety-first, II Read-before-write | PASS. No network-device writes. The only device write is installing the debug build on the owner's iPhone, approved by the owner in sitting B. Cloud work follows the standing authorization with an IaC/CLI-only, tagged, budgeted lifecycle and verified teardown. |
| III ITSM-gated changes | N/A. No production network change. |
| IV Immutable audit | PASS. Records are never modified. A local working copy is removed only after a verified sealed export to the archive, which is the default, with the watermark required. NetClaw never deletes archive bundles. With `export:none`, local audit is never pruned. The owner's 90-day decision therefore governs the online copy only (D-3). |
| V MCP-native, VII Skill modularity | PASS. The n2n MCP server keeps its tools and only sends the daemon key. |
| IX Security by default | PASS. This feature is mostly security remediation. |
| XI Artifact coherence | Tracked in TG7: README, admin-facing docs for the key files and retention, `.env.example` (no new env vars except `NETCLAW_DAEMON_API_KEY_FILE`, which is documented), installer skill, `TOOLS.md`, `AGENTS.md`. No new MCP server or skill, so catalog, install steps and HUD nodes are unchanged; `scripts/verify-catalog-coverage.py` still runs. |
| XIII Credential safety | PASS. The daemon key is a private dotenv-format file. The local HUD key is a 0600 JSON file, following the spec 060 precedent for key material. Neither goes in the main `.env`, because `PUT /api/env` can rewrite that file; this is the threat FR-004 closes. Nothing is passed in argv, and receipts are sanitized. |
| XIV, XVII External communication and blog | The R20A milestone post is drafted (not published) in T077 and presented to the owner. The 2.0 post is R20B. R20A posts nothing externally. |
| XV Backwards compatibility | Three documented migrations. (3) The local HUD key: released VS Code 1.6.2 and users' own scripts can't mint a local session without the key. The key requirement therefore ships together with the R20B client release, and until then the old cookie flow is accepted only with a logged deprecation warning when `NETCLAW_HUD_LEGACY_LOCAL=1` is set. The first two: callers of the daemon API need the key (in-repo callers are updated; users' own scripts use `netclaw daemon-api`), and open-lab labs must add the opt-in for protected execution. Single-user installs keep working through the launcher URL. Hermes homes are covered by `runtime.home`. |
| XVI Spec-driven development | This document, followed by tasks and analyze. |

**Gate result: PASS.** Migrations are recorded below; no unjustified violations.

## Project Structure

### Documentation (this feature)

```text
specs/209-r20a-audit-enterprise-gaps/
├── spec.md, plan.md, research.md, research-{authz,retention,cloud}.md
├── audit.md, audit/                    # Phase A
├── data-model.md, contracts/, quickstart.md
├── tasks.md, analysis.md
├── matrix.md                            # generated from cell receipts (TG6)
├── receipts/                            # sanitized receipts + receipt-index.json
├── checklists/{requirements,ralph}.md
└── verification.md
```

### Source code touched

```text
mcp-servers/protocol-mcp/bgp-daemon-v2.py
mcp-servers/protocol-mcp/bgp/federation/
  daemon_api_auth.py (new), retention.py (new), identity_policy.py (new),
  named_integration_read.py (new), audit_forwarders.py (new),
  protected_owner.py, local_accounts.py, protected_service.py, protected_device.py,
  protected_access.py, protected_contract.py, resource_policy.py, resource_catalog.py,
  policy_management.py, named_reviews.py, named_review_store.py, local_audit_delivery.py,
  team_knowledge.py, team_knowledge_facts.py, sso_identity.py, gait.py, audit.py,
  service.py, ha/{identity.py,identity_delivery.py,store.py,recovery.py,border.py,edge.py}
mcp-servers/n2n-mcp/server.py, mcp-servers/protocol-mcp/server.py
ui/netclaw-visual/server.js, src/security/*, src/hud-server/
  rate-limit.js, retention-config.js, secret-screen.js, runtime/daemon-key.js (new),
  protected-server.js, protected-operations.js, sso-routes.js, sso-providers.js, sso-store.js,
  private-workspace.js, personal-memory.js, team-knowledge.js, team-embedding.js,
  workspace-cohort.js, workspace-runtime.js, mobile-enrollment.js
ui/netclaw-visual/src/dashboard/* (banner, legacy view hiding, current user)
scripts/{netclaw,hud-launch.mjs,federation-control.py,workspace-audit.py,team-knowledge-embed.py,
         edge-*.py,sso-client.mjs,lib/sso-device.mjs,lib/claw-*.mjs,lib/protected_role.py}
scripts/workspace-runtime/{worker.py,native.py}
extensions/netclaw-vscode/src/{client/owner.ts,client/hud.ts,views/owner.ts,setup/connections.ts}
mobile/netclaw-mobile/lib/{cloud/owner_client.dart,ncfed/*,screens/*,main.dart}
labs/cloud/r20a/ (new campaign tooling), scripts/r20a-*.sh (new)
tests/n2n/test_*_209.py, tests/fixtures/secret-screen-209.json, labs/cloud/r20a/keycloak/ (fixture shared with cells)
```

## Phases and ordering

Each group's design is in its research file. Dependencies:

1. **TG1 daemon key and local HUD key first.** Every later test fixture needs them.
2. **TG3 store primitives and the identity database safe-open** next, because A-01 is CRITICAL and TG4's pruning depends on them.
3. **TG2 lifecycle, TG4 retention and TG5** in parallel after that.
4. **TG6 tooling and the local W0 window** once TG1 and TG2 have landed, because live cells must run the fixed code. Cloud windows W1 and W2 follow, scheduled with the owner's sittings.
5. **TG7 evidence corrections** can run at any time. Client updates follow TG1 and TG2. Verification comes last.

Bounded Ralph loops (at most 5 iterations per task group) are recorded in `checklists/ralph.md`.

## Cloud cost estimate and hygiene (G9)

| Cloud | Expected | With 3× rerun allowance | Cap / stop |
|---|---|---|---|
| GCP | about $1.3 | about $4 | $25 / $20 projected |
| Azure | about $1.4 | about $4.2 | $25 / $20 projected |
| AWS | about $0.9 (from the $100 credit) | about $3 | $25 / $20 projected |

- **Tags:** every resource carries `roadmap=R20A` (GCP lowercase), `run-id` and `expiry`.
- **Budgets:** a $25 budget alert per cloud, at 50% and 80%.
- **Ledgers:** one ledger per cloud.
- **Automatic expiry:** provider-side expiry on VMs, plus a launchd watchdog.
- **Teardown:** verified-zero teardown receipts per window.

## Risks

1. **The TG5 member-read refactor is the largest change.** It is staged: inventory first, then ISE.
2. **The live matrix depends on owner sittings and on the provider consoles.** A missed sitting leaves those cells UNQUALIFIED, never passed.
3. **Cross-cloud quorum in T5 runs over the internet.** Mitigation: US regions, mTLS and /32 firewalls.
4. **Changing the daemon API breaks users' own scripts.** This is documented, and a helper is provided. The local HUD key breaks released VS Code 1.6.2, so it is coupled to the R20B release with a time-limited legacy flag.
5. **Let's Encrypt limits, GoDaddy API policy and Azure MFA expiry** could interrupt windows. Certificates are issued once and reused.

## Complexity Tracking

| Deviation | Why needed | Simpler alternative rejected because |
|---|---|---|
| New campaign tooling under `labs/cloud/r20a/` instead of extending the spec 198 and 199 drivers | The existing drivers are hard-wired to open-lab and frozen packets | Changing them would regress qualified evidence |
| GAIT segment repositories | Physically pruning without rewriting history | A single repository can't free space without a rewrite |
| The daemon key and the local HUD key are files, not environment variables (XIII: MCP servers read credentials from env). MCP servers get the key file's path from `NETCLAW_DAEMON_API_KEY_FILE` | `PUT /api/env` can rewrite environment files, which is exactly the threat being closed | Putting the key in `.env` would leave A-08 exploitable. Precedent: spec 060 key material under `~/.openclaw/n2n/keys/` |
| IdP test-app secrets are copied to cell VMs as 0600 files over the provider's identity-aware path (GCP IAP, Azure `az ssh`/run-command, AWS SSM; no public port 22), not rendered from a cloud secret manager (G4/G9 deviation) | Cells live a few hours, hold only throwaway test-app secrets that are purged with the apps, and are torn down with verified zero | A secret manager per cloud adds resources, IAM and cost to every window for no qualification value. The production path in the NetClaw-in-GCP, Azure and AWS guides keeps secret-manager rendering |

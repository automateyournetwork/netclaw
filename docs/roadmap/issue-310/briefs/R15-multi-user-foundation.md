# R15 — Multi-user foundation

- **Roadmap item:** 8 — multi-user
- **Depends on:** R14 (and R02's principal model)
- **Gate:** human review; feature flag stays off in releases until R17

## Specify input

Many engineers use one NetClaw service through any Border, each with a
server-side identity. Each user has private, persistent conversations (several at
once) that resume across browsers and devices. The service and agent
configuration are shared; each user's runtime state is isolated: agent sessions,
working files, uploads, Canvas network terminals, and background tasks. OpenClaw
states that shared-agent session ownership is not a security boundary, so NetClaw
enforces isolation itself. Every HTTP, WebSocket and streaming endpoint
authorizes on the server-side principal; nothing relies on browser storage or a
client-supplied session ID for isolation.

Authorization and audit start here, not later. Until R17, only the owner or an
administrator can approve protected execution; other users can chat and read.
Access to a Border never implies administrator rights. Every action is attributed
to its principal in GAIT. Authentication goes through a pluggable authenticator
interface. The owner selected [named local accounts and emergency recovery](R15a-local-login-recovery.md)
for cloud and standalone on-prem on 2026-11-29. R15b uses those principals for isolation.
R16 adds enterprise identity providers.

User stories:
- P1: Engineer A investigates an ISE issue while Engineer B investigates an ASA
  issue on the same agent, concurrently, with no interference.
- P1: A user resumes yesterday's conversation from another device and another
  Border.
- P1: One user cannot read, attach to or influence another user's conversations,
  terminals, files or background results by any path.
- P2: Existing single-user installs upgrade with the owner's history intact.

For this stage, include separate VS Code and Mobile impact decisions and
implementation/verification work under [G12/G13](../README.md#global-invariants-every-brief-inherits-these).
Record a reasoned no-change disposition for an unaffected client; affected
integration gaps remain part of this feature.

## Spec203 owner decisions

1. Isolation under OpenClaw: per-user agent session namespace, per-user workspace
   directory and per-user sandbox for exec and terminals; shared configuration is
   read-only. Research OpenClaw's current session and trust model first. [research]
2. The owner requires concurrent named-user qualification for both OpenClaw and Hermes. Each principal receives an independently confined runtime.
3. Each subject has a customer-approved residency cohort. On home loss, a surviving approved majority can serve the original history and admit new work. Without an approved majority the workspace pauses. Cross-provider qualification uses fresh resources.
4. Bootstrap before R16 through R15a. Bind the existing installation owner's history to
   the verified owner and support additional named local users. The isolated on-prem case
   must work without cloud authentication.
5. Per-principal budgets and concurrency limits.
6. Migration: the owner's existing history becomes the owner principal's history.

## Plan notes

- The HUD's owned-session cookie lives in `ui/netclaw-visual/src/hud-server/bindings.js`;
  the gateway uses one bearer token for `/v1`. That shared token must never become
  the user isolation key.
- Related specs: 130 (chat interface), 131 (Canvas network terminals), 139 (chat
  history picker), 140 (HUD chat workflows); `bgp/federation/gateway_ws.py`.
- Isolation tests belong in CI from this feature onward.

## Acceptance evidence

| Group | Evidence |
|---|---|
| Concurrency | ISE/ASA scenario run concurrently with correct, separate results |
| Direct access | Guessed or swapped conversation, terminal, file and task IDs refused |
| Transport | WebSocket and streaming connections without a valid session refused |
| Leakage | Canary secret planted in A's conversation cannot be elicited by B through prompts, tools or memory |
| Background | Task results route only to the initiating principal |
| Authority | Non-owner principals cannot approve protected execution |
| Audit | GAIT shows the principal on every action |
| Mesh | Same user, same history through Borders in different providers |
| Compatibility | Single-user mode unchanged with the flag off |
| VS Code integration | Explicit G12 impact/disposition and evidence: Signed-in user, server-owned session and account switching preserve cross-user isolation |
| Mobile integration | Explicit G13 impact/disposition and evidence: Affected identity/session/account-switch flows preserve per-user isolation and revoke stale access; reasoned no-impact outcome if unaffected |

The numbered [R15b specification](../../../../specs/203-multi-user-isolation/spec.md) records the owner decisions and [qualification](../../../../specs/203-multi-user-isolation/verification.md).

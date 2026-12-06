# R16 · Bring your own single sign-on
Branch `205-enterprise-sso` · December 2, 2026 · Implementation and qualification in progress.

## User stories
1. **P1 · Sign in at a Border.** An administrator enables Google, Microsoft, GitHub, Apple or a company OIDC service by configuration. A user picks the provider in the HUD. Only a prelinked identity or a person meeting explicit customer admission rules receives a named NetClaw account. Two providers reporting the same email produce independent identities until an administrator deliberately links them.
2. **P1 · Control access across an HA group.** An operator keeps the same private workspace through another Border in the same group. An administrator can disable the account or unlink the identity. Logout takes effect throughout the group. A different group makes an independent admission decision. Risk members accept machine traffic only.
3. **P1 · Recover during an outage.** When ordinary local login is disabled and a provider is unreachable, an enrolled custodian can restore local access through trusted Border management. Audit evidence survives the outage. Removing the outage leaves the existing account and workspace intact.
4. **P2 · Use native clients.** CLI and VS Code show a short approval code for the user's external browser. Mobile opens the system browser and completes a one-use, verifier-bound handoff. The HUD, VS Code and Mobile support session expiry, sign-in again, logout, and administrator linking on the selected Border.

## Requirements and acceptance
| ID | Required observable behavior |
| --- | --- |
| FR01 | A private declarative configuration admits one or more providers with secrets referenced by protected files. Missing or ambiguous configuration refuses startup. Only configured display options reach clients. |
| FR02 | Configure enterprise and personal Google/Microsoft, GitHub.com or Enterprise Server, Apple and discovery-based OIDC. Enterprise rules validate tenant, hosted domain, active organization/team, or configured group. Google groups and Microsoft overage require provider verification. Personal accounts require explicit linking or an explicit admission rule. |
| FR03 | Provider exchanges validate state, nonce, issuer, audience, time and signing keys where supported. Match the numeric GitHub ID. Handle provider signing-key rotation. Use the supported provider flow and protect all native completions with S256. |
| FR04 | Bind a stable provider identity to one local principal within the installation or HA group. JIT creates operators only. Explicit linking, unlinking and disable require administrator authority. Preserve R15 workspace identity. |
| FR05 | Bound stale membership to five minutes and absolute session age to eight hours. Refresh requires fresh provider verification and preserves absolute expiry. Committed revocation denies the next authorized read on any Border in the group. Deny on quorum loss. |
| FR06 | A single HTTPS callback origin per group may serve several Borders. Trusted configuration determines all redirect destinations. The browser session and native grants are one use, origin-bound, time-limited and protected behind the TLS proxy. |
| FR07 | CLI and VS Code use an external verification page and user code. Mobile uses a system browser with state and a verifier. All client flows check the selected installation and group. Local recovery continues during provider downtime. |
| FR08 | Qualify real provider sign-in and admission denials, a nine-Border session matrix, trusted proxy operation, and the actual client paths. Record omissions separately from passes. |

## Clarifications
The owner requested Google, GitHub, Apple and Microsoft buttons. The existing GCP project and Azure directory are candidates for provider registration. Each customer chooses providers and controls membership. A private HTTPS origin can qualify the local implementation. Live registrations use the exact customer-approved redirects. One identity namespace belongs to each HA group. The qualified nine-Border topology has three independent groups with three voters each. SAML can enter through a customer OIDC broker. Zoom is outside the four requested clients. R17 owns granular authorization and delegated approvals.

## Exit criteria
Every row in the roadmap brief and the owner-added Apple sign-in has a dated receipt. Record whether each run used a real provider, a synthetic protocol fixture, a native simulator or a physical client. Human approval of provider registrations is part of the roadmap gate. Source integration and coordinated release are separate decisions.

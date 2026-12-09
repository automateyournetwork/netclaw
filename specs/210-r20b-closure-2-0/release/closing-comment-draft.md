# DRAFT: #310 closing comment

> **Status: draft for the owner.** Not posted. The owner reviews it, edits it and posts it on #310 after the 2.0 release is approved (spec 210 FR-024). Links are relative to the repository root; turn them into absolute GitHub links when posting.

---

Thank you for this issue, and to everyone who added to it (especially @byrn-baker's points on delegated authority, member-held credentials and "Border access is not admin access"). It shaped NetClaw 2.0. Here are answers to the five questions, each linked to what we built and how we verified it.

**1. Is native enterprise multi-user support planned for NetClaw Visual?**

Yes, and it ships in 2.0, in the HUD (NetClaw Visual) and also in VS Code and Mobile.
- **Sign-in:** a named sign-in to a NetClaw **Border**, the organisation's policy boundary.
- **Identity bar:** every screen shows who you are, your role and how you signed in.
- **Ownership labels:** content is labelled Personal or Shared.
- **Role-aware screens:** you only see what your role allows. Administrators get screens for accounts, roles and grants, audit, retention and recovery status.

See the [User guide](docs/USER-GUIDE.md), the [Admin guide](docs/ADMIN-GUIDE.md) and the [HUD administrator journey](specs/210-r20b-closure-2-0/evidence/hud-admin.md).

**2. Could a single OpenClaw agent safely support multiple isolated user contexts?**

Yes, with the isolation enforced outside the model:
- **Private state:** each person's conversations, files, Canvas, terminals and background tasks are private runtime state, keyed to their server-side identity. Browser storage and client-supplied session IDs are never trusted.
- **The Border:** it is control-only and runs no agent. It decides every request against the person's roles.
- **Members:** members run tools under that person's authority, carried through every delegation. Integration credentials stay on the member.
- **Admin rights:** Border access never implies administrator rights.

We wrote down the security considerations you listed: endpoint and WebSocket authorization, cross-user retrieval, temp files and terminals, credentials, unauthorized MCP execution, indirect tool access, retention, concurrency, delegated authority, admin separation and SSO session lifecycle.
- **On every pull request:** a cross-user isolation suite covers each of them. It fails on any skip, and it runs against a real Keycloak.
- **Proof the suite works:** for each consideration we planted a known leak, and the suite caught it.

See the [isolation report](specs/210-r20b-closure-2-0/evidence/isolation-report.md) and specs [203](specs/203-multi-user-isolation/verification.md) and [206](specs/206-rbac-delegation-audit/verification.md).

**3. Would Microsoft Entra ID / generic OIDC fit the architecture?**

Yes. The Border accepts local accounts plus Microsoft Entra ID, Google, GitHub (including Enterprise Server), Sign in with Apple and any OIDC provider such as Keycloak. You bring your own app registration, and secrets stay in owner-only files on the Border.
- **Admission:** by tenant, domain, group, app role, organisation or team, with just-in-time or prelinked accounts. Names and emails never link accounts.
- **Group roles:** provider groups map to NetClaw roles.
- **Revocation:** removal at the provider takes effect within a bounded refresh window. Back-channel logout ends sessions on every Border in an HA group.

Entra was qualified live across standalone, HA and multi-cloud topologies, including group and app-role mapping and Graph overage. GitHub and Keycloak were qualified live too. Google groups are covered by deterministic tests only, because Google refuses automated test sign-ins.

See spec [205](specs/205-enterprise-sso/verification.md) and the [R20A identity × topology matrix](specs/209-r20a-audit-enterprise-gaps/matrix.md).

**4. Could existing OpenClaw session and memory functionality be extended for this?**

Yes, and we kept the two kinds of memory separate:
- **Personal memory:** stays private to each person, who can inspect, correct, erase and export it.
- **Team knowledge:** reviewed findings are published only after an explicit preview and a second person's review. They carry provenance, verification date and supersession, and are searched only within scopes you can read. Before a past fix is reused, NetClaw checks the current network state and flags anything that may be stale.

Retention defaults to 90 days. Audit is exported to an append-only GAIT archive before any local pruning.

See specs [207](specs/207-personal-memory/verification.md) and [208](specs/208-shared-knowledge/verification.md), and [Retention](docs/RETENTION.md).

**5. Would the maintainers be open to a phased implementation?**

We were, and we did it in phases. The roadmap ran from transport and execution parity, through cloud and HA Borders (GCP, Azure, AWS and multi-cloud), to identity (R15), SSO (R16), roles, approvals and audit (R17), personal memory (R18) and team knowledge (R19). It closed with an independent audit and gap remediation (R20A), then this closure (R20B) and a final security audit (R21) before release.

Every row of this issue is traced to its evidence in the [README traceability table](README.md). Known limits are listed openly:
- Android is not qualified;
- some physical-iPhone journeys are covered by tests only;
- AWS cells have no load balancer;
- SCIM is out of scope;
- the raw Claude Code / Codex harness is single-user.

See the [roadmap](docs/roadmap/issue-310/README.md), [Upgrading to 2.0](docs/UPGRADE-2.0.md) and the [Mobile platform limits](docs/MOBILE-PLATFORM-LIMITS.md).

Closing this as delivered in NetClaw 2.0. Please open new issues for anything we missed.

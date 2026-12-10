# DRAFT: not for publication

> Constitution XVII milestone draft for NetClaw 2.0 (R20B, spec 210). The owner reviews it before anything is published. It contains no tenant, client, subject or group IDs, no email addresses and no IP addresses. Publication waits for the R21 security audit and the owner's release approval.

---

# NetClaw 2.0: one NetClaw for the whole team

NetClaw started as one engineer's AI coworker. Issue #310 asked whether it could be the team's: many engineers sharing one NetClaw, each with their own sign-in, private work and memory, permissions from the company directory, approvals for risky changes, and an audit trail. NetClaw 2.0 is our answer.

## What you get

- **Sign in your way.** Local accounts, or bring your own Microsoft Entra ID, Google, GitHub, Apple or any OIDC provider such as Keycloak. Every screen in the HUD, VS Code and Mobile shows who you are, your role and how you signed in.
- **Your work stays yours.** Conversations, files, Canvas, terminals and personal memory are private to you. You can inspect, correct, erase and export what NetClaw remembers. Administrators cannot read it.
- **Knowledge the team can trust.** Publish a finding only after previewing exactly what is shared. A second person reviews it. Before a past fix is reused, NetClaw checks the network as it is now.
- **Permissions from your directory.** Provider groups map to Viewer, Engineer, Approver, Auditor and Administrator, scoped by site, member and tool. The Border enforces them. Your authority travels with every delegation, and device credentials never leave the member that uses them.
- **Two people for risky changes.** High-impact changes run only from published templates, with a different person approving the exact before-and-after.
- **An audit you can hand to compliance.** Every sign-in, refusal, grant, approval and operation is recorded without secrets, exported to an append-only GAIT archive and forwarded to your SIEM. Retention defaults to 90 days.

## How we know it holds

Multi-user is a security feature first. Three things give us confidence:

1. **A cross-user isolation suite on every pull request.**
   - It covers the twelve security considerations raised in #310.
   - It runs against a real Keycloak container.
   - A skipped test fails the gate.
   - We proved the suite has teeth: for each consideration, we planted a known leak and confirmed the gate went red.
2. **A live identity × topology matrix (R20A).** It covered standalone, HA, multi-region and multi-cloud Borders in GCP, Azure and AWS, with Entra, GitHub, Keycloak, Apple and local accounts. Revocation by group removal ended sessions across three clouds within the bounded window.
3. **Real clients.**
   - **HUD:** the administrator journey was driven through the actual UI: grant, revoke, retention, recovery and audit.
   - **VS Code:** the extension was exercised in a real extension host.
   - **iPhone:** the app was run on a physical iPhone, including airplane mode, Wi-Fi loss and screen lock.

## Getting it

- **New installs:** `./scripts/setup.sh` now offers a guided "multi-user and SSO" path. It walks through the Border, providers, the first administrator, retention and DefenseClaw.
- **Upgrading from 1.12 or later:** `scripts/netclaw-upgrade.py` takes a verified snapshot, upgrades, checks that nothing was lost, and can roll back. Single-user installs keep working as before, including running NetClaw skills and MCP servers directly from Claude Code or Codex.

## What is not in 2.0

- Android is not yet qualified.
- Some physical-iPhone journeys are covered by tests only.
- AWS cells run without a load balancer.
- SCIM provisioning is out of scope.
- Named member execution is on by default, with a per-site off-switch.
- 2.0 clients check the Border's version and offer an update when they are too old.

Each limit is listed in the guides, not hidden in fine print.

## Thanks

To the #310 author and everyone who commented, especially on delegated authority and on "Border access is not admin access". Those points became design rules.

**Guides:** Admin guide · User guide · Upgrading to 2.0 · Mobile platform limits

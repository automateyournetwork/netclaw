# Fresh guided install, timed (spec 210 T020, SC-004)

## What ran

This was a local run at zero cost, in a scratch `HOME` on 2026-12-09.
- **Starting point:** the scratch `HOME` held an empty runtime home `~/.openclaw`, the state just after `install.sh`.
- **Identity provider:** a separate Keycloak 26.8.2 fixture, `labs/cloud/r20a/keycloak/kc.sh` run under its own container name and port so the shared R20A instance was not touched. Its realm had the Border's client and callback `https://localhost:9443/auth/sso/callback/keycloak` already registered, which stands in for the admin's provider-console step.
- **The guided session:** `scripts/setup.sh --enterprise` ran in a pseudo-terminal driven by `expect`, typing what an administrator would type and using arrow-key menus.
- **Secrets:** the client secret and the admin password were typed into hidden prompts. A scan of the full transcript afterwards found **neither value** in it.

## Guided session (sanitized transcript; menus collapsed)

```text
  NetClaw 2.0: multi-user and SSO
═══════════════════════════════════════════
  This sets up a protected Border: named accounts, single sign-on, roles and audit.
  A Border is control-only, so it gets its own home, separate from <scratch>/home-fresh/.openclaw.
  Role for this machine
  ↑/↓ move · Enter select · q quit
Border home [<scratch>/home-fresh/.netclaw/border]: 
Public HTTPS origin users will open (https://host[:port]): https://localhost:9443
  ✓ Border home ready: <scratch>/home-fresh/.netclaw/border
Add a single sign-on provider? [Y/n]: 
  Identity provider
  ↑/↓ move · Enter select · q quit
Short id for this provider (a-z, 0-9, - _) [oidc]: keycloak
  Register NetClaw at the provider:
    1 In your OpenID Connect provider (for example Keycloak), create a confidential client.
    2 Valid redirect URI: https://localhost:9443/auth/sso/callback/keycloak
    3 Add a "groups" claim to the ID token if you grant roles by group.
    4 Copy the issuer URL, client ID and client secret.
  Callback URL (copy exactly): https://localhost:9443/auth/sso/callback/keycloak
Button label [oidc]: Keycloak
Client ID: netclaw-border
Issuer URL (https://…): https://127.0.0.1:48470/realms/netclaw-r20a
Allowed groups, comma separated: staff
CA certificate for a private issuer (blank: system roots): <scratch>/kc/tls/ca.pem
Client secret (input hidden): 
  ✓ Provider keycloak saved (secret stored 0600; config holds only its path)
Add a single sign-on provider? [Y/n]: n
Create the first administrator now? [Y/n]: 
Administrator username [admin]: 
Display name [admin]: Administrator
  Password: at least 15 characters (hidden).
New password: 
{"issuer": "local", "subject": "<uuid>", "display_name": "Administrator", "roles": ["owner"]}
  ✓ Administrator admin created
Retention for conversations, memory, knowledge and audit (days) [90]: 
  ✓ Retention: 90 days (audit exported before any prune)
  ✓ Protected HUD configured
Enable the DefenseClaw security layer (recommended)? [Y/n]: n
═══════════════════════════════════════════
  Multi-user summary
═══════════════════════════════════════════
  Open: https://localhost:9443
  Callback to register for keycloak: https://localhost:9443/auth/sso/callback/keycloak
  Next steps:
   - Start the Border daemon: python3 <repo>/scripts/enterprise-setup.py start-border --home <scratch>/home-fresh/.netclaw/border
   - Put a TLS front (certificate for the origin host) before the loopback HUD; see docs/LOCAL-ACCESS-KEYS.md
   - Start the HUD: node <repo>/ui/netclaw-visual/protected-server.mjs --config <scratch>/home-fresh/.netclaw/border/netclaw-hud/protected-hud.json
   - Register each callback above at its provider (exactly as shown).
   - Grant roles: python3 <repo>/scripts/protected-owner.py --home <scratch>/home-fresh/.netclaw/border resource-policy ...
```

## Then: start and sign in

| Step | Result | Elapsed |
|---|---|---|
| Guided setup (`setup.sh --enterprise`), all prompts answered | exit 0 | 2 s machine time |
| `enterprise-setup.py start-border` (federation daemon), protected HUD, local TLS front (`labs/cloud/r20a/edge.mjs`, self-signed certificate for `localhost`) | all listening; daemon log 0 errors | 4 s |
| Local administrator sign-in (`POST /api/hud/owner/session`) | 200, `authenticated: true`, roles `["owner"]` | < 1 s |
| SSO sign-in as Keycloak `engineer` (group `staff`), headless Chrome: "Sign in with Keycloak", Keycloak login, back to the Border, "Signed in as" | **pass**: session `sso_provider: keycloak`, just-in-time account, role `operator` | 0.9 s |
| SSO sign-in as Keycloak `visitor` (no group) | **refused** by the allow policy; the browser stays on the callback with no session (expected) | n/a |

The DefenseClaw prompt was answered "n" in this run, so its installer was not exercised. That path is unchanged and documented in `docs/DEFENSECLAW.md`.

## Result against SC-004 (under 30 minutes)

**Machine time: PASS.** From an empty runtime home to a signed-in administrator, with an SSO provider configured and an SSO user signed in, took about 7 seconds of machine time across 19 prompts.

**Human time: UNQUALIFIED.** No person has timed this session. The run above types its answers instantly, and it does not include the provider console work: registering the client and callback, and copying the secret. That needs a person at a real provider; R20A's live matrix registered such clients in minutes per provider. The guided flow is short enough that 30 minutes is a generous bound, but that is an estimate, not a measurement.

## Notes

- **Prebuilt HUD:** the HUD bundle was the checkout's existing `ui/netclaw-visual/dist`, passed with `NETCLAW_HUD_DIST`. A real install builds it during `install.sh`.
- **Run from the main checkout:** the protected HUD process ran from the main checkout's `ui/netclaw-visual`, because this worktree has no `node_modules`. The HUD code is identical at this commit.
- **Teardown:** the Border processes were stopped and the fixture Keycloak container was removed (`docker ps -a` shows none). Its private state was deleted, and ports 9443, 48207, 48179/48180 and 48470 were confirmed free afterwards.

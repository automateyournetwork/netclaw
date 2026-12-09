# Contract: guided enterprise setup (`setup.sh` → "NetClaw 2.0: multi-user and SSO")

The steps run in order, and each can be re-run without side effects:
1. **Role:** Border | member | single-user (default single-user, which keeps 1.x behaviour).
2. **Multi-user:** provisions a control-only protected Border home, separate from the runtime home (default `~/.netclaw/border`). It writes the installation id, the Border identity and profile, the operator credential and the origin, then writes the protected HUD config (`netclaw-hud/protected-hud.json`, with SSO when providers exist). As built, a standalone Border has the local identity authority, so the config has no `access` key; `access.mode: named-local` is the HA group form. Refused with `open_lab_conflict` if open-lab is configured, and with `border_home_in_use` if the chosen home is a runtime home.
3. **Providers:** multi-select from Entra, Google, GitHub, Apple and generic OIDC/Keycloak. For each provider:
   - show its registration steps and the callback `https://<origin>/auth/sso/callback/<id>`;
   - ask for the client id;
   - take the secret, key or certificate with no echo (`read -rs`), trimmed of whitespace, and write it 0600 under `<home>/netclaw-hud/sso/`. The config stores the path only.

   Empty or malformed input is refused without echoing it.
4. **First admin:** `protected-owner.py bootstrap-local` (password of at least 15 characters, entered with no echo). Skipped if an admin exists.
5. **Retention:** shows the 90-day defaults and accepts per-store overrides (`retention-config.py write`).
6. **Security layer:** offers DefenseClaw (`defenseclaw-enable.sh`).
7. **Summary:** prints the URL to open, the provider callbacks to register, and the next steps. No secret appears in the output or the logs.

Non-interactive mode: `setup.sh --enterprise --answers FILE`. The answers file refers to secrets by path only. Used by the tests.

As built (Fork I, spec 210 T013–T014):
- **The engine** is `scripts/enterprise-setup.py`. Its subcommands are `provision-border`, `steps`, `add-provider`, `hud-config`, `summary`, `start-border` and `run --answers`. The bash module `scripts/lib/setup-enterprise.sh` is the interactive front end over the same subcommands.
- **The menu:** `setup.sh` asks "What would you like to set up?" with three choices: platforms, NetClaw 2.0 multi-user, or both. Without a terminal it takes the first choice, so scripted 1.x runs are unchanged.
- **A private-CA issuer** (generic OIDC) can be given a CA certificate. It is copied into the Border home.
- **The install record** (`netclaw-upgrade.py record`) gets `role`, `multi_user` and `border_home`. This lets a later upgrade snapshot both homes together.
- **Member role:** setup prints the `protected-enroll.py` step and records the role. Enrollment itself needs a packet from the Border administrator.

# Contract: guided enterprise setup (`setup.sh` → "NetClaw 2.0: multi-user and SSO")

The steps run in order, and each can be re-run without side effects:
1. **Role:** Border | member | single-user (default single-user, which keeps 1.x behaviour).
2. **Multi-user:** writes the protected HUD config with `access.mode: named-local`. Refused (`open_lab_conflict`) if open-lab is configured.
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

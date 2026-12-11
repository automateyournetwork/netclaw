# NetClaw HUD changelog

## 2.0.0 — NetClaw 2.0 multi-user (prepared, not published; release gate applies)

- `/api/runtime` now reports `netclaw: { version, minimumClient }` for the 2.0 client version check. 1.x clients ignore it.
- An identity bar on every screen: who is signed in, their role, resource roles and sign-in method.
- Personal and Shared labels; role-aware visibility.
- Administrator screens: accounts and linked identities, resource roles and grants, audit (paged, filtered), retention (90-day defaults) and recovery status. Recovery actions stay host-only. Each screen is refused and audited for non-administrators.
- **Breaking:** `NETCLAW_HUD_LEGACY_LOCAL` is removed. The HUD refuses to start when it is set (`legacy_local_removed`); use `netclaw hud open`.
- A protected HUD accepts a Hermes control-only Border as well as OpenClaw.
- **Security (spec 211):** npm advisory updates (dompurify 3.5.1, multer 2.5.0, ws 8.23.2, vite 6.4.6). The Terra terminal settings write the OpenClaw `.env` through the private atomic writer, which refuses a symlinked target (F-046). An unknown artifact format id is refused instead of being validated as JSON (F-047). The Twitter panel drops malformed socket messages, and a mention without text no longer breaks later renders (Appendix C #30).

Specs [210](../../specs/210-r20b-closure-2-0/spec.md) and [211](../../specs/211-security-audit/spec.md); builds on specs 202–209. Earlier HUD versions (1.0.0) shipped with the NetClaw 1.x source releases; see the root [CHANGELOG](../../CHANGELOG.md).

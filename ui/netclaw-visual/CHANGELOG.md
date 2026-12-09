# NetClaw HUD changelog

## 2.0.0 — NetClaw 2.0 multi-user (prepared, not published; release gate applies)

- `/api/runtime` now reports `netclaw: { version, minimumClient }` for the 2.0 client version check. 1.x clients ignore it.
- An identity bar on every screen: who is signed in, their role, resource roles and sign-in method.
- Personal and Shared labels; role-aware visibility.
- Administrator screens: accounts and linked identities, resource roles and grants, audit (paged, filtered), retention (90-day defaults) and recovery status. Recovery actions stay host-only. Each screen is refused and audited for non-administrators.
- **Breaking:** `NETCLAW_HUD_LEGACY_LOCAL` is removed. The HUD refuses to start when it is set (`legacy_local_removed`); use `netclaw hud open`.
- A protected HUD accepts a Hermes control-only Border as well as OpenClaw.

Spec [210](../../specs/210-r20b-closure-2-0/spec.md); builds on specs 202–209. Earlier HUD versions (1.0.0) shipped with the NetClaw 1.x source releases; see the root [CHANGELOG](../../CHANGELOG.md).

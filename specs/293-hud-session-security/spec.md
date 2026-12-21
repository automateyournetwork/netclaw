# 293 – HUD session security

A local HUD key rotation must invalidate browser, WebSocket and VS Code cookie
authentication. Session bindings must match the active installation and mode.
An unused sign-in link may be redeemed once, even across a HUD restart.
Local API routing must apply the same path casing as the access checks.
Preserve active local conversations on an authenticated cookie migration.

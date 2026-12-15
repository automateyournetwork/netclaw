# Quickstart: SonicWall NSM (spec 219)

1. Create (or reuse) a MySonicWall account whose NSM role is **ReadOnly** and generate an API key for it.
2. Install the component: `./scripts/install.sh --add sonicwall`.
3. Put the key in NetClaw's private env file as `MSW_API_KEY_READONLY` (or in the OS keyring, see the
   upstream README). If the account sees several tenants, also set `MSW_TENANT_NAME`. Other NSM regions:
   `NSM_URL`.
4. Restart the gateway and ask: "Is the Springfield site up?" NetClaw calls
   `sonicwall_site(view="status")` and answers with a verdict, provenance and cache age.
5. Optional: `SWEEP_ENABLED=1` turns on the background host sweep for "which site has MAC ...?".

With no key, every answer says the data is unavailable and how to fix it. Nothing is ever reported as healthy.

# Research

- **Why the gap went unnoticed:** the 2.1.27 live runs used `labs/foundry/qualify_service.py` against Border services directly, and the route tests (`protected-analyses.test.js`) mount the routes without the server's allowlist. Nothing exercised the whole HUD server.
- **The other browser check:** `check-protected-browser.mjs` waits for an "Owner sign-in" heading that the current page no longer shows ("Sign in to the Border"). It likely needs updating; that is out of scope here.
- **Expected 404:** `/api/hud/whoami` (the Itential session banner, spec 222) is not served by the protected server. It logs one harmless 404 per page.

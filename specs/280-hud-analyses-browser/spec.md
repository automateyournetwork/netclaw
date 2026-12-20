# Spec 280: HUD Analyses workflow in a real browser (issue #481 milestone 28; AC45) — 2.1.57

- **FR-1:** a browser check (`ui/netclaw-visual/scripts/check-analyses-browser.mjs`) serves the built HUD through `createProtectedServer` behind local HTTPS, with a synthetic Border bridge, and drives it in Chrome:
  - anonymous analyses requests are refused;
  - a named user signs in and sees their reachability grant;
  - they prepare one analysis (`reachability_analyze`, resource `reachability`), review it and run it once;
  - the evidence step and verdict are shown;
  - session storage holds identifiers only;
  - a user without a grant sees no analysis controls;
  - there are no console errors, and CSP blocks inline script.
- **FR-2 (found by FR-1):** the protected server allows the spec 250 analyses routes on named Borders only (not ordinary, not open lab):
  - GET grants and catalog;
  - POST prepare, grant, amend, revoke and decision, with UUID path parameters.

  Body shapes stay checked by `mountProtectedOperations`.
- **FR-3:** a server test covers the allowed routes and their near misses.

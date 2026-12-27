# Plan

1. `deploy/hostinger/Dockerfile`: Node 24 on Ubuntu 24.04, pinned uv, the existing
   installer with `--profile minimal`, HUD production build, Caddy, `tini`.
2. `deploy/hostinger/start.mjs`: seed or refresh the state volume, write gateway
   settings, then run the gateway, HUD API and Caddy. Any exit stops the
   container so Docker's restart policy applies.
3. `deploy/hostinger/login.mjs`: print a one-time link for the configured origin.
4. `deploy/hostinger/docker-compose.yml`: self-contained, no required variables.
5. `.github/workflows/hostinger-image.yml`: test on pull request; publish to
   GHCR only on a release tag or manual run.
6. `docs/HOSTINGER.md` and a README pointer.

Constitution: no new MCP server, skill, HUD feature or device operation, so
those artifact surfaces do not apply. Existing approval rules are unchanged.

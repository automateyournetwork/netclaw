# Research

- Hostinger documents the button as
  `https://www.hostinger.com/docker-hosting?compose_url=<compose URL>`:
  https://www.hostinger.com/support/deploy-on-hostinger-button/ . The page was
  read through search excerpts only. Its handling of environment variables is
  not established, so every variable has a safe default.
- `deploy/itential-gateway` is the existing container pattern, but it extends a
  licensed upstream image and provisions a Border. It cannot be reused directly.
- `scripts/install.sh --profile minimal` is scriptable. Onboarding is skipped
  when an OpenClaw configuration already exists, so the build seeds one.
- `netclaw hud` serves the UI through the Vite development server. That is not
  suitable for a public listener. The template serves the production build with
  Caddy and proxies only `/api` and `/ws` to the loopback API.
- The HUD accepts only loopback `Host`/`Origin` values. Caddy translates exactly
  the configured origin; every other origin reaches the HUD unchanged and is refused.
- Runtimes contain absolute paths. They stay in the image and are linked from
  the state volume, so replacing the image upgrades them.

# 314 – Hostinger Docker template

A network engineer with a Hostinger VPS should be able to start a single-user
NetClaw from one public Compose URL, without cloning the repository or running
the interactive installer. Hostinger is assumed to receive only the Compose
file, so nothing in it may depend on `build:` or on other repository files.

## Behaviour

- One prebuilt image contains OpenClaw, the HUD and the `minimal` profile.
- Model provider, model, domain and password come from environment variables.
- With no domain, the HUD is reachable only from the VPS itself (SSH tunnel).
- With a domain, it is served over HTTPS behind a password. Startup is refused
  if the password is missing or shorter than 12 characters.
- The HUD's own one-time sign-in stays in force in both modes. The HUD API and
  OpenClaw gateway keep listening on container loopback only.
- Settings, conversations, credentials and certificates survive container
  replacement. A newer image refreshes its runtimes and bundled skills without
  replacing operator settings, persona files or the testbed.

## Acceptance

1. `docker compose config` accepts the file alone, in an empty directory.
2. The container becomes healthy as a non-root user with all capabilities dropped.
3. A one-time link signs a browser in; the same link is refused the second time.
4. Unauthenticated API calls and foreign origins are refused in both modes.
5. Selected MCP servers complete tool discovery inside the image.
6. State survives `docker compose down` followed by `up`.

## Out of scope

Multi-user Border, HA, Hermes, DefenseClaw, components that need Docker or raw
sockets, and listing in Hostinger's own catalogue.

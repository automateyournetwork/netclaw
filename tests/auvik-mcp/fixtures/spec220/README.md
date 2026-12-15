# Spec 220 fixtures (Auvik live-API shapes)

These JSON files are **synthetic**: every tenant, device, id and value is
invented (`acme-hq`, `core-sw-01`, `DEV-1`). There is no real tenant data here.

Their *shapes* follow what Auvik's live API returns where it differs from the
published OpenAPI file (spec 220, deviations D-1, D-5, D-8, D-9): statistics
carry `statType` / `reportPeriod` / `stats[].data` rows and name the device
under `relationships`; about one alert in ten has no `entity`; lifecycle
statuses arrive Title-Case. Each deviation was observed against a live tenant
by the contributor's server and is documented there.

Source: [GTalksTech/auvik-mcp](https://github.com/GTalksTech/auvik-mcp)
`tests/fixtures/synthetic/` at commit `aebe7ea`, see `docs/API-DEVIATIONS.md`.
Copyright (c) 2026 Garrett Masters, MIT License (compatible with NetClaw's).

`SecurityOnly` in `lifecycle.json` applies the observed Title-Case rule to the
documented `securityOnly`; no live probe has returned that value yet.

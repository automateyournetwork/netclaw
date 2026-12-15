# Research: SolarWinds Orion MCP, read-only (spec 229)

## R1. Build or adopt

**Decision**: NetClaw-authored server under `mcp-servers/solarwinds-mcp/`, ported from the contributor's own read-only SolarWinds server (run against Orion Platform 2026.2).
**Rationale**: no SolarWinds-maintained MCP server exists. Community servers found pass raw SWQL or expose Invoke verbs; NetClaw needs read-only enforced in code.

## R2. API

**Decision**: SWIS JSON API, `POST /SolarWinds/InformationService/v3/Json/Query` with `{"query", "parameters"}`, HTTP Basic, port 17774 (OrionSDK REST: https://github.com/solarwinds/OrionSDK/wiki/REST).
**Rationale**: one endpoint reads every module's entities; `Metadata.Entity` and `Metadata.Property` describe the schema of the installed version. Query cannot change data; changes go through the separate Invoke, Create, Update and Delete endpoints, which the client cannot reach.

## R3. Guard

**Decision**: a tokenizer-based guard (not a regex over the whole text): every identifier and bracketed name is split into parts and each part checked against verb and sensitive-name lists; strings and `@parameters` are opaque. `SELECT *` is refused so a credential column can't come along unseen. `Cirrus.ConfigArchive` and any part named `Config` are refused because NCM configuration text carries passwords and keys.

## R4. TLS

**Decision**: verify by default (NetClaw's posture for every component), `SOLARWINDS_CA_BUNDLE` for the self-signed SWIS certificate, `SOLARWINDS_VERIFY_TLS=false` only explicitly, reported by `solarwinds_health` and the probe.
**Note**: the contributed server defaulted to not verifying when no CA bundle was set; this port changes that default.
**Live finding (2026.2.3)**: the certificate SWIS generates (`CN=SolarWinds-Orion`, no subject alternative name, often a 1024-bit key and SHA-1) cannot pass ordinary verification even when it is in the bundle. So when verification fails and the presented certificate is byte for byte one of the certificates in `SOLARWINDS_CA_BUNDLE`, the client pins it by SHA-256 fingerprint (urllib3 `assert_fingerprint`, checked on every new connection). Any other certificate still fails, and no request (so no credential) is sent on a failed connection. A site that replaces the SWIS certificate with one from its own CA gets ordinary verification and never uses the pin.

## R5. Scope

**Decision**: 4 tools plus skill recipes. KPI/SLA reporting from the contributed server (month and week evidence documents, saved to disk) is left out to keep this PR small and stateless.

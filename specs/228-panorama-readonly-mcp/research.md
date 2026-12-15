# Research: Palo Alto Panorama MCP, read-only (spec 228)

## R1. Vendor or fix upstream

**Decision**: NetClaw-authored server under `mcp-servers/panorama-mcp/`.
**Rationale**: the installed package is a single unlinked republish (0.1.0) of `cdot65/pan-os-mcp`, which has four tools and no commits since 2025-05-07. Extending it would mean maintaining a fork NetClaw can't pin to a source repository. Spec 080 (Fortinet) set the precedent for replacing an unbacked integration with a vendored one.
**Alternatives**: pin `cdot65/pan-os-mcp` by commit and contribute upstream (rejected: upstream inactive, scope gap too large); remote HTTP server (rejected: single-user component, stdio is the norm).

## R2. API

**Decision**: PAN-OS XML API on Panorama (`/api/`), GET only, key in `X-PAN-KEY`.
**Rationale**: the XML API exposes op commands, config `get`/`show`, logs and reports, and can proxy op commands to a managed firewall by serial (`target=`). The REST API covers policies and objects but not op commands or logs.
**Read paths**: `type=op` (`show ...`, `test security-policy-match`), `type=config&action=get|show`, `type=log` (async job: submit then poll), `type=report&reporttype=dynamic`.

## R3. Enforcing read-only

**Decision**: client shape (GET `/api/` only), deny-by-default guard (FR-003), and a least-privilege admin role.
**Notes**: `type=log` and `type=report` are submitted as jobs and polled with `action=get`; both are reads. `type=config&action=set|edit|delete|move|rename|clone|override|multi-move`, `type=commit`, `type=import`, `type=export`, `type=keygen`, `type=user-id` and `type=op` with anything other than `<show>` or `<test>` policy-match are refused.

## R4. Audit comments

**Decision**: read config logs rather than `show config list audit-comments`.
**Rationale**: the list command can return an empty result on PAN-OS 11.1; every config log entry carries a `comment` field and `audit-commit` entries carry the commit-time comment. Renames are followed through `rename` entries.

## R5. Caching and rate

**Decision**: rules and objects per device group cached 300 s; firewall and device-group state 60 s; at most 2 requests per second and 2 in flight per Panorama.

## R6. TLS

**Decision**: verify by default; `PANORAMA_CA_BUNDLE` for a private CA; `PANORAMA_VERIFY_TLS=false` only as an explicit choice, shown by `panorama_health`.

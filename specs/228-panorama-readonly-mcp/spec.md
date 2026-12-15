# Feature Specification: Palo Alto Panorama MCP, read-only (NetClaw-authored)

**Feature Branch**: `226-panorama-readonly-mcp` (opened as spec 226; renumbered to 228 after `main` used 226 for Cisco IQ. The branch name is kept so the open pull request stays attached)
**Created**: 2026-12-15
**Status**: Merged in [PR #462](https://github.com/automateyournetwork/netclaw/pull/462) for [2.1.6](../../docs/releases/2.1.6.md). Live read-only run against PAN-OS 11.1.16-h4 recorded (SC-004).
**Input**: NetClaw's `panorama` component has no working server. This spec replaces it with a NetClaw-authored, read-only Panorama MCP server, the way spec 080 replaced the unbacked Fortinet skill. The client, guard and tools are contributed from the contributor's own Panorama server, which has been run against PAN-OS 11.1, and are adapted here to NetClaw's stdio layout, settings and tool naming.

## Problem *(read first)*

Facts from `main` at `9b73bbc9` (NetClaw 2.1.2), unchanged at `1eb99131` (2.1.5):

| Item | Today |
|---|---|
| Registration | `config/openclaw.json` has no Palo Alto, PAN-OS or Panorama entry. The `panorama` catalog component has `"servers": []` |
| Installer | `component_install_panorama` (`scripts/lib/install-steps.sh`) runs `pip install iflow-mcp-cdot65-palo-alto-mcp`; `config/installer-preflight.json` points at the same PyPI project |
| Package provenance | PyPI project with one release (0.1.0) and no project or repository URL; metadata names cdot65 as author. Appears to republish `cdot65/pan-os-mcp` (last commit 2025-05-07) |
| Upstream tools | 4: `show_system_info`, `retrieve_address_objects`, `retrieve_security_zones`, `retrieve_security_policies` |
| Skill claims | `paloalto-panorama/SKILL.md` also lists templates and template stacks, NAT, services, tags, commit queues and job status |
| Settings | Catalog declares 5 (`PANORAMA_API_KEY`, `PANORAMA_URL`, `PANOS_API_KEY`, `PANOS_HOSTNAME`, `PANOS_MCP_CMD`); the skill requires 3; the upstream reads 2 |

A user who installs the Panorama component gets a skill that names tools no server provides.

## Clarifications

### Implemented scope

- Q: Fix upstream or vendor? -> A: Vendor a NetClaw-authored server under `mcp-servers/panorama-mcp/` (stdio), as spec 080 did for Fortinet. The upstream is small, unmaintained since May 2025 and reached only through an unlinked republish.
- Q: How is read-only enforced? -> A: Three layers. (1) The client has one network method, an HTTP GET to `/api/`, and never follows redirects. (2) A guard checks every request before it leaves (FR-003). (3) The documented Panorama admin role has no Commit, Import, Export or User-ID XML API rights, so the account can't write even if the code were wrong.
- Q: Writes? -> A: None in this spec. Changes stay with the existing change process.
- Q: Credentials? -> A: A PAN-OS API key, never the password. A key helper sends the password once (hidden prompt, POST body), writes the key through the private env writer, and is never called by the server.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Is this flow allowed? (Priority: P1)

An engineer asks whether 10.1.1.5 can reach 10.2.2.10 on TCP 443. NetClaw finds the firewall(s) in the path from Panorama, runs `test security-policy-match` on the firewall itself, and returns the rule hit, its device group and action. It can also list every rule in Shared and each device group that references the addresses, with objects and nested groups resolved.

**Independent Test**: `panorama_policy_match` and `panorama_find_rules` against recorded XML fixtures return the expected rule and resolved objects.

**Acceptance Scenarios**:
1. **Given** a flow matching a device-group rule, **Then** the rule name, device group, position (pre/post) and action are returned.
2. **Given** an IP inside a nested address group, **Then** `panorama_find_rules` returns the rules that reference the outer group and shows the resolution path.
3. **Given** a disconnected firewall, **Then** `panorama_policy_match` says so instead of returning no match.

### User Story 2 - Panorama health (Priority: P1)

One call gives PAN-OS version, HA state and config sync, managed firewalls connected, device groups and template stacks out of sync, and failed jobs in the last 24 hours.

**Independent Test**: `panorama_health`, `panorama_firewalls`, `panorama_device_groups`, `panorama_jobs` against fixtures, including a firewall that is out of sync and a failed push.

### User Story 3 - Who changed this rule? (Priority: P2)

From config logs, list who changed a rule, when, what, and the audit comment given (renames followed), and flag rules changed without a comment or without a ticket reference.

**Independent Test**: `panorama_rule_audit_comments` and `panorama_audit_check` against fixture config logs covering commented, uncommented, renamed, moved-only and deleted rules.

### User Story 4 - Live firewall state and logs (Priority: P2)

Interfaces, routes, ARP, sessions, HA, resources, VPN and BGP on one managed firewall through Panorama; traffic, threat, URL, system and config logs with validated filters; Panorama's predefined top-N reports.

**Independent Test**: `panorama_firewall_show`, `panorama_logs` and `panorama_top_report` against fixtures; a free-text log filter is refused.

### User Story 5 - Writes are impossible (Priority: P1)

Every request type that can change Panorama or a firewall is refused before any I/O.

**Independent Test**: the guard suite sends commit, push, `set`, `edit`, `delete`, `move`, `rename`, import, export, keygen and user-id requests, plus config reads of admin accounts and certificates; all are refused and no fake-session call is recorded.

### Edge Cases

- Key revoked or password changed (HTTP 403): not retried; the server stops calling Panorama until restart and says to regenerate the key.
- Missing XML API right on the account: only the tools that need it fail, with the right named.
- Large rulebases: rules and objects read once per device group and cached (default 300 s); state cached 60 s.
- Huge answers: row and character caps with visible truncation.
- Empty results: reported as "no records", never as healthy.
- Firewall-originated text (rule descriptions, log fields): returned as data, labelled untrusted.
- Self-signed Panorama certificate: refused unless `PANORAMA_CA_BUNDLE` is set or `PANORAMA_VERIFY_TLS=false` is set explicitly (reported by `panorama_health`).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST register `panorama-mcp` (stdio) for the `panorama` component, and MUST remove the `iflow-mcp-cdot65-palo-alto-mcp` install and preflight entry.
- **FR-002**: The client MUST have a single network method (GET `/api/`), send the key in the `X-PAN-KEY` header (never in a URL) and not follow redirects.
- **FR-003**: A deny-by-default guard MUST allow only: `type=op` with `<show>` (allow-listed first words) or `<test><security-policy-match>` / `<nat-policy-match>`; `type=config` with `action=get|show` on rulebases, objects, tags, zones, external lists or a device group; `type=log` for traffic, threat, url, system and config, at most 500 rows; `type=report` for allow-listed predefined dynamic reports only. Everything else MUST be refused before I/O.
- **FR-004**: Config reads of admin accounts, credentials, certificates, keys and authentication settings MUST be refused; fields with secret-looking names MUST be redacted in every answer.
- **FR-005**: Log and report filters MUST be built from validated values (IPs, ports, names), never raw query text.
- **FR-006**: Tools, each prefixed `panorama_` so names can't collide with other servers: `panorama_health`, `panorama_firewalls`, `panorama_device_groups`, `panorama_jobs`, `panorama_find_rules` (security, NAT and other rulebases), `panorama_find_object`, `panorama_policy_match`, `panorama_logs`, `panorama_top_report`, `panorama_rule_audit_comments`, `panorama_audit_check`, `panorama_firewall_show`. Every tool MUST carry `readOnlyHint=true`, `destructiveHint=false`. The tool manifest MUST stay within NetClaw's 5,000-token ceiling. A raw guarded query tool is deliberately not exposed.
- **FR-007**: Settings: `PANORAMA_HOST`, `PANORAMA_API_KEY` (secret), `PANORAMA_CA_BUNDLE`, `PANORAMA_VERIFY_TLS` (default `true`), `PANORAMA_TIMEOUT`, `PANORAMA_AUDIT_TICKET_REGEX`, `PANORAMA_AUDIT_REQUIRED_SINCE`. `PANOS_HOSTNAME` and `PANOS_API_KEY` MUST be read as fallbacks for one release with a deprecation notice; `PANOS_MCP_CMD` and `PANORAMA_URL` are removed.
- **FR-008**: A key helper (`keygen.py`) MUST take the password at a hidden prompt, send it once by POST, store only the key through `scripts/write-env.py` (stdin, 0600), never print it, and verify it with one `show system info`.
- **FR-009**: The `paloalto-panorama` skill MUST be rewritten to the real tools, with workflows for flow checks, health, audit comments and logs, and MUST mark log answers as containing user names and addresses.
- **FR-010**: An offline contract suite MUST cover the guard (including a write-refused test for every request type in User Story 5), redaction, every tool against recorded XML fixtures, the manifest ceiling and registration consistency.
- **FR-011**: All surfaces in `docs/ADDING-AN-MCP.md` MUST be updated and `scripts/reconcile-mcp.py` MUST exit 0.

## Success Criteria *(mandatory)*

- **SC-001**: Offline suite passes with no network access.
- **SC-002**: Zero requests outside the FR-003 allow list leave the client in any test.
- **SC-003**: `reconcile-mcp.py`, `verify-spec-artifacts.py`, `verify-catalog-coverage.py` and the skill-limit gates pass.
- **SC-004**: A live read-only run against a real Panorama is recorded in verification.md (versions, timings and counts only), or the gap is reported as `NEEDS_LIVE_CREDENTIALS`.

## Assumptions

- PAN-OS 10.2 or later on Panorama; XML API field names follow PAN-OS 11.1.
- The operator can create a custom Panorama admin role (Panorama > Admin Roles) with XML API Report, Log, Configuration and Operational Requests only.

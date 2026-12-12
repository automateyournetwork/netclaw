# Feature Specification: NetScaler (Citrix ADC) MCP integration, read-only by default

**Feature Branch**: `218-netscaler-adc-mcp`
**Created**: 2026-12-11
**Status**: Implemented (pending maintainer review), ships as NetClaw 2.0.7
**Input**: GitHub issue #399, "NetScaler (Citrix ADC) MCP integration, read-only by default". Integrate the official `netscaler/netscaler-mcp-server` (Tech Preview) with NetClaw's safety defaults for 2nd/3rd-level troubleshooting of load-balancing and gateway issues. The Jev audit (`docs/jev-audit/findings.md`) lists `citrix-netscaler-adc-ops` (skill, uncovered) and `citrix-netscaler-mcp` (MCP, borderline) as candidates.

## Contract Provenance *(read first)*

Every upstream fact is taken from the pinned image itself (`docker.io/netscaler/netscaler-mcp-server@sha256:51fd2729cb8cfc83cf935ad6c95105b1ba330b9182c39fd89a14a711a63889a5`, tag `tech-preview`, label version `0.1.0`, built 2026-07-24, linux/amd64 only): its `Config.Env`, and the unobfuscated Python source in `/app/netscaler_adc_mcp/` (`server.py`, `tools.py`, `ns_client.py`, `netscaler_session.py`, `tool_index/metadata.json`). Docker Hub and the NetScaler documentation supplied the rest; see research.md. Nothing is invented.

| Item | Value |
|---|---|
| Transport | Streamable HTTP, stateless, at `/mcp`; `/health` and `/` informational routes |
| Default port / bind | 10000 / image sets `MCP_SERVER_HOST=0.0.0.0` |
| HTTPS | `MCP_SERVER_PROTOCOL=https` (default) needs `/app/certs/server.crt` and `server.key` |
| Authentication | None unless `MCP_NS_OAUTH_ISSUER` and `MCP_NS_JWKS_URI` are both set (OAuth 2.1 resource server; audience and scopes are not enforced) |
| Tools (default `TOOL_MODE=discovery`) | `discover_tool(query, top_k=0, category="")`, `execute_tool(tool_name, arguments=None)` |
| Catalogue | 5,781 entries: 1,540 `_get` (incl. `_stat_get`), 1,410 each `_add`/`_update`/`_delete`, 12 `ns_*` service tools (save, clear, reboot, HA failover/sync, features, modes, `ns_stat_get`) |
| Read-only mode | None. `execute_tool` runs any entry |
| NITRO defaults | `NS_USERNAME=nsroot`, `NS_PROTOCOL=https`, `NS_ENABLE_CERT_VALIDATION=false` |
| NITRO TLS defect | The appliance certificate is verified only when `NS_CACERT_PATH` is set; the flag alone never verifies |
| License / source | No public repository; no license text on Docker Hub (sibling Console MCP is "Cloud Software Group, All Rights Reserved"). Treated as proprietary, used unmodified |

## Clarifications

### Session 2026-12-11

- Q: Register the upstream directly, or put NetClaw in front of it? -> A: A NetClaw FastMCP proxy `netscaler-mcp` (stdio, vendored under `mcp-servers/`) is the only registered server. The upstream runs as the operator's own pinned container on 127.0.0.1 and is never registered with OpenClaw, so the model cannot reach `execute_tool` except through the proxy's allow-list. See research.md R1.
- Q: How is read-only enforced? -> A: In three layers: (1) the proxy allow-list (`ns_policy.py`, deny-by-default); (2) a dedicated NITRO account bound to a custom read-only command policy with an explicit higher-priority DENY, never nsroot; (3) the launcher refuses unsafe container settings. The appliance account is the backstop if anything else reaches the container.
- Q: Is the built-in `read-only` command policy enough? -> A: Not on its own. It allows all `show` except `show system`, `show ns ns.conf` and `show ns runningConfig`, plus `stat`; it still allows `show gslb runningConfig` and `show techsupport`, and it has no explicit DENY. NetClaw documents a custom ALLOW + DENY pair (research.md R4). Not validated on a live appliance in this spec.
- Q: Writes? -> A: Off by default. `netscaler_change` exists only so that, when an operator explicitly sets `NETSCALER_ALLOW_WRITES=true`, a change still needs named human approval, an approved ServiceNow change record (fails closed), a verified HA primary, a captured baseline, a read-back verify and a GAIT record. Reboot, clear config, HA failover/sync, system users/policies and management-network changes are never run.
- Q: TLS? -> A: HTTPS with certificate verification on both legs: proxy -> container (local CA from `tls-init`, or the operator's CA) and container -> appliance (`NETSCALER_NITRO_CA_BUNDLE` mounted as `NS_CACERT_PATH`). Plain HTTP on either leg needs an explicit lab flag; for the proxy leg it is also limited to loopback.
- Q: Tech Preview? -> A: Pin by digest, label the integration experimental until GA, re-qualify on every digest change.
- Q: Console (ADM) MCP? -> A: Documented as an optional alternative backend (docs/NETSCALER.md); not registered by this spec.
- Q: Component and skill names? -> A: Component `netscaler`, server key `netscaler-mcp`, skill `citrix-netscaler-adc-ops` (the Jev audit candidate name).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Why is vserver X DOWN? (Priority: P1)

An engineer asks NetClaw why `web_lb` is DOWN. NetClaw reads the vserver, its bound services and service-group members, their states, the bound monitors and, for SSL vservers, the certificate binding, and names the likely cause.

**Independent Test**: `netscaler_vserver_diagnose(name="web_lb")` against the mock returns a `likely_cause` finding "all 2 bound backends are not UP".

**Acceptance Scenarios**:

1. **Given** a vserver whose backends are all DOWN, **Then** the finding says so and lists the monitors.
2. **Given** a vserver with nothing bound, **Then** the finding says a vserver with no bound services is DOWN.
3. **Given** an SSL vserver with no certificate bound, **Then** that is reported as the likely cause.
4. **Given** a disabled vserver, **Then** "administratively disabled" is reported.
5. **Given** a sub-read that fails, **Then** the result carries an `incomplete` finding, never "no findings".

### User Story 2 - Health overview (Priority: P1)

HA pair role and sync, SSL certificate expiry, system CPU/memory/disk and HTTP/TCP load, Gateway vserver state and AAA session counters, each as one bounded tool call.

**Independent Test**: `netscaler_ha_status`, `netscaler_ssl_expiry`, `netscaler_system_health`, `netscaler_gateway_overview` against the mock.

### User Story 3 - Safe connection (Priority: P1)

An operator creates the read-only NITRO account from printed CLI, stores the password through the private env writer, generates the local TLS certificate and starts the pinned container. Unsafe settings are refused before anything starts.

**Independent Test**: `scripts/netscaler-mcp.sh up --dry-run` refuses nsroot, a tag instead of a digest, HTTP NITRO, a missing NITRO CA and a missing server certificate; with a valid configuration it prints a loopback-only, memory-capped, digest-pinned command with no secret in it.

### User Story 4 - Writes are refused (Priority: P1)

Any add/set/rm/enable/disable/save request is refused unless writes are explicitly enabled, and even then only through the change workflow.

**Independent Test**: the offline suite proves no write reaches the mock NITRO through `netscaler_get` or `netscaler_change` in the default configuration, and that each gate has its own outcome.

### Edge Cases

- Node is the HA secondary: reads other than HA diagnostics are refused (`refused_ha_secondary`) unless `NETSCALER_ALLOW_SECONDARY=true`; writes are always refused.
- HA role cannot be read: reads are labelled `ha.role=unknown`; writes are refused (`refused_ha_unknown`).
- Huge answers (every lbvserver, every AAA session): sliced with `limit`/`offset`, cut to `NETSCALER_MAX_CHARS`, and the cut is reported.
- Empty results: reported as "no records, which is not all clear".
- Appliance text tries to instruct the model: returned as data with an `untrusted_content` notice.
- Upstream started with `TOOL_MODE=all`: `netscaler_status` reports `upstream_out_of_contract`.
- Wrong upstream CA, wrong bearer token, plain HTTP without the lab flag: explicit refusals; no secret echoed.
- `ns_stat_get` (upstream defect: routed to the service handler): refused with a pointer to `system_stat_get`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: NetClaw MUST register only its own proxy (`netscaler-mcp`, stdio); the upstream container MUST NOT be registered with OpenClaw.
- **FR-002**: The proxy MUST classify every upstream catalogue name as read, write or denied, deny-by-default, and MUST forward only reads through `netscaler_get` and the composite tools.
- **FR-003**: Writes MUST be refused unless `NETSCALER_ALLOW_WRITES=true`, and then only with named human approval, an approved ServiceNow change record (fail closed), a verified HA primary, a captured baseline, a read-back verify and a GAIT record. Each gate MUST have its own outcome.
- **FR-004**: Reboot, clear config, HA failover/sync, `system*` configuration, audit, partition, feature/mode and management-network writes MUST always be refused; secrets, raw files, running/saved configs, packet traces and appliance-originated probes MUST be refused even as reads.
- **FR-005**: Read arguments MUST be validated so they cannot add query parameters, path segments or fragments to the NITRO URL.
- **FR-006**: The proxy MUST identify the node's HA role from `hanode` and refuse non-diagnostic reads and all writes on a secondary.
- **FR-007**: Output MUST be bounded (records and characters) with visible truncation and pagination; empty results MUST NOT be reported as healthy; appliance content MUST be labelled untrusted.
- **FR-008**: The proxy MUST use HTTPS with certificate verification to the container; HTTP only with `NETSCALER_LAB_INSECURE=true` and a loopback URL.
- **FR-009**: The launcher MUST refuse nsroot/root, an unpinned image, NITRO over HTTP without `--lab-insecure`, a missing NITRO CA, and a missing server certificate; it MUST publish on 127.0.0.1 only, cap memory, drop capabilities and keep the NITRO password out of argv and `docker inspect`.
- **FR-010**: Secrets (`NETSCALER_NITRO_PASSWORD`, `NETSCALER_MCP_TOKEN`) MUST be stored only through the private env writer (stdin, 0600) and never printed or audited.
- **FR-011**: The skill `citrix-netscaler-adc-ops` MUST cover vserver/service/servicegroup state and "why is vserver X DOWN", HA health and sync, SSL expiry, system health and a Gateway/AAA overview, read-only.
- **FR-012**: `docs/NETSCALER.md` MUST document setup, the command policy, TLS, HA behaviour, limits, the Console (ADM) MCP alternative and the experimental status.
- **FR-013**: An offline contract suite MUST cover policy, gates (including a write-denied test), bounds, HA, TLS and the launcher, with a mock NITRO and a mock upstream MCP.
- **FR-014**: All NetClaw surfaces from docs/ADDING-AN-MCP.md MUST be updated and `scripts/reconcile-mcp.py` MUST exit 0.

### Key Entities

See data-model.md: Access classification, HA role, tool response envelope, change record, GAIT audit record.

## Success Criteria *(mandatory)*

- **SC-001**: Offline suite passes with zero network access beyond loopback.
- **SC-002**: In the Docker lab with the real upstream image, every read tool succeeds and zero writes reach NITRO through the proxy.
- **SC-003**: `reconcile-mcp.py`, `verify-spec-artifacts.py`, skill-limit and catalog gates pass.
- **SC-004**: Anything not run against a real NetScaler is labelled mock-tested in verification.md, the skill and the release notes.

## Assumptions

- The operator runs Docker (amd64 natively, or emulated on arm64) on the NetClaw host.
- The NITRO command-policy regex and the exact NITRO field names for HA/SSL/system statistics follow the NetScaler documentation and the upstream catalogue; they were not validated against a real appliance (NetScaler CPX could not run on the arm64 host; see verification.md).
- ServiceNow is the change system of record, as for Fortinet (spec 080) and multivendor CLI (spec 076).

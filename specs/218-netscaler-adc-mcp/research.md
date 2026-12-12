# Research: NetScaler ADC MCP integration (spec 218)

Date: 2026-12-11. Sources: the pinned image (config and `/app/netscaler_adc_mcp/*.py` read from
`docker create` + `docker cp`, never executed outside a container), Docker Hub
(`hub.docker.com/r/netscaler/netscaler-mcp-server`, registry API), the MCP Registry
(`registry.modelcontextprotocol.io`, search "netscaler"), Quay (`quay.io/netscaler/netscaler-cpx`),
and docs.netscaler.com (command policies, CPX deployment and licensing). The Citrix TechZone
announcement returned HTTP 403 to automated fetches and was not read.

## R1. Design: proxy in front of the official server (chosen)

**Decision**: a NetClaw FastMCP stdio server `netscaler-mcp` (`mcp-servers/netscaler-mcp/`) is the only
registered integration. It talks MCP over HTTPS to the upstream container, which runs on
127.0.0.1 and is never registered with OpenClaw.

**Why**: the upstream has no read-only mode and no per-tool authorization: `execute_tool` runs any of
5,781 catalogue entries, including `ns_reboot`, `ns_clear_config` and `ns_force_ha_failover`
(`tools.py`). OpenClaw has no per-tool gate for a remote MCP entry (spec 191 records the same
limit), so registering the upstream would hand the model the whole NITRO API. Only a server in the
path can enforce an allow-list.

**Alternatives considered**:

| Option | Verdict |
|---|---|
| Register the upstream URL directly, rely on DefenseClaw `tool block` and skill text | Rejected: both tools are generic; blocking `execute_tool` blocks all reads too |
| Talk NITRO directly from NetClaw (no upstream) | Simpler and removes the unauthenticated container, but the issue asks for the vendor server, which also maintains the 700+ resource catalogue and its search; kept as a fallback if the Tech Preview is withdrawn |
| Upstream with `TOOL_MODE=all` and an allow-list of tool names | Rejected: 5,781 tools in `tools/list` overflow skill and context budgets; the proxy treats it as out of contract |
| Read-only NITRO account only | Necessary but not sufficient: it does not bound output, does not know HA role, and the issue asks for an operation allow-list |

**Residual risk** (documented in docs/NETSCALER.md): without OAuth, any local process that can reach
127.0.0.1:10443 can call the upstream's `execute_tool` directly. The live lab demonstrates this: a
direct `execute_tool lbvserver_add` is forwarded to NITRO. The read-only command policy on the
appliance is what refuses it, which is why the dedicated account is mandatory rather than advised.

## R2. Upstream facts (from the image)

- Image `docker.io/netscaler/netscaler-mcp-server@sha256:51fd2729cb8cfc83cf935ad6c95105b1ba330b9182c39fd89a14a711a63889a5`;
  only tag `tech-preview`; single-platform linux/amd64 manifest; ~209 MB compressed; Ubuntu 24.04,
  Python 3.13, mcp 1.28.1, fastmcp 3.4.4; runs as uid 1001; `CMD python -m netscaler_adc_mcp.server`.
- Env (image defaults): `NS_IP=` (required), `NS_PORT=443`, `NS_PROTOCOL=https`, `NS_USERNAME=nsroot`,
  `NS_PASSWORD=` (code falls back to `nsroot`), `NS_ENABLE_CERT_VALIDATION=false`, `NS_CACERT_PATH`
  (code only), `MCP_SERVER_HOST=0.0.0.0`, `MCP_SERVER_PORT=10000`, `MCP_ALLOWED_HOSTS=*`,
  `MCP_SERVER_PROTOCOL` (code default `https`), `SSL_CERT_PATH`/`SSL_KEY_PATH` (`/app/certs/...`),
  `MCP_NS_OAUTH_ISSUER` + `MCP_NS_JWKS_URI` (both needed for OAuth), `TOOL_MODE` (`discovery`|`all`),
  `DISCOVERY_SEARCH_MODE` (`hybrid` default; embedding model bundled, no download), `DISCOVERY_MAX_TOOLS`.
- DNS-rebinding protection is disabled in code (`TransportSecuritySettings(enable_dns_rebinding_protection=False)`).
- OAuth: JWT signature/expiry are checked; audience is not (`require_resource=False`); scopes are not
  enforced. NetClaw supports sending a bearer token (`NETSCALER_MCP_TOKEN`) but relies on loopback
  binding, not OAuth, for the default deployment.
- **NITRO TLS defect**: `NetscalerNitroSession` sets `verify=NS_CACERT_PATH` only when a CA path is
  given; with the flag true and no path, it logs at debug level and sets `verify=False`. The launcher
  therefore requires `NETSCALER_NITRO_CA_BUNDLE` and mounts it as `NS_CACERT_PATH`. Verified live:
  with a wrong CA the upstream cannot log in.
- **`ns_stat_get` defect**: every name starting `ns_` is dispatched to the service handler, which does
  not know `ns_stat_get` ("Unknown ns_* service tool"). The proxy refuses it and points to
  `system_stat_get`.
- NITRO errors come back as `{"error": "Error executing GET for '<res>': Nitro exception: errorcode=<n>, message=<m>"}`.
- **License and source**: no public repository found (github.com/netscaler, github.com/citrix, `gh
  search`); Docker Hub page has no license section. The Console MCP page states "Copyright (c) 2026.
  Cloud Software Group, Inc. All Rights Reserved. Confidential & Proprietary". NetClaw treats the image
  as proprietary: it is pulled by the operator, never redistributed, never modified.

## R3. Tech Preview handling

Pin the digest in `scripts/netscaler_mcp.py` (`IMAGE`); refuse tags (`NETSCALER_MCP_IMAGE` must contain
`@sha256:`); label every response and the docs "experimental until GA"; re-run the offline suite and the
lab on every digest change. The image is amd64-only; on Apple Silicon it runs under emulation
(verified with OrbStack/Rosetta).

## R4. NITRO account and command policy

NetScaler authorizes NITRO calls with the same command policies as the CLI. The built-in `read-only`
policy is documented as "read-only access to all show commands except show ns runningConfig, show ns
ns.conf, and the show commands for the NetScaler command group" plus `stat`; its regex as commonly
reported is `(^man.*)|(^show\s+(?!system)(?!ns ns.conf)(?!ns runningConfig).*)|(^stat.*)`. Gaps for
NetClaw: `show gslb runningConfig` and `show techsupport` remain allowed, and a single ALLOW policy can be
widened silently by another binding. NetClaw prints (`scripts/netscaler-mcp.sh policy`) a custom pair:
an ALLOW for `show` (minus system, ns.conf, runningConfig, gslb runningConfig, techsupport) and `stat`,
and an explicit DENY (shell, every configuration verb, the excluded shows) bound at a higher priority
(10 before 20). **Not validated on a real appliance** (no VPX/MPX available; CPX would not start, R6).
The operator must confirm with `show system user netclaw_ro` and a refused `add lb vserver` test, both
in docs/NETSCALER.md.

## R5. HA awareness

NITRO `hanode` (config): `id` (0 = this node), `ipaddress`, `state` (Primary, Secondary, ...),
`hastatus`, `hasync`, `hasyncfailurereason`, ...; `hanode` (stat): `hacurstatus`, `hacurstate`,
`hacurmasterstate`, `haerrsyncfailure`, ... (from the upstream `metadata.json`). The proxy reads
`hanode_get`, takes node id 0 as local, caches the role for 30 s for reads and re-reads it before any
write. Standalone exact field values were not observed on a real appliance.

## R6. NetScaler CPX as a lab target

`quay.io/netscaler/netscaler-cpx:14.1-73.30` (`sha256:a6dd380c...ee04`, linux/amd64 only; CPX Express is
free, 100 Mbps, applied by default to Quay pulls; `EULA=yes` required; NITRO on 9080/9443). Pulled and run
on this host (Apple Silicon, Docker 29.8.2 via OrbStack, amd64 emulated) three ways: `--cap-add NET_ADMIN`;
`--privileged`; `--privileged --shm-size 1g`, each with `--memory 2g`. Every run exited within about 60 s:
`nsrpc_shm_proc pid file not written properly` repeated, then `service[nsrpc_shm_proc] start failed with
return code 1`, `Exiting CPX`. Several CPX daemons (`cpx_init`, `nsrpc_shm_proc`, `pitboss`) are 32-bit
i386 binaries. Conclusion: CPX does not run on this arm64 host; the NITRO target in the lab is a mock.

## R7. Console (ADM) MCP

`io.github.citrix/netscaler-console-mcp-server` 1.0.3 (MCP Registry, active, 2026-04-02), image
`docker.io/netscaler/netscaler-console-mcp-server` (amd64), Streamable HTTP at `/mcp` (registry; the
Docker Hub notes say SSE), credentials `CC_ID`/`CLIENT_ID`/`CLIENT_SECRET` or a bearer token, 10 read-
oriented tools (instances, features, scores, usage stats, interfaces, CVE details/advisories, SSL
certificates, SSL vservers). Documented as an optional alternative backend for estates managed by
NetScaler Console; not registered by this spec (needs its own spec and proxy decision).

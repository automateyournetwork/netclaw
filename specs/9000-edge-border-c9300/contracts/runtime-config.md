# Contract: runtime configuration

**Environment** (names only; values come from the operator's `.env`, injected at activation, never baked in): `C9K_HOST`, `C9K_USERNAME`, `C9K_PASSWORD` (service access), `ANTHROPIC_API_KEY`, `NETCLAW_EDGE_MODEL=claude-sonnet-5-5`, `NETCLAW_EDGE_HOSTNAME=netclawoncatalyst.automateyournetwork.com`, `NETCLAW_EDGE_APP_IP`, `NETCLAW_EDGE_MODE=lab|production`, `SYSLOG_RETENTION_HOURS=24`, `NETCLAW_EDGE_SESSION_IDLE_MIN=15`.

**Ports (container)**: 8443/tcp HUD (TLS); 514/udp syslog; 162/udp SNMP traps; the Border's federation listener is not published until federation is enabled (Story 7). The MCP services bind loopback only.

**Volumes**: `/var/lib/netclaw` (events, GAIT, keys, certificates, audit, snapshot index) bound to the SSD data share; `/run/secrets/...` for injected material.

**Resource profile** (initial): cpu 3700 units, memory 1536 MB, vcpu 2. The pyATS Member: one job, `nice 10`, wall-clock default 300 s, memory ceiling 768 MB.

**Health**: `GET /healthz` (no auth, no device data) returns version, uptime, feed summary booleans.

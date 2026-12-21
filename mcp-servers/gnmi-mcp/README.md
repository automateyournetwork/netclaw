# gNMI Streaming Telemetry MCP Server

A FastMCP server providing gNMI (gRPC Network Management Interface) operations as MCP tools for NetClaw. Supports multi-vendor devices (Cisco IOS-XE, Cisco IOS-XR, Juniper, Arista, Nokia SR OS) through OpenConfig and vendor-native YANG models.

## Tools (10)

| # | Tool | Description | Safety |
|---|------|-------------|--------|
| 1 | `gnmi_get` | Retrieve device state/config via gNMI Get using YANG paths | Read-only |
| 2 | `gnmi_set` | Apply config changes via gNMI Set (ITSM-gated) | Write — requires ServiceNow CR |
| 3 | `gnmi_subscribe` | Create streaming telemetry subscription | Read-only |
| 4 | `gnmi_unsubscribe` | Cancel an active subscription | N/A |
| 5 | `gnmi_get_subscriptions` | List all active subscriptions | Read-only |
| 6 | `gnmi_get_subscription_updates` | Get latest updates from a subscription | Read-only |
| 7 | `gnmi_capabilities` | Retrieve YANG models and encodings from device | Read-only |
| 8 | `gnmi_browse_yang_paths` | Browse YANG paths under a module | Read-only |
| 9 | `gnmi_compare_with_cli` | Compare gNMI state vs CLI state (pyATS) | Read-only |
| 10 | `gnmi_list_targets` | List configured target devices | Read-only |

## Transport

**stdio** — FastMCP over standard input/output (JSON-RPC).

## Vendor Support

| Vendor | Default Port | Default Encoding | ON_CHANGE |
|--------|-------------|-------------------|-----------|
| Cisco IOS-XE (`cisco-iosxe`) | 9339 | JSON_IETF | Yes |
| Cisco IOS-XR | 57400 | JSON_IETF | Yes |
| Juniper | 32767 | JSON_IETF | Yes |
| Arista | 6030 | JSON | Yes |
| Nokia SR OS | 57400 | JSON_IETF | Yes |

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GNMI_TARGETS` | Yes | JSON array of target device definitions |
| `GNMI_TLS_CA_CERT` | No | Global CA certificate path |
| `GNMI_TLS_CLIENT_CERT` | No | Global client certificate (mTLS) |
| `GNMI_TLS_CLIENT_KEY` | No | Global client private key (mTLS) |
| `GNMI_TLS_SKIP_VERIFY` | No | Skip TLS verification (lab mode only) |
| `GNMI_DEFAULT_PORT` | No | Override default gNMI port |
| `GNMI_MAX_RESPONSE_SIZE` | No | Response truncation threshold in bytes (default 1MB) |
| `GNMI_MAX_SUBSCRIPTIONS` | No | Max concurrent subscriptions (default 50) |

**Set a CA file for every target.** Without `tls_ca_cert` or `GNMI_TLS_CA_CERT`, the client accepts the certificate that the device presents, so it cannot detect an impostor.

### GNMI_TARGETS Format

```json
[
  {
    "name": "router1",
    "host": "10.1.1.1",
    "port": 57400,
    "username": "admin",
    "password": "changeme",
    "vendor": "cisco-iosxr",
    "tls_ca_cert": "/certs/ca.pem"
  },
  {
    "name": "switch1",
    "host": "10.1.2.1",
    "port": 6030,
    "username": "admin",
    "password": "changeme",
    "vendor": "arista",
    "tls_skip_verify": true
  }
]
```

## Installation

```bash
cd mcp-servers/gnmi-mcp
pip install -r requirements.txt
```

## Usage

```bash
# Run directly (stdio transport)
python gnmi_mcp_server.py
```

## Docker stdio

Run these commands in this directory. Use Docker Compose with raw environment
file support. Create a private, mode-0600 environment file outside the build
context containing only the server's required settings. Put one literal
`KEY=value` per line. Use single-line JSON for `GNMI_TARGETS` without surrounding
shell quotes. Include only the required ServiceNow settings for authorized writes.
Docker administrators can inspect container environment values. Never supply
the full NetClaw environment or publish rendered Compose output.

```bash
docker build -t gnmi-mcp:local .
export GNMI_MCP_ENV_FILE="$HOME/.config/netclaw/gnmi.env"
docker compose --env-file /dev/null -f compose.yaml run --rm --no-deps -T gnmi
```

Use the last command as the MCP client's stdio command after building locally.
Set its working directory here and supply the file path in its environment.
The service runs with UID and GID 10001, no Linux capabilities, no privilege
escalation and a read-only root filesystem. Its home and temporary files are
ephemeral. Outbound device and ServiceNow connections remain available.

When migrating from `docker run`, rebuild the local image, remove any mounts
over `/app` and update certificate paths. For mTLS, mount only a dedicated
certificate directory read-only. Grant UID 10001 read access to the necessary
files without making private keys world-readable. For example, use a separate
Compose override and add `-f /path/to/override.yaml` after `-f compose.yaml`.

```yaml
services:
  gnmi:
    volumes:
      - /path/to/dedicated-certs:/certs:ro
```

Check MCP discovery and a permitted read before restoring traffic. If startup
fails, stop the new service and restore the previous trusted image and launch
configuration. Rotate any credentials that may have entered an older image.

## Security

- TLS is mandatory for all device connections
- mTLS is supported when client cert/key are provided
- `tls_skip_verify` is for lab environments only
- gNMI Set requires an approved ServiceNow Change Request (ITSM gate)
- Credentials are never logged or included in error messages
- All operations are logged to the GAIT audit trail

## Dependencies

- fastmcp (MCP framework)
- grpcio / grpcio-tools (gRPC transport)
- pygnmi (gNMI client)
- protobuf (protocol buffers)
- cryptography (TLS handling)
- pydantic (data models)

## Spec124 production authorization update

Production writes now require the exact ServiceNow CR to be approved and in Implement state. Missing or failed verification blocks writes. See [change-gate migration](../../docs/CHANGE-GATE-MIGRATION.md) for private configuration, preflight, backup and recovery. No ServiceNow record is created or approved automatically.

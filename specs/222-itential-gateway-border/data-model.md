# Data Model: NetClaw Border on Itential Gateway 5

No new database. All entities live in existing stores (gateway DB, `federation.db`, the Border audit/GAIT trail) or in small files on the persistent volume.

## NetClaw gateway image
- **Fields**: upstream gateway image reference and digest, NetClaw source version (git describe), OpenClaw version, Node version, Python version, build time.
- **Where**: OCI image labels (`org.netclaw.*`), echoed by `netclaw_gateway_init.py version`.
- **Rules**: The upstream reference is a build argument and is required. No site value (Platform address, cluster id, certificate, secret) is baked into the image.

## Provisioning record (`/var/lib/netclaw/provisioned.json`)
- **Fields**: `schema` (1), `provisioned_at`, `image_digest`, `border_id`, `risk_name`, `members[]` (`member_id`, `role_spec`), `border_mcp_port`, `hud_ui_port`, `cluster_id`.
- **States**: absent → provisioning → provisioned. Provisioning is idempotent: a partial run is detected by the missing record and resumed. Homes that already exist are verified, never recreated.
- **Rules**: Never contains secret values. Mode 0600.

## Border home (`/var/lib/netclaw/border`)
- Same layout as a 2.0 Border home: `.env`, `n2n/federation.db`, `n2n/keys/`, `netclaw-federation/daemon-api.env`, `netclaw-hud/local-access.json`, GAIT repo, OpenClaw state.
- **Role env** (same keys as `setup_risk.py:35-47`): `N2N_ROLE=border`, `N2N_RISK_NAME`, `N2N_IN2N_BIND=127.0.0.1`, `N2N_IN2N_PORT`, `BGP_LISTEN_HOST=0.0.0.0` (NCFED only), `BGP_API_PORT=8179`, `BGP_LISTEN_PORT=1179`, `NETCLAW_MESH_OPEN=false`, `N2N_RISK_MODE=testing`.

## Member home (`/var/lib/netclaw/members/<id>`)
- **Role env**: `N2N_ROLE=member`, `N2N_MEMBER_ID=<border>/<id>`, `N2N_MEMBER_ENV_FILE`, `N2N_BORDER_ENDPOINT=127.0.0.1:<iN2N port>`, `N2N_MEMBER_SCOPE`, `N2N_MEMBER_MODEL`, `BGP_LISTEN_HOST=127.0.0.1`.
- **Relationship**: enrolled to the Border with `transport_binding='loopback'`. It has no listener.
- **Initial members**: `netbox` (NetBox MCP scope, read-only) and `pyats` (pyATS scope, read-only; enabled once a testbed is mounted).

## Gateway cluster (Platform record)
- **Fields** (Platform-owned): `cluster_id`, `certificates[]`, `groups[]`, `enabled`, `readonly`, `connection_status`.
- **Rules**: Registration refuses an existing `cluster_id` (FR-007) and never edits other clusters.

## Border MCP service registration (gateway `mcp_servers`)
- **Fields**: `name: netclaw-border`, `transport: streamable-http`, `command: http://127.0.0.1:8766/mcp`, `headers.Authorization` (Bearer, from the generated token), `description`, `tags: [netclaw, border]`.
- **Rules**: Exactly one NetClaw entry per gateway. No member entries (FR-009).

## Gateway service
- **Fields**: name, type (`python-script` | `opentofu-plan` | `ansible-playbook`), decorator schema, repository (`netclaw-services`, `file:///opt/netclaw/gateway-services`), working directory, secret references, tags, `access: read|write`.
- **Rules**: `additionalProperties: false`. No top-level `secrets:` in `services.yaml`. Write services are disabled until the 2.1 approvals spec.

## Gateway secret
- **Fields**: name, encrypted value (gateway-owned).
- **Rules**: Created only through `iagctl` client mode or the provisioner. Referenced by name. Never exported to the repo.

## Platform call record (Border audit)
- **Fields**: `request_id`, `at`, `caller` (`itential-gateway:<cluster_id>`), `platform_ref` (job id or agent session id, optional), `tool`, `member` (if delegated), `decision` (allowed | denied + reason), `outcome` (ok | error + code), `duration_ms`.
- **Rules**: Append-only. Written for every call, including denied and failed ones (FR-011, SC-004). Arguments are redacted with the existing `redact()` rules.

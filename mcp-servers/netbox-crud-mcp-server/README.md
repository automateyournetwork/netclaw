# netbox-crud-mcp-server (vendored, NetBox member only)

Vendored from https://github.com/automateyournetwork/NetBox_MCP at the commit in `PIN` (Apache-2.0, `LICENSE` kept). The upstream
README (`README.upstream.md`) is stale; the code under `src/` is the truth and is unmodified.

**Never run it directly.** Upstream exposes 11 tools including delete/bulk and 119 object types (users, tokens, permissions,
webhooks) and has no read-only mode or dry run. NetClaw runs `guarded_server.py`, which serves only
`netbox_get_object`, `netbox_list_objects`, `netbox_create_object`, `netbox_update_object`, restricted by `guard_policy.py`:

| | allowed |
|---|---|
| read | `dcim.devices`, `dcim.interfaces`, `ipam.ip-addresses`; `core.object-changes` for one interface/IP by id (max 3 rows) |
| create | `dcim.interfaces` (device, name, type, enabled, description), `ipam.ip-addresses` (address, status, assigned_object_type/id) |
| update (PATCH only) | interface `enabled`, `description`; IP `status` |
| never | delete, bulk, create_available, type discovery, any other object type or field |

Env: `NETBOX_URL`, `NETBOX_TOKEN`, `VERIFY_SSL` (never on argv). Use a NetBox token scoped to the sync account: write permission on
`dcim.interface` and `ipam.ipaddress` only, view on `dcim.device`/`core.objectchange`, no delete permissions (NetBox object
permissions are the second fence if the guard ever had a bug). Runs only inside the NetBox member; the Border/Edge app never
imports or calls it. Used by `workspace/skills/netbox-sync` (plan-hash and old-value checks live there).

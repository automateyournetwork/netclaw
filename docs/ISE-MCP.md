# Cisco ISE MCP

NetClaw installs [ISE_MCP](https://github.com/automateyournetwork/ISE_MCP) and applies reviewed, hash-pinned patches for FastMCP 4.x and ISE 3.4 (specs 235 and 238). The patcher refuses to run on source it has not reviewed.

## Tools worth knowing

- List tools (ERS) return `id`, `name`, `description` and `link`. Pass an id to **`ers_get_by_id`** with `resource` (for example `networkdevice`, `endpoint`, `sgt`) to read the full object, such as a network device's IP and groups. It is read-only, limited to the ERS resources the server already lists, and validates the id.
- `system_certificates`, `node_interfaces` and `profiles` are per node. Pass `query_params={"hostname": "<node>"}`, or omit it to query every node.
- `ISE_VERIFY_SSL` is `true`, `false` or the path of a CA bundle (case is kept).

## ISE accounts and admin groups

| API family | Examples | Needs |
|---|---|---|
| ERS and OpenAPI reads | list tools, `ers_get_by_id`, deployment, certificates | An ERS Operator admin account is enough for reads |
| MnT (Monitoring) | `version`, `*_session_count`, `failure_reasons` | The *MnT Admin* group, which grants full Monitoring REST access, so a strictly read-only deployment may choose not to use these tools |

## Endpoints removed

`telemetry_transport_gateway_settings` (Transport Gateway is gone from ISE 3.4) and `trustsec_sgacl_nbar_apps` (404 on 3.4) are not registered. Older ISE versions that still serve NBAR apps lose that tool; the reviewed patch does not gate by version.

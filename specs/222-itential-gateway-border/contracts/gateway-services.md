# Contract: NetClaw gateway services

The gateway pulls these from the image's local git repository `file:///opt/netclaw/gateway-services`. Each service has a decorator with `additionalProperties: false`. Results come back in the gateway's JSON-RPC envelope (`result.stdout` for Python and Ansible, `result.state_file.outputs` for OpenTofu).

## `netclaw-netbox-query` (python-script, read)

- **Params**: `object` ∈ {status, devices, sites, prefixes, ip_addresses, vlans, interfaces} (default status), `site?`, `name?`, `limit?` (string, ≤ 200).
- **Secrets**: `netclaw-netbox-url` → `NETBOX_URL`, `netclaw-netbox-token` → `NETBOX_TOKEN`.
- **stdout**: `{"success": true, "object", "count", "results": [{id, name, status, site}]}`, or `{"success": false, "error"}`.

## `netclaw-netbox-tofu-sites` (opentofu-plan, read)

- **Params**: `action` = `apply` (required by the gateway at run time; data sources only, so nothing is created).
- **Secrets**: same two, as `TF_VAR_netbox_url` and `TF_VAR_netbox_token`.
- **Outputs**: `site_count` (number), `site_names` (list of strings).

## `netclaw-device-show` (ansible-playbook, read)

- **Params**: `device_ip`, `network_os` ∈ {cisco.ios.ios, cisco.iosxr.iosxr, cisco.nxos.nxos}, `commands` (array of strings, each must start with `show `).
- **Secrets**: `netclaw-lab-username` → `DEVICE_USERNAME`, `netclaw-lab-password` → `DEVICE_PASSWORD`.
- **stdout**: the `ansible.posix.json` playbook result, with per-command output under the debug task.
- **Guard**: the playbook fails before connecting if any command does not start with `show `.

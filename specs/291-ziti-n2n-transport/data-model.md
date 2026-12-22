# Data Model

No new database or table.

- **Registry entry** (schema 2, spec 168): `transport` gains `ziti`. A `ziti` entry names its OpenZiti service in
  `address_ref` (letters, digits, `_` and `-`) and has no `routing_host`, `routing_port`, `bind_host` or `bind_port`.
  Two `ziti` entries with the same `address_ref` are refused. All other fields keep their spec 168 meaning. See
  [contracts/registry.md](contracts/registry.md).
- **Identity file**: `<home>/n2n/ziti/<jwt name>.json`, mode 0600 in a 0700 directory, written by
  `netclaw peering ziti enroll`. Holds a private key; never overwritten, never printed. The daemon refuses it unless
  it is owner-only (0600). One identity per claw process, named by `N2N_ZITI_IDENTITY`.
- **Settings**: `N2N_ZITI_IDENTITY`, `N2N_IN2N_ZITI_SERVICE`, `N2N_IN2N_TLS_NAME`, `N2N_MESH_ZITI_SERVICE`, and the
  `ziti://<service>` form of `N2N_BORDER_ENDPOINT`. See [contracts/settings.md](contracts/settings.md).
- **Caller name**: a connection accepted on an OpenZiti service reports the peer name
  `('ziti-identity:<identity name>', 0)`. The BGP speaker matches a passive OpenZiti peer by that name.

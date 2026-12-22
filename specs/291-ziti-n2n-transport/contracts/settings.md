# Settings and CLI Contract

## Settings

| Setting | Claw | Effect |
|---|---|---|
| `N2N_ZITI_IDENTITY` | any claw that uses OpenZiti | absolute path of the enrolled identity; one per process. With any OpenZiti setting and no `BGP_LISTEN_HOST`, the mesh opens no TCP listener (FR-018) |
| `N2N_IN2N_ZITI_SERVICE` | classic Border | iN2N listener binds this service; exclusive with `N2N_IN2N_PORT` |
| `N2N_BORDER_ENDPOINT=ziti://<service>` | classic member | dials the Border's service; opens no listener |
| `N2N_IN2N_TLS_NAME` | classic member on `ziti://` | the Border certificate name; required |
| `N2N_MESH_ZITI_SERVICE` | Border | BGP, NCFED and NCTUN listener binds this service instead of TCP 1179 |
| `NETCLAW_BGP_PEERS` `"ip": "ziti://<service>"` | Border | dial peer over OpenZiti |
| `NETCLAW_BGP_PEERS` `"ziti_identity": "<name>"` | Border | passive peer matched by OpenZiti identity name |
| `/n2n/connect` `"host": "ziti://<service>"` | Border | dial with no port; a bad service name returns 400 |

A missing package, identity or OpenZiti access fails with `ZitiUnavailable` (a `ConnectionError`), so a member reports
`connection_unavailable`. A TCP-MD5 key on an OpenZiti peer stops startup.

## CLI

| Command | Effect | Exit |
|---|---|---|
| `netclaw peering ziti enroll <jwt> [--home H]` | writes `<home>/n2n/ziti/<jwt name>.json`, 0600 in 0700; refuses to overwrite | 0; 1 refused |
| `netclaw peering ziti status [--home H]` | lists enrolled identities and the OpenZiti settings | 0 |
| `netclaw peering transport init [--file CERT]` | creates the installation identity (and, on a Border, the risk CA); prints the registry values (FR-022) | 0; 1 missing setting |
| `netclaw env set NAME=VALUE ...` | replaces each named line in the settings file, `0600`; writes nothing if any pair is bad | 0; 1 refused |
| `migrate-in2n-transport.py --ziti-service S --cert C --key K [--apply]` | writes `N2N_IN2N_ZITI_SERVICE`, removes `N2N_IN2N_PORT` | 0; non-zero refused |
| `migrate-in2n-transport.py --ziti-identity F [--apply]` | writes `N2N_ZITI_IDENTITY`; `F` must exist | 0; non-zero refused |

The migrate script is a dry run without `--apply`.

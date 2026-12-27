# Feature Specification: N2N over OpenZiti, the Border opens no TCP port

**Feature Branch**: `291-ziti-n2n-transport`
**Created**: 2026-12-14. Revised 2026-12-21: the daemon embeds the OpenZiti SDK; no tunneler.
**Status**: Implemented, in review. Live-tested on `ziti edge quickstart` (Linux x86_64); not tested with the
installer, on macOS or on WSL2 (see [verification.md](verification.md))
**Input**: Distributed members and eN2N peers must reach the Border, so today the Border opens TCP ports (11790,
11791, 1179) or uses ngrok. With the OpenZiti Python SDK the NetClaw daemon binds an OpenZiti service by name and
dials peers through it. The Border opens no TCP listener for N2N, and no tunneler or OpenZiti config is needed.
User guide: [docs/N2N-OVER-OPENZITI.md](../../docs/N2N-OVER-OPENZITI.md).

## Clarifications

- Q: Does OpenZiti replace any NetClaw trust check? -> A: No. TLS name, CA, pinned application trust, exporter
  binding, enrollment tokens and consent run unchanged on top of the OpenZiti socket. Offline tests rerun the
  existing adversarial suites through the OpenZiti code path.
- Q: New dependency? -> A: `openziti` (PyPI, Apache-2.0) is optional and imported only when a setting or entry uses
  OpenZiti. It is pinned to 1.7.1 in `mcp-servers/protocol-mcp/requirements-ziti.txt`, which nothing installs by
  default.
- Q: How many identities per process? -> A: One, from `N2N_ZITI_IDENTITY`. ziti-sdk-py 1.7.1 aborts (double free)
  when a process binds a service with one identity and dials it with another.
- Q: Tunnelers (intercept, host.v1, proxy.v1 configs)? -> A: Not used. Users run plain `ziti edge create identity`,
  `service` and `service-policy` commands; NetClaw binds and dials by service name.
- Q: How is an OpenZiti BGP peer matched, with no source IP? -> A: By the caller's OpenZiti identity name. The
  dialing SDK sets that name and the hosting SDK does not verify it, so it selects a configured peer and does not
  authenticate one. Access control is the Dial policy: every identity with Dial on a service is equally trusted at
  the transport layer. NCFED keys, TLS and consent still run on top (research R5).
- Q: Protected (native, spec 172) enrollment over OpenZiti? -> A: Out of scope. It stays `direct_tcp` only and is
  not tested over OpenZiti.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Classic Border and members, no open port (Priority: P1)

A classic `netclaw risk` Border sets `N2N_IN2N_ZITI_SERVICE` and `N2N_ZITI_IDENTITY`; a member sets
`N2N_BORDER_ENDPOINT=ziti://<service>`, `N2N_IN2N_TLS_NAME` and `N2N_ZITI_IDENTITY`.

**Independent Test**: live, on `ziti edge quickstart`, with the commands in the user guide section 3: the member
enrolls and is live; `ss -ltn` shows no iN2N listener on the Border.

### User Story 2 - Registry Border and members, no open port (Priority: P1)

Schema-2 `transport: ziti` entries name the service in `address_ref` and carry no routing or bind fields.

**Independent Test**: live, with the commands in the user guide section 4: `netclaw peering transport start`
starts the daemon; export, import and member enrollment work; no iN2N or eN2N listener on the Border.

### User Story 3 - Classic eN2N between Borders, no open mesh port (Priority: P2)

Border A sets `N2N_MESH_ZITI_SERVICE`; its BGP speaker binds that service instead of port 1179. Border B dials it
with `/n2n/connect` and `"host": "ziti://<service>"`.

**Independent Test**: live, with the commands in the user guide section 5: A and B federate; A has no 1179 listener.

### User Story 4 - Nothing changes for everyone else (Priority: P1)

**Independent Test**: the existing N2N transport suites pass unchanged (one label expectation updated, FR-005).

### Edge Cases

- `N2N_IN2N_ZITI_SERVICE` with `N2N_IN2N_PORT` or with `N2N_ENDPOINT_REGISTRY`: the daemon does not start (FR-009).
- The service bind fails (no Bind policy, no such service): the daemon does not start; no silent TCP fallback
  (FR-009, FR-014).
- No edge router online: the bind succeeds and the daemon starts; peers cannot connect until a router is online.
- A caller identity name outside `[A-Za-z0-9._@-]{1,128}`: the connection is closed (FR-019).
- An identity file that group or others can read: `ZitiUnavailable` (FR-020).
- `N2N_ZITI_IDENTITY` missing, relative or not a file, or `openziti` not installed: `ZitiUnavailable`, and a member
  reports `connection_unavailable` (FR-007).
- An identity with no Dial policy dials the service: OpenZiti refuses with `service not available`; the Border sees
  no connection.
- A classic member on `ziti://` without `N2N_IN2N_TLS_NAME`: the member refuses to start (FR-010).
- A TCP-MD5 key on an OpenZiti BGP peer: startup stops with a message naming OpenZiti (FR-016).
- Two identities in one process: not supported; ziti-sdk-py 1.7.1 aborts (research R3).

## Requirements *(mandatory)*

- **FR-001**: Schema-2 `transport` accepts `ziti` alongside `direct_tcp` and `ngrok_tcp`.
- **FR-002**: A `ziti` entry names its OpenZiti service in `address_ref` (letters, digits, `_` and `-`) and omits
  `routing_host`, `routing_port`, `bind_host` and `bind_port`. Listen entries bind the service; dial entries dial
  it. Two `ziti` entries with the same `address_ref` are refused, as two TCP entries with the same routing address
  are.
- **FR-003**: `exporter_tls.open_connection` and `start_server` accept a pre-connected or listening `sock=`; TLS
  logic is unchanged.
- **FR-004**: The member's strict dial (`dial_border`), the eN2N dial (`open_channel`) and the Border's iN2N and eN2N
  listeners (`bgp-daemon-v2.py _start_in2n`) use OpenZiti sockets when the entry's transport is `ziti`.
- **FR-005**: Peer transport label: `ngrok` only for `ngrok_tcp`, otherwise `other`.
- **FR-006**: Listener readiness treats a change of `address_ref` as a rebind for `ziti` entries (it names the bound
  service); for other transports it stays an address-only change.
- **FR-007**: A missing, relative or non-existent `N2N_ZITI_IDENTITY`, a missing `openziti` package, an identity that
  does not load or an OpenZiti connect or bind error fails with `ZitiUnavailable` (a `ConnectionError`) naming the
  cause, so a member reports `connection_unavailable`, never `tls_identity_refused`.
- **FR-008**: Blocking SDK calls (identity load, bind, dial) run in a worker thread, never on the event loop. A dial
  that the identity cannot make (no Dial policy, no such service) raises `ZitiUnavailable`. Otherwise the dial can
  return before the far end is reached, so a service with no terminator or an offline router shows up on the first
  read. Each OpenZiti dial path bounds that read: the TLS handshake (iN2N, 10 s or 30 s), the NCFED and NCTUN replies
  (10 s) and the BGP hold timer.
- **FR-009**: Classic Border: `N2N_IN2N_ZITI_SERVICE` binds the iN2N listener to that service, with the TLS
  certificate from `N2N_IN2N_TLS_CERT`/`N2N_IN2N_TLS_KEY`. It and `N2N_IN2N_PORT` are mutually exclusive, and it
  does not apply with `N2N_ENDPOINT_REGISTRY`. With a conflict, or with the bind failing, the daemon exits with
  status 2.
- **FR-010**: Classic member: `N2N_BORDER_ENDPOINT=ziti://<service>` dials that service and opens no listener. The
  TLS server name comes from `N2N_IN2N_TLS_NAME`; without it the member refuses to start.
- **FR-011**: `scripts/migrate-in2n-transport.py` gains `--ziti-service` (writes `N2N_IN2N_ZITI_SERVICE`, removes
  `N2N_IN2N_PORT`, requires `--cert` and `--key`) and `--ziti-identity` (writes `N2N_ZITI_IDENTITY`; must be an
  existing file). Dry run unless `--apply`.
- **FR-012**: `netclaw peering ziti enroll <jwt> [--home H]` enrolls the identity and writes
  `<home>/n2n/ziti/<jwt name>.json` mode 0600 in a 0700 directory, refusing to overwrite; it never prints the
  identity. `netclaw peering ziti status` lists enrolled identities and the OpenZiti settings.
- **FR-013**: `netclaw peering transport start|stop|restart` runs the federation daemon for a registry whose entries
  are all `ziti`, as for `direct_tcp`. `netclaw peering transport endpoint` prints `ziti://<service>`.
- **FR-014**: eN2N mesh: `N2N_MESH_ZITI_SERVICE` binds the BGP speaker's mesh listener (BGP, NCFED and NCTUN) to that
  service instead of TCP 1179, and the default advertised mesh endpoint is `ziti://<service>`. A bind failure stops
  the speaker from starting.
- **FR-015**: `/n2n/connect` accepts `"host": "ziti://<service>"` with no port; a malformed service name returns 400.
  `NETCLAW_BGP_PEERS` accepts `"ip": "ziti://<service>"` (dial) and `"ziti_identity": "<name>"` (passive). A passive
  OpenZiti peer is matched by the caller's OpenZiti identity name, not by IP. That name is not verified (see
  Clarifications).
- **FR-016**: A TCP-MD5 key on an OpenZiti peer is refused at startup with a message naming OpenZiti.
- **FR-017**: NCTUN tunnels to a `ziti://<service>` endpoint dial that service.
- **FR-018**: A claw that uses OpenZiti (`N2N_ZITI_IDENTITY`, `N2N_IN2N_ZITI_SERVICE` or `N2N_MESH_ZITI_SERVICE`
  set) and has no `BGP_LISTEN_HOST` opens no TCP mesh listener, on any address. It dials out only, or accepts on
  `N2N_MESH_ZITI_SERVICE` (FR-014). An explicit `BGP_LISTEN_HOST` still wins. The daemon logs a warning when it
  applies this default without a mesh service, and `migrate-in2n-transport.py --ziti-service` prints a note.
- **FR-019**: An accepted OpenZiti connection whose caller identity name does not match `[A-Za-z0-9._@-]{1,128}` is
  closed before NetClaw sees it, so a name cannot forge log lines or session keys.
- **FR-020**: `N2N_ZITI_IDENTITY` must be owned by the daemon user and not readable by group or others.
- **FR-021**: `netclaw peering ziti enroll` creates the directory and the identity file before it spends the JWT,
  and removes the file if enrollment fails.
- **FR-022**: `netclaw peering transport init [--file <cert>]` creates the installation identity and, on a Border,
  the risk CA, and prints the values a first registry needs: `installationId`, the `in2n` application identity and
  trust, and the `en2n` application identity and, with `--file`, the certificate's key pin. It is safe to run again,
  and on a Border it names a missing `N2N_RISK_NAME`, `NETCLAW_LOCAL_AS` or `NETCLAW_ROUTER_ID`.
- **FR-023**: `netclaw env set NAME=VALUE ...` replaces every line with that name in the claw's settings file and
  keeps it `0600`. It checks every pair before it writes any. The guide uses it instead of appending to `.env`.
- **FR-024**: `netclaw peering transport` and `netclaw peering ziti` run under the installer's recorded n2n Python,
  which holds `openziti`. `federation-control.py start` reports a daemon as started only after its OpenZiti binds
  have succeeded, so a claw that then exits is not reported as running.

## Success Criteria

- **SC-001**: In each setup (classic, registry, classic eN2N), `ss -ltnp` on the Border shows no TCP listener for
  the N2N services that use OpenZiti, and members show no listener.
- **SC-002**: A member enrolls and is active, and two Borders federate, using only outbound connections.
- **SC-003**: An identity without a Dial policy reaches no N2N service on the Border.
- **SC-004**: The existing N2N transport, TLS and protected enrollment suites pass, with one label expectation
  updated (FR-005).

## Out of scope / open for review

- Protected (native, spec 172) enrollment over OpenZiti.
- zrok (a later change).
- Status and HUD wording for OpenZiti listeners.
- Installer support for `requirements-ziti.txt`.
- Multiple identities per process (blocked upstream).
- A verified caller identity name. OpenZiti routers stamp an authenticated dialer name, but ziti-sdk-py 1.7.1 does
  not expose it.
- `ziti://` mesh endpoints in mesh endpoint discovery (`NETCLAW_MESH_OPEN`) and on claws without this change.

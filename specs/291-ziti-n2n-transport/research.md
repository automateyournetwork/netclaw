# Research: spec 291

## R1. SDK surface

`openziti.load(path, timeout)` returns a context; `ctx.bind(service)` returns a socket-like object that supports
`listen()`, `setblocking(False)` and works with `asyncio.start_server(sock=...)`. `ctx.connect(service)` dials a service
by name, so no intercept address or config is needed. Both produce real file descriptors, so asyncio and `ssl` work
unchanged (probe scripts, live runs).

## R2. Where the code hooks in

Strict N2N opens or accepts transport sockets in `service.dial_border`, `service.open_channel` and the two registry
listeners in `bgp-daemon-v2.py _start_in2n`. Classic iN2N adds the classic listener and `internal_security`'s dial;
the eN2N mesh adds the BGP speaker's listener (`agent.py`), `transport_security.open_connection` and NCTUN
(`tunnel.py`). Each gains an OpenZiti branch; everything after the socket (TLS, exporter binding, admission,
consent) is shared.

## R3. One identity per process

ziti-sdk-py 1.7.1 (C SDK 1.18.3) aborts with `free(): double free` when a process binds service S with identity B
and dials S with identity A (8/8 runs). Dial-only with two identities, or bind S and dial T, works. So a NetClaw
process loads exactly one identity; the Border's identity needs Bind on its own services and Dial on peers'.

## R4. Why not tunnelers?

Tunnelers need intercept, host and proxy configs, a separate process on every host, and a loopback TCP listener on
the Border. A `ziti tunnel proxy` without its `proxy.v1` config listens on `0.0.0.0` and lends the member's identity
to anyone who reaches that port. The SDK path removes the listener and the extra process, and the user's OpenZiti
setup shrinks to identities, services and two policies. It costs an optional native dependency (the wheel bundles
the C SDK).

## R5. Who is calling?

An OpenZiti caller has no useful source address. `zitilib.accept` returns `(fd, (caller_identity_name, 0))`. The bound
socket rewrites that to `('ziti-identity:<name>', 0)`, and asyncio keeps it as the connection's peer name. The BGP
speaker matches a passive OpenZiti peer by that name (`ziti-identity:<name>`).

The name is not authenticated. The dialing SDK sets it (`CallerIdHeader`), the edge router passes it on unchanged,
and C SDK 1.18.3 on the hosting side reads only that header. A live test confirmed that an identity with Dial on the
service can use another identity's name. Routers from OpenZiti 2.0 also stamp an authenticated `DialerIdentityName`,
which this SDK does not read. So the Dial policy is the access control, and the name only selects a configured peer.
The bound socket closes a connection whose name is outside `[A-Za-z0-9._@-]{1,128}` (FR-019). NetClaw's own TLS,
NCFED keys and consent still run after it.

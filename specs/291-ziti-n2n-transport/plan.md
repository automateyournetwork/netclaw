# Implementation Plan: spec 291 N2N over OpenZiti

**Branch**: `291-ziti-n2n-transport` | **Spec**: [spec.md](spec.md) | **Research**: [research.md](research.md)

## Summary

The federation daemon embeds the optional OpenZiti Python SDK. A Border binds an OpenZiti service by name instead of
opening a TCP listener, and members and peers dial that service by name. This covers the classic Border, the schema-2
registry Border (`transport: ziti`) and the classic eN2N mesh port. Everything after the socket (NetClaw TLS, pinned
trust, exporter binding, admission, consent) is the existing code.

## Technical context

- Python 3.10+ (contract tests on the 3.12 venv), Bash for `scripts/netclaw`.
- New optional dependency: `openziti==1.7.1` (PyPI, Apache-2.0) in `mcp-servers/protocol-mcp/requirements-ziti.txt`.
  Imported only when a setting or registry entry uses OpenZiti. Nothing installs it by default.
- Storage: no new store. Enrolled identities are files under `~/.openclaw/n2n/ziti/`; the registry gains one
  `transport` value. See [data-model.md](data-model.md).
- Tests: `pytest`, offline, with fake SDK sockets and a stub `openziti` module that runs the real wrapper. The stub
  cannot show the real SDK's caller name, connect timing or bind errors, so `labs/openziti/test_ziti_live.py` covers
  those against `ziti edge quickstart` (opt-in).

## Constitution check

- IX: off unless an OpenZiti setting or entry is present. OpenZiti only gates reachability; NetClaw's TLS, pinning,
  exporter binding, enrollment tokens and consent still run. A claw that uses OpenZiti opens no TCP mesh
  listener unless `BGP_LISTEN_HOST` is set (FR-018). TCP-MD5 is refused on OpenZiti peers (FR-016).
- XI: `README.md` (short section and guide link), `.env.example` (the four new variables), `docs/N2N-OVER-OPENZITI.md`,
  lab, tests. Not applicable: `scripts/lib/catalog.sh` and `install-steps.sh` (no new component; installer support
  for `requirements-ziti.txt` is open for maintainer review, T014), `ui/netclaw-visual/` (no new integration node;
  status wording is open for review), `SOUL.md`, `TOOLS.md` and skills (no tool or skill changes),
  `config/openclaw.json` (no MCP server registration).
- XIII: an enrolled identity holds a private key. It is written 0600 in a 0700 directory and is never printed.
- XV: existing settings and registries behave as before; the existing N2N transport suites pass, with one label
  expectation updated (FR-005).
- XVI: this spec set.

## Files

| File | Change |
|---|---|
| `mcp-servers/protocol-mcp/bgp/federation/ziti_transport.py` | identity loading, `connect_socket`, `open_connection`, `bind_socket`, `start_server` by service name (lazy `openziti` import); accepted sockets carry the caller's identity name |
| `bgp/federation/endpoint_registry.py` | `TRANSPORTS += {'ziti'}`; ziti entries without routing/bind fields; `route(entry)`; uniqueness by `address_ref` |
| `bgp/federation/exporter_tls.py` | `sock=` on `open_connection` / `start_server` |
| `bgp/federation/service.py` | ziti dial in `dial_border` and `open_channel`; transport label; readiness `stable()` |
| `bgp/federation/internal_security.py` | classic `ziti://` member dial takes its TLS name from `N2N_IN2N_TLS_NAME` |
| `bgp/transport_security.py`, `bgp/tunnel.py` | `ziti://` dials for the mesh and NCTUN; MD5 refused |
| `bgp/agent.py` | mesh listener binds `ziti_service`; MD5 refused on OpenZiti peers |
| `bgp-daemon-v2.py` | `N2N_IN2N_ZITI_SERVICE` (also drops the default TCP mesh listener), `N2N_MESH_ZITI_SERVICE`, `NETCLAW_BGP_PEERS` OpenZiti forms, `/n2n/connect` `ziti://` host; registry listeners bind `address_ref` |
| `scripts/ziti-peering.py` (new), `scripts/netclaw` | `netclaw peering ziti enroll|status` |
| `scripts/migrate-in2n-transport.py` | `--ziti-service`, `--ziti-identity` |
| `scripts/in2n-member.py`, `scripts/ngrok-control.py` | `ziti://` endpoints; daemon lifecycle for ziti registries |
| `mcp-servers/protocol-mcp/requirements-ziti.txt` | optional: `openziti==1.7.1` |
| `tests/n2n/test_ziti_transport_291.py` | offline tests (fake SDK sockets; a stub `openziti` module runs the real wrapper) |
| `labs/openziti/test_ziti_live.py` | opt-in live tests against a real OpenZiti network (skip unless `NETCLAW_ZITI_LAB=1`) |
| `tests/n2n/test_ngrok_transport_168.py` | label expectation follows FR-005; helpers take `ziti=` |
| `labs/openziti/setup.sh`, `README.md`, `docs/N2N-OVER-OPENZITI.md` | lab entities from the user guide, live lab, guide |
| `docs/N2N-OPENZITI-BEFORE-AFTER.md` | before and after steps per setup |
| `README.md`, `.env.example` | guide link; new variables |

## Release

Feature: minor bump at merge, coordinated with maintainers; not in this draft.

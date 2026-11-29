# Upgrade pyATS to stateless HTTP

NetClaw pins pyATS MCP revision `727ff7d81a0deec9e6627ccc252cafae0aa2122d`,
including HTTP bearer authentication, native process pCalls, Tasks and dynamic testbeds. This revision requires MCP SDK 2.x and
supports Streamable HTTP rather than direct STDIO. Install its dependencies in a
separate environment so other MCP 1.x integrations keep working.

## Install and migrate

The staged installer defaults to Python 3.12 via uv. Use `PYATS_PYTHON` only to
select another interpreter supported by the pinned pyATS package for your platform.
An unsupported wheel/interpreter fails installation; there is no unbounded package
fallback. macOS and Linux are supported host targets; use Linux inside WSL2 on
Windows. Native Windows is not a full pyATS host.

```bash
./scripts/install.sh --add pyats
python3 scripts/migrate-pyats-http.py --env-file ~/.openclaw/.env \
  --upstream ~/.openclaw/pyats-venv/upstream/pyats_mcp_server.py
python3 scripts/migrate-pyats-http.py --env-file ~/.openclaw/.env \
  --upstream ~/.openclaw/pyats-venv/upstream/pyats_mcp_server.py --apply
```

The installer writes the new runtime variables. The explicit migration command is
for existing/custom environment files: preview first, then apply. It preserves
unrelated settings and `PYATS_TESTBED_PATH`, creates a mode-0600
`.env.pre-pyats-managed` recovery file (preserving earlier `.pre-pyats-http` backups) before changes, and is safe to repeat when
already migrated. Reload the runtime environment after changes. For Hermes,
supply its environment path and `--venv ~/.hermes/pyats-venv`.

Restart existing pyATS clients and foreground sessions after upgrading so they
load the new source. A listener started separately from NetClaw has its own
lifecycle and must be upgraded and restarted separately.

The three settings are `PYATS_MCP_SCRIPT` (NetClaw bridge),
`PYATS_UPSTREAM_SCRIPT` (upstream server), and `PYATS_VENV` (dedicated environment).
The bridge expands no shell commands. Prefer absolute paths in environment files.

Existing static-mode skill calls keep this form. Dynamic mode requires a persistent
MCP process or the bounded preview helper described in [Dynamic testbeds](DYNAMIC-TESTBEDS.md):

```bash
MCP_CALL_TIMEOUT=120 python3 "$MCP_CALL" "python3 -u $PYATS_MCP_SCRIPT" \
  pyats_pcall_show_command \
  '{"device_names":["R1","R2"],"command":"show version"}'
```

Use device names discovered through `pyats_list_devices`. This is a native
`pyats.async_.pcall`, distinct from threaded `pyats_run_show_command_multi`.
Check each device's status and aggregate failure counts.

## Runtime lifecycle

Start NetClaw through `scripts/pyats-stdio.py`. The bridge binds its HTTP server
to `127.0.0.1` on a temporary port and generates a fresh bearer token for each
server process. Every HTTP request requires that token. The bridge supplies it
automatically, including when reconnecting through a private session descriptor.
The managed helper requires the bridge's credential and ignores standalone host
and token settings. The bridge bypasses HTTP proxies and stops its child on exit.

Stateless HTTP does not eliminate server caches or snapshot state. A single
bridge session can handle multiple requests, but separate one-shot invocations
have separate process state. Export baselines explicitly; never assume a previous
process's in-memory snapshot still exists. All device configuration changes still
require the baseline, approved change, and verification workflow.

For persistent clients, keep the owned `scripts/pyats-stdio.py` process alive across
calls. It launches `scripts/pyats-managed.py` around the pinned upstream and adds
the managed composition/lifecycle checks. Direct unmodified upstream HTTP launch
does not provide those checks and is not a managed dynamic deployment. The owned
HTTP endpoint remains on loopback. Keep it off untrusted networks. A client with
access to the tools can act on devices using the testbed credentials.

If you run the pinned upstream executable separately, its default is
`127.0.0.1:8080`. Set `PYATS_MCP_HTTP_TOKEN` to a secret bearer token for
authenticated access. A non-loopback bind requires it. Remote clients must use
HTTPS through a TLS-terminating proxy or a trusted encrypted tunnel. For the
standalone upstream Docker image, pass the token at runtime and publish the
port on host loopback with `-p 127.0.0.1:8080:8080`.

## Recovery

```bash
python3 scripts/migrate-pyats-http.py --env-file ~/.openclaw/.env --restore \
  --upstream ~/.openclaw/pyats-venv/upstream/pyats_mcp_server.py
python3 scripts/migrate-pyats-http.py --env-file ~/.openclaw/.env --restore --apply \
  --upstream ~/.openclaw/pyats-venv/upstream/pyats_mcp_server.py
python3 scripts/setup-pyats-runtime.py --restore
```

Restoring the environment alone does not turn an HTTP-only upstream into a STDIO
server. To return to the old runtime, also restore your recorded previous clone
revision and its compatible isolated Python environment. Keep both until you have
verified the new inventory and read-only commands. Do not reinstall older packages
into the shared environment. The migration does not modify the testbed or devices.

Managed generations retain the previous runtime at `pyats-venv.previous` and
leave legacy source clones intact. See [preservation and recovery details](AUDIT124-MIGRATIONS.md).

## Static or dynamic pyATS inventory (Spec160)

Select pyATS, then choose **Testbed mode & sources** in the VS Code setup wizard
or static/dynamic in the terminal plan. Existing-runtime `scripts/setup.sh --testbed-only`
configures the selected home. Dynamic mode stores selected sources privately and
creates no dummy YAML; setup performs no inventory fetch or device operation.
Source service credentials and device login references remain separate.

The managed MCP requires scoped, complete, fresh records, then actual schema and
credential validation before explicit activation. Inventory belongs to one MCP
process; separate one-shot calls do not share it. Use a persistent client or the
bounded session helper. The HUD static editor and collector grants are separate.
Readiness reports source access, candidate, activation and execution independently.
See [Dynamic testbeds](DYNAMIC-TESTBEDS.md) for all source contracts, unavailable
reader gaps, restart behavior and feasible qualification. Existing runtimes require
an explicit reviewed component upgrade; source selection alone does not install it.

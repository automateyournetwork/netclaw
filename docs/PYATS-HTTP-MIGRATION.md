# Upgrade pyATS to stateless HTTP

NetClaw pins pyATS MCP revision `35c2fbbe58835133cc71aa203d1ffc25b71e544e`,
including HTTP bearer authentication, native process pCalls, Tasks and dynamic testbeds. This revision requires MCP SDK 2.x and
supports Streamable HTTP rather than direct STDIO. Install its dependencies in a
separate environment so other MCP 1.x integrations keep working.

This revision moves the managed runtime from pyATS and Genie 25.2 to 26.9. Check any
automation that depends on exact parser output before upgrading. The separately locked
protected adapter stays on 25.2 and refuses other versions, so do not point it at this
runtime. A reachability profile that uses `managed-pyats` needs the rebuilt runtime,
because it checks the installed revision.

## Install and migrate

The staged installer defaults to Python 3.12 via uv. Use `PYATS_PYTHON` only to
select another interpreter supported by the pinned pyATS package for your platform.
An unsupported wheel/interpreter fails installation; there is no unbounded package
fallback. macOS and Linux are supported host targets; use Linux inside WSL2 on
Windows. Native Windows is not a full pyATS host.

```bash
./scripts/install.sh --add pyats
python3 scripts/migrations/migrate-pyats-http.py --env-file ~/.openclaw/.env \
  --upstream ~/.openclaw/pyats-venv/upstream/pyats_mcp_server.py
python3 scripts/migrations/migrate-pyats-http.py --env-file ~/.openclaw/.env \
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
python3 scripts/migrations/migrate-pyats-http.py --env-file ~/.openclaw/.env --restore \
  --upstream ~/.openclaw/pyats-venv/upstream/pyats_mcp_server.py
python3 scripts/migrations/migrate-pyats-http.py --env-file ~/.openclaw/.env --restore --apply \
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

## Collection controls

The [reviewed upstream implementation](https://github.com/automateyournetwork/pyATS_MCP/pull/23) parses a response already in memory. A parser failure can return cleaned text and `parse_error`. An execution failure remains an error. Never repeat an uncertain read to obtain a different representation.

Start with one isolated, approved static testbed. Confirm application and host-key policy before any real read. The following optional settings in the selected runtime apply at process creation. Existing processes need a controlled restart.

```dotenv
PYATS_MCP_TESTBED_LAZY=1
PYATS_MCP_TESTBED_RELOAD=change
PYATS_MCP_RESULT_MODE=structured
```

The selective loader validates independent rows using pyATS and materializes selected devices on demand. It rechecks file content and environment references. Aliases, topology, custom attributes, anchors and unsupported shapes use the native loader. External dependencies may require loading on each access. A rejected replacement blocks new reads. Fix the source inventory first. Default loading remains time based. Output modes are `legacy` (default), `compact` (same JSON text without extra whitespace) or `structured` (native object plus compact text).

### Optional static read limits

```dotenv
PYATS_MCP_CALL_TIMEOUT=20
PYATS_MCP_MAX_PARALLEL=2
PYATS_MCP_MAX_ABANDONED=2
PYATS_MCP_MAX_DEVICES=3
PYATS_MCP_MAX_CLI=10
```

Any read limit, shared budget or positive connection TTL selects a restricted read-only service. Use canonical device names. Keep dynamic composition, private collection and configuration on their separately authorized uncached runtime. The profile supports ordinary show, multi show, health, logging, inline running configuration, ping, neighbors, interface search and inventory inspection within the existing authorization boundary. It refuses unmetered operations including forked pCalls and opaque jobs. Managed `route_evidence` still requires a single exact command, static pinned SSH and zero connection TTL.

- Set the outer `MCP_CALL_TIMEOUT` longer than the read deadline. The authenticated relay overlaps tool calls when parallelism or a call timeout is configured. It checks the descriptor before forwarding, enforces the existing 32 MiB bound and correlates replies by ID. At most 32 RPCs can be in flight. A single relay defaults to one worker.
- Each service limits running device workers to the smaller of the parallel and abandoned caps. A blocked worker keeps its lease. Inspect every batch entry even when the overall call completed. A timed-out or cancelled attempt may have executed. Acknowledge `outcome_unknown` and `cleanup` before further action.
- Command and device limits normally cover one process. A new one-shot MCP client has a new process. For delegation on one host, a trusted launcher must supply the same `PYATS_MCP_REQUEST_SCOPE`, `PYATS_MCP_BUDGET_DB` and limits to every worker for that request. Use a fresh high-entropy scope of 32–128 ASCII letters, digits, underscores or hyphens and a unique absolute file in an owned 0700 directory on a local locking filesystem. Bind that scope to one principal, tenant, inventory and context. Never reuse a scope in a global environment or accept a model-supplied value. Distributed deployments need their own authoritative admission service.
- An over-budget batch is refused before connecting. Additional implicit parser commands require capacity. Setup is reported separately as `budget.init_cli`. Review `partial_evidence` after a late refusal. Preserve unknowns and reservations if a process terminates unexpectedly.

### Request-scoped connections

Leave `PYATS_MCP_CONN_CACHE_TTL=0` unless the launcher dedicates an authenticated process, inventory and scope to one authorized request. For that case inject `PYATS_MCP_REQUEST_SCOPE` and set a positive TTL in seconds (up to 3600). When limits are also set, inject the matching budget file. `PYATS_MCP_MAX_CACHED` defaults to eight idle connections. Persistent foreground sessions reject reuse. A reused process must never serve another principal, tenant or context.

Call `pyats_disconnect_all` at the end of a request when advertised. Check that `unconfirmed` is zero and stop the dedicated service. Timers expire idle connections. A transport in active use is quarantined through actual worker exit. Forced termination provides no proof of remote logout. Investigate a fenced device before starting replacement work. Roll back by stopping the isolated service, restoring the preceding reviewed source and runtime together and removing the optional controls. Keep ledgers for reconciliation. Never silently reset a spent budget.

See [Spec 289 verification](../specs/289-pyats-performance/verification.md) for reproducible measurements and boundaries.

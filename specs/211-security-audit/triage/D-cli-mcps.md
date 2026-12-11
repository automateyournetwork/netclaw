# Cluster D — CLI / lab / Fortinet MCP servers

Scope: `mcp-servers/multivendor-cli-mcp`, `mcp-servers/eve-ng-mcp-server`, `mcp-servers/fortinet-mcp`
and their tests. Verified against HEAD e26176c7. Transcripts: `../evidence/D-regressions.txt`
(new tests run against HEAD code (BEFORE, failing) and against the working tree (AFTER, passing)).

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-002 (code side) | Critical | FIXED | `live_sot.py`: SoT token only over https:// (or http:// to loopback), `MULTIVENDOR_SOT_ALLOW_HTTP=true` lab opt-in; explicit `verify=True, follow_redirects=False`. certifi pin → cluster G | tests/multivendor/test_211_cli_hardening.py `SoTSchemeTests` |
| F-012 | Medium | FIXED | `get_console_port` fails closed when the node lookup fails; 32768+id only for an existing node whose record lacks a port; port range checked | eve tests `ConsolePortTests` (live listener: HEAD dials it, fix does not) |
| F-013 | Medium | FIXED | `credentials.require_auth()`; change/raw/facts refuse username-without-password-or-key before any connect; change.py no longer sends `''` | `CredentialTests` |
| F-019 | Medium | ACCEPTED | Documented explicit lab opt-out retained; hardening: one-time stderr warning, `off` also accepted, unknown values stay strict | `test_strict_opt_out_is_loud` |
| F-028 | Medium | FIXED | `.unl` lab id must be a strict UUID, node id numeric, target exactly `<root>/<uuid>/<id>`; `local_lab_uuid` also validates | eve tests `RuntimeResetTests` |
| F-040 | Low | FIXED | `recv_until` caps at 1 MiB (raises `EVE_CONSOLE_OVERFLOW`) and 300 s | eve tests `RecvCapTests` (live streaming socket) |
| F-045 | Low | FIXED | `configured_planes()` strips like `load()` | tests/fortinet/test_211_audit_hardening.py |
| F-051 (code side) | Low | FIXED | `ssh_security.options()` disables `ssh-rsa` (SHA-1) host-key and pubkey signatures; `MULTIVENDOR_SSH_ALLOW_SHA1_RSA=true` legacy opt-in. paramiko pin → cluster G | `test_live_sha1_only_peer_refused_by_default`, `test_live_same_rsa_key_still_works_over_sha2` (real paramiko handshakes on 127.0.0.1) |
| F-052 | Low | FIXED | `auto` treats an empty file tier as a fallthrough with a reason; explicit tier selection may still return empty | `test_empty_cache_does_not_shadow_operator_inventory` |
| F-060 | Low | FIXED | path-local ancestor set + per-call fetch cache in `resolve_object` | fortinet diamond / cycle tests |
| F-061 | Low | FIXED | `is_generated()` parses the file and requires a top-level `_netclaw_generated: true` key | `test_marker_in_comment_is_not_a_cache`, `test_rendered_cache_still_recognised` |
| F-069 | Low | FIXED | recursive secret-key walk (dotted paths); SNMP community / PSK / auth/priv key names added | `test_nested_and_snmp_secrets_rejected` |
| F-074 | Low | FIXED | `collect_labs` goes through `handle_eve_response`; failures raise `EVEError` | eve tests `ListLabsTests` |
| F-075 | Low | FIXED | `build_verification` reports `after_running=None`, `verified=false` when the node was not observed | eve tests `StopVerificationTests` |
| App. D (message) | — | FIXED | `audit()` passes `message` through the redactor | fortinet `no credential survives in the audit line` |
| App. D (key-name only) | — | FIXED | key hints gain authorization/bearer/credential/private_key/auth/passwd; scalar patterns redact `Bearer/Basic/Token <x>`, URL userinfo, and secret-shaped pairs with optional quoted keys, `:`/`=` with spacing, quoted values to the closing quote (escapes honoured), bare values to the next delimiter | same + `test_quoted_pair_shapes_redacted` (review follow-up) |
| App. C #20, #29 | — | n/a to D | Not in cluster D components: `requestControl` is in `ui/netclaw-visual/src/shared/runtime-client.js` (and `StandardChat.jsx`, `canvas-chat/App.jsx`); the only first-party `loader.py` is `mcp-servers/analysis-mcp/loader.py`. Hand to the owning cluster | — |

## Evidence

### F-002 (code side) — live_sot.py
Claim: NetBox/Nautobot calls trust compromised emSign roots via certifi 2026.7.22.
HEAD: `inventory/live_sot.py` (HEAD :63-82, :104-118) called `httpx.get` with default verification (on) and
no redirect following, so TLS was verified against certifi. But any scheme was accepted:
`NETBOX_URL=http://…` sent `Authorization: Token …` in cleartext.
Decision: FIXED for the code side. The certifi pin itself belongs to cluster G.
Change: `_checked_endpoint()` (live_sot.py:66) refuses non-https URLs before any request, unless the
host is loopback or `MULTIVENDOR_SOT_ALLOW_HTTP=true` is set. A refusal raises `InventoryError`, so `auto`
falls through to a file tier and reports why. `_get()` (:87) pins `verify=True, follow_redirects=False`.
README documents the opt-in. Shipped templates (`.env.example:79,83`, quickstart) already use https.
Proof: `SoTSchemeTests`: a cleartext remote URL never reaches the transport. https and loopback do.

### F-012 — EVE console port guess
HEAD: `get_console_port` (eve_client.py HEAD :574-584) swallowed every exception, including a 404 for a
node that does not exist, and returned `32768+id`. `resolve_node_id` passes any digit string through.
Live proof (BEFORE): a 127.0.0.1 listener on port `32768+id` received a connection from
`eve_exec_ios(node=id)` for a node the API reported missing, and the tool returned `success: true`.
Change: eve_client.py:599. A lookup failure propagates as `EVEError` (404 → `EVE_NOT_FOUND`). The formula
is used only for an existing node whose record carries no numeric console port. EVE returns
`console: "telnet"`, so this preserves today's working path. The port must be 1-65535.
Proof: `ConsolePortTests` (AFTER: no connection, `EVE_NOT_FOUND`).

### F-013 — blank password
HEAD: `tools/change.py:445` `password=cred.password or ""`. `facts.py:155` did the same.
`credentials._from_environment` returns `password=None` when only a username is set.
Change: `credentials.require_auth()` (:153) raises `CredentialError` when there is neither a password nor
a key file. Key-file-only auth is still valid. It is called at change.py:437, raw.py:125 and facts.py:139,
before any socket. change.py now passes `cred.password` unchanged. facts' `or ""` stays only for
key-auth (NAPALM wants a str).
Proof: `CredentialTests`. `ConnectHandler` is never called. raw reports `auth_failed`.

### F-019 — MULTIVENDOR_SSH_STRICT opt-out
HEAD: secure by default (`'true'`). Values other than false/0/no stay strict. The opt-out is documented
for disposable labs only (docs/MULTIVENDOR-SSH-MIGRATION.md:30). Tool results disclose it as
`ssh_host_key_checking` (raw.py:76, facts.py:111). `scripts/migrate-ssh-trust.py` forces `true`.
`config/mcp-env-defaults.json:246` and `.env.example:1069` ship `true`.
Decision: ACCEPTED. It is an explicit, documented, disclosed operator choice. Removing it would break
lab workflows the migration guide supports. Hardening applied (ssh_security.py:18): a one-time stderr
warning when disabled, and `off` is treated the same as false/0/no.
Proof: `test_strict_opt_out_is_loud`. Garbage values remain strict.

### F-028 — crafted .unl id
HEAD: `tools_config._reset_node_runtime_dir` (HEAD :36-52) joined the raw XML `id`. `../0` stayed under
`EVE_RUNTIME_ROOT`, so it passed the prefix check, and `rmtree` ran on a sibling path. A bare
`id="<other-uuid>"` was also accepted.
Change: `valid_lab_uuid()` (eve_client.py:442) accepts a strict UUID only. tools_config.py:48 also requires
a numeric node id and `dirname(dirname(node_dir)) == runtime_root`. `local_lab_uuid` validates too.
Proof: `RuntimeResetTests`. HEAD: `id="0"` / `../0` reached the victim dir. AFTER: every malformed id is
refused, the victim file survives, and a real UUID still resets its own dir. A UUID that collides with
another lab's id is not detectable here; EVE itself would collide.

### F-040 — recv_until unbounded
Change: eve_console.py:20-21, :74-104. The caller timeout is clamped to [0, 300] s. When 1 MiB arrives
without a prompt, the call raises `EVE_CONSOLE_OVERFLOW`. `recv_all` was already bounded at 4 chunks.
Proof: `RecvCapTests` with a live 127.0.0.1 socket that streams forever and `timeout=10000`. HEAD has no
cap at all; the test errors there because there is no `MAX_RECV_BYTES` to patch, and the loop would only
end at the caller's timeout. AFTER aborts at the cap (test runs in under 1 s).

### F-045 — Fortinet whitespace env
Change: fortinet credentials.py:115 strips the same way as `load()`. Proof: fortinet test, posture checks.

### F-051 (code side) — SHA-1 RSA
HEAD: no `disabled_algorithms` anywhere. paramiko 4.0.0 offers `ssh-rsa` for host key and pubkey.
Change: ssh_security.py:31-39 passes `disabled_algorithms={'keys':['ssh-rsa'],'pubkeys':['ssh-rsa']}` to
every Netmiko/NAPALM connection by default. `MULTIVENDOR_SSH_ALLOW_SHA1_RSA=true` is the legacy opt-in.
RSA keys keep working over rsa-sha2-256/512. known_hosts entries typed `ssh-rsa` still match, because the
key name is unchanged.
Proof (real paramiko handshakes over loopback):
- A server that can only sign with SHA-1 RSA is refused ("Incompatible ssh peer (no acceptable host key)").
- With the opt-in, that server negotiates `ssh-rsa`.
- A normal RSA server negotiates rsa-sha2-512 under the default.
The existing `test_security.py` options assertion is updated for the new key.
**Owner decision:** very old IOS images that only sign with SHA-1 will now fail until the opt-in is set.

### F-052 — empty cache shadows inventory
Change: sources.py:283-289. In `auto`, an empty generated or operator file is recorded as a reason and
skipped. If every tier is empty, the result is the existing "no inventory source available" error.
`MULTIVENDOR_INVENTORY_SOURCE=generated|operator` still returns an empty fleet on purpose.

### F-060 — diamond groups
HEAD: a global `seen` set (manager.py HEAD :205-211) truncated the second branch. The BEFORE run crashed the
test walking the tree (`KeyError: 'members'`): GRP_D came back as `cycle_or_depth_limit` under GRP_C.
Change: manager.py:209-225. Ancestors are tracked per path, and a fetch cache means a shared group
costs one RPC. Real cycles are still flagged; depth is still capped at 10.
**Observation (not changed, needs a live FMG check):** `resolve_object` builds the group path as
`f"{obj_type}grp"`. For the default `obj_type="address"` that is `firewall/addressgrp`, but FortiManager's
object is `firewall/addrgrp`. Group expansion may therefore never trigger against a real FMG for the
default type. The tests mirror the code's path.

### F-061 — marker substring
Change: sources.py:187. `is_generated` parses the file with the same JSON/minimal-YAML loader and requires a
top-level marker key whose value is true. An unparsable file is never treated as a cache, so `render()`
refuses to overwrite it.

### F-069 — nested / SNMP secrets
Change: sources.py:77 `_secret_paths` walks nested dicts and lists. credentials.py:182 adds
community/psk/preshared/auth_key/priv_key markers. The two-level minimal-YAML subset can still be used;
nesting deeper is reachable only through JSON.

### F-074 / F-075 — EVE errors and verification
F-074: `collect_labs` (eve_client.py:359) uses `handle_eve_response`, raises on non-mapping payloads, and
wraps transport errors. BEFORE: a 401 returned `{"success": true, "message": "Found 0 labs"}`.
F-075: `build_verification` (eve_client.py:577) returns `after_running=None, verified=false` and an
explanatory note when the node was missing from the final poll or every poll failed. BEFORE: `verified: true`.
The start path is unchanged in effect (`bool(None)` was already False).

### Appendix D — fortinet audit redaction
Change: envelope.py. `_SECRET_HINTS` is extended. `_SCALAR_PATTERNS` (:198) is applied to every string
value at any depth. `audit()` redacts `message` (:246). Non-secret context (hosts, scope ids) is kept.
Proof: the BEFORE run leaked all 4 planted secrets (URL userinfo, Bearer, access_token=, `authorization`
key). AFTER: none.

Review follow-up: an independent review found three leak shapes in the first version of this fix:
`{"passwd": "hunter2"}` and `{'access_token': 'abc123456'}` (quoted keys, typical of JSON-RPC error
bodies and Python reprs, were not matched), and `password="my secret pw"`, which leaked
`secret pw` because a quoted value was only redacted up to the first space. `_SECRET_PAIR`
(envelope.py) now accepts an optional `"`/`'` around the key and optional whitespace around
`:`/`=`. A value that starts with a quote is redacted through its matching closing quote, honouring
`\"`/`\'` escapes. A bare value is redacted up to the next whitespace or one of `" ' & , ; } ] )`.
Quotes are kept around `<redacted>`, so the surrounding structure still reads correctly.
`test_quoted_pair_shapes_redacted` covers all three reported shapes, plus escaped quotes, `key = 'v w'`,
query strings, an untouched non-secret JSON body, and an end-to-end audit line. Fortinet suite: PASS (19/19 checks in the 211 file).

## Tests run
- `python3 scripts/run-contract-tests.py --suite multivendor --prepare` (baseline) and `--suite multivendor`
  (after): PASS. 12 suites/checks, 0 failed. The new file is 15/15. Live tier `NEEDS_DOCKER`
  (no lab on :2222).
- `--suite fortinet`: PASS. The new file is 19/19 after the review follow-up. Live tier `NEEDS_LIVE_CREDENTIALS`.
- `python3 mcp-servers/eve-ng-mcp-server/tests/test_211_eve_hardening.py`: 10/10. EVE has no entry in
  `tests/contract-suites.json`; the test stubs `mcp_init` so it runs under any interpreter with
  httpx+dotenv.
- `tests/unit/test_tls_default_boundaries.py`, `tests/unit/test_ssh_trust_migration.py`: 68 passed.
- Pre-existing, not caused here: `mcp-servers/eve-ng-mcp-server/tests/test_eve_skills_smoke.py` fails
  identically on a HEAD copy ("documented tools missing from server …": its AST scan does not see
  `@_task_tool` registrations).

## Requests for cluster G
- certifi >= 2026.10.18 in `mcp-servers/multivendor-cli-mcp/requirements.txt` (F-002; venv currently 2026.7.22).
- paramiko >= 5.0.0 for multivendor (F-051) if netmiko 4.7.0 / napalm 5.2.0 resolve with it.
  The code-side mitigation above does not depend on it.

## Follow-ups (not done here)
- Register the EVE regression file in a contract suite. `tests/contract-suites.json` is shared, so it
  was not edited.
- Consider listing `MULTIVENDOR_SOT_ALLOW_HTTP` / `MULTIVENDOR_SSH_ALLOW_SHA1_RSA` in `.env.example` /
  `config/components/catalog.json` (shared files, not edited by D).

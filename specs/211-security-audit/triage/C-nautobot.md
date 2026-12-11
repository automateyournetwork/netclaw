# Cluster C — Nautobot MCP family

Scope: `mcp-servers/nautobot-mcp-v2`, `mcp-servers/nautobot-golden-config-mcp`,
`mcp-servers/nautobot-routing-mcp` (and `mcp-nautobot`, see note). Assessed against HEAD `e26176c7`.

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-005 | High | FIXED | One fail-closed gate (`itsm_gate.py`, identical copy in all 3 servers) on every tool that sends a mutating Nautobot request (REST POST/PATCH/DELETE or a job run, so device-login jobs too); default is read-only; the 5 ungated v2 write tools and the 4 golden-config job tools now gated | `tests/unit/test_nautobot_gate_211.py` (AST: every mutating tool gated; live: every gated tool sends 0 requests); `evidence/C-nautobot-live.txt` |
| F-020 | Medium | FIXED | `nautobot_graphql` lexes the document and refuses anything but `query`/`fragment`/shorthand definitions before sending | `test_graphql_guard`; `evidence/C-nautobot-live.txt` |
| F-024 | Medium | FIXED | New `cisco_xe/_cli.j2` `cli()` macro; all 20 templates import it and wrap every `{{ }}`; values with line breaks/control chars refuse to render | `test_templates_wrap_every_value_and_refuse_line_breaks`; `evidence/C-nautobot-templates.txt` |
| F-027 | Medium | FIXED | CR validated against ServiceNow (exact single record, approved, Implement); `ITSM_LAB_MODE` code default `false`; `ITSM_ENABLED=true` overrides lab mode; 5 bypassing tools gated | `test_gate_modes_fail_closed`, `test_live_write_tools_send_nothing_without_change_control` |
| F-032 | Medium | FALSE-POSITIVE (code side) | None. Client uses httpx default trust or `ssl.create_default_context(cafile=NAUTOBOT_CA_BUNDLE)`; no custom CA handling. certifi pin is cluster G's | `nautobot_client.py` (3 copies) `httpx.AsyncClient(` at v2:66, gc:56, routing:56; `tests/unit/test_nautobot_tls.py` |
| F-036 | Medium | FIXED | `golden_config_get_template` resolves the path and requires `is_relative_to(templates root)`, `.j2` suffix, regular file | `test_template_path_containment`; live before/after reading `/etc/hosts` |
| F-039 | Low | FIXED | `_validated_base_url()` in all 3 clients: http(s) only, host required, no userinfo/query/fragment, no link-local/multicast/unspecified IP; cleartext http to a non-loopback host logs a warning | `test_nautobot_url_and_tls_opt_out`; live 169.254.169.254 startup refusal |
| F-043 | Low | FIXED | routing `routing_create_peering` / `routing_create_peer_group` (and same pattern in v2 BGP tools) return `status: partial`, `afi: null`, `missing_address_families`, the error | `test_routing_peering_reports_failed_address_family` |
| F-064 | Low | ACCEPTED | Opt-out kept for self-signed lab instances; startup now logs a loud warning; `NAUTOBOT_CA_BUNDLE` documented as the alternative | `test_nautobot_url_and_tls_opt_out` (warning asserted) |

## F-005 — destructive write tools, no caller auth

**Report:** FastMCP has no auth middleware; `nautobot_delete`, `nautobot_run_job`, `nautobot_create_secret`,
`nautobot_enable_job` run with the embedded token.

**HEAD:** True. `nautobot-mcp-v2/server.py:37-49` (HEAD) `_check_itsm` only did anything when
`ITSM_ENABLED=true and ITSM_LAB_MODE=false`; installers write `ITSM_ENABLED=false`
(`config/mcp-env-defaults.json`, nautobot entries), so every write was open by default. Live proof (HEAD,
installed defaults): `nautobot_delete` sent `DELETE /api/dcim/devices/<id>/`, `nautobot_enable_job
enable_all=true` sent `PATCH /api/extras/jobs/<id>/` (`evidence/C-nautobot-live.txt`, BEFORE).

**Decision:** stdio MCP servers have no caller identity, so "caller auth" can't be added in a meaningful way.
The control that works is: one gate that every write passes, which fails closed unless the operator opts in.
Fixed that way. Nautobot token RBAC is still the second layer. The README now says to use a least-privilege token.

**Change:**
- `itsm_gate.py` (new, byte-identical in all 3 servers): `check_write(cr_number)` reads the env on each call.
  `ITSM_ENABLED=true` → CR must match `CHG[0-9]{1,32}` and be exactly one approved, Implement-state ServiceNow
  record over https (any error/unconfigured → blocked). Else `ITSM_LAB_MODE=true` → allowed, with a warning
  logged on each write. With neither set, the write is refused and the message names both opt-ins.
- Each `server.py`: `_check_itsm = check_write` (v2 `server.py:43`); all call sites are now
  `blocked = await _check_itsm(cr_number)` (v2 27, golden-config 8, routing 8 tools).
- Gate added to the 5 tools that skipped it: `nautobot_enable_job` (v2:1184), `nautobot_create_bgp_peering`
  (2492), `nautobot_create_interface` (2624), `nautobot_create_autonomous_system` (2710),
  `nautobot_create_bgp_peer_group` (2742), each with a `cr_number` parameter.
- Golden-config job tools are gated as well (changed after independent review):
  `golden_config_generate_intended` writes intended-config records and commits to the intended repo,
  `golden_config_backup` logs into devices with Nautobot-held credentials and writes backup records,
  `golden_config_compliance` writes ConfigCompliance records, and `golden_config_full_pipeline` runs all
  three. Each now takes `cr_number` and calls the gate first, like `golden_config_remediate` (JOB_DEPLOY).
  The only golden-config tools left ungated are GraphQL/REST GET readers, plus
  `golden_config_update_template`. That tool was gated at first, but it makes **no request and stores
  nothing**: it only echoes the proposed content and the next steps. It is now ungated and its docstring is
  corrected (the old one said it "stores the template content locally", which was false). The write it
  prepares happens through `nautobot_sync_git_repository`, which is gated.
- **Exact scope of the claim:** "gated" means every `@mcp.tool` that sends a mutating HTTP request to
  Nautobot (REST POST/PATCH/DELETE, any `request()` other than GET/HEAD/OPTIONS) or starts a Nautobot job,
  directly or through a module-level helper. GraphQL reads are not gated (F-020 restricts them to queries).
  The structural test enforces this definition.
- **Design limitation (recorded, not fixed):** the gate checks that the CR is approved and in Implement
  state at the moment of each call. It doesn't bind the CR to a scope (objects, devices, operations) or a
  count. So one approved CR in its Implement window authorises any number of Nautobot writes, by any tool, for
  as long as ServiceNow keeps it in Implement. That matches the other first-party gates (gnmi, claroty,
  fortinet, multivendor). Scope-binding would need structured CR content (CI list / planned operations) and
  is a follow-up for the change-control design, not this remediation.

**Proof:** `test_every_write_tool_is_gated_before_any_mutation` parses each server. Any `@mcp.tool` that
calls a mutating client method (`rest_post/patch/delete`, `post`, `request` other than GET/HEAD/OPTIONS,
`run_job_and_wait`), directly or through a module helper, must start with the gate before its first
mutation. A new ungated write tool fails CI. Negative control on HEAD flags exactly the report's 5 tools.
`test_live_write_tools_send_nothing_without_change_control` calls **every** gated tool in all 3 servers
through `fastmcp.Client` with `ITSM_ENABLED=false ITSM_LAB_MODE=false` and then with `ITSM_ENABLED=true` + an
unverifiable CR. All are refused and the mock transport records **0** requests. `test_lab_opt_in_allows_writes`
covers the opt-in. The structural test also asserts that the 4 golden-config job tools and remediate are gated. `test_no_io_tools_are_ungated_and_make_no_request` checks that `golden_config_update_template` has no gate and no `await`, and that calling it sends 0 requests.

**Behaviour change (FR-006):** an install that relied on agent writes with the default env now gets a
refusal that names `ITSM_LAB_MODE=true`. The installer already writes `ITSM_LAB_MODE=false` /
`ITSM_ENABLED=false` (`config/mcp-env-defaults.json`; `tests/unit/test_mcp_env_defaults.py` still passes),
so default installs become read-only for Nautobot. Documented in `mcp-servers/nautobot-mcp-v2/README.md`
("Write gate (spec 211)"). **Owner decision flagged** below.

## F-020 — arbitrary GraphQL skips the gate

**HEAD:** `nautobot-mcp-v2/server.py:322-336` (HEAD) sent the caller's document unchanged. Its only
protection was a docstring claim that Nautobot 3.1.0 has no mutations. Live BEFORE: `mutation {...}` and a
comment-disguised `# comment\n mutation\n{ x }` both reached `POST /api/graphql/`.

**Change:** `_graphql_read_only_error()` (v2 `server.py:320`), called first in `nautobot_graphql` (:399).
It is a small GraphQL lexer: it skips whitespace, commas, BOM, `#` comments, `"..."` and `"""..."""`
strings (with escapes), and tracks `{}()[]` depth. Every top-level definition must begin with `{`, `query` or
`fragment`. `mutation`, `subscription`, SDL, top-level strings, unbalanced brackets, unterminated strings,
non-ASCII outside strings and empty documents are refused. Aliases are field-level and can't change the
operation type, so they need no special handling. Introspection (`__schema`) stays allowed: it is read-only
and gives the token holder nothing new.

**Proof:** `test_graphql_guard`: 7 valid read documents accepted, including `query mutation {...}` (an
operation *named* mutation) and "mutation" inside strings and comments. 16 bypass shapes are refused
(comment tricks, second operation after `}`, `# }` comment, description string prefix, object default
values, etc.). The tool-level call sends nothing for a mutation. Live AFTER in `evidence/C-nautobot-live.txt`.

## F-024 — Jinja2 templates allow IOS CLI injection

**HEAD:** True for every interpolation in the reference templates, not only the six named in the report.
Live render (`evidence/C-nautobot-templates.txt`): a password `x\nusername evil privilege 15 ...`, an
interface description with `\r\n ip address ...`, a VLAN name, `aaa.auth_method`, `ntp.auth_key` (`\x0b`),
`privilege` (` `) and `hostname` each injected extra CLI lines.

**Change:** these templates are rendered by the Nautobot Golden Config plugin's Jinja environment, which
can't load custom filters from this repo. So the fix uses only built-in Jinja. New
`references/templates/cisco_xe/_cli.j2` defines macro `cli(value)`. It renders `value|string` when
`str.isprintable()` (no CR/LF, VT, FF, U+2028, NUL or other control chars). Otherwise it calls an
undefined name, which raises `UndefinedError` in every Jinja `Undefined` flavour (including Golden Config's
`StrictUndefined`), so the intended-config job fails loudly and nothing is emitted. All 20 templates that
interpolate start with `{% from '/cisco_xe/_cli.j2' import cli -%}` and wrap every `{{ … }}` in `cli(…)`.
The `golden_config_get_template` docstring tells the agent to keep the macro in customized templates.

**Proof:** benign render is byte-identical to HEAD under `Undefined` and `StrictUndefined` with
`trim_blocks` (2569 chars). All 7 injection payloads are refused.
`test_templates_wrap_every_value_and_refuse_line_breaks` also checks that every `{{ }}` in the tree is
`cli(...)`, so a new unwrapped interpolation fails CI.

## F-027 — CR string only, lab default, 5 tools skip it

**HEAD:** True on all three counts (`server.py:37-49` v2, `:55-65` golden-config, `:55-63` routing at HEAD).
`ITSM_LAB_MODE` defaulted to `true` in code. Live BEFORE: `ITSM_ENABLED=true`, `cr_number="not-a-real-cr"`
→ the DELETE was sent, and `nautobot_enable_job` sent its PATCH with no CR at all.

**Change:** see F-005. The ServiceNow check reuses the repo's existing production gate pattern
(`mcp-servers/gnmi-mcp/itsm_gate.py`, `claroty-mcp/utils/itsm_gate.py`) and enforces the same rules:
ASCII `CHG` + digits, exact `number=` query, `sysparm_limit=2`, exactly one row with a matching number,
`approval=approved`, state `implement`/`-1`, https only, no redirects, any exception → deny. The one
difference is that it is async (`httpx.AsyncClient`) so it doesn't block the event loop. It deliberately
ignores `NETCLAW_LAB_MODE`, so a global lab flag can't silently skip ServiceNow when `ITSM_ENABLED=true`.
`ITSM_ENABLED=true` now overrides `ITSM_LAB_MODE=true`.

**Proof:** `test_gate_modes_fail_closed` covers default/false/false → blocked, explicit lab → allowed, and
enabled+lab → enforced. 7 malformed CRs never reach ServiceNow. The state/approval matrix is checked
(6 cases), as are 4 ambiguous/mismatched result sets, an outage (blocked) and an `http://` instance (blocked,
no call). Live AFTER: enabled+lab with a malformed CR is blocked. A well-formed CR with no ServiceNow
configured is blocked ("could not be verified").

## F-032 — certifi bundle (code side only)

**HEAD:** `nautobot_client.py` (all 3) passes `verify=True` (httpx → certifi) or
`ssl.create_default_context(cafile=NAUTOBOT_CA_BUNDLE)`. There is no custom bundle handling, pinning bypass
or CA mutation, and the default is verified TLS (`tests/unit/test_nautobot_tls.py`). The finding is about
the certifi **version**. At HEAD the Nautobot `requirements.txt` files didn't pin it (it came in
through httpx). **FALSE-POSITIVE for the code side.** The pin belongs to cluster G, which has added a
`certifi>=2026.10.18` floor in the working tree.

## F-036 — `golden_config_get_template` path traversal

**HEAD:** True. `server.py:690-715` (HEAD) `target = base / template_path` with no check. Live BEFORE:
both `../../../../../../../../etc/hosts` and `/etc/hosts` returned the file contents.

**Change:** v2 `server.py:~790-793`: `root = base.resolve()`, `target = (root / template_path).resolve()`;
refused unless `target.is_relative_to(root)`, suffix `.j2`, and `is_file()`. Refusal returns the same
"not found + available list" response as before.

**Proof:** `test_template_path_containment` accepts `management/users.j2` and refuses 7 traversal,
absolute, directory and missing paths. Live AFTER: both `/etc/hosts` reads are refused.

## F-039 — `NAUTOBOT_URL` unchecked

**HEAD:** True (`nautobot_client.py:21` golden-config and siblings). Only an attacker who can already set
the process environment can trigger it, so this is defense-in-depth.

**Change:** `_validated_base_url()` in all three clients (v2:16, gc:17, routing:17), called from
`NautobotClient.__init__`. It requires an `http`/`https` scheme and a host. It rejects userinfo, query and
fragment, and literal link-local (169.254/16, fe80::/10), multicast and unspecified IPs (the startup error
stops the server). `http://` to a non-loopback host is **not** rejected, because lab installs use it (e.g.
`http://localhost:8000` in docs). It logs a cleartext-token warning instead. A hostname that *resolves* to
a metadata address is not checked (DNS at startup would be brittle). Residual risk is low given the env
precondition.

**Proof:** `test_nautobot_url_and_tls_opt_out` (3 servers × 10 bad URLs, loopback http accepted, warning
asserted). Live AFTER: `NAUTOBOT_URL=http://169.254.169.254/latest` → `ValueError` at startup.

## F-043 — BGP AFI failure reported as success

**HEAD:** True. `nautobot-routing-mcp/server.py:482-502` and the peer-group equivalent used
`except NautobotError: pass` and then returned `status: created, afi: <requested>`. The v2 BGP tools had the
same pattern with `except Exception: pass`.

**Change:** routing `routing_create_peering` (`server.py:481-503`) and `routing_create_peer_group` return
`status: "partial"`, `afi: null`, `missing_address_families: [afi]` and `address_family_error`. The
endpoint/group was created by the same call, so "already exists" isn't a valid excuse. The v2
`nautobot_create_bgp_peering` and `nautobot_create_bgp_peer_group` report `success: false` /
`partial` with per-AFI errors.

**Proof:** `test_routing_peering_reports_failed_address_family` (mock transport returns 400 on the AFI
endpoint, and both tools report partial).

## F-064 — `NAUTOBOT_VERIFY_SSL=false`

**HEAD:** True but by design. The default is verified (`mcp-env-defaults.json` writes `true`), and the
catalog and README already describe `false` as an explicit lab exception. `NAUTOBOT_CA_BUNDLE` exists for
private CAs.

**Decision: ACCEPTED.** Removing the opt-out would break lab Nautobot instances that use self-signed certs
(the docker quick-start), and the operator who sets it already controls the token and the network path.
Compensating control added: `NautobotClient.__init__` logs a WARNING at startup when verification is
disabled, naming the URL and pointing to `NAUTOBOT_CA_BUNDLE` (v2 `nautobot_client.py:59`, gc/routing `:49`).

**Proof:** `test_nautobot_url_and_tls_opt_out` asserts the warning. The existing
`test_nautobot_tls.py` (verified default, CA-bundle context, explicit override) still passes.

## Note — `mcp-servers/mcp-nautobot`

This is a gitignored community clone (`.gitignore:74`, `aiopnet/mcp-nautobot`). It only offers IPAM read
tools (`get_ip_addresses`, `get_prefixes`, `search_ip_addresses`, `test_connection`) and isn't part of any
assigned finding. No change.

## Follow-ups (not in scope)

- The v2 tools `nautobot_create_bgp_peering`, `nautobot_create_interface`,
  `nautobot_create_autonomous_system`, `nautobot_create_bgp_peer_group` and `nautobot_render_device_config`
  call `client.get` / `client.post`, which don't exist on `NautobotClient`. They fail with `AttributeError`
  (caught and returned as `error`), which the report also noted. They are now gated. Making them work (or
  deleting them in favour of `nautobot-routing-mcp`) is a separate functional fix.
- `config/components/catalog.json` help text for `ITSM_LAB_MODE` / `ITSM_ENABLED` (Nautobot entries) is
  generic. It could state the new semantics. That file is outside cluster C's scope.

## Owner decision

- **Default-read-only Nautobot writes (F-005/F-027).** With the installed defaults
  (`ITSM_ENABLED=false`, `ITSM_LAB_MODE=false`), all Nautobot write tools now refuse, and so do the
  golden-config intended/backup/compliance/full-pipeline job tools (they write records or log into devices). Labs must set
  `ITSM_LAB_MODE=true` explicitly. Production needs `ITSM_ENABLED=true` plus ServiceNow credentials. This
  follows FR-004/FR-006, but it changes behaviour for existing installs that let the agent write to
  Nautobot. Confirm, or ask for the installer to prompt for the lab opt-in.

## Requests for cluster G

- F-032: the `certifi>=2026.10.18` floor already shows up in the three Nautobot `requirements.txt` files in the
  working tree (cluster G's edit, not this cluster's). Nothing more is needed from C. Optional: give
  `httpx` a lower bound in `nautobot-mcp-v2` and `nautobot-routing-mcp` (it is unbounded there).

## Tests run

- `.contract-test-envs/unit/bin/python -m pytest -q tests/unit/test_nautobot_gate_211.py
  tests/unit/test_nautobot_tls.py tests/unit/test_mcp_env_defaults.py tests/unit/test_production_change_gates.py`
  → **36 passed, 1 skipped** (new file: 17 tests).
- `python3 scripts/run-contract-tests.py --suite unit --prepare` → exit 1, but only from failures in
  `test_redfish_tls.py` (3), `test_dotenv_onboarding.py` (6) and `test_defenseclaw_enable.py` (4). None of
  them import or touch Nautobot code; they come from other clusters' concurrent edits or existing state. No
  Nautobot test failed.

# Analyze a flow with authorized MCP evidence

Use an evidence profile when a deployment already has approved read tools or targeted observations. The existing [reachability analyzer](REACHABILITY.md) asks for one decision at a time. A profile limits one subject to specific flows, resources, integrations, costs and a deadline. Credentials stay with the operator or enrolled member. The analysis makes no model calls, configures no device and issues no traffic probes.

## Try an offline replay

Run from a trusted source checkout. The following example creates an owner-only directory with a simulated route that expires in 15 minutes. It uses documentation addresses. No provider, credential, device, model or persistent service is needed.

```sh
umask 077
sample=$(mktemp -d)
sample=$(cd "$sample" && pwd -P)
python3 scripts/reachability-profile.py --example-replay > "$sample/example.json"
python3 scripts/reachability-profile.py --check "$sample/example.json"
python3 mcp-servers/reachability-mcp/analyze.py \
  --evidence-profile "$sample/example.json" --requester example --output json \
  'from 192.0.2.12 to 203.0.113.51 tcp 443'
```

Expect `INDETERMINATE`, one simulated observation, open forwarding and return demands, zero tool calls and zero commands. Inspect `targeting.facts`, `targeting.demands`, `targeting.assessment` and `targeting.accounting`. `last_verified` identifies the last boundary with evidence and records its decision, which can itself be unknown. A route alone does not establish delivery.

## Prepare a real profile

Keep the file in an owner-only directory (0700), use mode 0600, an absolute physical path, unique JSON keys and one file link. Use the selected installation's reachability Python with the MCP SDK for adaptive reads. The CLI takes a trusted local operator's requester argument. A standalone MCP launch sets `REACHABILITY_EVIDENCE_PROFILE` and `REACHABILITY_REQUESTER` outside tool arguments. This is a single-operator boundary. Multi-user requests must use the authenticated workflow below.

1. Give the profile a stable `id`, `subject`, `tenant`, `vrf`, `entry` and `expires_ms`. All times are UTC Unix milliseconds. List exact canonical host tuples under `flows` with `source`, `destination`, `protocol` and, for TCP/UDP, `destination_port`. Include `source_port` when known. Explicitly authorize every translated, backend or comparator tuple. Each authorized tuple is selectable in this profile.
2. For each resource, specify canonical `platform`, `context` and applicable `controls`. Use `policy`, `nat`, `vpn`, `identity`, `fabric`, `deployment` or `service`. Declare the ingress interface for NAT or ingress policy, and the possible owner addresses for adjacent resources. Never omit a control just to obtain a verdict. An ASA or FTD requires policy and NAT. A BIG-IP or NetScaler requires service analysis.
3. Bind each resource and capability to at most one approved integration. Declare the maximum nested `commands` and `tools` per invocation. Keep total `limits` small. Each attempted dispatch consumes a reservation first. A valid receipt records actual cost. The planner works serially, rechecks permissions on reuse and uses no automatic retry. A tool without enforceable cost ceilings is unsuitable.
4. Start in `replay` mode. Use authenticated archived records with their original timestamp and invocation. The operator-side [importer](../mcp-servers/reachability-mcp/reachability/evidence_import.py) accepts targeted IOS XE and ASA captures. It requires matching command, device and scope, and the same invocation for parsed and raw IOS XE output. Never edit a timestamp to refresh old evidence. See the [import regression](../tests/reachability/test_evidence_entry_290.py).
5. To permit missing reads, switch to `adaptive`, register the providers below and run `--check` again. The check reports counts and stale observations. It cannot authorize a read or qualify a remote tool. Use a controlled service before connecting enterprise systems.

The two modes select this collector exclusively. An invalid profile, missing capability, denied request or failed tool never selects a native device connection. Do not combine profiles with snapshot or direct collection arguments, remembered payloads, active authorization or ASA packet tracing. Keep profiles, reports and operation history private.

## Register providers

A binding for a targeted lookup can look like this.

```json
{"resource":"edge","capability":"route.lookup","integration":"network","adapter":"pyats",
 "tool":"pyats_run_show_command","commands":1,"tools":1}
```

On the standalone host or the appropriate member, place `<id>.clients.json` beside the profile. For example, a site with an existing read-only MCP service can use the following registration with a `fact` binding. Supply the actual approved origin and private file paths.

```json
{"schema":1,"subject":"example","tenant":"example","vrf":"BLUE",
 "clients":{"inventory":{"transport":"https","url":"https://inventory.example.invalid/mcp",
                          "ca":"/private/authority.pem","token":"/private/token"}}}
```

| Adapter | Registration and boundary |
|---|---|
| `archive` | No client. Use an exact captured observation. The binding has zero commands and no live dispatch. |
| `pyats` | `transport=managed-pyats`, absolute `venv`, private static `testbed`, its `sha256` and `known_hosts_sha256`. Uses the managed [Spec 289 generation](PYATS-HTTP-MIGRATION.md#collection-controls), strict pinned SSH and one command. Set the device's `custom.tenant`. ASA also requires matching `custom.context` and `custom.vrf`. Honor those fields on IOS XE when present. For testbed `%ENV{…}` references, explicitly list only the necessary `NETCLAW_USERNAME`, `NETCLAW_PASSWORD` or `NETCLAW_ENABLE_PASSWORD` names in `credential_environment`. |
| `memory` | Use the existing `memory_get_facts` MCP tool with an isolated store. The entity is `reachability:` plus the canonical digest of `[subject,query]`. The key is `memory.reference` or `memory.vpn`. Store a JSON string with `observed_ms` and `fact`. Memory can nominate a candidate. Current evidence must verify it. |
| `fact` | Use a registered read-only `read_*`, `get_*`, `lookup_*` or `resolve_*` tool with the exact contract below. Register an approved gateway for integrations with other schemas. Arbitrary vendor commands and generic shell execution are unsupported. |

For `memory` and `fact` use verified streamable HTTPS as shown, or `transport=stdio` with absolute `python`, absolute `script`, the script's `sha256` and explicit `environment` names. Use a pinned installation with trusted dependencies. The server and its own resource controls remain part of the trust boundary. HTTPS refuses redirects and uses certificate and hostname verification. Nothing from a tool response selects an executable, URL, credential or alternate member.

The generic tool advertises `readOnlyHint=true` and exactly three required arguments, `query` (object), `max_commands` and `max_tools` (integers). It returns `{item,commands,tools}` with actual costs within the reservation. The item echoes the exact query, integration and tool, and includes a unique capture reference, original `observed_ms`, classification, quality and a typed fact. A query binds tenant, VRF, context, resource, capability, original flow, direction and selectors. Return lookups use the source as target. See the [closed schemas](../mcp-servers/reachability-mcp/reachability/evidence_contract.py) and a [synthetic server](../tests/reachability/fixtures/evidence_service.py). Use `partial` for limited facts. Truncated, conflicting and unavailable answers carry an empty fact.

The built-in live pyATS adapter covers targeted IPv4 IOS XE route lookups and ASA route, access-group and named ACL reads. It requests no full running configuration. A paged NAT excerpt cannot prove the applicable rule. Other facts, including forwarding decisions, VPN, NAT, independent inventory, deployed policy, identity, fabric and VIP decisions, need authorized normalized evidence. A vendor's presence in inventory alone provides no such coverage.

## Named HUD operation

On an existing protected standalone Border and enrolled member, use the [R17 administrator procedure](../specs/206-rbac-delegation-audit/quickstart.md) and the protected launcher's named operation setting (`NETCLAW_R17_NAMED_EXECUTION=1`). This profile workflow is unavailable in open-lab or HA mode. Existing protected v3 and direct snapshot workflows retain their separate contracts.

1. Set the profile subject to the account UUID and `engine_sha256` to the output of `python3 scripts/reachability-profile.py --engine-sha256` on the reviewed tree. Include `member` on each live binding. Use identical `reachability/<id>.json` under the private federation state on both sides. Keep client registrations solely on the executing member. Re-review the engine digest after source changes.
2. Use `--check /absolute/path/to/profile.json --role border` on the Border and `--role member --member MEMBER_ID` with the member copy. Keep `named-device-policy.json` pinned to that Border's complete identity. Use direct-account grants on the member.
3. On the Border grant `diagnose` with exact `border` (installation UUID), `integration` (`reachability:<tenant>`), `workflow` (profile ID), `device` (entry), `tag` (`vrf:<vrf>`), and `tool` (`reachability_analyze`). Grant `read` on each binding with its device and tool in place of the root values, adding `mcp` (integration ID) and the assigned `member` for live reads. Use scope lists and `other=none`. Apply the corresponding direct-account read ceilings on the member. Existing broad grants alone do not enable access. See the [tested scope construction](../tests/n2n/test_named_reachability_290.py).
4. Sign in through the HUD resource access screen. Enter the profile ID and approved flow. Check the observed path, demands, citations and accounting. A live read requires a signed single-use permit after tool discovery. Each read is limited to 60 seconds and the analysis to 120 seconds and 24,000 estimated result tokens, subject to tighter profile limits.
5. Try a distinct user without access and an out-of-scope flow. Verify refusal and no extra provider calls. For comparison, use an authorized working source for the same service. The comparator needs an independent current success and complete decisions in both directions under the same budget.

## Handling gaps and rollback

A permit, a next hop or an established tunnel only proves its own scope. Confirm neighbor and inventory agreement, active ownership and authorization before following another device. Inspect NAT order, translation, reverse mapping, selector match and hidden segments separately. Only cited confirmed decisions support advice. Any actual change still requires change control.

If an outcome is unknown, preserve the private `evidence-journal.db` and member audit. Reconcile with the integration owner. Never bypass an outstanding operation by changing its profile ID or rerunning it in another integration. For rollback, revoke the profile's grants, withdraw its files from service and remove the standalone opt-in variables before restarting that launcher. Preserve journals and private evidence. Verify the remaining source configuration before allowing native collection.

See [qualification and deployment limits](../specs/290-authorized-evidence/verification.md) and the [82-criterion crosswalk](../specs/290-authorized-evidence/criteria.md).

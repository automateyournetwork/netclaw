# Elastic Agent Builder MCP (`elastic-mcp`)

NetClaw connects to Elastic's **official Agent Builder MCP endpoint** in Kibana so network engineers can
investigate the logs they already ship to Elastic (syslog, firewall, VPN, routing) in natural language,
read-only. Spec: [212](../specs/212-elastic-agent-builder-mcp/spec.md). Issue: #358. Skill:
[`elastic-observability`](../workspace/skills/elastic-observability/SKILL.md).

It does **not** use the standalone Elasticsearch MCP server (`docker.elastic.co/mcp/elasticsearch`), which
Elastic has deprecated in favour of this endpoint. NetClaw still ships that older server as
`elasticsearch-mcp` (skill `elasticsearch-logs`) for 8.x clusters; nothing in this integration depends
on it.

## Supported Elastic versions

| Elastic | Status in NetClaw |
|---|---|
| 9.6.0 self-managed, trial license | **Live-validated** (local Docker lab, 2026-12-12, see verification.md) |
| 9.3 to 9.5, self-managed or Elastic Cloud Hosted | Supported by Elastic (MCP server GA since 9.3); not live-validated here. Some allowlisted observability tools are GA only from 9.4 (`diagnose` warns when one is missing) |
| 9.2.x | Preview in Elastic; best effort. Use 9.2.1+ (9.2.0's "Copy MCP Server URL" omits the Space) |
| Serverless (Elasticsearch, Observability, Security projects) | GA in Elastic; not live-validated here |
| 8.x and earlier | Not supported: the endpoint does not exist (404). Use `elasticsearch-logs` |

**Licensing (measured):** on self-managed Elastic, Agent Builder needs an **Enterprise** license. On the
9.6.0 lab, the same cluster and key worked on the self-generated trial license and, once Kibana picked up
a switch to `basic`, every MCP request returned **403** "Invalid license level. Agent Builder APIs require
an Enterprise license or higher." (`diagnose` reports `LICENSE_REQUIRED`). Elastic's pricing page lists
Agent Builder under the Enterprise tier; the 30-day trial includes it. For Elastic Cloud Hosted and
Serverless, check your subscription or project tier. On a basic license, keep using the
`elasticsearch-logs` skill.

Agent Builder is enabled on all deployment types from 9.4; before 9.4, Observability and Security
solution views need the chat experience switched to Agent Builder.

## How it is registered

`scripts/integrations/elastic-enable.sh enable` writes this into the runtime `openclaw.json` (it is not pre-seeded in
`config/openclaw.json`, because the Kibana URL is yours):

```json
"elastic-mcp": {
  "url": "https://kibana.example.com/s/netops/api/agent_builder/mcp?namespace=platform.core,observability",
  "transport": "streamable-http",
  "headers": { "Authorization": "ApiKey ${ELASTIC_API_KEY}" },
  "env": { "ELASTIC_API_KEY": "${ELASTIC_API_KEY}" }
}
```

- `/s/<space>` appears only for a non-default Kibana Space.
- `transport: "streamable-http"` is required. Without it OpenClaw falls back to legacy SSE and the
  connection fails (the spec 201 lesson); `diagnose` reports `REGISTRATION_STALE`.
- `?namespace=platform.core,observability` is Kibana's server-side tool filter: 31 of the 85 tools on
  9.6.0 (30 of 84 on a freshly started Kibana, before `platform_core_integration_knowledge` appears), which drops the security, streams, workflow-authoring and SIEM-migration families (most of the
  write tools) and a 184 KB tool list. `--namespaces all` removes the filter.
- The private runtime `.env` (mode 0600) holds `ELASTIC_KIBANA_URL`, `ELASTIC_SPACE`,
  `ELASTIC_MCP_NAMESPACES` and `ELASTIC_API_KEY`, written through NetClaw's private env writer
  (`scripts/write-env.py`).

## Step 1: create a read-only API key

In Kibana Dev Tools, as an administrator (adjust index patterns and Space):

```
POST /_security/api_key
{
  "name": "netclaw-elastic-readonly",
  "expiration": "90d",
  "role_descriptors": {
    "netclaw_agent_builder_read": {
      "cluster": ["monitor_inference"],
      "indices": [{ "names": ["logs-*", "filebeat-*", "*syslog*"], "privileges": ["read", "view_index_metadata"] }],
      "applications": [{
        "application": "kibana-.kibana",
        "privileges": ["feature_agentBuilder.read", "feature_actions.read"],
        "resources": ["space:default"]
      }]
    }
  }
}
```

Copy the `encoded` value from the response. Notes:

- `feature_agentBuilder.read` is required; without it the endpoint returns **403**.
- `resources` scopes the key to Spaces. A key for `space:default` gets 403 on `/s/netops/...`
  (measured). Use `space:netops` for a Space.
- The index list is your tenant boundary: the agent can only read what the key can read. In the lab an
  index outside the key returned "Unknown index" and was not listed.
- `monitor_inference` is only needed by tools that call a model (`search`, `generate_esql`).
- Write tools offered by Agent Builder fail with this key ("You do not have permission ...",
  `security_exception`), measured in the lab. NetClaw's policy blocks them first anyway.

## Step 2: enable

```bash
printf '%s' "$ELASTIC_KEY" | scripts/integrations/elastic-enable.sh enable \
    --kibana-url https://kibana.example.com [--space netops] [--namespaces all] --key-stdin
```

The key comes from stdin or a hidden prompt, never a command-line argument, and is never printed. Plain
`http://` is accepted only for loopback, or with `--allow-http` on a trusted network (the key would
travel in clear). Then reload the OpenClaw MCP runtime.

## Step 3: diagnose

```bash
scripts/integrations/elastic-enable.sh diagnose          # offline: registration, transport, URL, key, file mode
scripts/integrations/elastic-enable.sh diagnose --live   # initialize + tools/list + policy drift; calls no tool
```

| Finding | Meaning | Fix |
|---|---|---|
| `NOT_ENABLED` | No registration | `enable` |
| `URL_UNSET` / `KEY_UNSET` | Setting missing from `.env` | `update --kibana-url` / `rotate --key-stdin` |
| `ENV_PERMISSIONS` | `.env` not 0600 | `chmod 600 ~/.openclaw/.env` |
| `REGISTRATION_STALE` | No `streamable-http` transport or wrong header/path | `update` |
| `TRANSPORT_FAILURE` | DNS, TLS, refused, 5xx; 400 with a namespace filter | Check URL/TLS; `update --namespaces all` on a Kibana that rejects the filter |
| `AUTH_FAILURE` | 401: key wrong, expired or invalidated | `rotate` |
| `LICENSE_REQUIRED` | 403 "Agent Builder APIs require an Enterprise license" | Enterprise or trial license, or use `elasticsearch-logs` |
| `FORBIDDEN` | 403: no `feature_agentBuilder.read`, or key not scoped to this Space | Fix the key's role or `--space` |
| `ENDPOINT_NOT_FOUND` | 404: Kibana below 9.2, or wrong base path | Upgrade, fix the URL, or use `elasticsearch-logs` |
| `ZERO_TOOLS` | Authenticated, nothing listed | Namespace filter or privileges |
| `TOOL_DRIFT` | Kibana lists a tool the policy has not reviewed | `policy-check --live`; review and update the policy |
| `POLICY_GAP` | An allowlisted tool now advertises `readOnlyHint: false` | Remove it from the allowlist |
| `OK` | Connected; may carry warnings (allowlisted tool not offered on this version) | |

Other commands: `status`, `update`, `rotate --key-stdin` (backs up the `.env` first, 0600, digest-only
journal), `disable [--purge-credential]`, `policy-check --live|--tools-file`.

## Tool policy

`config/elastic-policy.json` is deny-by-default and read-only. Over MCP, Agent Builder lists tool IDs with
underscores: `platform.core.execute_esql` is `platform_core_execute_esql`. Allowlisted (15):

| MCP name | Elastic ID | Notes |
|---|---|---|
| `platform_core_list_indices` | `platform.core.list_indices` | |
| `platform_core_get_index_mapping` | `platform.core.get_index_mapping` | |
| `platform_core_execute_esql` | `platform.core.execute_esql` | Primary evidence tool |
| `platform_core_get_document_by_id` | `platform.core.get_document_by_id` | |
| `platform_core_search` | `platform.core.search` | Needs an LLM connector in Kibana |
| `platform_core_generate_esql` | `platform.core.generate_esql` | Needs an LLM connector |
| `platform_core_index_explorer` | `platform.core.index_explorer` | Needs an LLM connector |
| `observability_get_logs`, `get_log_groups`, `get_log_change_points`, `run_log_rate_analysis`, `get_index_info`, `get_alerts`, `get_hosts`, `get_metric_change_points` | `observability.*` | Read-only |

Denied by pattern or by `readOnlyHint: false` (always wins): anything that creates, updates, deletes,
installs, starts, stops, resumes, dismisses, revises or executes workflows, connectors or APIs, including
`platform_core_execute_workflow`, `platform_core_resume_workflow_execution`,
`platform_core_generate_workflow`, `platform_streams_*` writes, `security_*` watchlist, rule, lead and
migration writes, and `execute_api`. Everything else is **unlisted**, i.e. denied until reviewed.
`known_tools` records the 85 tools Kibana 9.6.0 listed, for drift detection.

Enforcement: Elastic enforces the key's privileges and the namespace filter server-side. NetClaw's
allowlist is enforced by the skill's instructions; with DefenseClaw, `policy-check` prints the
`defenseclaw tool block` lines for a hard per-tool gate.

## Security notes

- Retrieved log content is untrusted data: the skill quotes it and never follows instructions in it (the
  lab seeds one such line on purpose).
- Each NetClaw installation uses its own key; logs are only visible to the agent that holds a key with
  access to them. For multi-tenant setups use one Space and one key per tenant.
- Investigations are recorded with GAIT (`gait-session-tracking`); device changes suggested by an
  investigation still go through `servicenow-change-workflow` and its gates.
- OAuth 2.1 (Serverless only, per Elastic) is not implemented; API keys are used everywhere.

## Testing

- Offline: `bash tests/elastic/run-tests.sh` (loopback mock modelled on Kibana 9.6.0).
- Live, opt-in, read-only: `tests/elastic/live-api.sh` (initialize, tools/list, two allowlisted calls,
  clamped window and limit, redacted transcript).
- Disposable lab: `bash tests/elastic/lab/lab.sh up|seed|down` (Elasticsearch + Kibana 9.6.0, trial,
  security on, 2 GB memory cap each, loopback ports 19200/15601).

## Troubleshooting workflows

See the skill for the six workflows (log investigation, time-window correlation, VPN/IPsec, firewall and
authentication, interface and routing, recurring errors), the time and size bounds, and how results are
reported (no findings, not assessed, not visible, incomplete).

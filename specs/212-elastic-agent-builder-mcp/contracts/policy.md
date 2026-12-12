# Contract: `config/elastic-policy.json`

Required keys: `schema_version` (1), `mode` (`deny-by-default`), `read_only` (true), `allow` (list of
`{name, elastic_id, purpose, needs_llm_connector, verified}`), `deny_patterns` (regex list),
`known_tools` (tools/list names the policy was reviewed against).

Classification of a listed tool, in order:
1. a deny pattern matches -> **denied**;
2. `annotations.readOnlyHint == false` and not allowlisted -> **denied**;
3. name in `allow` -> **allowed**;
4. otherwise -> **unlisted** (denied by default until reviewed).

Diagnose: an allowlisted tool advertising `readOnlyHint: false` -> `POLICY_GAP`; a listed tool not in
`known_tools` -> `TOOL_DRIFT`; an allowlisted tool not offered (within the namespace filter) -> warning.

Allowlist (MCP name = Elastic ID with `.` -> `_`): `platform_core_list_indices`, `get_index_mapping`,
`execute_esql`, `get_document_by_id`, `search`*, `generate_esql`*, `index_explorer`*;
`observability_get_logs`, `get_log_groups`, `get_log_change_points`, `run_log_rate_analysis`,
`get_index_info`, `get_alerts`, `get_hosts`, `get_metric_change_points`. (* needs an LLM connector.)

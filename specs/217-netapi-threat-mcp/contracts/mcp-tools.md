# Contract: NetAPI MCP tools used by netapi-threat-check (spec 217)

Source: `coderockers/netapi-mcp@8cbe5dea` `src/tools.ts`, confirmed by live `tools/list` on 2026-12-11 (public endpoint, 9 tools, all `readOnlyHint: true`).

## Public endpoint (9)

| Tool | Input | Skill use | Policy |
|---|---|---|---|
| `check_compromised` | `value` (1-255 chars: IP, domain, hostname or URL) | Primary check | allow |
| `search_new_domains` | `query` (4-100), `days` 1-7, `tld`, `match` `contains`/`starts`, `limit` 1-5000 (100 anon) | Look-alike watch | allow |
| `domain_rank` | `domain` | Context | allow |
| `registrar_info` | `query` | Context | allow |
| `dns_provider_info` | `query` | Context | allow |
| `tld_stats` | `tld` | Context | allow |
| `top_websites` | `tld` or `country`, `limit`, `offset` | Not used by the skill | allow |
| `top_1m` | `limit`, `offset` | Not used by the skill | allow |
| `list_zones` | `min_domains`, `cctld` | Not used by the skill | allow |

## Account endpoint only (4)

| Tool | Skill use | Policy |
|---|---|---|
| `lookup_domain` | Context for a suspicious domain (50/day on a free account) | allow |
| `lookup_ip` | Domains hosted on a public IP (50/day on a free account) | allow |
| `account_info` | Confirm plan and limits | allow |
| `get_download_url` | None: bulk dataset links | **deny** |

## `check_compromised` answer (live, 8.8.8.8)

```json
{
  "value": "8.8.8.8", "type": "ip", "listed_now": false, "listed_ever": false,
  "matched_value": null, "first_seen": null, "last_seen": null,
  "block_reason": null, "threat_type": null, "registrar": null,
  "note": "Not in the compromised IP feed (live list or the last 30 days).",
  "lists": { "page": "https://netapi.com/compromised-ips/", "current": "...", "all_time": "..." },
  "source": "NetAPI Nightwatch compromised IP feed, updated hourly (CC BY 4.0)"
}
```

Classification (`netapi_plan.py classify`):

| Condition | Status |
|---|---|
| `isError` true, or text not a JSON object | `not-assessed` (`rate-limited` when the text mentions a limit or 429, else `tool-error` / `unparseable`) |
| `listed_now is True` | `listed-now` |
| `listed_ever is True` | `listed-earlier` (an IP: within the last 30 days) |
| both `False` | `not-listed` |
| anything else | `not-assessed` (`unparseable`) |

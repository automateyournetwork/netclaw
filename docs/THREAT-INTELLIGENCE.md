# Threat intelligence tools

Install either optional component with `scripts/install.sh --add greynoise-community` or `scripts/install.sh --add threatintel`. Both advertise tools over stdio. A lookup sends its indicator to the corresponding external provider. [NetAPI](#netapi) is a third option: a hosted, keyless remote endpoint that needs only registration.

## GreyNoise Community

Call `greynoise_community_lookup` with a publicly routable IPv4 address. A 404 means GreyNoise has no record for that address. A 429 means the provider rate limit was reached. The API accepts an optional `GREYNOISE_API_KEY`. Set `GREYNOISE_TIMEOUT` to override the default ten-second request timeout (maximum sixty). [Community API](https://docs.greynoise.io/reference/getcommunityip)

## Community threat intelligence

The installer builds the [reviewed community server](https://github.com/aplaceforallmystuff/mcp-threatintel/tree/1f36c2d29877124bd60ac1fe4562b203e3fd3a14) with its npm lockfile. `threatintel_status` reports the providers available in this installation. GreyNoise Community and Feodo Tracker are available without credentials. Set the relevant optional key in the selected runtime environment to enable additional providers.

| Variable | Provider |
| --- | --- |
| GREYNOISE_API_KEY | GreyNoise |
| OTX_API_KEY | AlienVault OTX |
| ABUSEIPDB_API_KEY | AbuseIPDB |
| ABUSECH_AUTH_KEY | abuse.ch URLhaus, ThreatFox and MalwareBazaar |

## NetAPI

[NetAPI](https://netapi.com/) runs a hosted, read-only MCP server ([source](https://github.com/coderockers/netapi-mcp), MIT). NetClaw registers its public endpoint as `netapi-mcp`. Install it with `scripts/install.sh --add netapi`. This is a registration only. Nothing is downloaded, and no key is needed.

```json
"netapi-mcp": {
  "url": "https://mcp.netapi.com/mcp/public",
  "transport": "streamable-http"
}
```

**Provider relationship.** The integration was proposed in issue #397 by the person who operates NetAPI, who disclosed this in the issue. NetClaw has no commercial relationship with NetAPI. The IP list comes from NetAPI's own honeypot sensors. Treat it as one vendor's view and corroborate it with GreyNoise Community or the community threat intelligence server before acting on it.

**Your indicators leave your network.** Every address or domain sent to the public endpoint goes to NetAPI, a third party on the internet. The `netapi-threat-check` skill never sends private or reserved ranges: RFC 1918, CGNAT, loopback, link-local, multicast, documentation, benchmarking, unique-local IPv6, other non-global ranges, and internal names such as `.local`, `.internal`, `.corp` and `.home.arpa`. Operators must decide whether their own and their customers' public addresses may be queried. Pass the prefixes and domain suffixes that must not be sent to the skill's planner with `--exclude`.

| Tool | What it answers |
| --- | --- |
| `check_compromised` | For an IP: `listed_now` means it attacked NetAPI's sensors in the last 48 hours, and `listed_ever` means it was listed in the last 30 days. Both include the attack type and last-seen time. For a domain: whether it is in the malware and phishing domain feed. |
| `search_new_domains` | Domains registered in the last 1-7 days that contain a string. Use it to find look-alikes. |
| `domain_rank`, `registrar_info`, `dns_provider_info`, `tld_stats` | Context for a domain found during an investigation. |
| `top_websites`, `top_1m`, `list_zones` | Reference lists. |

**"Not listed" is not "benign".** A not-listed result means only that the indicator is absent from one vendor's 48-hour sensor list. Targeted attackers, new infrastructure, and sources that never reached NetAPI's sensors are not on it. The skill never reports an "all clear". It reports listed, not listed, not assessed (error or rate limit), excluded (never sent) and not checked (over the cap) separately.

**Rate limits.** Without an account, limits apply per client IP, so NetClaws behind one NAT share them. Lookups are limited to 30 a minute and 1,000 a day, and `search_new_domains` to 6 a minute and 50 a day. The skill checks at most 25 indicators per run by default and runs at most 6 look-alike searches. It stops at the first rate-limit answer.

**Optional token.** A free NetAPI account token raises the limits. It also adds `lookup_domain` and `lookup_ip`, with 50 lookups a day. The token is read from stdin, stored in the private runtime `.env`, and never printed:

```bash
printf '%s' "$TOKEN" | scripts/integrations/netapi-enable.sh account --token-stdin   # account endpoint, Bearer ${NETAPI_TOKEN}
scripts/integrations/netapi-enable.sh diagnose --live                                # initialize + tools/list only
scripts/integrations/netapi-enable.sh public                                         # back to keyless
```

`config/netapi-policy.json` allows the lookup tools and denies `get_download_url`. Re-running the installer may restore the keyless entry; if it does, run `account` again. Token mode is mock-tested only. It has not been validated live.

**Attribution.** NetAPI publishes this data under CC BY 4.0. Reports that use it must include the line "Data: NetAPI (https://netapi.com/), CC BY 4.0".

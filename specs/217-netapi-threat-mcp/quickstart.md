# Quickstart: NetAPI threat check (spec 217)

## 1. Install (registration only)

```bash
scripts/install.sh --add netapi
scripts/integrations/netapi-enable.sh status          # mode: public, endpoint https://mcp.netapi.com/mcp/public
scripts/integrations/netapi-enable.sh diagnose --live # initialize + tools/list only: 9 tools
```

Before the first lookup, decide which addresses may leave your network. Private and reserved ranges are never sent. Your own public prefixes and your customers' prefixes are sent unless you exclude them.

## 2. Check the top denied sources

Ask NetClaw:

> Here are the top 40 denied sources from today's firewall log. Which are known attackers right now? Exclude 198.51.100.0/24, that's ours.

The skill runs the planner, sends at most 25 `check_compromised` calls in one batch, and reports listed-now, listed-earlier, not-listed, not-assessed, excluded and not-checked (over the cap) counts, with the "not listed" caveat and the CC BY 4.0 attribution.

## 3. Look-alike domains

> Did anyone register look-alikes of "acmebank" this week?

At most 6 `search_new_domains` calls per run; results are leads, not verdicts.

## 4. Optional: a free NetAPI token

```bash
printf '%s' "$NETAPI_TOKEN_VALUE" | scripts/integrations/netapi-enable.sh account --token-stdin
scripts/integrations/netapi-enable.sh diagnose --live   # account tool list
scripts/integrations/netapi-enable.sh public            # back to keyless
```

Reload the OpenClaw MCP runtime after switching.

## 5. Tests

```bash
python3 scripts/run-contract-tests.py --suite netapi
NETAPI_LIVE=1 bash tests/netapi/live-api.sh   # opt-in, 5 public requests + one 401 probe
```

# Quickstart: spec 212

```bash
# 1. In Kibana Dev Tools, create a read-only key (role in docs/ELASTIC.md), copy its "encoded" value.
# 2. Register (key from stdin, never on the command line):
printf '%s' "$ELASTIC_KEY" | scripts/integrations/elastic-enable.sh enable --kibana-url https://kibana.example.com --key-stdin
#    optional: --space netops   --namespaces all
# 3. Reload the OpenClaw MCP runtime, then:
scripts/integrations/elastic-enable.sh diagnose --live
scripts/integrations/elastic-enable.sh policy-check --live
# 4. Ask NetClaw: "Investigate the IPsec flaps to 198.51.100.7 in the last 24 hours."
```

Offline tests: `bash tests/elastic/run-tests.sh`. Live lab: see `tests/elastic/live-api.sh` header.

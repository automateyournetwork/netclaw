# Quickstart (administrator, no AI required)

```bash
# Enable (region mandatory; key read from stdin or hidden prompt, never argv)
printf '%s' "$KEY" | scripts/integrations/cisco-iq-enable.sh enable --region us --key-stdin
scripts/integrations/cisco-iq-enable.sh enable --region us --dry-run      # preview, redacted
scripts/integrations/cisco-iq-enable.sh status
scripts/integrations/cisco-iq-enable.sh diagnose            # offline checks
scripts/integrations/cisco-iq-enable.sh diagnose --live     # opt-in network check
printf '%s' "$NEWKEY" | scripts/integrations/cisco-iq-enable.sh rotate --key-stdin
scripts/integrations/cisco-iq-enable.sh update --region emea
scripts/integrations/cisco-iq-enable.sh policy-check --live  # or --tools-file tools.json
scripts/integrations/cisco-iq-enable.sh disable [--purge-credential]
```
Validate offline: `bash tests/cisco-iq/run-tests.sh` and `python3 scripts/reconcile-mcp.py`.
Key guidance (corrected by spec 213): for an unattended agent use a service-account-owned key whose owner has exactly the needed role; it receives discover, describe and query, never mutate. Existing installs: run `scripts/integrations/cisco-iq-enable.sh update` to add `transport: streamable-http`.

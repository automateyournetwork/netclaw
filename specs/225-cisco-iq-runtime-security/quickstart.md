# Quickstart: Spec 225

```bash
printf '%s' "$KEY" | scripts/integrations/cisco-iq-enable.sh enable --region emea --account <account-id> --key-stdin
scripts/integrations/cisco-iq-enable.sh qualify
scripts/integrations/cisco-iq-enable.sh policy-check --live
tests/cisco-iq/run-tests.sh
```

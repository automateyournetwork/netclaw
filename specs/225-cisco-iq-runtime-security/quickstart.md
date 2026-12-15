# Quickstart: Spec 225

```bash
printf '%s' "$KEY" | scripts/cisco-iq-enable.sh enable --region emea --account <account-id> --key-stdin
scripts/cisco-iq-enable.sh qualify
scripts/cisco-iq-enable.sh policy-check --live
tests/cisco-iq/run-tests.sh
```

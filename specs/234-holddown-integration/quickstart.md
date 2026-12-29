# Quickstart (administrator)

```bash
uv tool install holddown==0.48.0
scripts/integrations/holddown-enable.sh enable             # without a policy: prints the `holddown init` command to run, and stops
# run it, edit the policy and the topology file, set up an approver key (docs/HOLDDOWN.md)
scripts/integrations/holddown-enable.sh enable --dry-run
scripts/integrations/holddown-enable.sh enable
openclaw gateway restart
scripts/integrations/holddown-enable.sh diagnose --live
scripts/integrations/holddown-enable.sh disable            # the direct entry again
```

Validate offline: `bash tests/holddown/run-tests.sh`.

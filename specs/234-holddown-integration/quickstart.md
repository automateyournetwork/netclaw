# Quickstart (administrator)

```bash
uv tool install holddown==0.48.0
scripts/holddown-enable.sh enable             # without a policy: prints the `holddown init` command to run, and stops
# run it, edit the policy and the topology file, set up an approver key (docs/HOLDDOWN.md)
scripts/holddown-enable.sh enable --dry-run
scripts/holddown-enable.sh enable
openclaw gateway restart
scripts/holddown-enable.sh diagnose --live
scripts/holddown-enable.sh disable            # the direct entry again
```

Validate offline: `bash tests/holddown/run-tests.sh`.

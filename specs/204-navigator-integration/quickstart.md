# Quickstart (administrator)

```bash
# On the device host: install and set up NAVIGATOR (its own tools; see docs/NAVIGATOR.md)
bash navigator-install.sh --version 0.3.4
navigator-setup
navigator-setup test-approval

# Register with NetClaw
scripts/navigator-enable.sh enable --dry-run
scripts/navigator-enable.sh enable
scripts/navigator-enable.sh hermes --profile <chat profile> --approvals <approval bot profile>   # Hermes

# Check
scripts/navigator-enable.sh status
scripts/navigator-enable.sh diagnose --live
scripts/navigator-enable.sh disable
```
Validate offline: `bash tests/navigator/run-tests.sh`.

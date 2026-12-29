# Quickstart (administrator)

```bash
# On the device host: install and set up NAVIGATOR (its own tools; see docs/NAVIGATOR.md)
bash navigator-install.sh --version 0.4.1
navigator-setup
navigator-setup test-approval

# Register with NetClaw
scripts/integrations/navigator-enable.sh enable --dry-run
scripts/integrations/navigator-enable.sh enable
scripts/integrations/navigator-enable.sh hermes --profile <chat profile> --approvals <approval bot profile>   # Hermes

# Check
scripts/integrations/navigator-enable.sh status
scripts/integrations/navigator-enable.sh diagnose --live
scripts/integrations/navigator-enable.sh disable
```
Validate offline: `bash tests/navigator/run-tests.sh`.

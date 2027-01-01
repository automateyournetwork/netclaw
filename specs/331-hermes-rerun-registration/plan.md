# Plan

**Language**: Python 3 standard library and Bash. **Tests**: pytest (`unit` suite).

1. `scripts/openclaw-to-hermes-mcp.py`: find the block, split generated and existing entries by name, insert the missing ones after the block's last indented line, and send differing ones to the sidecar. Keep the atomic private writer.
2. `scripts/installer-readiness.py`: load the Hermes config with PyYAML or ruamel.yaml, and turn parse errors into the existing "no readiness claim" result.
3. `scripts/lib/install-steps.sh` and `scripts/install.sh`: select the readiness interpreter. Refresh `sourceSha256` in `config/components/effects.json`; no component install function changes.
4. `config/installer-access.json`, `config/components/catalog.json` (then regenerate with `build-catalog.py`) and `scripts/setup.sh`: make the NVD key required.
5. `docs/INSTALLER-READINESS.md`: describe re-runs on Hermes.

**Constitution check**: XI, no new capability, so README counts, SOUL, TOOLS, HUD nodes and new skills do not apply. XIII, warnings print names only and files stay mode 0600. XV, existing entries are never changed. XVI, this spec precedes the code.

**Compatibility**: no migration. Rollback is reverting the commit. Entries already added to `config.yaml` stay valid.

**Release**: patch. The version is finalized with maintainers near merge, because other pull requests are open.

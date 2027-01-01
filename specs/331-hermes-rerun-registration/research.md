# Research

Checked on 2027-01-01 against `main` at `78f2987`.

1. **Registration.** `scripts/openclaw-to-hermes-mcp.py` appends only when no bare `mcp_servers:` line exists. Otherwise it writes everything to the sidecar. It does not recognize `mcp_servers: {}` or `mcp_servers:  # comment`, so it appends a second `mcp_servers` key in those cases. Hermes's YAML loader rejects duplicate keys.
2. **Readiness interpreter.** Issue #559 suggests running readiness with Hermes's interpreter, because Hermes 0.19.0 shipped PyYAML. The revision NetClaw pins now (`818c13be`, in `config/hermes-hud-compatibility.json`) declares `ruamel.yaml` and not PyYAML. Changing the interpreter alone would therefore still fail, so readiness has to accept either library.
3. **Readiness errors.** YAML parse errors are not `ValueError`s, so a malformed config currently ends in a traceback.
4. **NVD key.** The issue proposes changing `config/components/catalog.json`. Readiness does not read `required` from there. It reads `required_env` in `config/installer-access.json`, and `nvd-cve` has none. Both files need the change. [`mcp_nvd/server.py`](https://github.com/marcoeg/mcp-nvd/blob/main/mcp_nvd/server.py) raises `ValueError` at import when the key is unset. `scripts/in2n-profiles.py` already treats the key as required.
5. **Setup engine audit.** `scripts/lib/setup_deploy.py` refuses every component install when `scripts/lib/install-steps.sh` no longer matches `sourceSha256` in `config/components/effects.json`. Any edit to that file needs the hash refreshed. Found during implementation, when the `setup-installer` suite failed.

## Decisions

- **Merge text, not parsed YAML.** Loading and dumping can drop comments; the reporter lost 36 lines that way. The script finds the block's extent and its direct child names, and refuses any other shape.
- **Compare definitions as normalized lines** (indentation, quotes and comments removed). A formatting difference it cannot normalize counts as different. The cost is an unneeded sidecar entry, never an overwrite.
- **Prefer the system `python3` when it has a YAML library**, so hosts that work today do not change.
- **Rejected:** requiring `python3-yaml` as a host package, and overwriting entries that NetClaw generated earlier, because the script cannot tell those from operator edits.

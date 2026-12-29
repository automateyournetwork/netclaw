# Quickstart: Qualys for network devices (spec 216)

Mock-tested, not live-validated. Full guide: [docs/QUALYS.md](../../docs/QUALYS.md).

1. Install the component: `./scripts/install.sh --components qualys` (creates `mcp-servers/qualys-mcp/.venv`).
2. As the account that runs NetClaw, store the read-only Qualys account in the OS keyring:
   `mcp-servers/qualys-mcp/.venv/bin/qualys-cli configure --profile default`
3. Approve the network-device policies: add `QUALYS_PC_POLICY_IDS=<id>,<id>` to `~/.openclaw/.env`
   (find IDs with `mcp-servers/qualys-mcp/.venv/bin/qualys-cli pc policy list --format json`).
4. Check: `scripts/integrations/qualys-admin.sh diagnose` (add `--live` for a read-only `qualys-cli doctor`).
5. Restart the gateway and ask: "Which of our known network devices have vulnerabilities?"
6. Without AI: `scripts/integrations/qualys-admin.sh report --inventory testbed.yaml --live`.

Offline tests: `python3 scripts/run-contract-tests.py --suite qualys --prepare` then `bash tests/qualys/run-tests.sh`.

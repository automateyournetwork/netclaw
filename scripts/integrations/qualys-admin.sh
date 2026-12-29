#!/usr/bin/env bash
# Qualys integration administration (spec 216, issue #394). No logic lives here.
#   tools | policy-check | diagnose [--live] [--keyring-selftest] | report --inventory FILE (--live | --from-dir DIR)
# Secrets are never accepted as arguments and never printed. Credentials live in the OS
# keyring of the account that runs NetClaw (mcp-servers/qualys-mcp/.venv/bin/qualys-cli configure).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/../qualys_netclaw.py" "$@"

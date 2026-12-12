#!/usr/bin/env bash
# NetScaler MCP container administration (spec 218, issue #399). No logic lives here.
#   policy | set-secret | tls-init | up | down | status | diagnose   (run with -h for usage)
# Secrets are read from stdin or a hidden prompt, never from arguments, and never printed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/netscaler_mcp.py" "$@"

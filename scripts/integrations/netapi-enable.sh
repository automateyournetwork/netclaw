#!/usr/bin/env bash
# NetAPI remote MCP administration (spec 217, issue #397). No logic lives here.
#   status | account | public | diagnose | policy-check
# Run with -h for usage. The optional NetAPI token is read from stdin
# (--token-stdin) or a hidden prompt; it is never accepted as an argument and
# never printed. The shipped registration is keyless (public endpoint).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/../netapi.py" "$@"

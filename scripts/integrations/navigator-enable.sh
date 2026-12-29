#!/usr/bin/env bash
# NAVIGATOR change-control MCP for NetClaw (spec 204). No logic lives here.
#   enable | hermes | status | diagnose | disable      (-h for usage)
# Never installs software, reads credentials or approves a change.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/navigator_enable.py" "$@"

#!/usr/bin/env bash
# Holddown change firewall in front of junos-mcp (spec 234). No logic lives here.
#   enable | status | diagnose | disable      (-h for usage)
# Never installs software, reads device logins, writes a policy or approves a change.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/holddown_enable.py" "$@"

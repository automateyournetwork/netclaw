#!/usr/bin/env bash
# Operator-only approval helper for UniFi two-person change sets (spec 305). No logic lives here.
#   [--url URL] [--token-stdin] <controller> <change_set_id>
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/unifi_approve.py" "$@"

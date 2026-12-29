#!/usr/bin/env bash
# UniFi Network integration service control (spec 305). No logic lives here.
#   enable | disable | configure | start | stop | restart | status | diagnose [--live] | migrate-system | migrate-user | remove [--purge]
# Installs nothing: the pinned server comes from install.sh (component `unifi`).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/unifi_enable.py" "$@"

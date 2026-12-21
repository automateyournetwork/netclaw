#!/usr/bin/env bash
# Proxmox VE integration service control (spec 286). No logic lives here.
#   enable | disable | configure | start | stop | restart | status | diagnose [--live] | remove [--purge]
# Installs nothing: the pinned server comes from install.sh (component `proxmox`).
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/proxmox_enable.py" "$@"

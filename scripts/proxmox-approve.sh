#!/usr/bin/env bash
# Operator-only approval helper for Proxmox two-person change sets (spec 286). No logic lives here.
#   guest <cluster> <vmid> <id> | firewall <cluster> <id> --scope S --object O [--node N --vmid V --name X] | ha <cluster> <id> --rule R
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$HERE/proxmox_approve.py" "$@"

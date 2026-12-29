#!/usr/bin/env bash
# Spec 209 T057: R20A cloud entry point.
#   r20a-cloud.sh <gcp|azure|aws> <up|lb|lb-down|down|inventory> [options]   (see labs/cloud/r20a/clouds.py)
# up and lb are billable: they need R20A_GO=<the run's window> and a ledger reservation
# (`python3 labs/cloud/r20a/campaign.py reserve <run> <cloud>`, which stops at $20 projected).
# down, lb-down and inventory are never gated. Never read an exit code through a pipe.
set -euo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
cloud="${1:?cloud: gcp|azure|aws}"; shift
case "$cloud" in gcp|azure|aws) ;; *) echo "unknown cloud $cloud" >&2; exit 2 ;; esac
exec python3 -I "$here/labs/cloud/r20a/clouds.py" "$cloud" "$@"

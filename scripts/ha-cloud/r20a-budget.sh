#!/usr/bin/env bash
# Spec 209 T057: R20A budgets, $25 per cloud with alerts at 50% and 80%.
#   r20a-budget.sh check  [gcp|azure|aws]...   read-only
#   r20a-budget.sh create [gcp|azure|aws]...   needs R20A_GO=W1|W2; the billing account and the
#                                              alert address come from R20A_GCP_BILLING_ACCOUNT and
#                                              R20A_ALERT_EMAIL or private files, never argv
set -euo pipefail
here="$(cd "$(dirname "$0")/../.." && pwd)"
action="${1:?check|create}"; shift
case "$action" in check|create) ;; *) echo "check or create" >&2; exit 2 ;; esac
[ "$#" -gt 0 ] || set -- gcp azure aws
for cloud in "$@"; do
  printf '%s ' "$cloud"
  python3 -I "$here/labs/cloud/r20a/clouds.py" "$cloud" budget "$action"
done

#!/usr/bin/env bash
# Spec 209 T057: R20A Azure driver: up | lb | lb-down | down | inventory (labs/cloud/r20a/clouds.py).
# VMs: Standard_B2s in rg-r20a-<hex4>, tags roadmap=R20A, run-id, expiry, auto-shutdown at expiry.
# LB: Standard public IP, Standard LB, TCP probe 443, rule 443 with SourceIP distribution,
# outbound SNAT disabled, floating IP off. Billable verbs need R20A_GO.
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/r20a-cloud.sh" azure "$@"

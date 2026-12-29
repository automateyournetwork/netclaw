#!/usr/bin/env bash
# Spec 209 T057: R20A GCP driver: up | lb | lb-down | down | inventory (labs/cloud/r20a/clouds.py).
# VMs: e2-medium, labels roadmap=r20a,run-id,expiry, --max-run-duration with DELETE.
# LB: regional TCP health check, unmanaged instance group, EXTERNAL TCP backend service with
# CLIENT_IP affinity, regional static address, forwarding rule on 443. Billable verbs need R20A_GO.
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/r20a-cloud.sh" gcp "$@"

#!/usr/bin/env bash
# Spec 209 T057: R20A AWS driver: up | lb | lb-down | down | inventory (labs/cloud/r20a/clouds.py).
# VMs: t3.medium, tags roadmap=R20A, run-id, expiry, shutdown-behavior terminate plus a
# user-data shutdown at the deadline. LB: internet-facing NLB with its own security group,
# TCP:443 target group with source_ip stickiness. Billable verbs need R20A_GO.
set -euo pipefail
exec "$(cd "$(dirname "$0")" && pwd)/r20a-cloud.sh" aws "$@"

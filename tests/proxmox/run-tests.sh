#!/usr/bin/env bash
# Offline contract tests for the Proxmox VE integration (spec 286).
# No network, no credentials, stdlib only; fake cosign/curl and a stand-in MCP server.
# Live check is opt-in (VM 637 only): scripts/integrations/proxmox-enable.sh diagnose --live
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
FAILED=0
for file in tests/proxmox/test_*.py; do
    [ -e "$file" ] || continue
    t=$(basename "$file" .py)
    echo "== $t"
    python3 -I -m unittest discover -s tests/proxmox -p "$t.py" -t tests/proxmox 2>&1 || FAILED=$((FAILED+1))
done
echo "NEEDS_LIVE_SERVER: live tools/list not run (install the pinned server, then diagnose --live)"
[ "$FAILED" -eq 0 ] && { echo "ALL SUITES PASSED"; exit 0; }
echo "$FAILED SUITE(S) FAILED"; exit 1

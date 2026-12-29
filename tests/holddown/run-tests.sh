#!/usr/bin/env bash
# Offline contract tests for the Holddown integration (spec 234).
# No network, no credentials, stdlib only; stand-in servers answer tools/list.
# Live check is opt-in: scripts/integrations/holddown-enable.sh diagnose --live   (needs Holddown installed)
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.." || exit 1
FAILED=0
for t in test_enable test_docs; do
    echo "== $t"
    python3 -I -m unittest discover -s tests/holddown -p "$t.py" -t tests/holddown 2>&1 || FAILED=$((FAILED+1))
done
echo "NEEDS_LIVE_SERVER: live tools/list not run (install Holddown, then diagnose --live)"
[ "$FAILED" -eq 0 ] && { echo "ALL SUITES PASSED"; exit 0; }
echo "$FAILED SUITE(S) FAILED"; exit 1

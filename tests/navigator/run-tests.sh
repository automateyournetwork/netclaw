#!/usr/bin/env bash
# Offline contract tests for the NAVIGATOR integration (spec 204).
# No network, no credentials, stdlib only; a stand-in navigator-mcp answers tools/list.
# Live check is opt-in: scripts/integrations/navigator-enable.sh diagnose --live   (needs NAVIGATOR installed)
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1
FAILED=0
for t in test_enable test_docs; do
    echo "== $t"
    python3 -I -m unittest discover -s tests/navigator -p "$t.py" -t tests/navigator 2>&1 || FAILED=$((FAILED+1))
done
echo "NEEDS_LIVE_SERVER: live tools/list not run (install NAVIGATOR, then diagnose --live)"
[ "$FAILED" -eq 0 ] && { echo "ALL SUITES PASSED"; exit 0; }
echo "$FAILED SUITE(S) FAILED"; exit 1

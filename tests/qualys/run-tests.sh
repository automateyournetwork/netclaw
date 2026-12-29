#!/usr/bin/env bash
# Offline contract tests for the Qualys integration (spec 216). No network, no credentials.
# test_assess / test_admin: stdlib only. test_launcher: needs the pinned qualys-cli-mcp
# (python3 scripts/dev/run-contract-tests.py --suite qualys --prepare creates that venv);
# the qualys-cli binary is replaced by tests/qualys/stub_qualys_cli.py.
# Live check is opt-in: scripts/integrations/qualys-admin.sh diagnose --live   (needs a configured keyring profile)
# Mock-tested, not live-validated.
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1
PY="${QUALYS_TEST_PYTHON:-python3}"
FAILED=0
LOG="$(mktemp)"
trap 'rm -f "$LOG"' EXIT
for t in test_assess test_admin test_launcher; do
    echo "== $t"
    "$PY" -I -m unittest discover -s tests/qualys -p "$t.py" -t tests/qualys >"$LOG" 2>&1
    rc=$?
    # Drop the server's own INFO logging; keep unittest's report.
    grep -v -E '^(qualys-cli-mcp|mcp\.server\.lowlevel\.server|netclaw-qualys) \|' "$LOG" || true
    [ "$rc" -eq 0 ] || FAILED=$((FAILED+1))
done
if ! "$PY" -I -c "import qualys_mcp" >/dev/null 2>&1; then
    echo "BLOCKED_DEPENDENCY: qualys-cli-mcp not importable by $PY; launcher tests were skipped"
    FAILED=$((FAILED+1))
fi
echo "NEEDS_LIVE_CREDENTIALS: no Qualys subscription exercised (mock-tested, not live-validated)"
[ "$FAILED" -eq 0 ] && { echo "ALL SUITES PASSED"; exit 0; }
echo "$FAILED SUITE(S) FAILED"; exit 1

#!/usr/bin/env bash
# Offline contract tests for the Cisco IQ remote MCP integration (specs 191, 213-215, 223-226, 232; issues #346, #391-#393, #442-#445, #465).
# No network beyond 127.0.0.1 mocks, no credentials, stdlib only. Live checks are opt-in:
#   scripts/integrations/cisco-iq-enable.sh diagnose --live   (needs a real key; never run here)
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1
FAILED=0
for t in test_enable test_operate test_policy_docs test_contract_drift test_query_workflows test_tool_errors test_query_planning test_coverage_rules test_assessment_correctness test_runtime_security test_contract_validation test_read_boundary test_bounded_reads test_upgrade test_scale; do
    echo "== $t"
    python3 -I -m unittest discover -s tests/cisco-iq -p "$t.py" -t tests/cisco-iq 2>&1 || FAILED=$((FAILED+1))
done
echo "NEEDS_LIVE_CREDENTIALS: live Cisco IQ connectivity not run (set CISCO_IQ_API_KEY and use diagnose --live)"
[ "$FAILED" -eq 0 ] && { echo "ALL SUITES PASSED"; exit 0; }
echo "$FAILED SUITE(S) FAILED"; exit 1

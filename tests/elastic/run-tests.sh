#!/usr/bin/env bash
# Offline contract tests for the Elastic Agent Builder MCP integration (spec 212, issue #358).
# No network beyond 127.0.0.1 mocks, no credentials, stdlib only. Live checks are opt-in:
#   tests/elastic/live-api.sh                      (needs ELASTIC_KIBANA_URL + ELASTIC_API_KEY)
#   scripts/integrations/elastic-enable.sh diagnose --live      (against the registered endpoint)
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1
FAILED=0
for t in test_enable test_operate test_policy_docs; do
    echo "== $t"
    python3 -I -W ignore::ResourceWarning -m unittest discover -s tests/elastic -p "$t.py" -t tests/elastic 2>&1 \
        || FAILED=$((FAILED+1))
done
bash -n tests/elastic/live-api.sh tests/elastic/lab/lab.sh || FAILED=$((FAILED+1))
echo "NEEDS_LIVE_CREDENTIALS: live Elastic check not run (set ELASTIC_KIBANA_URL and ELASTIC_API_KEY, run tests/elastic/live-api.sh)"
[ "$FAILED" -eq 0 ] && { echo "ALL SUITES PASSED"; exit 0; }
echo "$FAILED SUITE(S) FAILED"; exit 1

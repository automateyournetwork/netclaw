#!/usr/bin/env bash
# Opt-in, read-only live check of an Elastic Agent Builder MCP endpoint (spec 212).
# Never part of the default offline suite. Needs ELASTIC_KIBANA_URL and
# ELASTIC_API_KEY (or ELASTIC_ENV_FILE naming a private dotenv file); optional
# ELASTIC_SPACE, ELASTIC_MCP_NAMESPACES, ELASTIC_LIVE_INDEX, ELASTIC_LIVE_HOURS,
# ELASTIC_LIVE_LIMIT. Runs initialize, tools/list and two allowlisted read-only
# tool calls; prints a redacted transcript and never prints the key.
#
# Disposable local lab (Docker, Elastic 9.6.0 trial, security on):
#   bash tests/elastic/lab/lab.sh up && bash tests/elastic/lab/lab.sh seed
#   ELASTIC_ENV_FILE="${TMPDIR:-/tmp}/netclaw-elastic-lab.env" ELASTIC_KIBANA_URL=http://127.0.0.1:15601 \
#     ELASTIC_LIVE_INDEX=netclaw-lab-syslog bash tests/elastic/live-api.sh
#   bash tests/elastic/lab/lab.sh down
set -uo pipefail
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$REPO_ROOT" || exit 1
exec python3 -I tests/elastic/live_check.py

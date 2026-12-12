#!/usr/bin/env bash
# Disposable Elastic lab for the opt-in live check (spec 212).
#   lab.sh up      start Elasticsearch + Kibana (trial license, security on, loopback only)
#   lab.sh seed    set kibana_system password, ingest synthetic network syslog,
#                  create a read-only Agent Builder API key -> private state file
#   lab.sh down    remove containers, volumes and network
#
# Secrets are generated per run and kept in a 0600 state file outside the repo
# (ELASTIC_LAB_STATE, default $TMPDIR/netclaw-elastic-lab.env). Nothing is printed.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE="${ELASTIC_LAB_STATE:-${TMPDIR:-/tmp}/netclaw-elastic-lab.env}"
COMPOSE=(docker compose -f "$HERE/docker-compose.yml")
ES="http://127.0.0.1:${ELASTIC_LAB_ES_PORT:-19200}"
KB="http://127.0.0.1:${ELASTIC_LAB_KIBANA_PORT:-15601}"

rand() { python3 -c 'import secrets; print(secrets.token_hex(int(__import__("sys").argv[1])))' "$1"; }

load_state() {
  [ -f "$STATE" ] || { echo "no lab state at $STATE; run: lab.sh up" >&2; exit 2; }
  set -a; . "$STATE"; set +a
}

case "${1:-}" in
  up)
    if [ ! -f "$STATE" ]; then
      umask 077
      {
        echo "ELASTIC_LAB_PASSWORD=$(rand 16)"
        echo "KIBANA_LAB_SYSTEM_PASSWORD=$(rand 16)"
        echo "KIBANA_LAB_KEY=$(rand 32)"
      } > "$STATE"
    fi
    load_state
    "${COMPOSE[@]}" up -d elasticsearch
    "${COMPOSE[@]}" up -d --wait elasticsearch
    # kibana_system must have its password before Kibana starts.
    curl -fsS -u "elastic:$ELASTIC_LAB_PASSWORD" -H 'Content-Type: application/json' \
      -X POST "$ES/_security/user/kibana_system/_password" \
      -d "{\"password\":\"$KIBANA_LAB_SYSTEM_PASSWORD\"}" >/dev/null
    "${COMPOSE[@]}" up -d kibana
    echo "waiting for Kibana..."
    for _ in $(seq 1 90); do
      code=$(curl -s -o /dev/null -w '%{http_code}' -u "elastic:$ELASTIC_LAB_PASSWORD" "$KB/api/status" || true)
      [ "$code" = "200" ] && { echo "Kibana ready"; exit 0; }
      sleep 5
    done
    echo "Kibana did not become ready" >&2; exit 1
    ;;
  seed)
    load_state
    python3 -I "$HERE/seed.py" --es "$ES" --state "$STATE"
    ;;
  down)
    # By project name: works without the state file (no interpolation needed).
    docker compose -p netclaw-elastic-lab down -v --remove-orphans
    rm -f "$STATE"
    ;;
  *)
    sed -n '2,9p' "$0"; exit 2 ;;
esac

#!/usr/bin/env bash
# Start the published Compose file with a local image and check spec 314 acceptance.
# Usage: tests/hostinger/smoke.sh IMAGE   (uses only its own project and volume)
set -euo pipefail
export NETCLAW_IMAGE="${1:?image reference required}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; WORK="$(mktemp -d)"
cp "$ROOT/deploy/hostinger/docker-compose.yml" "$WORK/"; cd "$WORK"
# *.localhost makes Caddy use a private certificate instead of a public CA.
export NETCLAW_DOMAIN=smoke.localhost NETCLAW_HUD_PASSWORD='smoke test $password' NETCLAW_HTTP_PORT=18080 NETCLAW_HTTPS_PORT=18443
compose() { docker compose -p netclaw-smoke-314 "$@"; }
trap 'compose logs --tail 40 2>/dev/null | grep -v "Sign-in link" || true; compose down -v >/dev/null 2>&1; rm -rf "$WORK"' EXIT
LOCAL=http://localhost:3000; PUBLIC=https://smoke.localhost
code() { curl -s -o /dev/null -w '%{http_code}' -k --connect-to smoke.localhost:443:127.0.0.1:18443 --resolve smoke.localhost:443:127.0.0.1 "$@"; }
expect() { local want="$1" name="$2" got; shift 2; got="$(code "$@")"; [ "$got" = "$want" ] || { echo "FAIL $name: $got, expected $want"; exit 1; }; echo "ok   $name"; }
ready() { for _ in $(seq 60); do [ "$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q netclaw)")" = healthy ] && return; sleep 1; done; echo "FAIL not healthy"; exit 1; }

compose up -d --quiet-pull; ready
[ "$(compose exec -T netclaw id -u)" = 1000 ] && echo "ok   runs as non-root"
AUTH=(-u "netclaw:$NETCLAW_HUD_PASSWORD"); DIRECT=(-H 'Sec-Fetch-Site: none')
expect 401 "public page needs the password" "$PUBLIC/"
expect 200 "password opens the page" "${AUTH[@]}" "$PUBLIC/"
expect 401 "password alone does not open the API" "${AUTH[@]}" "$PUBLIC/api/graph"
expect 401 "private address still needs sign-in" "$LOCAL/api/graph"
expect 403 "unknown host is refused" -H 'Host: evil.example' "$LOCAL/api/runtime"
link="$(compose exec -T netclaw netclaw-login)"
expect 303 "one-time link signs in" "${AUTH[@]}" "${DIRECT[@]}" -c jar "$link"
expect 401 "one-time link cannot be reused" "${AUTH[@]}" "${DIRECT[@]}" "$link"
expect 200 "signed-in API works" "${AUTH[@]}" -b jar -H "Origin: $PUBLIC" "$PUBLIC/api/graph"
expect 403 "foreign origin is refused" "${AUTH[@]}" -b jar -H 'Origin: https://smoke.localhost.evil.example' "$PUBLIC/api/graph"

compose exec -T netclaw sh -c 'echo "# operator edit" >> ~/.openclaw/workspace/testbed/testbed.yaml; echo old > ~/.openclaw/.netclaw-image'
compose down >/dev/null 2>&1; compose up -d; ready
compose logs netclaw | grep -q "New image: refreshing" && echo "ok   image refresh ran"
compose exec -T netclaw grep -q "# operator edit" /home/netclaw/.openclaw/workspace/testbed/testbed.yaml && echo "ok   testbed kept"
expect 200 "session survives replacement" "${AUTH[@]}" -b jar "$PUBLIC/api/graph"
trap - EXIT; compose down -v >/dev/null 2>&1; rm -rf "$WORK"
echo PASS

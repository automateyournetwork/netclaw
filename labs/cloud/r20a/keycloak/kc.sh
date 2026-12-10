#!/usr/bin/env bash
# Spec 209 T056: the R20A Keycloak fixture, shared by `pytest -m keycloak` and the matrix cells.
#
#   kc.sh up [--redirect URI]... [--backchannel URL]   start (Docker if available, else native)
#   kc.sh status                                       print the env file path if healthy
#   kc.sh down                                         stop; keep private state
#   kc.sh purge                                        stop and delete all private state
#
# Private state (secrets, TLS, realm import, database) lives in NETCLAW_KC_STATE
# (default ~/.local/share/netclaw/r20a-keycloak, mode 0700). Nothing secret is ever
# passed on a command line or written into the repository. After `up`:
#   set -a; . "$NETCLAW_KC_STATE/env"; set +a     # exports NETCLAW_KEYCLOAK_URL
#
# Native mode (no Docker) needs a Keycloak distribution and a JDK 21:
#   NETCLAW_KC_DIST=<dir with bin/kc.sh>  NETCLAW_KC_JAVA=<JAVA_HOME>
# Cloud cells set NETCLAW_KC_HOSTNAME to the VM's public name and NETCLAW_KC_BIND=0.0.0.0.
set -euo pipefail

KC_VERSION=26.8.2
IMAGE="quay.io/keycloak/keycloak:${KC_VERSION}"
CONTAINER=netclaw-r20a-keycloak
HERE="$(cd "$(dirname "$0")" && pwd)"
STATE="${NETCLAW_KC_STATE:-$HOME/.local/share/netclaw/r20a-keycloak}"
PORT="${NETCLAW_KC_PORT:-48420}"
HOST="${NETCLAW_KC_HOSTNAME:-127.0.0.1}"
BIND="${NETCLAW_KC_BIND:-127.0.0.1}"
URL="https://${HOST}:${PORT}"
export NETCLAW_KC_STATE="$STATE"

die() { echo "kc.sh: $*" >&2; exit 1; }
admin() { python3 -I "$HERE/admin.py" "$@"; }
have_docker() { command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; }

tls() {
  local d="$STATE/tls"
  [ -s "$d/server.pem" ] && return
  mkdir -p "$d" && chmod 700 "$d"
  local san="IP:127.0.0.1,DNS:localhost"
  case "$HOST" in 127.0.0.1|localhost) ;; *[!0-9.]*) san="$san,DNS:$HOST" ;; *) san="$san,IP:$HOST" ;; esac
  (umask 077
   openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 7 \
     -subj "/CN=NetClaw R20A fixture CA" -keyout "$d/ca.key" -out "$d/ca.pem" \
     -addext basicConstraints=critical,CA:TRUE -addext keyUsage=critical,keyCertSign \
     -addext subjectKeyIdentifier=hash -addext authorityKeyIdentifier=keyid:always >/dev/null 2>&1
   openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -subj "/CN=$HOST" \
     -keyout "$d/server.key" -out "$d/server.csr" >/dev/null 2>&1
   # Strict X.509 verifiers (Python 3.13+ defaults) need the key identifiers.
   printf 'subjectAltName=%s\nextendedKeyUsage=serverAuth\nkeyUsage=critical,digitalSignature\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid:always\n' "$san" > "$d/ext.cnf"
   openssl x509 -req -in "$d/server.csr" -CA "$d/ca.pem" -CAkey "$d/ca.key" -CAcreateserial \
     -days 7 -extfile "$d/ext.cnf" -out "$d/server.pem" >/dev/null 2>&1)
  chmod 644 "$d/server.pem" "$d/ca.pem"   # certificates only; keys stay 0600 in a 0700 directory
}

bootstrap_env() {
  (umask 077
   python3 -I -c 'import json,sys; s=json.load(open(sys.argv[1]))
print("KC_BOOTSTRAP_ADMIN_USERNAME="+s["admin_username"]); print("KC_BOOTSTRAP_ADMIN_PASSWORD="+s["admin_password"])' \
     "$STATE/secrets.json" > "$STATE/bootstrap.env")
}

wait_ready() {
  local i
  for i in $(seq 1 120); do
    if curl -fsS --cacert "$STATE/tls/ca.pem" "$URL/realms/netclaw-r20a/.well-known/openid-configuration" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}

up() {
  local redirects=() backchannel=()
  while [ $# -gt 0 ]; do
    case "$1" in
      --redirect) redirects+=(--redirect "$2"); shift 2 ;;
      --backchannel) backchannel=(--backchannel "$2"); shift 2 ;;
      *) die "unknown option $1" ;;
    esac
  done
  [ ${#redirects[@]} -gt 0 ] || redirects=(--redirect "https://localhost:48443/auth/sso/callback/keycloak")
  if curl -ksS -o /dev/null --max-time 3 "$URL/" 2>/dev/null; then
    die "something already answers at $URL; run kc.sh down first"
  fi
  mkdir -p "$STATE" && chmod 700 "$STATE"
  admin init-secrets
  admin render "${redirects[@]}" "${backchannel[@]}"
  tls
  bootstrap_env
  local opts=(start --import-realm --hostname="$URL" --http-enabled=false --https-port=8443
              --https-certificate-file=/tls/server.pem --https-certificate-key-file=/tls/server.key
              --health-enabled=true)
  if have_docker; then
    docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
    # Run as the host uid (group 0, which the image supports) so the 0600 key stays private.
    docker run -d --name "$CONTAINER" --user "$(id -u):0" --label roadmap=R20A --label "expires=$(date -u -v+1d +%Y-%m-%dT%H:%MZ 2>/dev/null || date -u -d '+1 day' +%Y-%m-%dT%H:%MZ)" \
      --env-file "$STATE/bootstrap.env" -p "$BIND:$PORT:8443" \
      -v "$STATE/tls:/tls:ro" -v "$STATE/import:/opt/keycloak/data/import:ro" \
      "$IMAGE" "${opts[@]}" >/dev/null
    echo docker > "$STATE/mode"
  else
    local dist="${NETCLAW_KC_DIST:-}" java="${NETCLAW_KC_JAVA:-}"
    [ -x "$dist/bin/kc.sh" ] || die "Docker is not running; set NETCLAW_KC_DIST to a Keycloak $KC_VERSION distribution"
    [ -x "$java/bin/java" ] || die "Docker is not running; set NETCLAW_KC_JAVA to a JDK 21 home"
    if [ ! -x "$STATE/dist/bin/kc.sh" ]; then
      cp -R "$dist" "$STATE/dist"
      # A fresh realm database: a copied one keeps its own master admin and ignores the bootstrap.
      rm -rf "$STATE/dist/data"
    fi
    rm -rf "$STATE/dist/data/import" && mkdir -p "$STATE/dist/data/import"
    cp "$STATE/import/"*.json "$STATE/dist/data/import/"
    local native=("${opts[@]/\/tls\//$STATE/tls/}")
    (umask 077; set -a; . "$STATE/bootstrap.env"; set +a
     JAVA_HOME="$java" nohup "$STATE/dist/bin/kc.sh" "${native[@]/--https-port=8443/--https-port=$PORT}" \
       --http-host="$BIND" > "$STATE/keycloak.log" 2>&1 &
     echo $! > "$STATE/pid")
    echo native > "$STATE/mode"
  fi
  wait_ready || die "Keycloak did not become ready at $URL (see $STATE/keycloak.log or docker logs $CONTAINER)"
  rm -f "$STATE/bootstrap.env"   # the admin exists now; the bootstrap secret file is not kept
  (umask 077; printf 'NETCLAW_KEYCLOAK_URL=%s\nNETCLAW_KEYCLOAK_CA=%s\nNETCLAW_KC_STATE=%s\n' \
     "$URL" "$STATE/tls/ca.pem" "$STATE" > "$STATE/env")
  echo "$STATE/env"
}

down() {
  [ -d "$STATE" ] || return 0
  case "$(cat "$STATE/mode" 2>/dev/null)" in
    docker) docker rm -f "$CONTAINER" >/dev/null 2>&1 || true ;;
    native)
      if [ -s "$STATE/pid" ]; then
        local pid i; pid="$(cat "$STATE/pid")"
        kill "$pid" 2>/dev/null || true
        # TERM returns at once; wait for the JVM to exit so a following `up` cannot reach it.
        for i in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
        kill -9 "$pid" 2>/dev/null || true
      fi
      rm -f "$STATE/pid" ;;
  esac
  rm -f "$STATE/mode" "$STATE/env"
}

case "${1:-}" in
  up) shift; up "$@" ;;
  status) [ -s "$STATE/env" ] && wait_ready && echo "$STATE/env" ;;
  down) down ;;
  purge)
    down
    case "$STATE" in *r20a-keycloak*) rm -rf "$STATE" ;; *) die "refusing to delete $STATE" ;; esac ;;
  *) sed -n '2,17p' "$0"; exit 2 ;;
esac

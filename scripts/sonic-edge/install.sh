#!/usr/bin/env bash
# Guided install for the NetClaw edge agent on SONiC (EdgeCore).
#
#   scripts/sonic-edge/install.sh --check
#   scripts/sonic-edge/install.sh install
#   scripts/sonic-edge/install.sh status
#   scripts/sonic-edge/install.sh uninstall
#   scripts/sonic-edge/install.sh --dry-run install
#
# Workstation settings come from .env (mode 0600):
#   SONIC_HOST SONIC_USER SONIC_SSH_KEY SONIC_PASSWORD
# The model key, if you have one, is SONIC_MODEL_API_KEY or ANTHROPIC_API_KEY.
# This script never prints secrets. It never reloads the switch and never
# touches SONiC feature containers (bgp, swss, syncd and the rest).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

CMD=""
CHECK=0
DRY=0
ASSUME_YES=0
while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
    --dry-run) DRY=1 ;;
    --yes|-y) ASSUME_YES=1 ;;
    install|status|uninstall|check) CMD="$1" ;;
    -h|--help)
      sed -n '2,16p' "$0"
      exit 0
      ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
[ "$CHECK" = 1 ] && CMD=check
[ -n "$CMD" ] || CMD=install

ENVF="$ROOT/.env"
say() { printf "  %s\n" "$*"; }
ok() { printf "  ok  %s\n" "$*"; }
warn() { printf "  !   %s\n" "$*"; }
bad() { printf "  err %s\n" "$*"; }
step() { printf "\n== %s ==\n" "$*"; }

env_get() {
  local key="$1"
  [ -f "$ENVF" ] || return 0
  python3 - "$ENVF" "$key" <<'PY'
import sys
path, key = sys.argv[1], sys.argv[2]
for line in open(path, encoding="utf-8"):
    line = line.strip()
    if not line or line.startswith("#") or "=" not in line:
        continue
    name, value = line.split("=", 1)
    name = name.replace("export ", "").strip()
    if name == key:
        print(value.strip().strip('"').strip("'"))
        break
PY
}

need_env_mode() {
  if [ -f "$ENVF" ]; then
    perm="$(stat -c '%a' "$ENVF" 2>/dev/null || stat -f '%Lp' "$ENVF")"
    if [ "$perm" != "600" ]; then
      warn ".env mode is $perm; setting it to 600"
      chmod 600 "$ENVF" || true
    fi
  fi
}

ssh_base() {
  local host user key
  host="$(env_get SONIC_HOST)"
  user="$(env_get SONIC_USER)"
  user="${user:-admin}"
  key="$(env_get SONIC_SSH_KEY)"
  SSH=(ssh -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8)
  SCP=(scp -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8)
  if [ -n "$key" ]; then
    SSH+=(-i "$key")
    SCP+=(-i "$key")
  fi
  TARGET="${user}@${host}"
}

remote() {
  if [ "$DRY" = 1 ]; then
    say "dry-run ssh $TARGET $*"
    return 0
  fi
  "${SSH[@]}" "$TARGET" "$@"
}

check_workstation() {
  step "Workstation"
  local fail=0
  if command -v python3 >/dev/null 2>&1; then ok "python3 $(python3 --version 2>&1)"; else bad "python3 is required"; fail=1; fi
  if command -v ssh >/dev/null 2>&1; then ok "ssh present"; else bad "ssh is required"; fail=1; fi
  if command -v scp >/dev/null 2>&1; then ok "scp present"; else bad "scp is required"; fail=1; fi
  if command -v docker >/dev/null 2>&1; then ok "docker present (needed to build the image)"; else warn "docker is missing; you can still copy a prebuilt tar"; fi
  need_env_mode
  local host; host="$(env_get SONIC_HOST)"
  if [ -n "$host" ]; then ok "SONIC_HOST is set"; else bad "SONIC_HOST is missing from .env"; fail=1; fi
  return $fail
}

check_switch() {
  step "Switch (read-only)"
  ssh_base
  if [ "$DRY" = 1 ]; then
    say "dry-run: would SSH to $TARGET and read show version, docker and CPU"
    return 0
  fi
  remote "show version"
  remote "uname -m; docker info >/dev/null && echo docker-ok; python3 --version"
  if remote "show version" | grep -qi sonic; then
    ok "SONiC CLI answered"
  else
    bad "show version did not look like SONiC"
    return 1
  fi
  platform="$(remote "show platform summary" || true)"
  printf "%s\n" "$platform"
  if printf "%s\n" "$platform" | grep -qiE 'edgecore|accton'; then
    ok "platform looks like EdgeCore / Accton"
  else
    warn "platform summary did not mention EdgeCore or Accton; continuing only because this is a lab path"
  fi
}

stage_bundle() {
  BUNDLE="$(mktemp -d)"
  trap 'rm -rf "$BUNDLE"' EXIT
  cp "$ROOT/deploy/sonic-edge/on-switch.sh" \
     "$ROOT/deploy/sonic-edge/collector.py" \
     "$ROOT/deploy/sonic-edge/policy.py" \
     "$ROOT/deploy/sonic-edge/sonic-edge.service" \
     "$ROOT/deploy/sonic-edge/sonic-edge-collector.service" \
     "$ROOT/deploy/sonic-edge/edge.env.example" \
     "$BUNDLE/"
  cp "$ROOT/deploy/sonic-edge/edge.env.example" "$BUNDLE/edge.env"
  umask 077
  : > "$BUNDLE/edge.secrets.env"
  key="$(env_get SONIC_MODEL_API_KEY)"
  [ -n "$key" ] || key="$(env_get ANTHROPIC_API_KEY)"
  if [ -n "$key" ]; then
    printf "ANTHROPIC_API_KEY=%s\n" "$key" >> "$BUNDLE/edge.secrets.env"
    if ! grep -q '^NETCLAW_MODEL_PROVIDER=' "$BUNDLE/edge.env"; then
      printf "NETCLAW_MODEL_PROVIDER=anthropic\n" >> "$BUNDLE/edge.env"
    fi
  fi
  chmod 600 "$BUNDLE/edge.secrets.env"
  arch="$(remote "uname -m" | tr -d '\r')"
  case "$arch" in
    x86_64|amd64) tarname=netclaw-sonic-edge-amd64.tar ;;
    aarch64|arm64) tarname=netclaw-sonic-edge-arm64.tar ;;
    *)
      if [ "$DRY" = 1 ]; then tarname=netclaw-sonic-edge-amd64.tar
      else bad "unsupported remote architecture: $arch"; exit 1
      fi
      ;;
  esac
  if [ ! -f "$ROOT/build/sonic-edge/$tarname" ]; then
    if [ "$DRY" = 1 ]; then
      say "dry-run: would build $tarname"
    else
      "$ROOT/deploy/sonic-edge/build.sh"
    fi
  fi
  if [ "$DRY" != 1 ]; then
    cp "$ROOT/build/sonic-edge/$tarname" "$BUNDLE/"
  fi
}

do_install() {
  check_workstation
  check_switch
  ssh_base
  if [ "$ASSUME_YES" != 1 ] && [ "$DRY" != 1 ]; then
    printf "Install the edge container on %s now? [y/N] " "$TARGET"
    read -r ans
    case "$ans" in y|Y|yes) ;; *) say "nothing changed"; exit 0 ;; esac
  fi
  step "Copy and start"
  stage_bundle
  if [ "$DRY" = 1 ]; then
    say "dry-run: would copy the bundle to /tmp/sonic-edge and run load + start"
    return 0
  fi
  remote "rm -rf /tmp/sonic-edge && mkdir -p /tmp/sonic-edge"
  "${SCP[@]}" -r "$BUNDLE/." "$TARGET:/tmp/sonic-edge/"
  remote "sudo bash /tmp/sonic-edge/on-switch.sh load && sudo bash /tmp/sonic-edge/on-switch.sh start"
  remote "rm -f /tmp/sonic-edge/netclaw-sonic-edge-*.tar /tmp/sonic-edge/edge.secrets.env"
  ok "installed. Health: curl http://$(env_get SONIC_HOST):9108/healthz"
}

do_status() {
  ssh_base
  check_workstation || true
  if [ "$DRY" = 1 ]; then
    say "dry-run: would run on-switch.sh status"
    return 0
  fi
  remote "sudo bash /opt/sonic-edge/on-switch.sh status || sudo bash /tmp/sonic-edge/on-switch.sh status"
}

do_uninstall() {
  ssh_base
  if [ "$ASSUME_YES" != 1 ] && [ "$DRY" != 1 ]; then
    printf "Remove the edge container and its files from %s? [y/N] " "$TARGET"
    read -r ans
    case "$ans" in y|Y|yes) ;; *) say "nothing changed"; exit 0 ;; esac
  fi
  if [ "$DRY" = 1 ]; then
    say "dry-run: would run on-switch.sh uninstall"
    return 0
  fi
  remote "sudo bash /opt/sonic-edge/on-switch.sh uninstall"
}

case "$CMD" in
  check) check_workstation; check_switch ;;
  install) do_install ;;
  status) do_status ;;
  uninstall) do_uninstall ;;
esac

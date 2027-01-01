#!/bin/bash
# Run on the SONiC switch as root (or with sudo).
#   load       docker load the image tar for this CPU
#   start      install units, start the collector and the container
#   status     collector, container and health
#   stop       stop the container and collector; leave files in place
#   uninstall  stop, disable units, remove the container, image and /opt/sonic-edge
# Settings live in edge.env beside this script. Secrets live in edge.secrets.env.
set -euo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
home=$(cd "$(dirname "$0")" && pwd)
samples=/var/lib/sonic-edge/samples
data=/var/lib/sonic-edge/data
image=netclaw-sonic-edge:latest

need_root() {
  if [ "$(id -u)" -ne 0 ]; then
    echo "run as root: sudo $0 $*" >&2
    exit 1
  fi
}

ensure_files() {
  install -d -m 755 /opt/sonic-edge "$samples"
  install -d -o 10001 -g 10001 -m 700 "$data"
  if [ "$home" != /opt/sonic-edge ]; then
    install -m 755 "$home/on-switch.sh" /opt/sonic-edge/on-switch.sh
    install -m 644 "$home/collector.py" /opt/sonic-edge/collector.py
    install -m 644 "$home/policy.py" /opt/sonic-edge/policy.py
    install -m 644 "$home/sonic-edge.service" /opt/sonic-edge/sonic-edge.service
    install -m 644 "$home/sonic-edge-collector.service" /opt/sonic-edge/sonic-edge-collector.service
    if [ -f "$home/edge.env" ]; then
      install -m 644 "$home/edge.env" /opt/sonic-edge/edge.env
    fi
    if [ -f "$home/edge.secrets.env" ]; then
      install -m 600 "$home/edge.secrets.env" /opt/sonic-edge/edge.secrets.env
    fi
  fi
  if [ ! -f /opt/sonic-edge/edge.env ]; then
    install -m 644 "$home/edge.env.example" /opt/sonic-edge/edge.env 2>/dev/null || true
  fi
  if [ ! -f /opt/sonic-edge/edge.env ]; then
    cat > /opt/sonic-edge/edge.env <<'EOF'
NETCLAW_SONIC_MODE=read-only
NETCLAW_SONIC_PORT=9108
NETCLAW_SONIC_MEMORY=512m
NETCLAW_SONIC_CPUS=1.0
EOF
    chmod 644 /opt/sonic-edge/edge.env
  fi
  if [ ! -f /opt/sonic-edge/edge.secrets.env ]; then
    install -m 600 /dev/null /opt/sonic-edge/edge.secrets.env
  fi
  chmod 600 /opt/sonic-edge/edge.secrets.env
}

load_image() {
  arch=$(uname -m)
  case "$arch" in
    x86_64|amd64) tar="$home/netclaw-sonic-edge-amd64.tar" ;;
    aarch64|arm64) tar="$home/netclaw-sonic-edge-arm64.tar" ;;
    *) echo "unsupported CPU architecture: $arch" >&2; exit 1 ;;
  esac
  if [ ! -f "$tar" ] && [ -f "$home/netclaw-sonic-edge.tar" ]; then
    tar="$home/netclaw-sonic-edge.tar"
  fi
  [ -f "$tar" ] || { echo "missing image archive $tar" >&2; exit 1; }
  loaded=$(docker load -i "$tar" | awk -F': ' '/Loaded image/{print $2; exit}')
  [ -n "$loaded" ] || { echo "docker load did not report an image name" >&2; exit 1; }
  docker tag "$loaded" "$image"
  docker image inspect "$image" >/dev/null
}

install_units() {
  install -m 644 /opt/sonic-edge/sonic-edge-collector.service /etc/systemd/system/sonic-edge-collector.service
  install -m 644 /opt/sonic-edge/sonic-edge.service /etc/systemd/system/sonic-edge.service
  systemctl daemon-reload
}

health() {
  port=$(awk -F= '/^NETCLAW_SONIC_PORT=/{print $2}' /opt/sonic-edge/edge.env 2>/dev/null || true)
  port=${port:-9108}
  if command -v curl >/dev/null 2>&1; then
    curl -fsS "http://127.0.0.1:${port}/healthz" || true
  else
    python3 - "$port" <<'PY'
import sys, urllib.request
port = sys.argv[1]
print(urllib.request.urlopen("http://127.0.0.1:%s/healthz" % port, timeout=5).read().decode())
PY
  fi
}

case "${1:-}" in
  load)
    need_root
    load_image
    ;;
  start)
    need_root
    ensure_files
    docker image inspect "$image" >/dev/null
    python3 /opt/sonic-edge/collector.py --out "$samples/snapshot.json"
    install_units
    systemctl enable --now sonic-edge-collector.service
    systemctl enable --now sonic-edge.service
    sleep 2
    health
    ;;
  status)
    echo "collector: $(systemctl is-active sonic-edge-collector.service 2>/dev/null || echo inactive)"
    echo "container unit: $(systemctl is-active sonic-edge.service 2>/dev/null || echo inactive)"
    docker ps --filter name=netclaw-sonic-edge --format '{{.Names}} {{.Status}} {{.Ports}}' || true
    health
    ;;
  stop)
    need_root
    systemctl stop sonic-edge.service 2>/dev/null || docker rm -f netclaw-sonic-edge >/dev/null 2>&1 || true
    systemctl stop sonic-edge-collector.service 2>/dev/null || true
    ;;
  uninstall)
    need_root
    systemctl disable --now sonic-edge.service 2>/dev/null || true
    systemctl disable --now sonic-edge-collector.service 2>/dev/null || true
    docker rm -f netclaw-sonic-edge >/dev/null 2>&1 || true
    docker rmi "$image" >/dev/null 2>&1 || true
    rm -f /etc/systemd/system/sonic-edge.service /etc/systemd/system/sonic-edge-collector.service
    systemctl daemon-reload || true
    rm -rf /opt/sonic-edge /var/lib/sonic-edge
    echo "removed the SONiC edge agent, its units and its local data"
    ;;
  *)
    echo "usage: $0 load|start|status|stop|uninstall" >&2
    exit 2
    ;;
esac

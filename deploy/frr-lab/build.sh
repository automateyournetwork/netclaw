#!/usr/bin/env bash
# Build the FRR lab router as a linux/amd64 docker-archive for `app-hosting install appid frr_lab package usbflash1:frr-lab.tar`.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; OUT="${1:-$ROOT/build/frr-lab}"; mkdir -p "$OUT"
rm -rf "$ROOT/deploy/frr-lab/lldp-src"; cp -R "$ROOT/mcp-servers/protocol-mcp/lldp" "$ROOT/deploy/frr-lab/lldp-src"; find "$ROOT/deploy/frr-lab/lldp-src" -name __pycache__ -prune -exec rm -rf {} +
trap 'rm -rf "$ROOT/deploy/frr-lab/lldp-src"' EXIT
B="${NETCLAW_EDGE_BUILDER:-netclaw-edge}"
docker buildx inspect "$B" >/dev/null 2>&1 || { echo "creating the Docker builder $B"; docker buildx create --name "$B" --driver docker-container >/dev/null; }
docker buildx build --builder "$B" --platform linux/amd64 --build-arg FRR_TAG="${FRR_TAG:-10.2.1}" -f "$ROOT/deploy/frr-lab/Dockerfile" \
  --output "type=docker,dest=$OUT/frr-lab.tar,name=${FRR_IMAGE_NAME:-frr-lab:dev}" "$ROOT/deploy/frr-lab"
echo "built $OUT/frr-lab.tar ($(( $(stat -f%z "$OUT/frr-lab.tar" 2>/dev/null || stat -c%s "$OUT/frr-lab.tar") /1024/1024 )) MB)"

#!/usr/bin/env bash
# Build the FRR lab router as a linux/amd64 docker-archive for `app-hosting install appid frr_lab package usbflash1:frr-lab.tar`.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; OUT="${1:-$ROOT/build/frr-lab}"; mkdir -p "$OUT"
docker buildx build --builder "${NETCLAW_EDGE_BUILDER:-netclaw-edge}" --platform linux/amd64 -f "$ROOT/deploy/frr-lab/Dockerfile" \
  --output "type=docker,dest=$OUT/frr-lab.tar,name=frr-lab:dev" "$ROOT/deploy/frr-lab"
echo "built $OUT/frr-lab.tar ($(( $(stat -f%z "$OUT/frr-lab.tar" 2>/dev/null || stat -c%s "$OUT/frr-lab.tar") /1024/1024 )) MB)"

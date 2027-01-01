#!/usr/bin/env bash
# Build the Edge Border image for linux/amd64 and write a docker-archive tarball for `app-hosting install`.
# Usage: deploy/catalyst-edge/build.sh [outdir]   (stages only the files the image needs; never copies .env)
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/build/catalyst-edge}"; TAG="netclaw-edge:${NETCLAW_EDGE_TAG:-dev}"
STAGE="$(mktemp -d)"; trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/mcp-servers" "$STAGE/deploy" "$OUT"
rsync -a --exclude __pycache__ --exclude '*.pyc' "$ROOT/mcp-servers/catalyst-edge-mcp" "$STAGE/mcp-servers/"
rsync -a "$ROOT/deploy/catalyst-edge" "$STAGE/deploy/"
# A value that is a call to the secret getter (e.g. ANTHROPIC_API_KEY=secret("anthropic-key") in eos/agent.py) is code, not a stored secret.
if grep -R -I -n -E '(C9K_PASSWORD|ANTHROPIC_API_KEY|GODADDY_PAT)=[^[:space:]]+' "$STAGE" 2>/dev/null | grep -v -E '=secret\(' | grep -q .; then
  echo "hygiene: a secret-like assignment is in the build context; refusing to build" >&2; exit 1
fi
B="${NETCLAW_EDGE_BUILDER:-netclaw-edge}"
docker buildx inspect "$B" >/dev/null 2>&1 || { echo "creating the Docker builder $B"; docker buildx create --name "$B" --driver docker-container >/dev/null; }
docker buildx build --builder "$B" --platform linux/amd64 -f "$STAGE/deploy/catalyst-edge/Dockerfile" \
  --label "org.opencontainers.image.version=$(cat "$ROOT/VERSION")" \
  --output "type=docker,dest=$OUT/netclaw-edge.tar,name=$TAG" "$STAGE"
SIZE=$(stat -f%z "$OUT/netclaw-edge.tar" 2>/dev/null || stat -c%s "$OUT/netclaw-edge.tar")
echo "built $OUT/netclaw-edge.tar ($((SIZE/1024/1024)) MB)"
[ "$SIZE" -le $((2500*1024*1024)) ] || { echo "image exceeds the 2.5 GB budget" >&2; exit 1; }

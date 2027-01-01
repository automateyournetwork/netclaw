#!/usr/bin/env bash
# Build the SONiC edge image for linux/amd64 and linux/arm64 and write one
# docker-archive tarball per architecture. Never copies .env or secrets.
# Usage: deploy/sonic-edge/build.sh [outdir]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${1:-$ROOT/build/sonic-edge}"
TAG="netclaw-sonic-edge:${NETCLAW_SONIC_TAG:-dev}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE/deploy/sonic-edge" "$OUT"
cp "$ROOT/deploy/sonic-edge/Dockerfile" \
   "$ROOT/deploy/sonic-edge/policy.py" \
   "$ROOT/deploy/sonic-edge/agent.py" \
   "$ROOT/deploy/sonic-edge/start.sh" \
   "$STAGE/deploy/sonic-edge/"
if grep -R -I -n -E '(SONIC_PASSWORD|ANTHROPIC_API_KEY|OPENAI_API_KEY|NETCLAW_MODEL_API_KEY)=[^[:space:]]+' "$STAGE" 2>/dev/null | grep -q .; then
  echo "hygiene: a secret-like assignment is in the build context; refusing to build" >&2
  exit 1
fi
if ! command -v docker >/dev/null 2>&1; then
  echo "docker is required to build the image" >&2
  exit 1
fi
DOCKER=(docker)
if ! docker info >/dev/null 2>&1; then
  if sudo -n docker info >/dev/null 2>&1; then
    DOCKER=(sudo docker)
  else
    echo "docker is installed but the daemon is not reachable" >&2
    exit 1
  fi
fi
B="${NETCLAW_SONIC_BUILDER:-netclaw-sonic-edge}"
if "${DOCKER[@]}" buildx version >/dev/null 2>&1; then
  "${DOCKER[@]}" buildx inspect "$B" >/dev/null 2>&1 || "${DOCKER[@]}" buildx create --name "$B" --driver docker-container >/dev/null
  BUILD=("${DOCKER[@]}" buildx build --builder "$B")
else
  BUILD=("${DOCKER[@]}" build)
fi
VERSION="$(cat "$ROOT/VERSION")"
for arch in amd64 arm64; do
  dest="$OUT/netclaw-sonic-edge-${arch}.tar"
  echo "building $TAG for linux/$arch"
  "${BUILD[@]}" --platform "linux/$arch" -f "$STAGE/deploy/sonic-edge/Dockerfile" \
    --label "org.opencontainers.image.version=$VERSION" \
    --label "org.opencontainers.image.title=netclaw-sonic-edge" \
    --output "type=docker,dest=$dest,name=$TAG" "$STAGE"
  SIZE=$(stat -c%s "$dest" 2>/dev/null || stat -f%z "$dest")
  echo "built $dest ($((SIZE/1024/1024)) MB)"
  [ "$SIZE" -le $((400*1024*1024)) ] || { echo "image exceeds the 400 MB budget" >&2; exit 1; }
done

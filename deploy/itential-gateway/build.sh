#!/usr/bin/env bash
# Build the NetClaw-on-Itential-Gateway image (spec 222).
# Stages a build context from git-tracked (and modified) files only, so no local
# secrets, node_modules or untracked state can enter the image. Never prunes.
set -euo pipefail
: "${GATEWAY5_IMAGE:?set GATEWAY5_IMAGE to the upstream Itential Gateway 5 image (5.5.x, amd64)}"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TAG="${NETCLAW_IMAGE_TAG:-netclaw-itential-gateway:dev}"
NEED_GB="${NETCLAW_BUILD_NEED_GB:-6}"

free_gb="$(docker run --rm alpine df -Pk / | awk 'NR==2{print int($4/1048576)}')"
if [ "${free_gb:-0}" -lt "$NEED_GB" ]; then
  echo "Docker has ${free_gb} GB free; this build needs ${NEED_GB} GB. Free space yourself (nothing is pruned here)." >&2
  exit 1
fi

version="$(git -C "$ROOT" describe --always --dirty 2>/dev/null || echo dev)"
stage="$(mktemp -d)"
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/source"
( cd "$ROOT" && git ls-files -co --exclude-standard -z \
    -- . ':!mobile' ':!extensions' ':!specs' ':!labs' ':!captures' ':!tests' ':!spec153-wsl-return' ':!docs/ietf' \
  | tar --null -T - -cf - ) | tar -xf - -C "$stage/source"
# Dependency manifests only (cached runtime layers do not change when source does).
( cd "$ROOT" && for f in mcp-servers/n2n-mcp/requirements.txt mcp-servers/protocol-mcp/requirements.txt \
      mcp-servers/netclaw-border-mcp/requirements.txt config/python-components/n2n.txt \
      config/python-components/cml.txt config/python-components/subnet-calc.txt scripts/netbox-compat.py scripts/lib/netbox_http.py \
      ui/netclaw-visual/package.json ui/netclaw-visual/package-lock.json; do
    mkdir -p "$stage/deps/$(dirname "$f")"; cp -p "$f" "$stage/deps/$f"; done )
cp "$ROOT/deploy/itential-gateway/Dockerfile" "$stage/Dockerfile"

docker build --platform linux/amd64 \
  --build-arg GATEWAY5_IMAGE="$GATEWAY5_IMAGE" \
  --build-arg NETCLAW_VERSION="$version" \
  ${OPENCLAW_VERSION:+--build-arg OPENCLAW_VERSION="$OPENCLAW_VERSION"} \
  -t "$TAG" "$stage"
echo "Built $TAG ($version)"

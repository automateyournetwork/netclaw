# syntax=docker/dockerfile:1
# Single-user NetClaw for a Docker VPS (spec 314). Build from the repository root:
#   docker build -f deploy/hostinger/Dockerfile -t netclaw-hostinger:dev .
FROM caddy:2-alpine AS caddy
FROM node:24-trixie-slim AS node

FROM node AS hud
WORKDIR /opt/netclaw/ui/netclaw-visual
COPY ui/netclaw-visual/package.json ui/netclaw-visual/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY . /opt/netclaw
RUN npm run build && npm prune --omit=dev --no-fund --no-audit

FROM ubuntu:24.04
RUN userdel --remove ubuntu 2>/dev/null; apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl git openssh-client procps python3 python3-venv tini \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --create-home --uid 1000 --shell /bin/bash netclaw \
 && install -d -o netclaw -g netclaw /opt/netclaw /opt/netclaw-runtime
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
# cp drops the upstream file capability, which would stop Caddy from starting
# with every capability dropped. It only listens on unprivileged ports here.
COPY --from=caddy /usr/bin/caddy /tmp/caddy
RUN cp /tmp/caddy /usr/local/bin/caddy && rm /tmp/caddy

USER netclaw
ARG NETCLAW_PROFILE=minimal
ENV HOME=/home/netclaw \
    PATH=/home/netclaw/.local/bin:/usr/local/bin:/usr/bin:/bin \
    NETCLAW_RUNTIME=openclaw
WORKDIR /opt/netclaw
COPY --chown=netclaw:netclaw . .

# The two npx tools are started once so that their dependencies are cached and
# later starts do not depend on the npm registry. Versions match config/installer-access.json.
# An existing configuration makes the installer skip its interactive onboarding.
# Its exit code also covers provider readiness, which needs a key that must not
# be in the image, so check-build.py requires working tool discovery instead.
RUN mkdir -p -m 700 "$HOME/.openclaw" \
 && printf '{"gateway":{"mode":"local"}}\n' > "$HOME/.openclaw/openclaw.json" \
 && chmod 600 "$HOME/.openclaw/openclaw.json" \
 && python3 -I -S scripts/install-pinned-artifact.py uv --destination "$HOME/.local/bin" \
 && echo 'prefer-offline=true' > "$HOME/.npmrc" \
 && for package in @drawio/mcp@1.13.1 @mjpitz/mcp-rfc@0.2504.4; do \
      timeout 90 npx -y "$package" </dev/null >/dev/null 2>&1 || true; done \
 && { ./scripts/install.sh --profile "$NETCLAW_PROFILE" </dev/null || true; } \
 && python3 deploy/hostinger/check-build.py "$HOME/.openclaw" \
 && rm -rf "$HOME/.openclaw/logs" "$HOME/.cache/uv" "$HOME/.cache/pip" .env \
 && mkdir /opt/netclaw-runtime/links \
 && find "$HOME/.openclaw" -mindepth 1 -maxdepth 1 \( -name python-runtimes -o -name '*-venv' -o -name '.*-venv-generation-*' \) \
      -exec mv -t /opt/netclaw-runtime/links {} + \
 && mv "$HOME/.openclaw" /opt/netclaw-runtime/seed \
 && date -u +%Y%m%dT%H%M%S.%N > /opt/netclaw-runtime/build-id \
 && mkdir -m 700 "$HOME/.openclaw"

COPY --from=hud --chown=netclaw:netclaw /opt/netclaw/ui/netclaw-visual/node_modules ui/netclaw-visual/node_modules
COPY --from=hud --chown=netclaw:netclaw /opt/netclaw/ui/netclaw-visual/dist ui/netclaw-visual/dist

USER root
RUN ln -s /opt/netclaw/deploy/hostinger/login.mjs /usr/local/bin/netclaw-login \
 && chmod 755 /opt/netclaw/deploy/hostinger/login.mjs
USER netclaw

ARG NETCLAW_REVISION=dev
# GHCR links the package to this repository and refuses a publisher without
# access to it, so the workflow passes the repository it runs in.
ARG NETCLAW_SOURCE=https://github.com/automateyournetwork/netclaw
ENV NETCLAW_IMAGE_REVISION=${NETCLAW_REVISION}
LABEL org.opencontainers.image.source="${NETCLAW_SOURCE}" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.revision="${NETCLAW_REVISION}"
VOLUME ["/home/netclaw/.openclaw"]
EXPOSE 3000 8080 8443
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
  CMD curl -fsS -o /dev/null http://localhost:3000/api/runtime && curl -s -o /dev/null http://127.0.0.1:18789/
ENTRYPOINT ["/usr/bin/tini", "--", "node", "/opt/netclaw/deploy/hostinger/start.mjs"]

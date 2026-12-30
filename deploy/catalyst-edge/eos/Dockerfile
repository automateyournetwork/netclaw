# NetClaw Edge for Arista EOS: dashboard, local chat, change control and MCP. linux/amd64, runs under the switch's own Podman.
# No package manager extras, no root process and no switch credentials. Build from the repository root.
FROM python:3.12-slim AS build
COPY mcp-servers/catalyst-edge-mcp/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check --target /site -r /tmp/requirements.txt python-multipart itsdangerous \
 && find /site -name __pycache__ -prune -exec rm -rf {} + \
 && rm -rf /site/pygnmi/spec/v0[1-7]*

FROM python:3.12-slim
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends tini ca-certificates \
 && rm -rf /var/lib/apt/lists/* /usr/local/lib/python3.12/site-packages/pip* /usr/local/bin/pip* \
 && useradd --uid 10001 --no-create-home --home-dir /data edge && install -d -o 10001 -g 10001 -m 700 /data
COPY --from=build /site /opt/netclaw/site
COPY mcp-servers/catalyst-edge-mcp /opt/netclaw/catalyst-edge-mcp
COPY deploy/catalyst-edge/chat-dist /opt/netclaw/catalyst-edge-chat
COPY deploy/catalyst-edge/viz-dist /opt/netclaw/catalyst-edge-viz
COPY deploy/catalyst-edge/make_selfsigned.py deploy/catalyst-edge/eos/start.sh /opt/netclaw/
RUN chmod -R a+rX /opt/netclaw && chmod 755 /opt/netclaw/start.sh && python -m compileall -q /opt/netclaw/site /opt/netclaw/catalyst-edge-mcp || true
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/data \
    PYTHONPATH=/opt/netclaw/site:/opt/netclaw/catalyst-edge-mcp \
    NETCLAW_EDGE_PLATFORM=eos NETCLAW_EDGE_DATA=/data NETCLAW_EDGE_HUD=0 \
    NETCLAW_EDGE_CHAT_DIST=/opt/netclaw/catalyst-edge-chat NETCLAW_EDGE_VIZ_DIST=/opt/netclaw/catalyst-edge-viz
WORKDIR /opt/netclaw/catalyst-edge-mcp
USER 10001:10001
VOLUME /data
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/netclaw/start.sh"]

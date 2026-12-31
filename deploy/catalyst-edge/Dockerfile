# NetClaw Edge Border for a Catalyst 9300 (spec 9000). linux/amd64, runs under IOx Application Hosting.
# Stage 1 (this file) carries the edge gateway, listeners, device tools and MCP server. Heavy members
# (HUD, Border daemon, pyATS) are added as separate layers in later builds.
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends tini git util-linux ca-certificates openssh-client procps tshark \
 && rm -rf /var/lib/apt/lists/*
COPY mcp-servers/catalyst-edge-mcp/requirements.txt /tmp/req.txt
RUN pip install -r /tmp/req.txt supervisor cryptography python-multipart itsdangerous
COPY mcp-servers/catalyst-edge-mcp /opt/netclaw/catalyst-edge-mcp
# The REAL NetClaw Canvas bundle for /chat (built from ui/netclaw-visual by vite.chat-edge.config.js; no node/vite at runtime; MIT notice inside)
COPY deploy/catalyst-edge/chat-dist /opt/netclaw/catalyst-edge-chat
# The live-telemetry tab /edge/viz (three.js bundle built by vite.viz-edge.config.js; no node at runtime)
COPY deploy/catalyst-edge/viz-dist /opt/netclaw/catalyst-edge-viz
COPY deploy/catalyst-edge/supervisord.conf /etc/netclaw/supervisord.conf
COPY deploy/catalyst-edge/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY deploy/catalyst-edge/make_selfsigned.py /usr/local/bin/make_selfsigned.py
RUN find /opt/netclaw -type d -exec chmod 0755 {} + && chmod 0755 /usr/local/bin/entrypoint.sh && useradd -r -u 10001 -m netclaw && mkdir -p /var/lib/netclaw && chown netclaw /var/lib/netclaw
ENV NETCLAW_EDGE_DATA=/var/lib/netclaw SYSLOG_PORT=5514 SNMPTRAP_PORT=5162 PYTHONPATH=/opt/netclaw/catalyst-edge-mcp NETCLAW_EDGE_CHAT_DIST=/opt/netclaw/catalyst-edge-chat NETCLAW_EDGE_VIZ_DIST=/opt/netclaw/catalyst-edge-viz
EXPOSE 8443/tcp 5514/udp 5162/udp
VOLUME /var/lib/netclaw
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/entrypoint.sh"]

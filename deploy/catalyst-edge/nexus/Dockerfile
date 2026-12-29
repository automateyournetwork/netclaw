# Optional native Nexus Edge federation service. No switch credentials or Docker socket.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates procps git tini && rm -rf /var/lib/apt/lists/*
WORKDIR /opt/netclaw
COPY mcp-servers/protocol-mcp/requirements.txt /tmp/requirements.txt
RUN python -m pip install -r /tmp/requirements.txt
COPY mcp-servers/protocol-mcp/bgp /opt/netclaw/mcp-servers/protocol-mcp/bgp
COPY mcp-servers/protocol-mcp/bgp-daemon-v2.py /opt/netclaw/mcp-servers/protocol-mcp/
COPY scripts/runtime-selection.py scripts/component-launch.py scripts/federation-control.py scripts/in2n-profiles.py /opt/netclaw/scripts/
COPY config/installer-access.json /opt/netclaw/config/
COPY mcp-servers/catalyst-edge-mcp/nxos/ /opt/netclaw/mcp-servers/catalyst-edge-mcp/nxos/
COPY deploy/catalyst-edge/nexus/peer.py deploy/catalyst-edge/nexus/report.py deploy/catalyst-edge/nexus/observe.py deploy/catalyst-edge/nexus/enroll.py deploy/catalyst-edge/nexus/member.py deploy/catalyst-edge/nexus/specialties.py /opt/netclaw/
RUN chmod -R a+rX /opt/netclaw && useradd --uid 10002 --no-create-home --home-dir /state edge-peer && mkdir /state && chown 10002:10002 /state
ENV PYTHONPATH=/opt/netclaw/mcp-servers/protocol-mcp:/opt/netclaw/mcp-servers/catalyst-edge-mcp \
    HOME=/state OPENCLAW_STATE_DIR=/state/border NETCLAW_RUNTIME=openclaw \
    BGP_LISTEN_PORT=1179 BGP_API_PORT=8179 N2N_ENABLED=true N2N_ROLE=border \
    N2N_CERT_MODE=enforce N2N_CHANNEL_HEARTBEAT_S=15 N2N_INVENTORY_REFRESH_S=600
USER 10002:10002
ENTRYPOINT ["/usr/bin/tini","--","python","/opt/netclaw/peer.py"]

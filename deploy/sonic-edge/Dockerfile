# NetClaw edge agent for SONiC on EdgeCore. linux/amd64 and linux/arm64.
# The large model stays outside the switch. Build from the repository root.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends tini ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --no-create-home --home-dir /data edge \
 && install -d -o 10001 -g 10001 -m 700 /data /samples
COPY deploy/sonic-edge/policy.py deploy/sonic-edge/agent.py deploy/sonic-edge/start.sh /opt/netclaw/
RUN chmod -R a+rX /opt/netclaw && chmod 755 /opt/netclaw/start.sh
ENV NETCLAW_SONIC_DATA=/data \
    NETCLAW_SONIC_SNAPSHOT=/samples/snapshot.json \
    NETCLAW_SONIC_PORT=9108 \
    NETCLAW_SONIC_MODE=read-only \
    HOME=/data
WORKDIR /opt/netclaw
USER 10001:10001
EXPOSE 9108/tcp
VOLUME /data
ENTRYPOINT ["/usr/bin/tini", "--", "/opt/netclaw/start.sh"]

# The AI agent for NetClaw Edge on Arista EOS: OpenClaw with seven read tools. linux/amd64. Runs beside the Edge app, not in it,
# because this container holds the AI key. Build from the repository root.
FROM node:24-slim AS agent
# The version NetClaw qualified (deploy/catalyst-edge/risk_bootstrap.py), with the same one-line Claude 5 fix.
RUN npm install --global --no-fund --no-audit --omit=dev openclaw@2026.7.1-2
COPY deploy/catalyst-edge/risk_bootstrap.py /tmp/risk_bootstrap.py

FROM python:3.12-slim
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends tini ca-certificates libatomic1 \
 && rm -rf /var/lib/apt/lists/* && useradd --uid 10003 --no-create-home --home-dir /agent agent && install -d -o 10003 -g 10003 -m 700 /agent
COPY mcp-servers/catalyst-edge-mcp/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --disable-pip-version-check -r /tmp/requirements.txt python-multipart itsdangerous \
 && rm -rf /usr/local/lib/python3.12/site-packages/pygnmi/spec/v0[1-7]*
COPY --from=agent /usr/local/bin/node /usr/local/bin/node
COPY --from=agent /usr/local/lib/node_modules/openclaw /usr/local/lib/node_modules/openclaw
COPY --from=agent /tmp/risk_bootstrap.py /tmp/risk_bootstrap.py
RUN ln -s ../lib/node_modules/openclaw/openclaw.mjs /usr/local/bin/openclaw \
 && NETCLAW_DATA=/tmp python -c "import sys; sys.path.insert(0,'/tmp'); from risk_bootstrap import patch_claude5_thinking as p; r=p('/usr/local/lib/node_modules/openclaw/dist'); print(r); sys.exit(r!='patched')" \
 && rm -rf /tmp/* && openclaw --version
COPY mcp-servers/catalyst-edge-mcp /opt/netclaw/catalyst-edge-mcp
RUN chmod -R a+rX /opt/netclaw
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/opt/netclaw/catalyst-edge-mcp
USER 10003:10003
WORKDIR /agent
VOLUME /agent
ENTRYPOINT ["/usr/bin/tini", "--", "python3", "/opt/netclaw/catalyst-edge-mcp/eos/agent.py"]

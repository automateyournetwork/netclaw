#!/bin/sh
# Inside the container, as uid 10001. A certificate you issue goes in /data/tls and is never overwritten.
set -eu
umask 077
tls=/data/tls
mkdir -p "$tls" /data/audit /data/changes
if [ ! -s "$tls/fullchain.pem" ] || [ ! -s "$tls/privkey.pem" ]; then
  python /opt/netclaw/make_selfsigned.py "$tls" "${NETCLAW_EDGE_HOSTNAME:-$NETCLAW_EOS_DEVICE}"
fi
if [ "${NETCLAW_EOS_CHAT:-local}" = gateway ]; then
  # The agent is a separate container on the same loopback. Two tokens join them; the AI key never comes here.
  mkdir -p /data/run/secrets /data/border
  cat /run/edge-secrets/mcp-token > /data/run/secrets/mcp-token
  echo '{"gateway":{"port":18789,"http":{"endpoints":{"chatCompletions":{"enabled":true}}}}}' > /data/border/openclaw.json
  OPENCLAW_GATEWAY_TOKEN=$(cat /run/edge-secrets/gateway-token)
  export OPENCLAW_GATEWAY_TOKEN NETCLAW_EDGE_CHAT_POSTURE=0   # no prepared facts in the prompt: the agent looks for itself
fi
exec python -m uvicorn edge_app:build_app --factory --host "${NETCLAW_EDGE_LISTEN:-127.0.0.1}" --port "${NETCLAW_EDGE_PORT:-8443}" \
  --ssl-keyfile "$tls/privkey.pem" --ssl-certfile "$tls/fullchain.pem" --log-level warning --no-server-header

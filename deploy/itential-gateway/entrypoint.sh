#!/bin/sh
# NetClaw on an Itential Gateway 5 container (spec 219).
# 1. provision a fresh Border + members on the persistent volume (idempotent)
# 2. hand over to supervisord: gateway, gateway-config (one-shot, client mode via the
#    running server), Border processes and members
set -eu
INIT=/opt/netclaw/source/deploy/itential-gateway/netclaw_gateway_init.py
PY=/opt/netclaw/venvs/n2n/bin/python
mkdir -p /var/lib/netclaw/run && chmod 700 /var/lib/netclaw /var/lib/netclaw/run
"$PY" "$INIT" provision
rm -f /var/lib/netclaw/run/gateway-configured
exec /usr/bin/supervisord -c /var/lib/netclaw/run/supervisord.conf

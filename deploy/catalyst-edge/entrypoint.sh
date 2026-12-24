#!/bin/sh
# Supervisor stays root (to open stdout); every program runs as the unprivileged netclaw user.
set -eu
DATA="${NETCLAW_EDGE_DATA:-/var/lib/netclaw}"
export NETCLAW_TLS_DIR="$DATA/tls"
# Credentials are delivered as a private file in the app data directory, never as run options or image content.
if [ -f "$DATA/edge.env" ]; then chmod 0600 "$DATA/edge.env"; chown 10001:10001 "$DATA/edge.env" 2>/dev/null || true; set -a; . "$DATA/edge.env"; set +a; fi
mkdir -p "$DATA/tls" "$DATA/audit" "$DATA/changes"
# OSPF/IS-IS/EIGRP neighbour views (spec 9000): the Border's protocol-mcp exports speaker snapshots here (defaults; edge.env may override).
# The full on-box HUD (vite + node, ~300 MB RSS) is optional; the /chat tab (the NetClaw Canvas) is always there. 1 starts the HUD too.
export NETCLAW_EDGE_HUD="${NETCLAW_EDGE_HUD:-0}"
export NETCLAW_NEIGHBOUR_EXPORT="${NETCLAW_NEIGHBOUR_EXPORT:-1}"
export NETCLAW_NEIGHBOUR_EXPORT_DIR="${NETCLAW_NEIGHBOUR_EXPORT_DIR:-$DATA/neighbour-view}"
mkdir -p "$NETCLAW_NEIGHBOUR_EXPORT_DIR"; chown 10001:10001 "$NETCLAW_NEIGHBOUR_EXPORT_DIR" 2>/dev/null || true; chmod 0700 "$NETCLAW_NEIGHBOUR_EXPORT_DIR" 2>/dev/null || true
if [ ! -s "$NETCLAW_TLS_DIR/fullchain.pem" ] || [ ! -s "$NETCLAW_TLS_DIR/privkey.pem" ]; then
  python /usr/local/bin/make_selfsigned.py "$NETCLAW_TLS_DIR" "${NETCLAW_EDGE_HOSTNAME:-netclaw-edge}"
fi
chmod 0700 "$DATA/tls" "$DATA/audit" 2>/dev/null || true
chown -R 10001:10001 "$DATA" 2>/dev/null || true
chmod 0600 "$NETCLAW_TLS_DIR"/privkey.pem 2>/dev/null || true
# Code overlay: files placed in $DATA/overlay (small data-copy deliveries) replace the image's copies, so a code
# change does not need a 10-minute image push. Only *.py files are taken, from a root-owned-or-netclaw directory.
if [ -d "$DATA/overlay" ]; then
  for f in "$DATA"/overlay/*.py; do [ -f "$f" ] && cp -f "$f" /opt/netclaw/catalyst-edge-mcp/ \
    && chmod 0644 "/opt/netclaw/catalyst-edge-mcp/$(basename "$f")" || true; done
fi
exec supervisord -c /etc/netclaw/supervisord.conf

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
# The Edge app reads the BGP daemon through its API key FILE (a path, not a secret); the daemon writes it under the Border home.
export NETCLAW_LOCAL_AS="${NETCLAW_LOCAL_AS:-65010}"   # the Border's AS (docs/EDGE-LOCAL-PEERING.md); the routing card compares it with what the switch expects
# gNMI subscriptions beyond the four base paths, each PROBED against the 26.02.01 switch (2026-12-25): they returned live data (interface oper-status,
# BGP, OSPF, LLDP, platform). IS-IS and STP use list-level paths (the container paths returned nothing); CDP is valid but empty (no CDP neighbours). EIGRP stays off by design.
export NETCLAW_EDGE_SUBS_ENABLE="${NETCLAW_EDGE_SUBS_ENABLE:-gnmi_if_state,gnmi_bgp,gnmi_ospf,gnmi_isis,gnmi_stp,gnmi_lldp,gnmi_cdp,gnmi_platform}"
export NETCLAW_MEMBER_MODE_DEFAULT="${NETCLAW_MEMBER_MODE_DEFAULT:-cold}"   # core members take turns in the 2 GB pool; auto would promote one to hot while the gateway sleeps
export NETCLAW_MEMBER_MAX="${NETCLAW_MEMBER_MAX:-1}" NETCLAW_MEMBER_MARGIN="${NETCLAW_MEMBER_MARGIN:-0.10}"   # core members run one at a time in the 2 GB IOx pool
export NETCLAW_DAEMON_API_KEY_FILE="${NETCLAW_DAEMON_API_KEY_FILE:-$DATA/border/netclaw-federation/daemon-api.env}"
mkdir -p "$NETCLAW_NEIGHBOUR_EXPORT_DIR"; chown 10001:10001 "$NETCLAW_NEIGHBOUR_EXPORT_DIR" 2>/dev/null || true; chmod 0700 "$NETCLAW_NEIGHBOUR_EXPORT_DIR" 2>/dev/null || true
if [ ! -s "$NETCLAW_TLS_DIR/fullchain.pem" ] || [ ! -s "$NETCLAW_TLS_DIR/privkey.pem" ]; then
  python /usr/local/bin/make_selfsigned.py "$NETCLAW_TLS_DIR" "${NETCLAW_EDGE_HOSTNAME:-netclaw-edge}"
fi
chmod 0700 "$DATA/tls" "$DATA/audit" 2>/dev/null || true
chown -R 10001:10001 "$DATA" 2>/dev/null || true
chmod 0600 "$NETCLAW_TLS_DIR"/privkey.pem 2>/dev/null || true
# Code overlay: files placed in $DATA/overlay (small data-copy deliveries) replace the image's copies, so a code
# change does not need a 10-minute image push. Only *.py and *.js files are taken, from a root-owned-or-netclaw directory.
if [ -d "$DATA/overlay" ]; then
  for f in "$DATA"/overlay/*.py "$DATA"/overlay/*.js; do [ -f "$f" ] && cp -f "$f" /opt/netclaw/catalyst-edge-mcp/ \
    && chmod 0644 "/opt/netclaw/catalyst-edge-mcp/$(basename "$f")" || true; done
fi
# Viz overlay: a rebuilt /edge/viz bundle placed in $DATA/viz-dist replaces the image's copy the same way (the app serves
# /opt/netclaw/catalyst-edge-viz). Only regular files below the bundle directory are taken.
if [ -f "$DATA/viz-dist/viz-edge.html" ]; then
  cp -rf "$DATA"/viz-dist/. /opt/netclaw/catalyst-edge-viz/ 2>/dev/null \
    && chmod -R a+rX /opt/netclaw/catalyst-edge-viz || true
fi
if [ "${NETCLAW_EDGE_PLATFORM:-iosxe}" = nxos ]; then
  # No protocol speakers, IOx time bridge or raw packet capabilities on Nexus.
  sed '/^\[program:\(protocols\|timebridge\)\]$/a autostart=false' /etc/netclaw/supervisord.conf > /tmp/nexus-supervisor.conf
  exec supervisord -c /tmp/nexus-supervisor.conf
fi
exec supervisord -c /etc/netclaw/supervisord.conf

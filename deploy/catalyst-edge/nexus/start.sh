#!/usr/bin/env bash
# Invocation is per role. No privileged mode, host mounts, host network,
# bootstrap credentials, external ports or implicit device configuration.
set -euo pipefail
umask 077
: "${NEXUS_HOME:?set an absolute private installation root}"
: "${NEXUS_SAMPLES:?set the switch collector directory}"
: "${NEXUS_VERSION:?set the verified manifest version}"
[[ "$NEXUS_VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || exit 1
for dir in "$NEXUS_HOME" "$NEXUS_SAMPLES"; do
  [[ "$dir" =~ ^/[[:alnum:]_.-]+(/[[:alnum:]_.-]+)+$ && -d "$dir" && ! -L "$dir" && "$(cd "$dir" && pwd -P)" = "$dir" ]] || exit 1
done
root=$NEXUS_HOME
role=${1:-help}
ui=netclaw-edge:$NEXUS_VERSION
peer=nexusclaw-peer:$NEXUS_VERSION
# No fallback pull. Local tags must match the inspected image IDs.
image=$peer
[[ "$role" != edge ]] || image=$ui
expected=$(python3 - "$root/manifest.json" "${image%:*}" "$NEXUS_VERSION" <<'PY'
import json,re,sys
data=json.load(open(sys.argv[1]))
if data["profile"]!="nxos" or data["version"]!=sys.argv[3]:
    raise SystemExit("Wrong profile or version")
digest=data["images"][sys.argv[2]]["id"]
if not re.fullmatch("sha256:[0-9a-f]{64}",digest):
    raise SystemExit("Invalid image ID")
print(digest)
PY
)
[[ "$(docker image inspect -f '{{.Id}}' "$image")" = "$expected" ]] || exit 1
common=(--read-only --cap-drop ALL --security-opt no-new-privileges --tmpfs /tmp:rw,noexec,nosuid,size=48m)
samples=(-v "$NEXUS_SAMPLES:/run/nexus:ro")
isolated=(--network container:nexusclaw)
if [[ "$role" == edge ]]; then
  [[ -d "$root/data" && ! -L "$root/data" && ! -L "$root/data/tls" ]] || exit 1
  for file in data/tls/privkey.pem data/tls/fullchain.pem data/switch-ca.pem data/intent.json edge.env; do
    [[ -f "$root/$file" && ! -L "$root/$file" ]] || exit 1
  done
  grep -qx 'NETCLAW_EDGE_PLATFORM=nxos' "$root/edge.env" || exit 1
  exec docker run -d --name nexusclaw --network none "${common[@]}" --memory 512m --user 10001:10001 \
    -v "$root/data:/var/lib/netclaw" "${samples[@]}" --env-file "$root/edge.env" \
    -e NETCLAW_EDGE_PLATFORM=nxos -e "NETCLAW_EDGE_VERSION=$NEXUS_VERSION" -e HOME=/var/lib/netclaw -e PYTHONDONTWRITEBYTECODE=1 \
    --entrypoint /usr/bin/tini "$expected" -- supervisord -c /opt/netclaw/catalyst-edge-mcp/nxos/nexus-supervisor.conf
fi
[[ -f "$root/peer.env" && ! -L "$root/peer.env" && -d "$root/peer" && ! -L "$root/peer" ]] || exit 1
case "$role" in
  enroll)
    # Only for initial provisioning of an empty state, before starting the agent.
    [[ -d "$root/members" && ! -L "$root/members" && -z "$(ls -A "$root/members")" && -z "$(ls -A "$root/peer")" ]] || exit 1
    exec docker run --rm --network none "${common[@]}" --user 10002:10002 --env-file "$root/peer.env" \
      -v "$root/peer:/state" -v "$root/members:/members" --entrypoint python "$expected" enroll.py ;;
  peer)
    [[ -f "$NEXUS_SAMPLES/intent.json" && ! -L "$NEXUS_SAMPLES/intent.json" ]] || exit 1
    hud=()
    if grep -qx 'NETCLAW_NXOS_HUD_DETAIL=1' "$root/peer.env"; then
      path="$root/data/nexus-hud"
      [[ -d "$path" && "$(cd "$path" && pwd -P)" = "$path" && "$(stat -c '%u:%g:%a' "$path")" = '10001:10002:2750' ]] || exit 1
      hud=(-v "$path:/run/nexus-hud:ro")
    fi
    exec docker run -d --name nexus-peer "${isolated[@]}" "${common[@]}" --user 10002:10002 \
      --memory 384m --env-file "$root/peer.env" -v "$root/peer:/state" "${samples[@]}" "${hud[@]}" "$expected" ;;
  netbox|pyats|psirt|cve)
    dir="$root/members/$role"
    [[ -d "$dir/home" && ! -L "$root/members" && ! -L "$dir" && ! -L "$dir/home" ]] || exit 1
    for file in member.key member.pem ca.pem; do
      [[ -f "$dir/$file" && ! -L "$dir/$file" ]] || exit 1
    done
    exec docker run -d --name "nexus-$role" "${isolated[@]}" "${common[@]}" --user 10002:10002 \
      --memory 128m --env-file "$root/peer.env" -e NETCLAW_NXOS_INCIDENTS=0 -e "NETCLAW_NXOS_MEMBER=$role" \
      -v "$dir:/members/$role" "${samples[@]}" --entrypoint python "$expected" member.py ;;
  *) echo "Choose enroll, edge, peer, netbox, pyats, psirt or cve." >&2; exit 2 ;;
esac

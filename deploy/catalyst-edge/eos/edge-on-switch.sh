#!/bin/bash
# On the EOS host, started by EOS itself (`daemon ... exec`), which restarts it and brings it back after a reload.
#   edge-on-switch.sh collect   the read-only collector, as root on the host
#   edge-on-switch.sh app       the dashboard, unprivileged in a container that shares only the management VRF's network
#   edge-on-switch.sh load      load image.tar into the app's own image store
# Settings are in edge.env beside this script. They hold no secrets.
set -euo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
home=$(cd "$(dirname "$0")" && pwd)
samples=/run/eos-edge
set -a; . "$home/edge.env"; set +a
engine() { podman --root "$home/store" --runroot /run/eos-edge-podman --cgroup-manager=cgroupfs --log-level=error "$@"; }

case "${1:-}" in
  collect)
    install -d -o root -g root -m 755 "$samples"
    exec python3 -I "$home/collector.py" "$samples" --interval "${EDGE_INTERVAL:-30}"
    ;;
  load)
    engine load -q -i "$home/image.tar"
    engine image prune -f >/dev/null
    ;;
  app)
    install -d -o root -g root -m 755 "$samples"
    install -d -o 10001 -g 10001 -m 700 "$home/data"
    netns=/var/run/netns/ns-${EDGE_VRF:?}
    [ "$EDGE_VRF" = default ] && netns=/proc/1/ns/net
    for _ in $(seq 60); do [ -e "$netns" ] && break; sleep 2; done
    engine ps -aq --filter label=netclaw-edge | while read -r old; do engine rm -f -t 5 "$old" >/dev/null; done
    # Podman's container outlives a killed `podman run`, so `shutdown` in EOS would leave the app serving.
    # This watcher outlives us too, and removes exactly the container this process started.
    name=edge-$$
    setsid bash -c 'while kill -0 "$1" 2>/dev/null; do sleep 2; done
      exec podman --root "$2" --runroot /run/eos-edge-podman --cgroup-manager=cgroupfs --log-level=error rm -f -t 5 "$3"' \
      watcher "$$" "$home/store" "$name" >/dev/null 2>&1 </dev/null &
    exec podman --root "$home/store" --runroot /run/eos-edge-podman --cgroup-manager=cgroupfs --log-level=error \
      run --rm --name "$name" --label netclaw-edge --network "ns:$netns" --user 10001:10001 \
      --read-only --tmpfs /tmp:rw,noexec,nosuid,size=32m --cap-drop all --security-opt no-new-privileges \
      --memory "${EDGE_MEMORY:-512m}" --pids-limit 128 --log-driver none \
      --env-file <(grep -E '^(NETCLAW_|EOS_HOST|SYSLOG_PORT|SNMPTRAP_PORT)' "$home/edge.env") \
      -v "$home/data:/data" -v "$samples:/run/eos-edge:ro" --pull never \
      "${EDGE_IMAGE:-docker.io/library/netclaw-edge-eos:latest}"
    ;;
  *) echo "usage: $0 collect|app|load" >&2; exit 2 ;;
esac

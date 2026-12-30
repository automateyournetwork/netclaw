#!/bin/bash
# On the EOS host, as root. EOS starts the first three (`daemon ... exec`), restarts them and brings them back after a reload.
#   collect   the read-only collector, on the host
#   app       the dashboard, unprivileged in a container that shares only the management VRF's network
#   agent     optional: the AI agent, in a second container that holds the AI key
#   load      load image.tar and agent.tar, whichever is here, into the app's own image store
#   key       ask for the AI key (hidden), check it, encrypt it, and restart the agent with it
#   forget    remove the AI key from the switch
# Settings are in edge.env beside this script. They hold no secrets.
set -euo pipefail
PATH=/usr/sbin:/usr/bin:/sbin:/bin
home=$(cd "$(dirname "$0")" && pwd)
samples=/run/eos-edge
engine=(podman --root "$home/store" --runroot /run/eos-edge-podman --cgroup-manager=cgroupfs --log-level=error)
set -a; . "$home/edge.env"; set +a

# The AI key is encrypted on flash. The key that opens it is in EOS's own protected storage, beside the SSH host keys, so a copy of
# this folder or of the configuration gives nothing away. Root on this switch can still open it: the agent has to start unattended.
locked=$home/anthropic-key.enc
opener=${EDGE_OPENER:-/persist/secure/netclaw-edge.key}
open_secrets=/run/eos-edge-secrets   # RAM: the opened key and the containers' shared tokens are never written to flash
crypt() { openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -pass "file:$opener" "$@"; }

hand() { install -o "$2" -g "$2" -m 400 /dev/stdin "$open_secrets/$1/$3"; }   # hand <app|agent> <uid> <name>, value on stdin

share() {  # share <app|agent> <uid>: the two random tokens that join the containers, new at each reboot
  install -d -m 700 "$open_secrets"; install -d -o "$2" -g "$2" -m 500 "$open_secrets/$1"
  exec 9>"$open_secrets/lock"; flock 9
  for token in mcp-token gateway-token; do
    [ -s "$open_secrets/$token" ] || (umask 077; head -c 36 /dev/urandom | base64 | tr -d '/+=\n' > "$open_secrets/$token")
    hand "$1" "$2" "$token" < "$open_secrets/$token"
  done
  exec 9>&-
}

stop_old() { "${engine[@]}" ps -aq --filter "label=netclaw-edge=$1" | while read -r old; do "${engine[@]}" rm -f -t 5 "$old" >/dev/null; done; }

contain() {  # contain <app|agent> <uid> <memory> <image> <podman options...>
  local role=$1 uid=$2 memory=$3 image=$4 name=edge-$1-$$ netns=/var/run/netns/ns-${EDGE_VRF:?}; shift 4
  [ "$EDGE_VRF" = default ] && netns=/proc/1/ns/net
  for _ in $(seq 60); do [ -e "$netns" ] && break; sleep 2; done
  stop_old "$role"
  # Podman's container outlives a killed `podman run`, so `shutdown` in EOS would leave it serving.
  # This watcher outlives us too, and removes exactly the container this process started.
  setsid bash -c 'me=$1 name=$2; shift 2; while kill -0 "$me" 2>/dev/null; do sleep 2; done; exec "$@" rm -f -t 5 "$name"' \
    watcher "$$" "$name" "${engine[@]}" >/dev/null 2>&1 </dev/null &
  exec "${engine[@]}" run --rm --name "$name" --label "netclaw-edge=$role" --network "ns:$netns" --user "$uid:$uid" \
    --read-only --tmpfs /tmp:rw,noexec,nosuid,size=64m --cap-drop all --security-opt no-new-privileges \
    --memory "$memory" --pids-limit 128 --log-driver none \
    --env-file <(grep -E '^(NETCLAW_|EOS_HOST|SYSLOG_PORT|SNMPTRAP_PORT)' "$home/edge.env") --pull never "$@" "$image"
}

case "${1:-}" in
  collect)
    install -d -o root -g root -m 755 "$samples"
    exec python3 -I "$home/collector.py" "$samples" --interval "${EDGE_INTERVAL:-30}"
    ;;
  app)
    install -d -o root -g root -m 755 "$samples"
    install -d -o 10001 -g 10001 -m 700 "$home/data"
    extra=()
    if [ "${NETCLAW_EOS_CHAT:-local}" = gateway ]; then
      share app 10001
      extra=(-v "$open_secrets/app:/run/edge-secrets:ro")
    fi
    contain app 10001 "${EDGE_MEMORY:-512m}" "${EDGE_IMAGE:-docker.io/library/netclaw-edge-eos:latest}" \
      -v "$home/data:/data" -v "$samples:/run/eos-edge:ro" "${extra[@]}"
    ;;
  agent)
    until [ -s "$locked" ]; do sleep 5; done   # until someone runs `key`
    install -d -o 10003 -g 10003 -m 700 "$home/agent"
    share agent 10003
    crypt -d -in "$locked" | hand agent 10003 anthropic-key || { echo "cannot open the AI key; type it again with: $0 key"; sleep 30; exit 1; }
    contain agent 10003 "${EDGE_AGENT_MEMORY:-1200m}" "${EDGE_AGENT_IMAGE:-docker.io/library/netclaw-edge-eos-agent:latest}" \
      -v "$home/agent:/agent" -v "$open_secrets/agent:/run/edge-secrets:ro"
    ;;
  load)
    export TMPDIR="$home/unpack"   # /var/tmp is a small RAM disk on EOS
    install -d -m 700 "$TMPDIR"; trap 'rm -rf "$TMPDIR"' EXIT
    for tar in image.tar agent.tar; do [ ! -f "$home/$tar" ] || "${engine[@]}" load -q -i "$home/$tar"; done
    "${engine[@]}" image prune -f >/dev/null
    ;;
  key)
    if [ -t 0 ]; then stty -echo; trap 'stty echo' EXIT; printf 'Anthropic API key (nothing will show): '; fi
    IFS= read -r key; echo
    [[ "$key" =~ ^sk-ant-[A-Za-z0-9_-]{20,200}$ ]] || { echo "That does not look like an Anthropic key. Nothing changed."; exit 1; }
    # Listing the models is free. The key goes in on stdin, so it never shows in the process list.
    code=$(printf 'header = "x-api-key: %s"\nheader = "anthropic-version: 2023-06-01"\n' "$key" | ip netns exec "ns-${EDGE_VRF:?}" \
      curl -s -m 20 -o /dev/null -w '%{http_code}' -K - https://api.anthropic.com/v1/models || true)
    [ "$code" = 200 ] || { echo "Anthropic did not accept the key (HTTP $code). Nothing changed."; exit 1; }
    [ -s "$opener" ] || (umask 077; head -c 48 /dev/urandom | base64 -w0 > "$opener")
    chmod 600 "$opener"
    printf %s "$key" | crypt -e -salt -out "$locked.new"; chmod 600 "$locked.new"; mv "$locked.new" "$locked"
    unset key
    stop_old agent
    echo "Anthropic accepted the key. Saved, encrypted. The agent restarts by itself in about 30 seconds."
    ;;
  forget)
    rm -f "$locked" "$opener" "$open_secrets/agent/anthropic-key"; stop_old agent
    echo "The AI key is gone from this switch. Also revoke it at Anthropic if it is no longer needed."
    ;;
  *) echo "usage: $0 collect|app|agent|load|key|forget" >&2; exit 2 ;;
esac

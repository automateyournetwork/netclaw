#!/bin/bash
# Spec 211 F-031: the netops SSH password is supplied at run time (docker run --env-file),
# never baked into the image. Refuse to start sshd without one.
if [ -z "${NETOPS_PASSWORD:-}" ] || [ "${#NETOPS_PASSWORD}" -lt 12 ]; then
  echo "NETOPS_PASSWORD (12+ characters) is required; see labs/multivendor-r1/README.md" >&2
  exit 1
fi
printf 'netops:%s\n' "$NETOPS_PASSWORD" | chpasswd
unset NETOPS_PASSWORD
/usr/lib/frr/frrinit.sh start || /usr/lib/frr/docker-start &
sleep 3
exec /usr/sbin/sshd -D -e

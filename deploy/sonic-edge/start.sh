#!/bin/sh
# Inside the container, as uid 10001. Snapshot data is mounted read-only at /samples.
set -eu
umask 077
mkdir -p /data
exec python /opt/netclaw/agent.py

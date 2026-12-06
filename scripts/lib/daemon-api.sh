#!/usr/bin/env bash
# Shared daemon API helpers for NetClaw shell tools (spec 209 FR-001, A-03).
# shellcheck shell=bash
#
# The daemon API requires its owner-private key. The key is
# read with bash builtins and handed to curl through a process-substitution
# header file, so it never appears in argv (`ps`) or the environment.
daemon_key_file() { printf '%s' "${NETCLAW_DAEMON_API_KEY_FILE:-$RUNTIME_HOME/netclaw-federation/daemon-api.env}"; }
daemon_key() {
    local file line
    file="$(daemon_key_file)"
    [ -f "$file" ] && [ ! -L "$file" ] && [ -O "$file" ] || return 1
    IFS= read -r line < "$file" || [ -n "$line" ] || return 1
    case "$line" in NETCLAW_DAEMON_API_KEY=*) printf '%s' "${line#NETCLAW_DAEMON_API_KEY=}" ;; *) return 1 ;; esac
}
daemon_curl() {
    local key
    key="$(daemon_key)" || { echo '{"error":"daemon_key_unavailable"}'; return 0; }
    curl -s --noproxy '*' -H @<(printf 'X-NetClaw-Daemon-Key: %s\n' "$key") "$@"
}


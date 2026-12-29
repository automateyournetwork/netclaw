#!/usr/bin/env bash
# Spec 315: find a Python >= 3.10 for the setup engine. Never installs anything.
#
# Source it and call netclaw_python_select, or run it: it prints the absolute
# path of the first supported interpreter and exits 0, or prints an install hint
# to stderr and exits 2. Order: $NETCLAW_PYTHON (must be supported), then
# python3.14..python3.10 and python3 on PATH, then the same names in
# $NETCLAW_PYTHON_SEARCH_DIRS (default: Homebrew and /usr/local), then
# `uv python find '>=3.10'` (no download). Stock macOS /usr/bin/python3 is 3.9
# and is skipped by the version check, not by name.
# Bash 3.2 compatible.

_netclaw_python_ok() {
    [ -x "$1" ] || return 1
    "$1" -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)' >/dev/null 2>&1
}

_netclaw_python_abs() {
    case "$1" in
        /*) printf '%s\n' "$1" ;;
        *) printf '%s/%s\n' "$(cd "$(dirname "$1")" && pwd -P)" "$(basename "$1")" ;;
    esac
}

netclaw_python_select() {
    local name candidate dir uv found
    if [ -n "${NETCLAW_PYTHON:-}" ]; then
        candidate="$(command -v "$NETCLAW_PYTHON" 2>/dev/null || true)"
        if [ -n "$candidate" ] && _netclaw_python_ok "$candidate"; then
            _netclaw_python_abs "$candidate"; return 0
        fi
        echo "NETCLAW_PYTHON=$NETCLAW_PYTHON is not Python 3.10 or newer." >&2
        return 2
    fi
    for name in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
        candidate="$(command -v "$name" 2>/dev/null || true)"
        if [ -n "$candidate" ] && _netclaw_python_ok "$candidate"; then
            _netclaw_python_abs "$candidate"; return 0
        fi
    done
    for dir in ${NETCLAW_PYTHON_SEARCH_DIRS-/opt/homebrew/bin /usr/local/bin}; do
        for name in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
            if _netclaw_python_ok "$dir/$name"; then
                printf '%s\n' "$dir/$name"; return 0
            fi
        done
    done
    uv="$(command -v uv 2>/dev/null || true)"
    if [ -z "$uv" ]; then
        for dir in ${NETCLAW_PYTHON_SEARCH_DIRS-/opt/homebrew/bin /usr/local/bin}; do
            if [ -x "$dir/uv" ]; then uv="$dir/uv"; break; fi
        done
    fi
    if [ -n "$uv" ]; then
        found="$(UV_PYTHON_DOWNLOADS=never "$uv" python find '>=3.10' 2>/dev/null || true)"
        if [ -n "$found" ] && _netclaw_python_ok "$found"; then
            printf '%s\n' "$found"; return 0
        fi
    fi
    {
        echo "NetClaw setup needs Python 3.10 or newer; none was found."
        echo "  macOS: brew install python@3.13   (the system /usr/bin/python3 is 3.9)"
        echo "  Ubuntu/WSL2: sudo apt install python3   (24.04 ships 3.12)"
        echo "  or: uv python install 3.13"
        echo "Then run this again, or set NETCLAW_PYTHON to the interpreter's path."
    } >&2
    return 2
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    netclaw_python_select
fi

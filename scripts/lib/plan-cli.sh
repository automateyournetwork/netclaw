#!/usr/bin/env bash
# Early, side-effect-free dispatch. Historical installer options bypass this.
netclaw_plan_dispatch() {
    local operation="" file="" python
    case "${1:-}" in
        --emit-plan) operation=emit ;;
        --validate-plan) operation=validate ;;
        --explain-plan) operation=explain ;;
        --plan) operation=apply ;;
        *) return 1 ;;
    esac
    [ "$#" -eq 2 ] && [ -n "$2" ] || { echo 'This plan option requires exactly one file.' >&2; exit 2; }
    file="$2"
    # Spec 315: the engine needs Python 3.10+; stock macOS python3 is 3.9.
    # shellcheck source=python-select.sh
    source "$(dirname "${BASH_SOURCE[0]}")/python-select.sh"
    python="$(netclaw_python_select)" || exit 2
    if [ "$operation" = emit ]; then
        exec "$python" "$SCRIPT_DIR/lib/setup_cli.py" "$file"
    fi
    exec "$python" "$SCRIPT_DIR/setup-engine.py" "$operation" --plan "$file"
}

# Spec 315 FR-005/FR-007: the one-line pointer printed by the legacy menus.
netclaw_setup_notice() {
    echo "Note: this menu manages the existing installation. New installations use 'scripts/netclaw setup'." >&2
}

# Spec 315 FR-005: with no arguments, a clean macOS or WSL2 Ubuntu host goes
# to `netclaw setup`. Returns (to run the legacy menu) when an OpenClaw,
# Hermes or NetClaw installation exists, when the host is one the wizard does
# not support (for example native Linux), when no Python 3.10+ is found, or
# when NETCLAW_LEGACY_MENU=1. Never writes anything.
netclaw_setup_route() {
    local lib python
    [ "${NETCLAW_LEGACY_MENU:-0}" = "1" ] && return 0
    lib="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    # shellcheck source=python-select.sh
    source "$lib/python-select.sh"
    python="$(netclaw_python_select 2>/dev/null)" || return 0
    if "$python" -B "$lib/setup_existing.py" --has-existing >/dev/null 2>&1; then
        netclaw_setup_notice
        return 0
    fi
    "$python" -I -B -c 'import sys; sys.path.insert(0, sys.argv[1]); from setup_observation import host_identity; host_identity()' \
        "$lib" >/dev/null 2>&1 || return 0
    exec "$python" "$lib/../netclaw-setup.py"
}

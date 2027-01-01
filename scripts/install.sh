#!/usr/bin/env bash
# NetClaw — CCIE Network Agent installer.
#
# Interactive TUI: pick an install profile, fine-tune the MCP server list in a
# checklist, and only the selected components are installed. Selections are
# recorded in ~/.openclaw/netclaw-components.conf so setup.sh only asks for
# credentials that matter. Re-run anytime to add or change components.
#
# Non-interactive / scripted use:
#   ./scripts/install.sh --profile recommended
#   ./scripts/install.sh --components "pyats netbox gait"   # exact set (replaces manifest)
#   ./scripts/install.sh --add "gns3 cml"                   # add to what's installed
#   ./scripts/install.sh --all
#   ./scripts/install.sh --list
#
# Install logic lives in scripts/lib/:
#   common.sh         shared helpers, canonical paths, component manifest
#   tui.sh            logo, arrow-key menu, multi-select checklist
#   catalog.sh        component catalog + profiles
#   install-steps.sh  one install function per component

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NETCLAW_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
source "$SCRIPT_DIR/lib/plan-cli.sh"
netclaw_plan_dispatch "$@" || true
# Spec 315: no arguments on a clean host starts `netclaw setup` (does not return).
if [ "$#" -eq 0 ]; then netclaw_setup_route; fi
NETCLAW_PY_EXPLICIT=0
[ -z "${NETCLAW_PY:-}" ] || NETCLAW_PY_EXPLICIT=1

source "$SCRIPT_DIR/lib/common.sh"
source "$SCRIPT_DIR/lib/tui.sh"
source "$SCRIPT_DIR/lib/catalog.sh"
source "$SCRIPT_DIR/lib/install-steps.sh"
source "$SCRIPT_DIR/lib/preflight.sh"

define_paths

# Agent runtime (openclaw default | hermes). Exported so setup.sh and the
# `netclaw` launcher inherit the same choice. --runtime / the TUI can change it.
# If it was set in the environment, treat it as explicit (skip the TUI prompt).
[ -n "${NETCLAW_RUNTIME:-}" ] && NETCLAW_RUNTIME_EXPLICIT=1
export NETCLAW_RUNTIME="${NETCLAW_RUNTIME:-$RUNTIME}"

TOTAL_COMPONENTS=$(catalog_ids | wc -l | tr -d ' ')

# ═══════════════════════════════════════════
# CLI arguments
# ═══════════════════════════════════════════

usage() {
    echo "Usage: ./scripts/install.sh [options]"
    echo ""
    echo "  (no options)              clean macOS or WSL2 Ubuntu host: runs 'scripts/netclaw setup';"
    echo "                            existing installation: interactive TUI installer"
    echo "                            (NETCLAW_LEGACY_MENU=1 always uses the TUI installer)"
    echo "  --runtime <name>          agent runtime to install: openclaw (default) or hermes"
    echo "                            (or set NETCLAW_RUNTIME=hermes)"
    echo "  --profile <name>          install a profile without the TUI"
    echo "                            ($PROFILE_NAMES)"
    echo "  --components \"id id ...\"  install an exact component list (see --list);"
    echo "                            REPLACES the recorded component set"
    echo "  --add \"id id ...\"         install components on top of an existing install;"
    echo "                            merges into the recorded component set"
    echo "  --all                     install everything ($TOTAL_COMPONENTS components)"
    echo "  --preflight               check the selection without installing anything"
    echo "  --list                    list all components and profiles, then exit"
    echo "  --help                    this help"
    echo ""
    echo "Claw Plan options (the same engine as 'scripts/netclaw setup'):"
    echo "  --emit-plan FILE          ask the setup questions and save a plan    (netclaw setup, then save)"
    echo "  --validate-plan FILE      validate a plan                            (netclaw setup validate FILE)"
    echo "  --explain-plan FILE       show a plan's effects, ports and homes     (netclaw setup explain FILE)"
    echo "  --plan FILE               review and apply a plan                    (netclaw setup --plan FILE)"
}

list_components() {
    local entry id cat name desc last_cat="" p
    echo ""
    echo "Components ($TOTAL_COMPONENTS):"
    for entry in "${CATALOG[@]}"; do
        IFS='|' read -r id cat name desc <<< "$entry"
        if [ "$cat" != "$last_cat" ]; then
            echo ""
            echo "  $cat"
            last_cat="$cat"
        fi
        printf '    %-16s %-26s %s\n' "$id" "$name" "$desc"
    done
    echo ""
    echo "Profiles:"
    for p in $PROFILE_NAMES; do
        printf '    %-16s %s\n' "$p" "$(profile_components "$p" | tr -s ' ')"
    done
    echo ""
}

SELECTED=""
CLI_MODE=0
FROM_PROFILE=0
ADD_MODE=0
PREFLIGHT_ONLY=0

while [ $# -gt 0 ]; do
    case "$1" in
        --runtime)
            [ $# -ge 2 ] || { log_error "--runtime needs a value (openclaw|hermes)"; usage; exit 1; }
            case "$2" in
                openclaw|hermes) NETCLAW_RUNTIME="$2"; NETCLAW_RUNTIME_EXPLICIT=1; define_runtime ;;
                *) log_error "Unknown runtime: $2 (valid: openclaw, hermes)"; exit 1 ;;
            esac
            shift 2 ;;
        --profile)
            [ $# -ge 2 ] || { log_error "--profile needs a value"; usage; exit 1; }
            SELECTED="$(profile_components "$2")" || { log_error "Unknown profile: $2 (valid: $PROFILE_NAMES)"; exit 1; }
            FROM_PROFILE=1; CLI_MODE=1; shift 2 ;;
        --components)
            [ $# -ge 2 ] || { log_error "--components needs a value"; usage; exit 1; }
            for id in $2; do
                catalog_has "$id" || { log_error "Unknown component: $id (run --list to see valid ids)"; exit 1; }
            done
            SELECTED="$2"
            CLI_MODE=1; shift 2 ;;
        --add)
            [ $# -ge 2 ] || { log_error "--add needs a value"; usage; exit 1; }
            for id in $2; do
                catalog_has "$id" || { log_error "Unknown component: $id (run --list to see valid ids)"; exit 1; }
            done
            SELECTED="$2"
            ADD_MODE=1
            CLI_MODE=1; shift 2 ;;
        --all|--full)
            SELECTED="$(profile_components full)"
            FROM_PROFILE=1; CLI_MODE=1; shift ;;
        --preflight) PREFLIGHT_ONLY=1; shift ;;
        --list)  list_components; exit 0 ;;
        --help|-h) usage; exit 0 ;;
        *) log_error "Unknown option: $1"; usage; exit 1 ;;
    esac
done

netclaw_detect_platform
netclaw_choose_component_python
netclaw_platform_banner
NETCLAW_UNSUPPORTED_COMPONENTS="$(python3 "$SCRIPT_DIR/installer-preflight.py" \
    --os "$NETCLAW_OS" --arch "$NETCLAW_ARCH" --platform-only)" || exit 1
[ "$FROM_PROFILE" -eq 0 ] || netclaw_keep_host_components

# ═══════════════════════════════════════════
# Refuse to run under sudo
# ═══════════════════════════════════════════
# Under sudo, $HOME is /root: OpenClaw config, credentials, skills, and the
# component manifest would all land in /root/.openclaw — invisible to the
# user who will actually run openclaw. The installer asks before running the
# specific commands that need root instead.
if [ "$(id -u)" = "0" ] && [ -n "${SUDO_USER:-}" ] && [ "${NETCLAW_ALLOW_ROOT:-0}" != "1" ]; then
    log_error "Do not run the installer with sudo."
    log_error "Everything (OpenClaw config, API keys, skills) would be installed for root in /root/.openclaw,"
    log_error "not for $SUDO_USER — openclaw run as $SUDO_USER would then see none of it."
    echo ""
    log_info "Re-run as your normal user:  ./scripts/install.sh"
    log_info "The installer prompts before each command that actually needs sudo."
    log_info "(Installing deliberately for root? Set NETCLAW_ALLOW_ROOT=1 to override.)"
    exit 1
elif [ "$(id -u)" = "0" ]; then
    log_warn "Running as root — NetClaw will be installed for the root user (/root/.openclaw)."
fi

# ═══════════════════════════════════════════
# Existing-install detection
# ═══════════════════════════════════════════
# Probe real state instead of asking the user what's installed:
# OpenClaw binary, onboard state, gateway service, component manifest.
# Sets DETECTED_* for the banner, the menu, and the core-step skips.

DETECTED_OPENCLAW=""
DETECTED_ONBOARDED=0
DETECTED_GATEWAY=0
DETECTED_COMPONENTS=""

detect_existing() {
    DETECTED_OPENCLAW=""; DETECTED_ONBOARDED=0; DETECTED_GATEWAY=0
    if command -v "$RUNTIME_CMD" &> /dev/null; then
        if [ "$RUNTIME" = "hermes" ]; then
            DETECTED_OPENCLAW="$(hermes version 2>/dev/null | head -1 || true)"
        else
            DETECTED_OPENCLAW="$(openclaw --version 2>/dev/null | head -1 || true)"
        fi
        DETECTED_OPENCLAW="${DETECTED_OPENCLAW:-unknown version}"
    fi
    [ -f "$RUNTIME_CONFIG" ] && DETECTED_ONBOARDED=1
    if [ "$RUNTIME" = "hermes" ]; then
        if command -v hermes &> /dev/null && \
           hermes gateway status 2>/dev/null | grep -qiE "running|active|online"; then
            DETECTED_GATEWAY=1
        fi
    elif command -v systemctl &> /dev/null && \
       [ "$(systemctl --user is-active openclaw-gateway.service 2>/dev/null || true)" = "active" ]; then
        DETECTED_GATEWAY=1
    elif (exec 3<>/dev/tcp/127.0.0.1/18789) 2>/dev/null; then
        DETECTED_GATEWAY=1
    fi
    DETECTED_COMPONENTS=""
    if [ -f "$NETCLAW_MANIFEST" ]; then
        # `|| true` guards pipefail: grep -v exits 1 on a comments-only manifest
        DETECTED_COMPONENTS="$(grep -v '^#' "$NETCLAW_MANIFEST" 2>/dev/null | tr '\n' ' ' | tr -s ' ' || true)"
        DETECTED_COMPONENTS="${DETECTED_COMPONENTS# }"; DETECTED_COMPONENTS="${DETECTED_COMPONENTS% }"
    fi
}

detect_banner() {
    local ok="${T_CYAN}✓${T_NC}" no="${T_DIM}—${T_NC}" parts=""
    if [ -n "$DETECTED_OPENCLAW" ]; then
        parts="${DETECTED_OPENCLAW} $ok"
        [ "$DETECTED_ONBOARDED" = "1" ] && parts="$parts ${T_DIM}·${T_NC} onboarded $ok" \
                                        || parts="$parts ${T_DIM}·${T_NC} not onboarded $no"
        [ "$DETECTED_GATEWAY" = "1" ]   && parts="$parts ${T_DIM}·${T_NC} gateway running $ok" \
                                        || parts="$parts ${T_DIM}·${T_NC} gateway not running $no"
        if [ -n "$DETECTED_COMPONENTS" ]; then
            parts="$parts ${T_DIM}·${T_NC} $(echo "$DETECTED_COMPONENTS" | wc -w | tr -d ' ') components installed"
        fi
    else
        parts="$RUNTIME_NAME not installed $no ${T_DIM}— full setup will run${T_NC}"
    fi
    echo -e "  ${T_BOLD}Detected:${T_NC} $parts"
    echo ""
}

[ "$PREFLIGHT_ONLY" -eq 1 ] || detect_existing

# ═══════════════════════════════════════════
# Component selection (TUI)
# ═══════════════════════════════════════════

# Fill CL_IDS/CL_LABELS/CL_ON from the catalog with category headers.
# $1 = space-separated ids to preselect.
build_checklist() {
    local preselect=" $1 " entry id cat name desc last_cat="" label maxw reason
    maxw=$(( $(tput cols 2>/dev/null || echo 100) - 12 ))
    CL_IDS=(); CL_LABELS=(); CL_ON=()
    for entry in "${CATALOG[@]}"; do
        IFS='|' read -r id cat name desc <<< "$entry"
        if [ "$cat" != "$last_cat" ]; then
            CL_IDS+=(""); CL_LABELS+=("── $cat ──"); CL_ON+=(0)
            last_cat="$cat"
        fi
        reason="$(netclaw_platform_reason "$id")"
        if [ -n "$reason" ]; then
            CL_IDS+=(""); CL_LABELS+=("$name — unavailable: $reason"); CL_ON+=(0)
            continue
        fi
        label="$(printf '%-26s %s' "$name" "$desc")"
        CL_IDS+=("$id")
        CL_LABELS+=("${label:0:$maxw}")
        if [[ "$preselect" == *" $id "* ]]; then CL_ON+=(1); else CL_ON+=(0); fi
    done
}

select_runtime() {
    # Let the user pick the agent runtime interactively. Skipped when
    # --runtime / NETCLAW_RUNTIME was already given explicitly.
    [ "${NETCLAW_RUNTIME_EXPLICIT:-0}" = "1" ] && return 0

    local rt_opts=(
        "OpenClaw   — default NetClaw runtime (npm), fully integrated"
        "Hermes     — Nous Research agent (installed via its own installer)"
    )
    tui_menu "Which agent runtime should NetClaw run on?" "${rt_opts[@]}" || { log_warn "Install cancelled."; exit 1; }
    case "$TUI_CHOICE" in
        0) NETCLAW_RUNTIME="openclaw" ;;
        1) NETCLAW_RUNTIME="hermes" ;;
    esac
    export NETCLAW_RUNTIME
    define_runtime
}

select_components() {
    netclaw_logo
    select_runtime
    # Re-probe against the chosen runtime (detection at startup used the default).
    detect_existing
    detect_banner

    # Preselect previously installed components on a re-run
    local previous="$DETECTED_COMPONENTS"

    local rec_count
    rec_count=$(echo $PROFILE_RECOMMENDED | wc -w | tr -d ' ')

    local options=() profiles=()
    if [ -n "$previous" ]; then
        local prev_count
        prev_count=$(echo $previous | wc -w | tr -d ' ')
        options+=("Add / update    — your $prev_count installed components, preselected; tick more to add")
        profiles+=(update)
    fi
    options+=(
        "Recommended     — curated starter set for most users ($rec_count servers)"
        "Custom          — pick exactly the MCP servers you want"
        "Everything      — all $TOTAL_COMPONENTS components (the classic full install)"
        "Cisco           — pyATS, ACI, ISE, Catalyst Center, Meraki, SD-WAN, CML, FMC..."
        "Multivendor     — Cisco + Juniper, Arista, Aruba, F5, NetBox, Nautobot..."
        "Cloud           — AWS, Azure, GCP, Cloudflare, Terraform, Vault, GitHub"
        "Security        — ISE, FMC, Panorama, FortiManager, Check Point, Zscaler..."
        "Labs            — CML, ContainerLab, Batfish, protocol peering, SuzieQ"
        "Observability   — Grafana, Prometheus, Datadog, Splunk, ThousandEyes..."
        "Minimal         — pyATS + audit trail + core utilities"
    )
    profiles+=(recommended custom full cisco multivendor cloud security labs observability minimal)

    tui_menu "How do you want to set up NetClaw?" "${options[@]}" || { log_warn "Install cancelled."; exit 1; }
    local choice="${profiles[$TUI_CHOICE]}"

    if [ "$choice" = "custom" ] || [ "$choice" = "update" ]; then
        build_checklist "${previous:-$PROFILE_RECOMMENDED}"
        tui_checklist "Select MCP servers to install ($TOTAL_COMPONENTS available)" || { log_warn "Install cancelled."; exit 1; }
        SELECTED="$TUI_SELECTED"
    else
        SELECTED="$(profile_components "$choice")"
        netclaw_keep_host_components
        if [ "$choice" != "full" ] && tui_yesno "Fine-tune this selection in the component picker?" "n"; then
            build_checklist "$SELECTED"
            tui_checklist "Select MCP servers to install ($TOTAL_COMPONENTS available)" || { log_warn "Install cancelled."; exit 1; }
            SELECTED="$TUI_SELECTED"
        fi
    fi

    if [ -z "$SELECTED" ]; then
        log_warn "Nothing selected — nothing to install."
        exit 0
    fi
}

# Print the current selection grouped by category.
show_selection() {
    local sel=" $SELECTED " entry id cat name desc last_cat="" line=""
    echo ""
    echo -e "  ${T_BOLD}Selected components ($(echo $SELECTED | wc -w | tr -d ' ') of $TOTAL_COMPONENTS):${T_NC}"
    for entry in "${CATALOG[@]}"; do
        IFS='|' read -r id cat name desc <<< "$entry"
        [[ "$sel" == *" $id "* ]] || continue
        if [ "$cat" != "$last_cat" ]; then
            [ -n "$line" ] && echo "$line"
            echo -e "  ${T_PINK}${cat}:${T_NC}"
            line="    "
            last_cat="$cat"
        fi
        if [ ${#line} -gt 4 ] && [ $(( ${#line} + ${#name} + 2 )) -gt 78 ]; then
            echo "$line"
            line="    "
        fi
        [ ${#line} -gt 4 ] && line="$line, $name" || line="$line$name"
    done
    [ -n "$line" ] && [ ${#line} -gt 4 ] && echo "$line"
    echo ""
}

if [ "$CLI_MODE" -eq 0 ]; then
    if tui_is_tty; then
        select_components
        show_selection
    else
        # Piped / CI with no flags: don't guess — a full catalog install
        # is far too big to start implicitly.
        log_error "No TTY and no selection flags — refusing to guess what to install."
        log_info "Scripted installs must pick explicitly:"
        log_info "  ./scripts/install.sh --profile recommended"
        log_info "  ./scripts/install.sh --components \"pyats netbox gait\""
        log_info "  ./scripts/install.sh --add \"gns3 cml\"       # add to an existing install"
        log_info "  ./scripts/install.sh --all"
        exit 1
    fi
else
    echo ""
    [ "$PREFLIGHT_ONLY" -eq 1 ] || detect_banner
    show_selection
fi

# The private bridge belongs only to Hermes; omit it from OpenClaw
# selections. Install it explicitly with --runtime hermes --add hermes-hud.
if [ "$RUNTIME" != "hermes" ]; then
    SELECTED="$(printf '%s\n' $SELECTED | awk '$0 != "hermes-hud"')"
fi
require_standalone_setup_home || exit 1
if ! netclaw_component_preflight; then
    log_error "Preflight blocked this selection. Resolve the reported prerequisites or choose fewer components."
    exit 1
fi
[ "$PREFLIGHT_ONLY" -eq 0 ] || exit 0
if [ "$CLI_MODE" -eq 0 ]; then
    tui_yesno "Install these now?" "y" || { log_warn "Install cancelled."; exit 1; }
fi

SELECTED_COUNT=$(echo $SELECTED | wc -w | tr -d ' ')

echo "========================================="
echo "  NetClaw - CCIE Network Agent"
echo "  Installing $SELECTED_COUNT of $TOTAL_COMPONENTS components"
echo "========================================="
echo ""
echo "  Project: $NETCLAW_DIR"
echo ""

# ═══════════════════════════════════════════
# Core steps (always run)
# ═══════════════════════════════════════════

core_prereqs
core_runtime
core_onboard
core_gateway_check
core_mcpdir

# ═══════════════════════════════════════════
# Selected components
# ═══════════════════════════════════════════
# Installer output goes to a per-component log at full verbosity; the
# terminal gets one line per component. On failure the log tail prints
# immediately AND in the final problem report, so nothing depends on
# terminal scrollback. NETCLAW_VERBOSE=1 streams everything like before.
# Components whose installers prompt for input keep the terminal.

INSTALL_LOG_ROOT="$RUNTIME_HOME/logs/install"
mkdir -p "$INSTALL_LOG_ROOT"
INSTALL_LOG_DIR="$(mktemp -d "$INSTALL_LOG_ROOT/run-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")"
log_info "Logs for this run: $INSTALL_LOG_DIR"
printf 'Host: %s %s / %s\nBash: %s\nComponent Python: %s\nSelected: %s\n' \
    "$NETCLAW_OS" "$NETCLAW_OS_VERSION" "$NETCLAW_ARCH" "$BASH_VERSION" "$NETCLAW_PY" "$SELECTED" \
    > "$INSTALL_LOG_DIR/run-info.txt"
NETCLAW_RUNTIME_ROOT="$RUNTIME_HOME/python-runtimes"
export NETCLAW_RUNTIME_ROOT
INTERACTIVE_COMPONENTS=" checkpoint ipfabric threejs-viz jev "

run_component() {
    # $1 = component id, $2 = function name, $3 = display name
    local id="$1" fn="$2" name="$3" logf="$INSTALL_LOG_DIR/$1.log"
    local NETCLAW_INSTALL_COMPONENT="$id"
    local PATH="${NETCLAW_VENV:-$NETCLAW_RUNTIME_ROOT/$id}/bin:$PATH"
    export PATH
    local NETCLAW_INSTALL_FAILURE_FILE
    NETCLAW_INSTALL_FAILURE_FILE="$(mktemp "$INSTALL_LOG_DIR/.failure.XXXXXX")"
    export NETCLAW_INSTALL_COMPONENT NETCLAW_INSTALL_FAILURE_FILE
    local rc=0 interactive=0
    if [ "${NETCLAW_VERBOSE:-0}" = "1" ] || [[ "$INTERACTIVE_COMPONENTS" == *" $id "* ]]; then
        interactive=1
        "$fn" || rc=$?
    else
        "$fn" > "$logf" 2>&1 || rc=$?
    fi
    if [ -s "$NETCLAW_INSTALL_FAILURE_FILE" ]; then
        cat "$NETCLAW_INSTALL_FAILURE_FILE" >> "$logf"
        [ "$interactive" -eq 0 ] || cat "$NETCLAW_INSTALL_FAILURE_FILE" >&2
        rc=1
    fi
    rm -f "$NETCLAW_INSTALL_FAILURE_FILE"
    if [ "$interactive" -eq 1 ]; then
        [ "$rc" -eq 0 ] || log_error "$name install failed; review the output above."
        return "$rc"
    fi
    if [ "$rc" -eq 0 ]; then
        # Safety net for installers that log [ERROR] but still return 0 —
        # don't let a component claim success with errors in its log.
        if [ -f "$logf" ] && grep -aq "\[ERROR\]" "$logf"; then
            log_error "$name reported errors despite finishing — last 15 log lines:"
            tail -15 "$logf" | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^/    /'
            log_warn "Full log: $logf — continuing."
            return 1
        fi
        log_info "$name installed  ${DIM}(log: $logf)${NC}"
        return 0
    fi
    log_error "$name install failed — last 15 log lines:"
    [ ! -f "$logf" ] || tail -15 "$logf" | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^/    /'
    log_warn "Full log: $logf — continuing."
    return 1
}

FAILED_COMPONENTS=""
STEP=0
for id in $SELECTED; do
    STEP=$((STEP + 1))
    fn="component_install_${id//-/_}"
    echo -e "${CYAN}── [$STEP/$SELECTED_COUNT] $(catalog_field "$id" 3) ──────────────────${NC}"
    if declare -F "$fn" > /dev/null; then
        run_component "$id" "$fn" "$(catalog_field "$id" 3)" || \
            FAILED_COMPONENTS="$FAILED_COMPONENTS $id"
    else
        log_warn "No installer found for '$id' — skipping."
        FAILED_COMPONENTS="$FAILED_COMPONENTS $id"
    fi
done

CORE_FAILED=0
export NETCLAW_INSTALL_COMPONENT=core-tokens
if [ "${NETCLAW_VERBOSE:-0}" = "1" ]; then
    core_tokens || CORE_FAILED=1
else
    if core_tokens > "$INSTALL_LOG_DIR/core-tokens.log" 2>&1; then
        log_info "Token optimization library installed  ${DIM}(log: $INSTALL_LOG_DIR/core-tokens.log)${NC}"
    else
        CORE_FAILED=1
        log_warn "Token optimization install reported an error — last 10 log lines:"
        tail -10 "$INSTALL_LOG_DIR/core-tokens.log" | sed 's/^/    /'
    fi
fi
unset NETCLAW_INSTALL_COMPONENT

# Record the selection so setup.sh only prompts for what's installed.
# --add merges into the existing manifest; every other path records the
# exact selection (unticking a component in the TUI removes it).
if [ "$ADD_MODE" = "1" ] && [ -n "$DETECTED_COMPONENTS" ]; then
    MERGED="$(printf '%s\n' $DETECTED_COMPONENTS $SELECTED | awk 'NF && !seen[$0]++')"
    manifest_write $MERGED
else
    manifest_write $SELECTED
fi
log_info "Component manifest written: $NETCLAW_MANIFEST"
echo ""

# Top-level `netclaw` command (menu: TUI / installer / protocol peering)
"$SCRIPT_DIR/netclaw" link
echo ""

# ═══════════════════════════════════════════
# Verify installation (selected components only)
# ═══════════════════════════════════════════

log_step "Checking installed artifacts (tool discovery follows setup)..."

SERVERS_OK=0
SERVERS_FAIL=0

verify_file() {
    local name="$1" path="$2"
    if [ -f "$path" ]; then
        log_info "$name: artifact present (discovery pending)"
        SERVERS_OK=$((SERVERS_OK + 1))
    else
        log_error "$name: MISSING ($path)"
        SERVERS_FAIL=$((SERVERS_FAIL + 1))
    fi
}

verify_dir() {
    local name="$1" path="$2"
    if [ -d "$path" ]; then
        log_info "$name: directory present (discovery pending)"
        SERVERS_OK=$((SERVERS_OK + 1))
    else
        log_warn "$name: NOT INSTALLED ($path missing)"
        SERVERS_FAIL=$((SERVERS_FAIL + 1))
    fi
}

verify_cmd_or_module() {
    local name="$1" cmd="$2" module="$3" hint="$4"
    if command -v "$cmd" &> /dev/null || python3 -c 'import importlib, sys; importlib.import_module(sys.argv[1])' "$module" 2>/dev/null; then
        log_info "$name: executable/module present (discovery pending)"
        SERVERS_OK=$((SERVERS_OK + 1))
    else
        log_warn "$name: NOT INSTALLED ($hint)"
        SERVERS_FAIL=$((SERVERS_FAIL + 1))
    fi
}

verify_runner() {
    local name="$1" cmd="$2" note="$3"
    if command -v "$cmd" &> /dev/null; then
        log_info "$name: launcher present ($note; discovery pending)"
        SERVERS_OK=$((SERVERS_OK + 1))
    else
        log_warn "$name: NOT AVAILABLE ($cmd not installed)"
        SERVERS_FAIL=$((SERVERS_FAIL + 1))
    fi
}

verify_remote() {
    log_info "$1: remote declaration present (connectivity unverified)"
    SERVERS_OK=$((SERVERS_OK + 1))
}

verify_component() {
    local id="$1" name
    local PATH="$PATH" runtime_python
    if [ -f "$NETCLAW_RUNTIME_ROOT/records/$id" ]; then
        read -r runtime_python < "$NETCLAW_RUNTIME_ROOT/records/$id"
        PATH="$(dirname "$runtime_python"):$PATH"
    fi
    export PATH
    name="$(catalog_field "$id" 3)"
    case "$id" in
        pyats)           verify_file "$name" "$PYATS_MCP_DIR/pyats_mcp_server.py" ;;
        junos)           verify_dir  "$name" "$JUNOS_MCP_DIR" ;;
        proxmox)         verify_file "$name" "$RUNTIME_HOME/proxmox/bin/current" ;;
        unifi)           verify_file "$name" "$RUNTIME_HOME/unifi/bin/current" ;;
        arista-cvp)      verify_dir  "$name" "$CVP_MCP_DIR" ;;
        f5)              verify_file "$name" "$F5_MCP_DIR/F5MCPserver.py" ;;
        catalyst-center) verify_file "$name" "$CATC_MCP_DIR/catalyst-center-mcp.py" ;;
        aruba-cx)        verify_dir  "$name" "$ARUBA_CX_MCP_DIR" ;;
        gnmi)            verify_dir  "$name" "$GNMI_MCP_DIR" ;;
        radkit)          verify_dir  "$name" "$RADKIT_MCP_DIR" ;;
        netbox)          verify_file "$name" "$NETBOX_MCP_DIR/src/netbox_mcp_server/server.py" ;;
        nautobot)        verify_dir  "$name" "$NAUTOBOT_MCP_DIR" ;;
        infrahub)        verify_cmd_or_module "$name" infrahub-mcp infrahub_mcp "pip3 install infrahub-mcp" ;;
        infoblox)        verify_cmd_or_module "$name" infoblox-ddi-mcp infoblox_ddi_mcp "pip3 install infoblox-ddi-mcp" ;;
        aci)             verify_file "$name" "$ACI_MCP_DIR/aci_mcp/main.py" ;;
        nso)             verify_cmd_or_module "$name" cisco-nso-mcp-server cisco_nso_mcp_server "requires Python 3.12+, pip3 install cisco-nso-mcp-server" ;;
        itential)        verify_cmd_or_module "$name" itential-mcp itential_mcp "pip3 install itential-mcp" ;;
        meraki)          verify_dir  "$name" "$MERAKI_MCP_DIR" ;;
        sdwan)           verify_dir  "$name" "$SDWAN_MCP_DIR" ;;
        prisma-sdwan)    verify_dir  "$name" "$PRISMA_SDWAN_MCP_DIR" ;;
        aap)             verify_dir  "$name" "$AAP_MCP_DIR" ;;
        ise)             verify_file "$name" "$ISE_MCP_DIR/src/ise_mcp_server/server.py" ;;
        fmc)             verify_dir  "$name" "$FMC_MCP_DIR" ;;
        panorama)        verify_file "$name" "$NETCLAW_DIR/mcp-servers/panorama-mcp/server.py" ;;
        tines)           verify_file "$name" "$NETCLAW_DIR/mcp-servers/tines-mcp/server.py" ;;
        baseline)        verify_file "$name" "$NETCLAW_DIR/mcp-servers/baseline-mcp/server.py" ;;
        reachability)    verify_file "$name" "$NETCLAW_DIR/mcp-servers/reachability-mcp/server.py" ;;
        fortinet)        verify_file "$name" "$FORTINET_MCP_DIR/server.py" ;;
        greynoise-community) verify_file "$name" "$NETCLAW_DIR/mcp-servers/greynoise-community-mcp/server.py" ;;
        solarwinds)      verify_file "$name" "$NETCLAW_DIR/mcp-servers/solarwinds-mcp/server.py" ;;
        netscaler)       verify_file "$name" "$NETCLAW_DIR/mcp-servers/netscaler-mcp/server.py" ;;
        sonicwall)       verify_file "$name" "$SONICWALL_MCP_DIR/server.py" ;;
        threatintel)     verify_file "$name" "$MCP_DIR/mcp-threatintel/dist/index.js" ;;
        bgp-intel)       verify_file "$name" "$BGP_INTEL_MCP_DIR/server.py" ;;
        checkpoint)      verify_dir  "$name" "$CHECKPOINT_MCP_DIR" ;;
        claroty)         verify_dir  "$name" "$CLAROTY_MCP_DIR" ;;
        nvd-cve)         verify_file "$name" "$NVD_MCP_DIR/mcp_nvd/main.py" ;;
        nmap)            verify_file "$name" "$NMAP_MCP_DIR/server.py" ;;
        fwrule)          verify_dir  "$name" "$FWRULE_MCP_DIR" ;;
        aws)
            if [ -x "${runtime_python:-}" ] && "$runtime_python" -I -S -B "$NETCLAW_DIR/scripts/aws-mcp.py" verify; then
                log_info "$name: locked files verified (cloud access untested)"
                SERVERS_OK=$((SERVERS_OK + 1))
            else
                log_error "$name: missing or changed AWS runtime"
                SERVERS_FAIL=$((SERVERS_FAIL + 1))
            fi ;;
        azure)           verify_dir  "$name" "$AZURE_NET_MCP_DIR" ;;
        gcp|cloudflare|terraform|vault|zscaler|datadog|jenkins|kubeshark|ue5|forward)
                         verify_remote "$name" ;;
        grafana)         verify_runner "$name" uvx "mcp-grafana==2.10.0" ;;
        splunk)          verify_runner "$name" splunk-mcp "operator-provisioned executable" ;;
        pagerduty)       verify_runner "$name" uvx "pagerduty-mcp==1.1.0" ;;
        atlassian)       verify_runner "$name" uvx "mcp-atlassian==0.24.10" ;;
        gitlab)          verify_runner "$name" npx "@zereight/mcp-gitlab@3.4.2" ;;
        prometheus)      verify_runner "$name" prometheus-mcp-server "pip CLI entry point" ;;
        te-community)    verify_file "$name" "$TE_COMMUNITY_MCP_DIR/src/server.py" ;;
        te-official)     verify_runner "$name" npx "remote HTTP via npx mcp-remote" ;;
        suzieq)          verify_dir  "$name" "$SUZIEQ_MCP_DIR" ;;
        gtrace)          verify_runner "$name" gtrace "standalone Go binary" ;;
        cml)             verify_cmd_or_module "$name" cml-mcp cml_mcp "requires Python 3.12+, pip3 install cml-mcp" ;;
        containerlab)    verify_file "$name" "$CLAB_MCP_DIR/clab_mcp_server.py" ;;
        batfish)         verify_dir  "$name" "$BATFISH_MCP_DIR" ;;
        protocol)        verify_file "$name" "$PROTOCOL_MCP_DIR/server.py" ;;
        servicenow)      verify_file "$name" "$SERVICENOW_MCP_DIR/src/servicenow_mcp/cli.py" ;;
        github)          verify_runner "$name" docker "runs the GitHub MCP Docker image" ;;
        msgraph|drawio-rfc)
                         verify_runner "$name" npx "runs via npx" ;;
        packet-buddy)    verify_file "$name" "$PACKET_BUDDY_MCP_DIR/server.py" ;;
        markmap)         verify_file "$name" "$MARKMAP_INNER/dist/index.js" ;;
        uml)             verify_dir  "$name" "$UML_MCP_DIR" ;;
        subnet-calc)     verify_file "$name" "$SUBNET_MCP_DIR/servers/subnetcalculator_mcp.py" ;;
        wikipedia)       verify_file "$name" "$WIKIPEDIA_MCP_DIR/main.py" ;;
        tts)             verify_file "$name" "$TTS_MCP_DIR/server.py" ;;
        twitter)         verify_file "$name" "$TWITTER_MCP_DIR/server.py" ;;
        twilio)          verify_file "$name" "$TWILIO_MCP_DIR/server.py" ;;
        gait)            verify_file "$name" "$GAIT_MCP_DIR/gait_mcp.py" ;;
        mempalace)       verify_cmd_or_module "$name" mempalace-mcp mempalace.mcp_server "MemPalace module or console entry point missing" ;;
        humanrail)       verify_file "$name" "$HUMANRAIL_MCP_DIR/server.py" ;;
        *)               log_info "$name: configured (no local artifact to check)"
                         SERVERS_OK=$((SERVERS_OK + 1)) ;;
    esac
}

VERIFY_FAILED_COMPONENTS=""
for id in $SELECTED; do
    if [[ " $FAILED_COMPONENTS " == *" $id "* ]]; then
        log_error "$(catalog_field "$id" 3): installation failed; artifact verification skipped"
        SERVERS_FAIL=$((SERVERS_FAIL + 1))
        VERIFY_FAILED_COMPONENTS="$VERIFY_FAILED_COMPONENTS $id"
        continue
    fi
    FAILS_BEFORE=$SERVERS_FAIL
    verify_component "$id"
    if [ "$SERVERS_FAIL" -gt "$FAILS_BEFORE" ]; then
        VERIFY_FAILED_COMPONENTS="$VERIFY_FAILED_COMPONENTS $id"
    fi
done
verify_file "MCP Call Script" "$NETCLAW_DIR/scripts/mcp-call.py"

echo ""
log_info "Artifacts: $SERVERS_OK present/deferred, $SERVERS_FAIL FAILED; this is not tool readiness."

SUCCESSFUL_COMPONENTS=""
for id in $SELECTED; do
    [[ " $FAILED_COMPONENTS $VERIFY_FAILED_COMPONENTS " == *" $id "* ]] || SUCCESSFUL_COMPONENTS="$SUCCESSFUL_COMPONENTS $id"
done
export SUCCESSFUL_COMPONENTS
core_deploy || CORE_FAILED=1

echo ""

# ═══════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════

log_step "Installation Summary"
echo ""
echo "========================================="
echo "  NetClaw Installation Results"
echo "========================================="
echo ""

SKILL_COUNT=$(ls -d "$NETCLAW_DIR/workspace/skills/"*/ 2>/dev/null | wc -l | tr -d ' ')

echo "Selected MCP components ($SELECTED_COUNT of $TOTAL_COMPONENTS):"
SEL=" $SELECTED "
LAST_CAT=""
for entry in "${CATALOG[@]}"; do
    IFS='|' read -r id cat name desc <<< "$entry"
    [[ "$SEL" == *" $id "* ]] || continue
    if [ "$cat" != "$LAST_CAT" ]; then
        echo ""
        echo "  $cat:"
        LAST_CAT="$cat"
    fi
    printf '    %-26s %s\n' "$name" "$desc"
done
echo ""

echo "Skills deployed: $SKILL_COUNT → ${RUNTIME_WORKSPACE:-$RUNTIME_HOME/workspace}/skills/"
echo "Component manifest: $NETCLAW_MANIFEST"
echo "  (setup.sh only asks about platforms you installed — re-run install.sh to add more)"
echo ""

# ═══════════════════════════════════════════
# DefenseClaw Security Layer (Opt-In)
# ═══════════════════════════════════════════

if tui_is_tty; then
    core_defenseclaw
else
    log_info "Non-interactive shell — skipping the DefenseClaw prompt."
    log_info "Enable later: ./scripts/integrations/defenseclaw-enable.sh"
fi

echo ""

# ═══════════════════════════════════════════
# Launch NetClaw Platform Setup
# ═══════════════════════════════════════════

# Optional: deploy a Border / Member to GCP (spec 193). Interactive only; never part of a non-interactive install.
if [ "$CLI_MODE" != "1" ] && tui_is_tty && [ -f "$NETCLAW_DIR/scripts/lib/gcp-menu.sh" ]; then
    # shellcheck source=lib/gcp-menu.sh
    source "$NETCLAW_DIR/scripts/lib/gcp-menu.sh"
    if tui_yesno "Deploy a NetClaw Border or Member to Google Cloud (GCP) now?" "n"; then
        gcp_deploy_menu || log_warn "GCP deployment did not complete; nothing further was changed."
    fi
fi

# Optional: Azure operator path (spec 198). Interactive only; read-only preflight and printed commands, nothing billable is created here.
if [ "$CLI_MODE" != "1" ] && tui_is_tty && [ -f "$NETCLAW_DIR/scripts/lib/azure-menu.sh" ]; then
    # shellcheck source=lib/azure-menu.sh
    source "$NETCLAW_DIR/scripts/lib/azure-menu.sh"
    if tui_yesno "Plan a NetClaw Border or HA group in Microsoft Azure now (read-only preflight, nothing is created)?" "n"; then
        azure_deploy_menu || log_warn "Azure planning did not complete; nothing was created."
    fi
fi

SETUP_SCRIPT="$NETCLAW_DIR/scripts/setup.sh"
if [ -f "$SETUP_SCRIPT" ] && tui_is_tty; then
    echo ""
    echo -e "${CYAN}Now let's configure your network platform credentials.${NC}"
    echo -e "${DIM}Only the platforms you just installed will be offered.${NC}"
    echo ""
    if tui_yesno "Run NetClaw platform setup now?" "y"; then
        bash "$SETUP_SCRIPT"
    else
        echo ""
        log_info "Skipped platform setup. Run it later:"
        echo "  ./scripts/setup.sh"
    fi
fi

# Check the actual registered commands after credentials/setup are available.
# Missing credentials are configuration-required; failed discovery is a failure.
READINESS_FAILED=0
log_step "Checking selected MCP discovery and provider readiness..."
"$(_readiness_python)" "$SCRIPT_DIR/installer-readiness.py" --runtime "$RUNTIME" \
    --runtime-root "$NETCLAW_RUNTIME_ROOT" --config "$RUNTIME_CONFIG" \
    --components "$SELECTED" --failed-components "$FAILED_COMPONENTS $VERIFY_FAILED_COMPONENTS" \
    --output "$INSTALL_LOG_DIR/readiness.json" --probe --check-provider || READINESS_FAILED=1

echo ""
echo "========================================="
echo "  Next Steps"
echo "========================================="
echo ""
if [ "$RUNTIME" = "hermes" ]; then
    echo "  1. nano testbed/testbed.yaml        # Add your network devices"
    echo "  2. hermes gateway start             # Start the gateway (or: hermes gateway run)"
    echo "  3. hermes chat                      # Talk to NetClaw (or: hermes --tui)"
    echo "  4. netclaw hud                      # Shared HUD; install --add hermes-hud first"
    echo ""
    echo "  Re-run setup anytime:"
    echo "    hermes setup                       # AI provider, gateway, channels"
    echo "    hermes mcp list                    # See registered MCP servers"
    echo "    ./scripts/setup.sh                 # Network platform credentials"
    echo "    ./scripts/install.sh --runtime hermes   # Add or remove MCP servers"
else
    echo "  1. nano testbed/testbed.yaml        # Add your network devices"
    echo "  2. openclaw gateway                 # Start the gateway"
    echo "  3. openclaw chat --new              # Talk to NetClaw"
    echo ""
    echo "  Re-run setup anytime:"
    echo "    openclaw onboard --install-daemon  # AI provider, gateway, channels"
    echo "    ./scripts/setup.sh                 # Network platform credentials"
    echo "    ./scripts/install.sh               # Add or remove MCP servers"
fi
echo ""

# ═══════════════════════════════════════════
# Problem report — printed LAST so it can't scroll away behind
# the setup wizard or the summary.
# ═══════════════════════════════════════════

PROBLEM_COMPONENTS="$(printf '%s\n' $FAILED_COMPONENTS $VERIFY_FAILED_COMPONENTS | awk 'NF && !seen[$0]++')"
if [ -n "$PROBLEM_COMPONENTS" ]; then
    PROBLEM_COUNT=$(echo "$PROBLEM_COMPONENTS" | wc -l | tr -d ' ')
    echo -e "${RED}=========================================${NC}"
    echo -e "${RED}  ⚠  $PROBLEM_COUNT component(s) did not install cleanly${NC}"
    echo -e "${RED}=========================================${NC}"
    echo ""
    for id in $PROBLEM_COMPONENTS; do
        reason=""
        [[ " $FAILED_COMPONENTS " == *" $id "* ]] && reason="install step reported an error"
        if [[ " $VERIFY_FAILED_COMPONENTS " == *" $id "* ]]; then
            [ -n "$reason" ] && reason="$reason; failed verification" || reason="failed verification"
        fi
        printf "    %-18s %s\n" "$id" "$reason"
        if [ -f "$INSTALL_LOG_DIR/$id.log" ]; then
            # Replay the tail of the error here so nothing depends on scrollback
            grep -aE "\[(ERROR|WARN)\]|[Ee]rror|ERR!|fatal" "$INSTALL_LOG_DIR/$id.log" 2>/dev/null \
                | tail -3 | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^/        /' || true
            echo "        full log: $INSTALL_LOG_DIR/$id.log"
        fi
    done
    echo ""
    echo "  Retry these installation failures with:"
    echo ""
    echo "    ./scripts/install.sh --add \"$(echo $PROBLEM_COMPONENTS | tr '\n' ' ' | sed 's/ $//')\""
    echo ""
fi

if [ "$CORE_FAILED" -ne 0 ]; then
    log_error "Core installation or configuration deployment failed. Review the errors above and $INSTALL_LOG_DIR/core-tokens.log before retrying."
fi
if [ "$READINESS_FAILED" -ne 0 ]; then
    log_error "Tool/provider readiness failed. Inspect $INSTALL_LOG_DIR/readiness.json; installation is incomplete."
fi
if [ -n "$PROBLEM_COMPONENTS" ] || [ "$SERVERS_FAIL" -ne 0 ] || [ "$CORE_FAILED" -ne 0 ] || [ "$READINESS_FAILED" -ne 0 ]; then
    exit 1
fi
log_info "Installation steps finished. Review readiness.json for configuration-required/unverified checks before using tools."

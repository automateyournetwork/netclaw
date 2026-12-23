#!/usr/bin/env bash

# Single installation path for all Python dependencies (spec 077 FR-003).
# Sourced here so no install step can bypass it: pip3 and python3 are not
# guaranteed to be the same interpreter, and a bare pip lands where the
# servers cannot import from.
# shellcheck source=scripts/lib/pip-helper.sh
source "$(dirname "${BASH_SOURCE[0]}")/pip-helper.sh"
source "$(dirname "${BASH_SOURCE[0]}")/runtime-install.sh"
# shellcheck source=scripts/lib/external-binary.sh
source "$(dirname "${BASH_SOURCE[0]}")/external-binary.sh"
# NetClaw install steps — one function per component.
# Extracted mechanically from the original monolithic install.sh (all install
# logic preserved). Sourced by scripts/install.sh; requires lib/common.sh first.

# ── Step 1: Check Prerequisites ─────────────────────────────────

# Detect the system package manager (sets PKG_MGR, empty if none found).
_detect_pkg_mgr() {
    PKG_MGR=""
    if [ "$(uname -s)" = Darwin ]; then
        command -v brew >/dev/null 2>&1 && PKG_MGR=brew
        return 0
    fi
    if command -v apt-get &> /dev/null;  then PKG_MGR="apt"
    elif command -v dnf &> /dev/null;    then PKG_MGR="dnf"
    elif command -v yum &> /dev/null;    then PKG_MGR="yum"
    elif command -v pacman &> /dev/null; then PKG_MGR="pacman"
    elif command -v apk &> /dev/null;    then PKG_MGR="apk"
    elif command -v brew &> /dev/null;   then PKG_MGR="brew"
    fi
}

# Translate generic package ids (nodejs npm python3 git pip) to this
# platform's package names.
_pkg_names() {
    local id out=""
    for id in "$@"; do
        case "$PKG_MGR:$id" in
            pacman:python3) out="$out python" ;;
            pacman:pip)     out="$out python-pip" ;;
            apk:pip)        out="$out py3-pip" ;;
            brew:nodejs)    out="$out node" ;;
            brew:npm)       ;;                      # ships with node
            brew:python3)   out="$out python@3.12" ;;
            brew:pip)       ;;                      # ships with python
            *:pip)          out="$out python3-pip" ;;
            *)              out="$out $id" ;;
        esac
    done
    echo "${out# }"
}

_pkg_install_cmd() {
    local pkgs="$1" sp="sudo "
    [ "$(id -u)" = "0" ] && sp=""
    case "$PKG_MGR" in
        apt)    echo "${sp}apt-get update && ${sp}apt-get install -y $pkgs" ;;
        dnf)    echo "${sp}dnf install -y $pkgs" ;;
        yum)    echo "${sp}yum install -y $pkgs" ;;
        pacman) echo "${sp}pacman -S --noconfirm $pkgs" ;;
        apk)    echo "${sp}apk add $pkgs" ;;
        brew)   echo "brew install $pkgs" ;;
    esac
}

# Offer to run the platform's install command for whatever is missing.
# Uses MISSING_IDS / NODE_TOO_OLD set by core_prereqs.
# Returns 0 if an install command was run (caller re-checks), 1 otherwise.
prereqs_offer_install() {
    local ran=1 pkgs cmd sp="sudo " spe="sudo -E "
    [ "$(id -u)" = "0" ] && { sp=""; spe=""; }
    _detect_pkg_mgr

    if [ ! -t 0 ]; then
        # Non-interactive: print the fix, let the caller fail with guidance.
        if [ -n "$PKG_MGR" ] && [ -n "$MISSING_IDS" ]; then
            log_warn "Install the missing prerequisites with:"
            echo "    $(_pkg_install_cmd "$(_pkg_names $MISSING_IDS)")"
        fi
        return 1
    fi

    if [ -n "$MISSING_IDS" ]; then
        if [ -z "$PKG_MGR" ]; then
            log_warn "No supported package manager found (apt/dnf/yum/pacman/apk/brew)."
            log_warn "Install these manually, then re-run:$MISSING_IDS"
        else
            pkgs="$(_pkg_names $MISSING_IDS)"
            cmd="$(_pkg_install_cmd "$pkgs")"
            echo ""
            echo -e "  Missing:${BOLD}$MISSING_IDS${NC}"
            echo "  These can be installed now with:"
            echo -e "    ${CYAN}${cmd}${NC}"
            echo ""
            read -rp "Run this install command now? [Y/n] " RUN_PREREQS
            RUN_PREREQS="${RUN_PREREQS:-y}"
            if [[ "$RUN_PREREQS" =~ ^[Yy] ]]; then
                if bash -c "$cmd"; then
                    log_info "Prerequisite install finished."
                    ran=0
                else
                    log_error "Prerequisite install failed — check the output above."
                fi
            fi
        fi
    fi

    if [ "${NODE_TOO_OLD:-0}" -eq 1 ]; then
        local node_cmd=""
        case "$PKG_MGR" in
            apt)     node_cmd="curl -fsSL https://deb.nodesource.com/setup_26.x | ${spe}bash - && ${sp}apt-get install -y nodejs" ;;
            dnf|yum) node_cmd="curl -fsSL https://rpm.nodesource.com/setup_26.x | ${spe}bash - && ${sp}${PKG_MGR} install -y nodejs" ;;
            brew)    node_cmd="brew install node" ;;
        esac
        if [ -n "$node_cmd" ]; then
            echo ""
            echo "  Node.js does not satisfy the selected runtime. Upgrade with:"
            echo -e "    ${CYAN}${node_cmd}${NC}"
            echo ""
            read -rp "Run the Node.js upgrade now? [Y/n] " RUN_NODE_UP
            RUN_NODE_UP="${RUN_NODE_UP:-y}"
            if [[ "$RUN_NODE_UP" =~ ^[Yy] ]]; then
                if bash -c "$node_cmd"; then ran=0; else log_error "Node.js upgrade failed."; fi
            fi
        else
            log_warn "Select supported Node.js (26.1+ or 24.16+ on OpenClaw) manually (https://nodejs.org/ or nvm)."
        fi
    fi

    return $ran
}

core_prereqs() {
local attempt="${1:-first}"
log_step "Checking prerequisites..."

MISSING=0
MISSING_IDS=""
NODE_TOO_OLD=0

if ! check_command node; then
    log_error "Node.js is required. See config/installer-runtime.json and https://nodejs.org/"
    MISSING=1
    MISSING_IDS="$MISSING_IDS nodejs npm"
else
    if ! python3 "$NETCLAW_DIR/scripts/runtime-policy.py" --runtime "${RUNTIME:-openclaw}" --node "$(node --version)"; then
        MISSING=1
        NODE_TOO_OLD=1
    else
        log_info "Node.js version: $(node --version)"
    fi
fi

for cmd in npm npx; do
    if ! check_command "$cmd"; then
        MISSING=1
        case " $MISSING_IDS " in
            *" npm "*) ;;
            *) MISSING_IDS="$MISSING_IDS npm" ;;
        esac
    fi
done

if ! check_command python3; then
    MISSING=1
    MISSING_IDS="$MISSING_IDS python3"
elif ! _netclaw_require_python "$(command -v python3)"; then
    MISSING=1
    MISSING_IDS="$MISSING_IDS python3"
fi
if ! _netclaw_require_python "$NETCLAW_PY"; then
    log_error "NETCLAW_PY must select a compatible Python 3.10+ interpreter."
    MISSING=1
fi
case " ${SELECTED:-} " in
    *" pyats "*|*" gait "*)
        if ! check_command uv; then
            log_error "uv is required to create the isolated pyATS/GAIT runtime."
            log_info "Install uv: brew install uv (macOS), or https://docs.astral.sh/uv/getting-started/installation/"
            MISSING=1
        fi
        ;;
esac
if [ "$MISSING" -eq 0 ]; then
    log_info "Component Python: $NETCLAW_PY ($("$NETCLAW_PY" --version 2>&1))"
fi
if ! check_command git; then
    MISSING=1
    MISSING_IDS="$MISSING_IDS git"
fi

# Component preflight checks venv/ensurepip or an installed seeding tool.
# No global pip executable is needed for interpreter-scoped installation.

if [ "$MISSING" -eq 1 ]; then
    if [ "$attempt" = "first" ] && prereqs_offer_install; then
        echo ""
        log_step "Re-checking prerequisites..."
        hash -r
        if [ "${NETCLAW_PY_EXPLICIT:-0}" != 1 ]; then
            NETCLAW_PY="$(command -v python3)"
            netclaw_choose_component_python
            export NETCLAW_PY
        fi
        core_prereqs retry
        return
    fi
    log_error "Missing prerequisites. Please install them and re-run this script."
    exit 1
fi

log_info "All prerequisites satisfied."

# PEP 668 is a protection, not an installation error to override globally.
# Shared MCP dependencies require an explicitly selected compatible runtime.
if python3 -c 'import os,sys,sysconfig; sys.exit(0 if sys.prefix == sys.base_prefix and os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED")) else 1)' 2>/dev/null; then
    log_info "System Python is externally managed. Installer Python dependencies use isolated component runtimes."
    log_info "See docs/PYTHON-RUNTIME-MIGRATION.md; system package protection remains enabled."
fi

echo ""
}

# ── Step 2: Install OpenClaw ────────────────────────────────────

# ── Step 2: Install the agent runtime (OpenClaw or Hermes) ──────
# Every NetClaw MCP server needs Hermes's `mcp` extra (issue #382). The upstream
# installer and many existing installs omit it, and `hermes mcp list` still shows
# the servers as enabled, so verify by importing `mcp` in Hermes's own interpreter.
_hermes_has_mcp() {
    local launcher interp
    launcher="$(command -v hermes)" || return 1
    interp="$(head -n1 "$launcher" 2>/dev/null | sed -n 's/^#![[:space:]]*//p' | awk '{print $1}')"
    [ -n "$interp" ] && [ -x "$interp" ] || return 1
    "$interp" -c 'import mcp' >/dev/null 2>&1
}

_hermes_ensure_mcp_extra() {
    if _hermes_has_mcp; then
        return 0
    fi
    log_warn "Hermes is installed without the 'mcp' extra; NetClaw MCP servers cannot connect without it."
    if command -v uv &> /dev/null && uv tool list 2>/dev/null | grep -q '^hermes-agent'; then
        log_info "Reinstalling Hermes with the mcp extra: uv tool install --force \"hermes-agent[mcp]\""
        uv tool install --force "hermes-agent[mcp]" || true
    fi
    if _hermes_has_mcp; then
        log_info "Hermes MCP support verified"
        return 0
    fi
    log_error "Hermes cannot import the 'mcp' Python SDK."
    log_warn "Fix: uv tool install --force \"hermes-agent[mcp]\"   (or: pip install 'hermes-agent[mcp]' in Hermes's environment), then re-run the installer."
    return 1
}

core_runtime() {
log_step "Installing $RUNTIME_NAME..."

# ── Hermes (Nous Research) ──
if [ "$RUNTIME" = "hermes" ]; then
    if command -v hermes &> /dev/null; then
        log_info "Hermes already installed: $(hermes version 2>/dev/null | head -1 || echo 'version unknown')"
    else
        log_info "Installing Hermes via the Nous Research installer..."
        if ! curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash; then
            log_error "Hermes install script failed."
            log_warn "Re-run manually: curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash"
            return 1
        fi
        # Hermes installs the launcher to ~/.local/bin — make it reachable now.
        case ":$PATH:" in
            *":$HOME/.local/bin:"*) : ;;
            *) export PATH="$HOME/.local/bin:$PATH" ;;
        esac
        if command -v hermes &> /dev/null; then
            log_info "Hermes installed successfully"
        else
            log_error "hermes not found on PATH after install"
            log_warn "Add it to PATH: export PATH=\"\$HOME/.local/bin:\$PATH\""
            return 1
        fi
    fi
    hermes version >/dev/null 2>&1 || { log_error "Hermes executable verification failed"; return 1; }
    _hermes_ensure_mcp_extra || return 1
    echo ""
    return 0
fi

# ── OpenClaw (default) ──
if command -v openclaw &> /dev/null; then
    if ! openclaw --version; then
        log_error "Existing OpenClaw executable failed; repair it before onboarding."
        return 1
    fi
    log_info "OpenClaw already installed."
else
    log_info "Installing OpenClaw via npm..."
    netclaw_install_openclaw || return 1
fi

echo ""
}

# ── Step 3: Runtime onboarding (provider, gateway, channels) ────
core_onboard() {
_import_runtime_env || return 1
python3 -I "$NETCLAW_DIR/mcp-servers/protocol-mcp/bgp/federation/human_entry.py" "$RUNTIME_HOME" || {
    log_error "This runtime cannot start human onboarding. Provision a Risk member through the Border or the Risk setup plan."
    return 1
}
# ── Hermes: `hermes setup` wizard + `hermes gateway install` ──
if [ "$RUNTIME" = "hermes" ]; then
    log_step "Running Hermes setup..."

    if [ -f "$RUNTIME_CONFIG" ] && [ "${NETCLAW_FORCE_ONBOARD:-0}" != "1" ]; then
        log_info "Hermes is already configured ($RUNTIME_CONFIG exists) — skipping the wizard."
        log_info "Reconfigure anytime: hermes setup"
        echo ""
        return 0
    fi

    echo ""
    echo "  This is Hermes' built-in setup wizard."
    echo "  You'll pick your AI provider/model, tools, and gateway/channels"
    echo "  like Slack, Discord, Telegram, WhatsApp, etc."
    echo ""

    if command -v hermes &> /dev/null; then
        hermes setup || {
            log_error "hermes setup failed; onboarding is incomplete."
            log_warn "You can re-run it later: hermes setup"
            return 1
        }
        # Install the gateway as a background service (analogue to
        # openclaw's --install-daemon). Best-effort — the agent still
        # runs interactively without it.
        hermes gateway install >/dev/null 2>&1 \
            && log_info "Hermes gateway service installed" \
            || log_info "Hermes gateway service not installed — run 'hermes gateway install' later if you want channels."
        log_info "Hermes setup complete"
    else
        log_error "hermes command not found — skipping setup"
        log_warn "After fixing your PATH, run: hermes setup"
        return 1
    fi

    echo ""
    return 0
fi

# ── OpenClaw (default) ──
log_step "Running OpenClaw onboard..."

# Already onboarded? Don't drag the user through the wizard again just to
# add components. NETCLAW_FORCE_ONBOARD=1 re-runs it regardless.
if [ -f "$RUNTIME_CONFIG" ] && [ "${NETCLAW_FORCE_ONBOARD:-0}" != "1" ]; then
    log_info "OpenClaw config exists ($RUNTIME_CONFIG) — skipping the wizard."
    log_info "Reconfigure provider/gateway/channels anytime: openclaw onboard --install-daemon"
    echo ""
    return 0
fi

echo ""
echo "  This is OpenClaw's built-in setup wizard."
echo "  You'll pick your AI provider, set up the gateway, and connect"
echo "  channels like Slack, Discord, Telegram, WebEx, etc."
echo "  Filled .env settings were imported above; reuse detected credentials."
echo "  Credentials alone do not choose a model or configure the gateway."
echo ""

if command -v openclaw &> /dev/null; then
    OPENCLAW_STATE_DIR="$RUNTIME_HOME" OPENCLAW_CONFIG_PATH="$RUNTIME_CONFIG" openclaw onboard --install-daemon || {
        log_error "openclaw onboard failed; onboarding is incomplete."
        log_warn "You can re-run it later: openclaw onboard --install-daemon"
        return 1
    }
    log_info "OpenClaw onboard complete"
else
    log_error "openclaw command not found — skipping onboard"
    log_warn "After fixing your PATH, run: openclaw onboard --install-daemon"
    return 1
fi

echo ""
}

# ── Step 3b: Verify the gateway service actually installed ──────
# `openclaw onboard --install-daemon` can report success while the gateway
# service fails to install or start (no systemd user bus, headless session,
# permissions). Verify the real state instead of trusting the message.
core_gateway_check() {
    local attempt="${1:-first}" state="" i
    python3 -I "$NETCLAW_DIR/mcp-servers/protocol-mcp/bgp/federation/human_entry.py" "$RUNTIME_HOME" || return 1

    # ── Hermes: ask the CLI directly ──
    if [ "$RUNTIME" = "hermes" ]; then
        command -v hermes &> /dev/null || return 0
        log_step "Checking Hermes gateway service..."
        if hermes gateway status 2>/dev/null | grep -qiE "running|active|online"; then
            log_info "Hermes gateway service is running"
        else
            log_warn "Hermes gateway does not appear to be running."
            echo "    Start it with:   hermes gateway start"
            echo "    Or foreground:   hermes gateway run"
            echo "    Diagnose:        hermes gateway status  ·  hermes doctor"
        fi
        echo ""
        return 0
    fi

    command -v openclaw &> /dev/null || return 0

    log_step "Checking OpenClaw gateway service..."

    if command -v systemctl &> /dev/null; then
        for i in 1 2 3 4 5; do
            state="$(systemctl --user is-active openclaw-gateway.service 2>/dev/null || true)"
            case "$state" in
                active)                 break ;;
                activating|reloading)   sleep 1 ;;
                *)                      break ;;   # inactive/failed/no user bus
            esac
        done
        if [ "$state" = "active" ]; then
            log_info "Gateway service is running (openclaw-gateway.service)"
            echo ""
            return 0
        fi
    elif [ "$(uname)" = "Darwin" ] && launchctl list 2>/dev/null | grep -qi openclaw; then
        log_info "Gateway service is loaded (LaunchAgent)"
        echo ""
        return 0
    fi

    # Fallback: the gateway may be running outside a service manager —
    # probe its default port.
    if (exec 3<>/dev/tcp/127.0.0.1/18789) 2>/dev/null; then
        log_info "Gateway is answering on 127.0.0.1:18789"
        echo ""
        return 0
    fi

    log_warn "The gateway service does not appear to be running${state:+ (state: $state)}."
    if command -v systemctl &> /dev/null; then
        if journalctl --user -u openclaw-gateway.service -n 10 --no-pager &> /dev/null; then
            echo ""
            echo "  Last gateway service log lines:"
            journalctl --user -u openclaw-gateway.service -n 10 --no-pager 2>/dev/null | sed 's/^/    /'
        fi
        echo ""
        echo "  Diagnose with:"
        echo "    systemctl --user status openclaw-gateway.service"
        echo "    journalctl --user -u openclaw-gateway.service -n 50 --no-pager"
    fi
    echo ""
    echo "  Common fixes:"
    echo "    openclaw onboard --install-daemon      # re-run the service install"
    echo "    openclaw gateway                       # or run it in the foreground"
    if command -v loginctl &> /dev/null && [ "$(id -u)" != "0" ]; then
        echo "    sudo loginctl enable-linger $USER      # headless box: run user services without a login session"
    fi
    echo ""

    if [ "$attempt" = "first" ] && [ -t 0 ]; then
        read -rp "Retry the gateway service install now? [y/N] " RETRY_GW
        RETRY_GW="${RETRY_GW:-n}"
        if [[ "$RETRY_GW" =~ ^[Yy] ]]; then
            openclaw onboard --install-daemon || log_warn "openclaw onboard exited with an error."
            core_gateway_check retry
            return
        fi
    fi

    log_warn "Continuing install — the gateway can be fixed afterwards and started with: openclaw gateway"
    echo ""
}

# ── Step 4: Create mcp-servers directory ────────────────────────
core_mcpdir() {
log_step "Setting up MCP servers directory..."

mkdir -p "$MCP_DIR"

# Legacy sudo installs leave root-owned clones behind — git then refuses
# to pull ("dubious ownership") and npm/pip die with EACCES mid-install.
# Catch it up front with the exact fix instead of failing 9 components in.
FOREIGN_OWNED="$(find "$NETCLAW_DIR" -maxdepth 2 ! -user "$(id -un)" 2>/dev/null | head -5 || true)"
if [ -n "$FOREIGN_OWNED" ]; then
    log_error "Files in this repo are not owned by $(id -un) (leftover from a sudo install):"
    echo "$FOREIGN_OWNED" | sed 's/^/    /'
    echo ""
    log_warn "Fix ownership first, then re-run the installer:"
    echo "    sudo chown -R $(id -un):$(id -gn) \"$NETCLAW_DIR\""
    echo ""
    exit 1
fi

log_info "MCP servers directory: $MCP_DIR"
echo ""
}

# ── Step 5: pyATS MCP (clone + pip install) ─────────────────────
component_install_pyats() {
log_step "Installing pyATS MCP Server..."
echo "  Source: https://github.com/automateyournetwork/pyATS_MCP"

local pyats_venv="${PYATS_VENV:-$RUNTIME_HOME/pyats-venv}"
local previous_existed=0
if [ -e "$pyats_venv.previous" ] || [ -L "$pyats_venv.previous" ]; then previous_existed=1; fi
# Source and dependencies are staged together. Keep legacy clones untouched.
python3 "$NETCLAW_DIR/scripts/setup-pyats-runtime.py" --target "$pyats_venv" || return 1
PYATS_MCP_DIR="$pyats_venv/upstream"
mkdir -p "$RUNTIME_HOME"
if ! python3 "$NETCLAW_DIR/scripts/migrate-pyats-http.py" \
    --env-file "$RUNTIME_ENV" --repo "$NETCLAW_DIR" --venv "$pyats_venv" \
    --upstream "$PYATS_MCP_DIR/pyats_mcp_server.py" --apply; then
    # Roll back only the generation this invocation displaced, never an older
    # retained backup on an idempotent rerun.
    if [ "$previous_existed" -eq 0 ] && { [ -e "$pyats_venv.previous" ] || [ -L "$pyats_venv.previous" ]; }; then
        python3 "$NETCLAW_DIR/scripts/setup-pyats-runtime.py" --target "$pyats_venv" --restore || return 1
    fi
    return 1
fi
log_info "pyATS stateless HTTP runtime ready, with NetClaw compatibility launcher."

echo ""
}

# ── Step 6: JunOS MCP (clone + pip install) ─────────────────────
component_install_junos() {
log_step "Installing Juniper JunOS MCP Server..."
echo "  Source: https://github.com/Juniper/junos-mcp-server"
echo "  Juniper device automation — CLI execution, config mgmt, Jinja2 templates, batch ops (10 tools)"

JUNOS_MCP_DIR="$MCP_DIR/junos-mcp-server"
if [ -d "$JUNOS_MCP_DIR" ]; then
    log_info "JunOS MCP already cloned, pulling latest..."
    git -C "$JUNOS_MCP_DIR" pull --quiet 2>/dev/null || true
else
    git clone https://github.com/Juniper/junos-mcp-server.git "$JUNOS_MCP_DIR" 2>/dev/null
fi

if [ -d "$JUNOS_MCP_DIR" ]; then
    PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
    if [ "$PY_MINOR" -ge 10 ]; then
        log_info "Python 3.$PY_MINOR detected (3.10+ required for JunOS MCP)"
        if [ -f "$JUNOS_MCP_DIR/requirements.txt" ]; then
            # Spec 090: netclaw_pip_install handles PEP 668 itself now, so the inline
            # --break-system-packages retry is gone -- and stderr is no longer discarded.
            # The old `2>/dev/null || log_warn` turned a total install failure into one
            # warning line, which is how this server sat dead while the installer said OK.
            netclaw_pip_install -r "$JUNOS_MCP_DIR/requirements.txt" || \
                log_error "JunOS MCP dependencies install FAILED — the server will not start"
        fi
        # Also install the package itself for its entry point. Failure here is tolerable:
        # the server runs from jmcp.py directly, so the entry point is a convenience.
        (cd "$JUNOS_MCP_DIR" && netclaw_pip_install .) || \
            log_info "JunOS MCP entry-point install skipped (running from jmcp.py directly)"

        # jmcp.py exits at startup if its device-mapping file is absent, and the repo ships
        # only devices-template.json -- which contains placeholder credentials and a device
        # whose ip is literally "ip". Seed an EMPTY inventory instead: the server then starts
        # and reports 0 devices, which is honest, rather than dying or advertising fake ones.
        if [ ! -f "$JUNOS_MCP_DIR/devices.json" ]; then
            printf '{}\n' > "$JUNOS_MCP_DIR/devices.json"
            log_info "Seeded an empty devices.json — add real devices before use"
            log_info "  Shape: see $JUNOS_MCP_DIR/devices-template.json"
        fi
        log_info "JunOS MCP installed (stdio transport via PyEZ/NETCONF)"
    else
        log_warn "Python 3.10+ required for JunOS MCP (found 3.$PY_MINOR)"
        log_info "JunOS MCP skipped — upgrade Python or install manually"
    fi
else
    log_warn "JunOS MCP clone failed"
fi

echo ""
}

# ── Step 7: Arista CloudVision MCP (clone + uv) ─────────────────
component_install_arista_cvp() {
log_step "Installing Arista CloudVision (CVP) MCP Server..."
echo "  Source: https://github.com/noredistribution/mcp-cvp-fun"
echo "  Arista CVP automation — device inventory, events, connectivity monitor, tags (4 tools)"

CVP_MCP_DIR="$MCP_DIR/mcp-cvp-fun"
clone_or_pull "$CVP_MCP_DIR" "https://github.com/noredistribution/mcp-cvp-fun.git" || return 1

if [ -d "$CVP_MCP_DIR" ]; then
    # Spec 141 applies the reviewed framework and stderr logging migration together.
    netclaw_pip_install 'fastmcp==4.1.2' 'mcp==2.3.0' httpx urllib3 python-dotenv || return 1
    log_info "CVP MCP ready in its isolated FastMCP runtime"

else
    log_warn "CVP MCP clone failed"
fi

echo ""
}

# ── Step 8: Markmap MCP (clone + npm build) ─────────────────────
component_install_markmap() {
log_step "Installing Markmap MCP Server..."
echo "  Source: https://github.com/automateyournetwork/markmap_mcp"

MARKMAP_MCP_DIR="$MCP_DIR/markmap_mcp"
clone_or_pull "$MARKMAP_MCP_DIR" "https://github.com/automateyournetwork/markmap_mcp.git"

MARKMAP_INNER="$MARKMAP_MCP_DIR/markmap-mcp"
BUILD_DIR="$MARKMAP_INNER"
if [ ! -d "$MARKMAP_INNER" ]; then
    log_warn "Nested markmap-mcp/ not found, trying top-level..."
    BUILD_DIR="$MARKMAP_MCP_DIR"
fi
MARKMAP_INNER="$BUILD_DIR"

log_info "Building Markmap MCP..."
# Subshell keeps the installer's cwd intact even when the build fails.
if (cd "$BUILD_DIR" && npm install && npm run build); then
    log_info "Markmap MCP ready: node $MARKMAP_INNER/dist/index.js"
else
    log_error "Markmap npm install/build failed (see npm output above)."
    log_warn "Fix the error, then retry with: ./scripts/install.sh --add \"markmap\""
    echo ""
    return 1
fi

echo ""
}

# ── Step 9: GAIT MCP (clone + pip install) ──────────────────────
component_install_gait() {
log_step "Installing GAIT MCP Server..."
echo "  Source: https://github.com/automateyournetwork/gait_mcp"

GAIT_MCP_DIR="$MCP_DIR/gait_mcp"
clone_or_pull "$GAIT_MCP_DIR" "https://github.com/automateyournetwork/gait_mcp.git"

log_info "Installing GAIT dependencies..."
# Build in the active runtime home: the generated registration points GAIT_VENV at
# <runtime-home>/gait-venv (issue #381). An explicit GAIT_VENV still wins.
GAIT_VENV="${GAIT_VENV:-$RUNTIME_HOME/gait-venv}" bash "$NETCLAW_DIR/scripts/gait-venv-setup.sh" || return 1

[ -f "$GAIT_MCP_DIR/gait_mcp.py" ] && \
    log_info "GAIT MCP ready: $GAIT_MCP_DIR/gait_mcp.py (runs via gait-stdio.py wrapper)" || \
    log_error "gait_mcp.py not found"

echo ""
}

# ── Step 10: NetBox MCP (clone + pip install) ───────────────────
component_install_netbox() {
log_step "Installing NetBox MCP Server..."
echo "  Source: https://github.com/netboxlabs/netbox-mcp-server"

NETBOX_MCP_DIR="$MCP_DIR/netbox-mcp-server"
clone_or_pull "$NETBOX_MCP_DIR" "https://github.com/netboxlabs/netbox-mcp-server.git"

log_info "Installing NetBox dependencies..."
netclaw_pip_install httpx "fastmcp==4.1.2" "fastmcp-tasks==4.1.2" requests pydantic pydantic-settings 2>/dev/null || \
    { log_error "NetBox dependency installation failed"; return 1; }

python3 "$SCRIPT_DIR/netbox-compat.py" --source "$NETBOX_MCP_DIR" || return 1
log_info "NetBox MCP ready: python3 -m netbox_mcp_server.server"

echo ""
}

# ── Step 11: Nautobot MCP (clone + pip install) ─────────────────
component_install_nautobot() {
log_step "Installing Nautobot MCP Server..."
# Install the server actually registered by config/openclaw.json.
NAUTOBOT_MCP_DIR="$NETCLAW_DIR/mcp-servers/nautobot-mcp-v2"
netclaw_pip_install -r "$NAUTOBOT_MCP_DIR/requirements.txt" || return 1
log_info "Nautobot MCP dependencies installed"
}

# ── Step 12: Infrahub MCP (pip install) ─────────────────────────
component_install_infrahub() {
log_step "Installing Infrahub MCP in its isolated runtime..."
local INFRAHUB_MCP_DIR="$MCP_DIR/infrahub-mcp"
clone_or_pull "$INFRAHUB_MCP_DIR" "https://github.com/opsmill/infrahub-mcp.git" || return 1
netclaw_pip_install -e "$INFRAHUB_MCP_DIR" || return 1
log_info "Infrahub MCP installed; register the recorded infrahub-mcp executable"
}

# ── Step 13: Itential MCP (pip install) ─────────────────────────
component_install_itential() {
log_step "Installing Itential MCP Server..."
echo "  Source: https://github.com/itential/itential-mcp"
echo "  Itential Automation Platform — config mgmt, compliance, workflows, golden config, lifecycle (65+ tools)"

PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
if [ "$PY_MINOR" -ge 10 ]; then
    log_info "Python 3.$PY_MINOR detected (3.10+ required for Itential MCP)"
    ITENTIAL_MCP_DIR="$MCP_DIR/itential-mcp"
    clone_or_pull "$ITENTIAL_MCP_DIR" "https://github.com/itential/itential-mcp.git" || return 1
    netclaw_pip_install -e "$ITENTIAL_MCP_DIR" || return 1

    if command -v itential-mcp &> /dev/null; then
        log_info "Itential MCP installed: itential-mcp run (stdio transport)"
    elif python3 -c "import itential_mcp" 2>/dev/null; then
        log_info "Itential MCP installed (module importable)"
    else
        log_warn "Itential MCP not available after install"
    fi
else
    log_warn "Python 3.10+ required for Itential MCP (found 3.$PY_MINOR)"
    log_info "Itential MCP skipped — upgrade Python or install manually: pip3 install itential-mcp"
fi

echo ""
}

# ── Step 14: ServiceNow MCP (clone + pip install) ───────────────
component_install_servicenow() {
log_step "Installing ServiceNow MCP Server..."
echo "  Source: https://github.com/echelon-ai-labs/servicenow-mcp"

SERVICENOW_MCP_DIR="$MCP_DIR/servicenow-mcp"
clone_or_pull "$SERVICENOW_MCP_DIR" "https://github.com/echelon-ai-labs/servicenow-mcp.git"

log_info "Installing ServiceNow dependencies..."
netclaw_pip_install "mcp[cli]>=1.13,<2" requests "pydantic>=2.0.0" python-dotenv starlette uvicorn httpx PyYAML 2>/dev/null || \
    { log_error "ServiceNow dependency installation failed"; return 1; }

log_info "ServiceNow MCP ready"

echo ""
}

# ── Step 15: ACI MCP (clone + pip install) ──────────────────────
component_install_aci() {
log_step "Installing Cisco ACI MCP Server..."
echo "  Source: https://github.com/automateyournetwork/ACI_MCP"

ACI_MCP_DIR="$MCP_DIR/ACI_MCP"
clone_or_pull "$ACI_MCP_DIR" "https://github.com/automateyournetwork/ACI_MCP.git"

log_info "Installing ACI dependencies..."
netclaw_pip_install requests pydantic python-dotenv fastmcp 2>/dev/null || \
    log_warn "Some ACI deps failed"

[ -f "$ACI_MCP_DIR/aci_mcp/main.py" ] && \
    log_info "ACI MCP ready: $ACI_MCP_DIR/aci_mcp/main.py" || \
    log_error "aci_mcp/main.py not found"

echo ""
}

# ── Step 16: ISE MCP (clone + pip install) ──────────────────────
component_install_ise() {
log_step "Installing Cisco ISE MCP Server..."
echo "  Source: https://github.com/automateyournetwork/ISE_MCP"

ISE_MCP_DIR="$MCP_DIR/ISE_MCP"
clone_or_pull "$ISE_MCP_DIR" "https://github.com/automateyournetwork/ISE_MCP.git"

log_info "Installing ISE dependencies..."
netclaw_pip_install pydantic python-dotenv fastmcp httpx aiocache aiolimiter 2>/dev/null || \
    log_warn "Some ISE deps failed"

[ -f "$ISE_MCP_DIR/src/ise_mcp_server/server.py" ] && \
    log_info "ISE MCP ready: $ISE_MCP_DIR/src/ise_mcp_server/server.py" || \
    log_error "ISE server.py not found"

echo ""
}

# ── Step 17: Wikipedia MCP (clone + pip install) ────────────────
component_install_wikipedia() {
log_step "Installing Wikipedia MCP Server..."
echo "  Source: https://github.com/automateyournetwork/Wikipedia_MCP"

WIKIPEDIA_MCP_DIR="$MCP_DIR/Wikipedia_MCP"
clone_or_pull "$WIKIPEDIA_MCP_DIR" "https://github.com/automateyournetwork/Wikipedia_MCP.git"

log_info "Installing Wikipedia dependencies..."
netclaw_pip_install fastmcp "fastmcp-tasks==4.1.2" wikipedia pydantic 2>/dev/null || \
    log_warn "Some Wikipedia deps failed"

[ -f "$WIKIPEDIA_MCP_DIR/main.py" ] && \
    log_info "Wikipedia MCP ready: $WIKIPEDIA_MCP_DIR/main.py" || \
    log_error "Wikipedia main.py not found"

echo ""
}

# ── Step 18: NVD CVE MCP (clone + pip install) ──────────────────
component_install_nvd_cve() {
log_step "Installing NVD CVE MCP Server..."
echo "  Source: https://github.com/marcoeg/mcp-nvd"

NVD_MCP_DIR="$MCP_DIR/mcp-nvd"
clone_or_pull "$NVD_MCP_DIR" "https://github.com/marcoeg/mcp-nvd.git"

log_info "Installing NVD dependencies..."
(cd "$NVD_MCP_DIR" && netclaw_pip_install -e .) || return 1

log_info "NVD CVE MCP ready: python3 -m mcp_nvd.main"

echo ""
}

# ── Step 19: Subnet Calculator MCP (clone + pip install) ────────
component_install_subnet_calc() {
log_step "Installing Subnet Calculator MCP Server..."
echo "  Source: https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension"

SUBNET_MCP_DIR="$MCP_DIR/subnet-calculator-mcp"
clone_or_pull "$SUBNET_MCP_DIR" "https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension.git"

# R05 summary preparation is explicit. Existing installed/runtime source is never
# silently rewritten; the helper refuses any unreviewed before/after bytes.
if [ "${NETCLAW_SUBNET_SUMMARY_PROFILE:-0}" = "1" ]; then
    python3 "$SCRIPT_DIR/apply-subnet-summary.py" "$SUBNET_MCP_DIR" || return 1
fi

log_info "Installing Subnet Calculator dependencies..."
netclaw_pip_install pydantic python-dotenv "fastmcp==4.1.2" "mcp==2.3.0" 2>/dev/null || \
    log_warn "Some Subnet Calculator deps failed"

[ -f "$SUBNET_MCP_DIR/servers/subnetcalculator_mcp.py" ] && \
    log_info "Subnet Calculator MCP ready: $SUBNET_MCP_DIR/servers/subnetcalculator_mcp.py" || \
    log_error "subnetcalculator_mcp.py not found"

echo ""
}

# ── Step 20: F5 BIG-IP MCP (clone + pip install) ────────────────
component_install_f5() {
log_step "Installing F5 BIG-IP MCP Server..."
echo "  Source: https://github.com/czirakim/F5.MCP.server"

F5_MCP_DIR="$MCP_DIR/f5-mcp-server"
clone_or_pull "$F5_MCP_DIR" "https://github.com/czirakim/F5.MCP.server.git"

log_info "Installing F5 dependencies..."
netclaw_pip_install -r "$F5_MCP_DIR/requirements.txt" 2>/dev/null || \
    netclaw_pip_install requests mcp python-dotenv

[ -f "$F5_MCP_DIR/F5MCPserver.py" ] && \
    log_info "F5 MCP ready: $F5_MCP_DIR/F5MCPserver.py" || \
    log_error "F5MCPserver.py not found"

echo ""
}


# ── Step 22: Microsoft Graph MCP (npx, no clone) ────────────────
component_install_msgraph() {
log_step "Caching Microsoft Graph MCP Server..."
echo "  Package: @microsoft/microsoft-graph-mcp"
echo "  Auth: Azure AD app registration (Tenant ID, Client ID, Client Secret)"

log_info "Pre-caching @microsoft/microsoft-graph-mcp..."
npm cache add "@anthropic-ai/microsoft-graph-mcp" 2>/dev/null || \
    npm cache add "@microsoft/microsoft-graph-mcp" 2>/dev/null || \
    log_warn "Could not pre-cache Microsoft Graph MCP — will download on first use via npx"

log_info "Microsoft Graph MCP ready: npx -y @anthropic-ai/microsoft-graph-mcp"
echo "  Requires: AZURE_TENANT_ID, AZURE_CLIENT_ID, AZURE_CLIENT_SECRET in $RUNTIME_ENV"

echo ""
}

# ── Step 23: npx MCP servers (Draw.io, RFC) ─────────────────────
component_install_drawio_rfc() {
log_step "Caching npx-based MCP servers..."

# Spec 211 F-034: exact versions, identical to the config/installer-access.json launch variants.
for pkg in "@drawio/mcp@1.13.1" "@mjpitz/mcp-rfc@0.2504.4"; do
    log_info "Pre-caching $pkg..."
    npm cache add "$pkg" 2>/dev/null || log_warn "Could not pre-cache $pkg"
done

echo ""
}

# ── Step 24: GitHub MCP Server ──────────────────────────────────
component_install_github() {
log_step "Installing GitHub MCP Server..."
echo "  Source: https://github.com/github/github-mcp-server"
echo "  Auth: GitHub Personal Access Token (PAT)"

GITHUB_MCP_IMAGE="ghcr.io/github/github-mcp-server"

# Pull docker image if docker is available, otherwise note for manual setup
if command -v docker &> /dev/null; then
    log_info "Pulling GitHub MCP Server Docker image..."
    docker pull "$GITHUB_MCP_IMAGE" 2>/dev/null || \
        log_warn "Could not pull GitHub MCP image — will pull on first use"
    log_info "GitHub MCP ready: docker run -i --rm -e GITHUB_PERSONAL_ACCESS_TOKEN ghcr.io/github/github-mcp-server"
else
    log_warn "Docker not found — GitHub MCP server requires Docker"
    log_info "Install Docker, then run: docker pull $GITHUB_MCP_IMAGE"
fi

echo ""
}

# ── Step 24b: GitLab MCP Server ─────────────────────────────────
component_install_gitlab() {
log_step "Configuring GitLab MCP Server..."
echo "  Source: https://github.com/zereight/gitlab-mcp"
echo "  Auth: GitLab Personal Access Token (PAT)"
echo "  Transport: stdio via npx @zereight/mcp-gitlab"

# GitLab MCP runs via npx — requires Node.js 18+
if command -v npx &> /dev/null; then
    log_info "npx found — GitLab MCP server will auto-install on first use via: npx -y @zereight/mcp-gitlab"
else
    log_warn "npx not found — GitLab MCP server requires Node.js 18+ with npx"
    log_info "Install Node.js 18+: https://nodejs.org/"
fi

echo ""
}

# ── Step 24c: Jenkins MCP Server ────────────────────────────────
component_install_jenkins() {
log_step "Configuring Jenkins MCP Server..."
echo "  Source: https://plugins.jenkins.io/mcp-server/"
echo "  Auth: HTTP Basic Auth (Jenkins API Token)"
echo "  Transport: Remote HTTP (Streamable HTTP at /mcp-server/mcp)"

# Jenkins MCP runs natively inside Jenkins — no local dependencies to install
# Requires: Jenkins 2.533+ with MCP Server plugin v0.158+
log_info "Jenkins MCP server is a remote HTTP service — runs natively inside Jenkins"
log_info "Prerequisites: Jenkins 2.533+ with MCP Server plugin v0.158+ installed"
log_info "Generate JENKINS_AUTH_BASE64: echo -n 'username:api_token' | base64"

echo ""
}

# ── Step 24d: Atlassian MCP Server ──────────────────────────────
component_install_atlassian() {
log_step "Configuring Atlassian MCP Server..."
echo "  Source: https://github.com/sooperset/mcp-atlassian"
echo "  Auth: API Token (Cloud) or Personal Access Token (Server/DC)"
echo "  Transport: stdio (via uvx mcp-atlassian)"

# Atlassian MCP runs via uvx — requires uv installed
if command -v uv &> /dev/null; then
    log_info "uv found: $(uv --version 2>/dev/null || echo 'version unknown')"
else
    log_warn "uv not found — install via: curl -LsSf https://astral.sh/uv/install.sh | sh"
fi

log_info "Atlassian MCP server runs via 'uvx mcp-atlassian'"
log_info "Supports both Jira and Confluence (Cloud + Server/DC)"
log_info "Configure: JIRA_URL, JIRA_USERNAME, JIRA_API_TOKEN"
log_info "Configure: CONFLUENCE_URL, CONFLUENCE_USERNAME, CONFLUENCE_API_TOKEN"

echo ""
}

# ── Step 25: Packet Buddy MCP Server (pcap analysis) ────────────
component_install_packet_buddy() {
log_step "Installing Packet Buddy MCP Server..."
echo "  Pcap analysis via tshark — upload pcaps via Slack or disk"

PACKET_BUDDY_MCP_DIR="$MCP_DIR/packet-buddy-mcp"

# Check for tshark
if command -v tshark &> /dev/null; then
    log_info "tshark found: $(tshark --version 2>/dev/null | head -1)"
else
    log_warn "tshark not found — installing wireshark-common..."
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y tshark 2>/dev/null || \
        log_warn "Could not install tshark. Install manually: apt install tshark"
fi

# Check for capinfos
if ! command -v capinfos &> /dev/null; then
    log_warn "capinfos not found — pcap_summary will use fallback mode"
fi

log_info "Installing Packet Buddy MCP dependencies..."
netclaw_pip_install -r "$PACKET_BUDDY_MCP_DIR/requirements.txt" || return 1

# Create pcap upload directory
mkdir -p /tmp/netclaw-pcaps
log_info "Pcap upload directory: /tmp/netclaw-pcaps"

if [ -f "$PACKET_BUDDY_MCP_DIR/server.py" ]; then
    log_info "Packet Buddy MCP ready: $PACKET_BUDDY_MCP_DIR/server.py"
else
    log_error "packet-buddy-mcp/server.py is missing from this checkout."
    log_warn "packet-buddy-mcp is documented as built-in but was never committed"
    log_warn "(excluded by .gitignore's mcp-servers/*). Needs an upstream fix in"
    log_warn "automateyournetwork/netclaw — nothing to retry locally."
    echo ""
    return 1
fi

echo ""
}

# ── Step 26: Cisco Modeling Labs (CML) MCP Server ───────────────
component_install_cml() {
log_step "Installing Cisco CML MCP Server..."
echo "  Source: https://github.com/xorrkaz/cml-mcp"
echo "  Manage CML labs via natural language — create, wire, start, stop, capture"

# Check Python version (CML MCP requires 3.12+)
PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
if [ "$PY_MINOR" -ge 12 ]; then
    log_info "Python 3.$PY_MINOR detected (3.12+ required for CML MCP)"

    CML_MCP_DIR="$MCP_DIR/cml-mcp"
    clone_or_pull "$CML_MCP_DIR" "https://github.com/xorrkaz/cml-mcp.git" || return 1
    netclaw_pip_install -e "$CML_MCP_DIR" || return 1
    log_info "CML MCP ready in its isolated component runtime"

    # Optional: install with pyATS support for CLI execution
    echo ""
    log_info "Tip: For pyATS CLI execution on CML nodes, install with:"
    echo "      pip3 install 'cml-mcp[pyats]'"
else
    log_warn "Python 3.12+ required for CML MCP (found 3.$PY_MINOR)"
    log_info "CML MCP skipped — upgrade Python or install manually: pip3 install cml-mcp"
fi

echo ""
}

# ── Step 27: Cisco NSO MCP Server ───────────────────────────────
component_install_nso() {
log_step "Installing Cisco NSO MCP Server..."
echo "  Source: https://github.com/NSO-developer/cisco-nso-mcp-server"
echo "  Network orchestration via natural language — device config, sync, services"

# Check Python version (NSO MCP requires 3.12+)
PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
if [ "$PY_MINOR" -ge 12 ]; then
    log_info "Python 3.$PY_MINOR detected (3.12+ required for NSO MCP)"

    log_info "Installing NSO MCP via pip..."
    netclaw_pip_install cisco-nso-mcp-server==3.1.0 || {
            log_warn "NSO MCP install failed. Install manually: pip3 install cisco-nso-mcp-server"
    }

    # Verify cisco-nso-mcp-server is available
    if command -v cisco-nso-mcp-server &> /dev/null; then
        log_info "NSO MCP installed successfully: cisco-nso-mcp-server (stdio transport)"
    elif python3 -c "import cisco_nso_mcp_server" 2>/dev/null; then
        log_info "NSO MCP installed successfully (module importable)"
    else
        log_warn "NSO MCP package not found after install"
    fi
else
    log_warn "Python 3.12+ required for NSO MCP (found 3.$PY_MINOR)"
    log_info "NSO MCP skipped — upgrade Python or install manually: pip3 install cisco-nso-mcp-server"
fi

echo ""
}

# ── Step 28: Cisco FMC MCP Server ───────────────────────────────
component_install_fmc() {
log_step "Installing Cisco FMC MCP Server..."
echo "  Source: https://github.com/CiscoDevNet/CiscoFMC-MCP-server-community"
echo "  Cisco Secure Firewall policy search — access rules, FTD targeting, multi-FMC"

FMC_MCP_DIR="$MCP_DIR/CiscoFMC-MCP-server-community"
clone_or_pull "$FMC_MCP_DIR" "https://github.com/CiscoDevNet/CiscoFMC-MCP-server-community.git" || return 1

if [ -d "$FMC_MCP_DIR" ]; then
    if [ -f "$FMC_MCP_DIR/requirements.txt" ]; then
        netclaw_pip_install -r "$FMC_MCP_DIR/requirements.txt" || \
            log_warn "FMC MCP dependencies install failed"
    fi
    log_info "Cisco FMC MCP installed (HTTP transport on port 8000)"
else
    log_warn "Cisco FMC MCP clone failed"
fi

echo ""
}

# ── Step 28.7: Redfish BMC out-of-band (spec 094, roadmap R15) ──
component_install_redfish() {
log_step "Installing Redfish BMC MCP Server..."
echo "  NetClaw-authored: mcp-servers/redfish-mcp (6 tools, READ-ONLY)"
echo "  Out-of-band hardware visibility: health, power state, thermal, firmware, SEL logs."
echo "  Answers 'is the box dead or is it the network' — the BMC answers when the OS cannot."

netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/redfish-mcp/requirements.txt" || \
    log_error "redfish-mcp dependencies install FAILED — the server will not start"

# Read-only is enforced at the transport: the client implements GET and nothing else. Redfish
# exposes #ComputerSystem.Reset as a POST on every system, and a power cycle on the wrong box
# is an outage, so no code path here can issue one.
log_info "Read-only: no power control. Reset/power actions are deliberately not implemented."

if [ -z "${REDFISH_URL:-}" ]; then
    log_info "Set REDFISH_URL (e.g. https://10.0.0.5), REDFISH_USERNAME and REDFISH_PASSWORD in .env"
    log_info "  Store BMC credentials in Vault where available — they are root-equivalent on the host."
fi
if [ "${REDFISH_VERIFY_TLS:-false}" != "true" ]; then
    log_warn "TLS verification defaults OFF — BMCs ship self-signed certs. Every response says so."
fi

echo ""
}

# ── Step 28.6: DuckDB analysis surface (spec 092, roadmap R17) ──
component_install_analysis() {
log_step "Installing DuckDB Analysis MCP Server..."
echo "  NetClaw-authored: mcp-servers/analysis-mcp (3 tools)"
echo "  Read-only SQL over exported network data — Zeek logs, Suricata eve.json, reports."

netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/analysis-mcp/requirements.txt" || \
    log_error "analysis-mcp dependencies install FAILED — the server will not start"

# The sandbox loads only allowlisted roots and then closes DuckDB's filesystem and network
# access permanently (enable_external_access=false + lock_configuration=true). NetClaw's
# memory, RAG, federation and GAIT stores are never readable from it -- a generic SQL
# surface over those would be a backdoor, not an analysis tool (roadmap R17).
mkdir -p "$HOME/.openclaw/analysis"
log_info "Analyst scratch root: $HOME/.openclaw/analysis (place your own exports here)"
log_info "Reads Zeek/Suricata output from nsm-mcp; run nsm_analyze first to have data"

echo ""
}

component_install_result_analysis() {
log_step "Installing Large Result Analysis MCP Server..."
echo "  NetClaw-authored: mcp-servers/result-analysis-mcp (7 tools, spec 187)"
echo "  Read-only, declarative analysis of complete results retained server-side; no code execution."

netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/result-analysis-mcp/requirements.txt" || \
    log_error "result-analysis-mcp dependencies install FAILED — the server will not start"
mkdir -p "$HOME/.openclaw/results" && chmod 700 "$HOME/.openclaw/results"
log_info "Retained-result store: $HOME/.openclaw/results (private, 1h TTL, size-capped)"

echo ""
}

# ── Step 28.5: Zeek + Suricata NSM (spec 091, roadmap R13) ──────
component_install_anta() {
log_step "Installing Arista ANTA Validation MCP Server..."
echo "  NetClaw-authored server over ANTA 1.9.0 (Apache-2.0, Arista Networks)"
echo "  208 tests behind 4 tools, 1,272/5,000 tokens. Read-only: ANTA tests, it never configures."

# DEDICATED VIRTUALENV, AND NOT BY PREFERENCE. A system install of `anta` moves
# cryptography 46.0.5 -> 50.0.0. Four installed distributions depend on cryptography with
# NO upper bound -- Authlib, pygnmi, service-identity, sshsig -- and NetClaw's own
# federation TLS stack (spec 060) is built on it. Measured by `pip install --dry-run`
# BEFORE installing anything, which is the lesson spec 076's cryptography incident taught.
ANTA_DIR="$NETCLAW_DIR/mcp-servers/anta-mcp"
ANTA_VENV="$ANTA_DIR/.venv"

netclaw_component_venv "$ANTA_VENV" || return 1
ANTA_VENV="$NETCLAW_COMPONENT_VENV"
NETCLAW_VENV="$ANTA_VENV" netclaw_pip_install -r "$ANTA_DIR/requirements.txt" || return 1

if "$ANTA_VENV/bin/python" -c "import anta, mcp" 2>/dev/null; then
    ANTA_V=$("$ANTA_VENV/bin/python" -c "import importlib.metadata as m; print(m.version('anta'))" 2>/dev/null)
    log_info "ANTA $ANTA_V installed in its own venv"
    # Prove the isolation held. If the system cryptography moved, the venv did not do its job.
    SYS_CRYPTO=$(python3 -c "import importlib.metadata as m; print(m.version('cryptography'))" 2>/dev/null || echo "absent")
    log_info "  system cryptography still: $SYS_CRYPTO (venv holds its own copy)"
else
    log_error "anta-mcp imports failed — check $ANTA_VENV"
    return 1
fi

# THE POINT OF THIS BLOCK. ANTA reports a test for a feature the device does not run as
# FAILURE, not skipped. Measured: VerifyBGPPeerCount on a device with no BGP returns
# "failure: 'show bgp summary vrf all' failed: BGP inactive". Counted naively, that reports
# a BGP fault on a box with no BGP at all. The server reclassifies it to not_applicable.
log_info "Verdicts: pass / fail / not_applicable / skipped / error — counted separately"
log_info "  'not configured' is NOT a failure, and no health percentage is ever emitted"
echo "  Credentials: ANTA_USERNAME / ANTA_PASSWORD (environment only, never tool arguments)"
echo "  Devices: ANTA_ALLOWED_HOSTS (required; hostnames/IPs/CIDRs, or '*' for any host)"

# Spec 211 (C#27): ANTA refuses every host until ANTA_ALLOWED_HOSTS is set. Offer to
# write it only on a real terminal. The prompt goes to /dev/tty because this
# function's stdout is the component log; scripted and plan runs (stdin is not a
# terminal) leave it unset and print the instruction instead.
local anta_env="${RUNTIME_ENV:-${OPENCLAW_ENV:-$HOME/.openclaw/.env}}" anta_hosts=""
if [ -n "${ANTA_ALLOWED_HOSTS:-}" ] || grep -Eq '^[[:space:]]*(export[[:space:]]+)?ANTA_ALLOWED_HOSTS[[:space:]]*=[[:space:]]*[^[:space:]]' "$anta_env" 2>/dev/null; then
    log_info "ANTA_ALLOWED_HOSTS is already set; leaving it unchanged"
elif [ -t 0 ] && { : > /dev/tty; } 2>/dev/null; then
    printf '  ANTA sends device credentials only to hosts in ANTA_ALLOWED_HOSTS.\n  Comma-separated hostnames, IPs or CIDRs (e.g. 10.20.0.0/24,leaf1), or * for any host.\n  Allowed EOS hosts (Enter to skip): ' > /dev/tty
    IFS= read -r anta_hosts < /dev/tty || anta_hosts=""
    anta_hosts="$(printf '%s' "$anta_hosts" | tr -d '[:space:]')"
    if [ -z "$anta_hosts" ]; then
        log_warn "ANTA_ALLOWED_HOSTS not set: every ANTA run is refused until you add it to $anta_env"
    elif printf '%s' "$anta_hosts" | grep -Eq '^(\*|[A-Za-z0-9._:/-]+(,[A-Za-z0-9._:/-]+)*)$'; then
        _set_env_var "ANTA_ALLOWED_HOSTS" "$anta_hosts" || return 1
        log_info "ANTA_ALLOWED_HOSTS written to $anta_env"
    else
        log_warn "Ignored an invalid ANTA_ALLOWED_HOSTS value; set it in $anta_env (hostnames/IPs/CIDRs, comma-separated, or *)"
    fi
else
    log_warn "ANTA_ALLOWED_HOSTS is not set: every ANTA run is refused until you add it to $anta_env"
    echo "  e.g. ANTA_ALLOWED_HOSTS=10.20.0.0/24,leaf1.lab.example   (or * to allow any host)"
fi
}

component_install_elastic() {
log_step "Installing Elasticsearch Logs MCP Server..."
echo "  Adopted: docker.elastic.co/mcp/elasticsearch (Apache-2.0, 5 tools, 1,094 tokens)"
echo "  Read-only log search over an Elasticsearch YOU already run. NetClaw installs no cluster."

# DEPRECATED UPSTREAM, ADOPTED DELIBERATELY. Elastic superseded this server with Agent
# Builder, which is ENTERPRISE-tier on self-managed -- so the supported path is paywalled
# and the free path is this one. Apache-2.0 and already published: Elastic cannot withdraw
# it. Pinned by DIGEST so a security-only upstream cannot change answers underneath us.
if ! command -v docker >/dev/null 2>&1; then
    log_warn "docker not found — elasticsearch-mcp cannot run without it"
    log_info "  The server still registers; it will fail to start until docker is present."
else
    log_info "Pulling pinned Elasticsearch MCP image..."
    docker pull --quiet \
        docker.elastic.co/mcp/elasticsearch@sha256:d57ea11dcb3451ca332cb6d3bb8c4bb1ea29f15e498937ad6c2eada9f88eb003 \
        >/dev/null 2>&1 || log_warn "Elasticsearch MCP image pull failed"
fi

# ES_URL is reached from INSIDE the container. A cluster on this host is not 'localhost'
# there -- the registration adds host.docker.internal, so a local cluster is
# http://host.docker.internal:9200, not http://localhost:9200.
if [ -z "${ES_URL:-}" ]; then
    log_warn "ES_URL is not set — the server starts but every tool call will fail"
    log_info "  Local cluster:  ES_URL=http://host.docker.internal:9200"
    log_info "  Remote cluster: ES_URL=https://<host>:9243 plus ES_API_KEY"
fi

# THE POINT OF THIS BLOCK. Elasticsearch caps hits.total at 10,000 and marks it
# relation:"gte". This server DROPS that qualifier and prints "Total results: 10000",
# which is indistinguishable from an exact count. Measured: 10,075 real documents
# reported as 10,000. The skill mandates track_total_hits:true and routes counting
# through ESQL; an operator who bypasses the skill gets silently truncated totals.
log_info "Counting rule: ESQL for totals, or search with track_total_hits:true"
log_info "  A bare search total caps at 10,000 and reads as exact — see specs/096-elastic-logs/"
}

component_install_nsm() {
log_step "Installing Zeek + Suricata NSM MCP Server..."
echo "  NetClaw-authored: mcp-servers/nsm-mcp (6 tools)"
echo "  Offline PCAP analysis — Zeek session/protocol metadata + Suricata IDS alerting."
echo "  Read-only: input is a capture file on disk; nothing sniffs an interface."

# Containers, not host packages, and not by preference: `zeek` has NO apt candidate on
# Ubuntu 26.04, and `suricata` needs root to install. Both images are pinned by DIGEST --
# a floating tag would let a security tool's analysis change under the operator silently.
if ! command -v docker >/dev/null 2>&1; then
    log_warn "docker not found — nsm-mcp cannot run Zeek or Suricata without it"
    log_info "  The server still registers; nsm_status will report docker unavailable."
else
    log_info "Pulling pinned Zeek 8.2.1 and Suricata 8.0.6 images (may take a few minutes)..."
    docker pull --quiet zeek/zeek@sha256:eca2b3915d3e067cbb4a904f23f4c4f461ea2b60613ab30f7ee77bbc707c87c7 \
        >/dev/null 2>&1 || log_warn "Zeek image pull failed"
    docker pull --quiet jasonish/suricata@sha256:81468a22f0b685f3d7e0c1646ab4fdb9a67c1b3dfa3357c52b1434dd4f39dc49 \
        >/dev/null 2>&1 || log_warn "Suricata image pull failed"
fi

netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/nsm-mcp/requirements.txt" || \
    log_error "nsm-mcp dependencies install FAILED — the server will not start"

# THE POINT OF THIS BLOCK. Stock Suricata loads ZERO signatures and reports ZERO alerts,
# announcing it with two NON-FATAL warnings. Measured: 0 signatures on stock config versus
# 52,205 after an update. An operator who skips this gets a detector that inspects nothing
# and an analyst who reads "0 alerts" as "clean traffic".
NSM_RULES="${NSM_HOME:-$HOME/.openclaw/nsm}/rules"
if [ -s "$NSM_RULES/suricata.rules" ]; then
    log_info "Suricata ruleset already present at $NSM_RULES"
elif command -v docker >/dev/null 2>&1; then
    log_info "Fetching Emerging Threats Open ruleset (Suricata alerts on NOTHING without it)..."
    mkdir -p "$NSM_RULES"
    if docker run --rm -v "$NSM_RULES:/var/lib/suricata/rules" \
        jasonish/suricata@sha256:81468a22f0b685f3d7e0c1646ab4fdb9a67c1b3dfa3357c52b1434dd4f39dc49 \
        suricata-update --no-test >/dev/null 2>&1 && [ -s "$NSM_RULES/suricata.rules" ]; then
        log_info "Suricata ruleset installed"
    else
        log_warn "Ruleset fetch failed — Suricata will load 0 signatures and alert on NOTHING"
        log_info "  Remedy: call the nsm_update_rules tool once network access is available."
    fi
fi

echo ""
}

# ── Step 29: Cisco Meraki — official remote MCP (spec 089) ──────
component_install_meraki() {
log_step "Enabling Cisco Meraki (official remote MCP)..."
echo "  Source: Cisco's official server at https://mcp.meraki.com/mcp"
echo "  494 read-only Meraki Dashboard capabilities behind 2 tools:"
echo "  semantic_search (discover) + execute_api (invoke)."

# Nothing to clone or pip install: this is Cisco's hosted endpoint (spec 089 FR-001).
# It replaced the community meraki-magic-mcp, which needed the `meraki` SDK and could
# not start at all on a PEP 668 host -- one of the seven found by spec 088.
log_info "Registered at https://mcp.meraki.com/mcp (no local install required)"

# Read-only is enforced upstream by catalogue omission, not by prompt text: only
# non-deprecated GET operations are built into the capability set, so all 431 mutating
# operations return "Capability not found". Verified live against 10 mutating verbs.
log_info "Read-only: writes are structurally absent upstream, not merely discouraged"

if [ -z "${MERAKI_DASHBOARD_API_KEY:-}" ]; then
    log_info "Set MERAKI_DASHBOARD_API_KEY in .env to enable it."
    log_info "  Use a READ-ONLY dashboard key. Generate: Dashboard > My Profile > API access."
fi

# DefenseClaw silently 403s outbound calls to unregistered domains -- this has cost this
# project a full day twice already (see docs/DEFENSECLAW.md). Register the host.
if command -v defenseclaw >/dev/null 2>&1; then
    log_info "DefenseClaw detected — registering mcp.meraki.com as an outbound provider"
    defenseclaw setup provider add mcp.meraki.com >/dev/null 2>&1 || \
        log_warn "Could not register mcp.meraki.com with DefenseClaw; outbound calls may be 403'd"
fi

# The old community clone is left on disk if present: removing an operator's local tree is
# not the installer's call. It is unregistered, so nothing routes to it.
if [ -d "$MCP_DIR/meraki-magic-mcp-community" ]; then
    log_info "Superseded clone still present at $MCP_DIR/meraki-magic-mcp-community"
    log_info "  It is no longer registered; remove it at your convenience."
fi

echo ""
}

# ── Step 30: ThousandEyes Community MCP Server ──────────────────
component_install_te_community() {
log_step "Installing ThousandEyes Community MCP Server..."
echo "  Source: https://github.com/CiscoDevNet/thousandeyes-mcp-community"
echo "  ThousandEyes monitoring — tests, agents, path visualization, dashboards (9 read-only tools)"

TE_COMMUNITY_MCP_DIR="$MCP_DIR/thousandeyes-mcp-community"
clone_or_pull "$TE_COMMUNITY_MCP_DIR" "https://github.com/CiscoDevNet/thousandeyes-mcp-community.git" || return 1

if [ -d "$TE_COMMUNITY_MCP_DIR" ]; then
    PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
    if [ "$PY_MINOR" -ge 12 ]; then
        log_info "Python 3.$PY_MINOR detected (3.12+ required for ThousandEyes Community MCP)"
        if [ -f "$TE_COMMUNITY_MCP_DIR/requirements.txt" ]; then
            netclaw_pip_install -r "$TE_COMMUNITY_MCP_DIR/requirements.txt" || \
                log_warn "ThousandEyes Community MCP dependencies install failed"
        fi
        log_info "ThousandEyes Community MCP installed (stdio transport)"
    else
        log_warn "Python 3.12+ required for ThousandEyes Community MCP (found 3.$PY_MINOR)"
        log_info "Installing core dependencies..."
        netclaw_pip_install httpx "fastmcp==4.1.2" "mcp==2.3.0" || \
            log_warn "ThousandEyes Community deps install failed"
    fi
else
    log_warn "ThousandEyes Community MCP clone failed"
fi

echo ""
}

# ── Step 31: ThousandEyes Official MCP Server (remote HTTP) ─────
component_install_te_official() {
log_step "Configuring ThousandEyes Official MCP Server..."
echo "  Source: https://github.com/CiscoDevNet/ThousandEyes-MCP-Server-official"
echo "  Remote HTTP endpoint hosted by Cisco — ~20 tools: alerts, outages, BGP, instant tests, endpoint agents"
echo ""
echo "  ThousandEyes Official MCP is a REMOTE HTTP endpoint — nothing to install locally."
echo "  Endpoint: https://api.thousandeyes.com/mcp"
echo "  Auth: Bearer token via TE_TOKEN environment variable"
echo ""

# Check for npx (required for mcp-remote bridge)
if command -v npx &> /dev/null; then
    log_info "npx found — ThousandEyes Official MCP will use npx mcp-remote for connectivity"
    log_info "Pre-caching mcp-remote..."
    npm cache add "mcp-remote" 2>/dev/null || log_warn "Could not pre-cache mcp-remote"
else
    log_warn "npx not found — install Node.js for ThousandEyes Official MCP connectivity"
fi

log_info "ThousandEyes Official MCP ready (remote HTTP — hosted by Cisco)"

echo ""
}

# ── Step 32: Cisco RADKit MCP Server ────────────────────────────
component_install_radkit() {
log_step "Installing Cisco RADKit MCP Server..."
echo "  Source: https://github.com/CiscoDevNet/radkit-mcp-server-community"
echo "  Cloud-relayed remote device access — CLI execution, SNMP polling, device inventory (5 tools)"

RADKIT_MCP_DIR="$MCP_DIR/radkit-mcp-server-community"
clone_or_pull "$RADKIT_MCP_DIR" "https://github.com/CiscoDevNet/radkit-mcp-server-community.git" || return 1

if [ -d "$RADKIT_MCP_DIR" ]; then
    PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
    if [ "$PY_MINOR" -ge 10 ]; then
        log_info "Python 3.$PY_MINOR detected (3.10+ required for RADKit MCP)"
        if [ -f "$RADKIT_MCP_DIR/pyproject.toml" ]; then
            log_info "Installing RADKit MCP dependencies..."
            cd "$RADKIT_MCP_DIR" && netclaw_pip_install -e . || {
                log_warn "Full RADKit install failed — installing core deps..."
                netclaw_pip_install fastmcp python-dotenv pydantic-settings || \
                    log_warn "RADKit core deps install failed"
            }
            cd "$NETCLAW_DIR"
        fi
        log_info "RADKit MCP installed (stdio transport via FastMCP)"
        log_info "  Requires: active RADKit service instance + certificate-based auth"
    else
        log_warn "Python 3.10+ required for RADKit MCP (found 3.$PY_MINOR)"
        log_info "RADKit MCP skipped — upgrade Python or install manually"
    fi
else
    log_warn "RADKit MCP clone failed"
fi

echo ""
}

# ── Step 33: AWS Cloud MCP Servers (6 servers) ──────────────────
component_install_aws() {
log_step "Installing AWS Cloud MCP Servers..."
echo "  Source: https://github.com/awslabs/mcp"
echo "  6 AWS MCP servers for cloud networking, monitoring, security, costs, diagrams"

# AWS MCPs require uv (Rust-based Python package manager) for uvx runtime
if command -v uvx &> /dev/null; then
    log_info "uvx found — AWS MCP servers will run via uvx at runtime"
else
    log_info "Installing uv (required for AWS MCP servers)..."
    if command -v pip3 &> /dev/null; then
        netclaw_pip_install uv || true
    fi
    if ! command -v uvx &> /dev/null; then
        curl -LsSf https://astral.sh/uv/install.sh 2>/dev/null | sh 2>/dev/null || true
        export PATH="$HOME/.local/bin:$PATH"
    fi
    if command -v uvx &> /dev/null; then
        log_info "uv installed successfully"
    else
        log_warn "uv not installed — AWS MCP servers will not work"
        log_info "Install manually: curl -LsSf https://astral.sh/uv/install.sh | sh"
    fi
fi

# Pre-validate AWS MCP packages (uvx will download on first run)
if command -v uvx &> /dev/null; then
    AWS_MCPS=(
        "awslabs.aws-network-mcp-server"
        "awslabs.cloudwatch-mcp-server"
        "awslabs.iam-mcp-server"
        "awslabs.cloudtrail-mcp-server"
        "awslabs.cost-explorer-mcp-server"
        "awslabs.aws-diagram-mcp-server"
    )
    for pkg in "${AWS_MCPS[@]}"; do
        echo "  Validating: $pkg"
    done
    log_info "AWS MCP servers ready (6 servers via uvx — downloaded on first use)"

    # Check for graphviz (required by aws-diagram-mcp-server)
    if command -v dot &> /dev/null; then
        log_info "GraphViz found (required for AWS Diagram MCP)"
    else
        log_warn "GraphViz not found — install for AWS architecture diagrams: apt install graphviz"
    fi
else
    log_warn "uvx not available — AWS MCP servers skipped"
fi

echo ""
}

# ── Step 34: Google Cloud MCP Servers (4 servers) ───────────────
component_install_gcp() {
log_step "Configuring Google Cloud MCP Servers..."
echo "  Source: https://docs.cloud.google.com/mcp/supported-products"
echo "  4 GCP remote MCP servers for compute, monitoring, logging, resource management"
echo ""
echo "  Google Cloud MCP servers are REMOTE HTTP endpoints — nothing to install locally."
echo "  They authenticate via OAuth 2.0 / Google IAM."
echo ""

# Check for gcloud CLI (recommended for auth)
if command -v gcloud &> /dev/null; then
    GCLOUD_VERSION=$(gcloud version 2>/dev/null | head -1 | grep -oE '[0-9.]+' || echo "unknown")
    log_info "gcloud CLI found (version: $GCLOUD_VERSION)"

    # Check for application-default credentials
    if [ -f "$HOME/.config/gcloud/application_default_credentials.json" ] || [ -n "${GOOGLE_APPLICATION_CREDENTIALS:-}" ]; then
        log_info "Google Cloud credentials detected"
    else
        log_info "No application-default credentials found"
        log_info "Run: gcloud auth application-default login (or set GOOGLE_APPLICATION_CREDENTIALS)"
    fi
else
    log_info "gcloud CLI not found — install from https://cloud.google.com/sdk/docs/install"
    log_info "Or set GOOGLE_APPLICATION_CREDENTIALS to a service account key JSON file"
fi

GCP_MCPS=(
    "compute.googleapis.com/mcp         (Compute Engine — 28 tools: VMs, disks, templates)"
    "monitoring.googleapis.com/mcp       (Cloud Monitoring — 6 tools: metrics, alerts)"
    "logging.googleapis.com/mcp          (Cloud Logging — 6 tools: log search, flow logs)"
    "cloudresourcemanager.googleapis.com/mcp (Resource Manager — 1 tool: project discovery)"
)
for mcp in "${GCP_MCPS[@]}"; do
    echo "  Remote: $mcp"
done
log_info "GCP MCP servers ready (4 remote HTTP endpoints — hosted by Google)"

echo ""
}

# ── Step 35: UML MCP Server ─────────────────────────────────────
component_install_uml() {
log_step "Installing UML MCP Server..."
echo "  Source: https://github.com/antoinebou12/uml-mcp"
echo "  27+ diagram types via Kroki — class, sequence, network, rack, packet, C4, Mermaid, D2, Graphviz (2 tools)"

UML_MCP_DIR="$MCP_DIR/uml-mcp"
clone_or_pull "$UML_MCP_DIR" "https://github.com/antoinebou12/uml-mcp.git" || return 1

if [ -d "$UML_MCP_DIR" ]; then
    PY_MINOR=$("$NETCLAW_PY" -c 'import sys; print(sys.version_info.minor)' 2>/dev/null || echo "0")
    if [ "$PY_MINOR" -ge 12 ]; then
        log_info "Python 3.$PY_MINOR detected (3.12+ required for UML MCP)"
        if [ -f "$UML_MCP_DIR/pyproject.toml" ]; then
            log_info "Installing UML MCP dependencies..."
            netclaw_pip_install -e "$UML_MCP_DIR" || return 1
        else
            log_error "UML MCP pyproject.toml is missing"
            return 1
        fi
        log_info "UML MCP installed (stdio transport via FastMCP)"
        log_info "  Rendering: Kroki (public by default, configurable for local instance)"
    else
        log_warn "Python 3.12+ required for UML MCP (found 3.$PY_MINOR)"
        return 1
    fi
else
    log_error "UML MCP clone failed"
    return 1
fi

echo ""
}

# ── Step 36: ContainerLab MCP Server (Python) ───────────────────
component_install_containerlab() {
log_step "Installing ContainerLab MCP Server..."
echo "  Source: https://github.com/seanerama/clab-mcp-server"
echo "  Deploy and manage containerized network labs (SR Linux, cEOS, FRR, etc.)"

CLAB_MCP_DIR="$MCP_DIR/clab-mcp-server"
clone_or_pull "$CLAB_MCP_DIR" "https://github.com/seanerama/clab-mcp-server.git"

log_info "Installing ContainerLab MCP dependencies..."
netclaw_pip_install -r "$CLAB_MCP_DIR/requirements.txt" || \
    log_warn "ContainerLab MCP dependencies install failed"

[ -f "$CLAB_MCP_DIR/clab_mcp_server.py" ] && \
    log_info "ContainerLab MCP ready: $CLAB_MCP_DIR/clab_mcp_server.py" || \
    log_error "clab_mcp_server.py not found"

echo ""
echo "  Prerequisite: ContainerLab API server (clab-api-server) must be running."
echo "  Create a Linux user on the API server host:"
echo "    sudo groupadd -f clab_admins && sudo groupadd -f clab_api"
echo "    sudo useradd -m -s /bin/bash netclaw && sudo usermod -aG clab_admins netclaw"
echo "    sudo passwd netclaw"
echo "  If the API server runs in Docker, restart it: docker restart clab-api-server"
echo ""

echo ""
}

# ── Step 37: Cisco SD-WAN MCP Server (vManage) ──────────────────
component_install_sdwan() {
log_step "Installing Cisco SD-WAN MCP Server..."
echo "  Source: https://github.com/siddhartha2303/cisco-sdwan-mcp"
echo "  Read-only vManage API — 12 tools for SD-WAN fabric monitoring"

SDWAN_MCP_DIR="$MCP_DIR/cisco-sdwan-mcp"
clone_or_pull "$SDWAN_MCP_DIR" "https://github.com/siddhartha2303/cisco-sdwan-mcp.git"

if [ -d "$SDWAN_MCP_DIR" ]; then
    log_info "Installing SD-WAN MCP dependencies..."
    if [ -f "$SDWAN_MCP_DIR/requirements.txt" ]; then
        netclaw_pip_install -r "$SDWAN_MCP_DIR/requirements.txt" || {
            log_warn "SD-WAN MCP requirements.txt install failed — installing core deps..."
            netclaw_pip_install fastmcp "fastmcp-tasks==4.1.2" requests python-dotenv || \
                log_warn "SD-WAN MCP core deps install failed"
        }
    else
        netclaw_pip_install fastmcp "fastmcp-tasks==4.1.2" requests python-dotenv || \
            log_warn "SD-WAN MCP deps install failed"
    fi
    [ -f "$SDWAN_MCP_DIR/sdwan_mcp_server.py" ] && \
        log_info "SD-WAN MCP ready: $SDWAN_MCP_DIR/sdwan_mcp_server.py" || \
        log_warn "sdwan_mcp_server.py not found — check repo structure"
else
    log_warn "SD-WAN MCP clone failed"
fi

echo ""
}

# ── Step 38: Grafana MCP Server (Observability) ─────────────────
component_install_grafana() {
log_step "Installing Grafana MCP Server..."
echo "  Source: https://github.com/grafana/mcp-grafana"
echo "  Grafana observability — dashboards, Prometheus, Loki, alerting, incidents, OnCall (75+ tools)"

if command -v uvx &> /dev/null; then
    log_info "uvx available — Grafana MCP will run via: uvx mcp-grafana"
    # Pre-cache the package
    uvx --help &>/dev/null || true
    log_info "Grafana MCP ready (runs via uvx mcp-grafana, stdio transport)"
else
    log_warn "uvx not found — install uv first (curl -LsSf https://astral.sh/uv/install.sh | sh)"
    log_warn "Grafana MCP requires uvx to run"
fi

echo ""
}

# ── Step 39: Prometheus MCP Server (Monitoring) ─────────────────
component_install_prometheus() {
log_step "Installing Prometheus MCP Server..."
echo "  Source: https://github.com/pab1it0/prometheus-mcp-server"
echo "  Prometheus monitoring — PromQL queries, metric discovery, target health (6 tools)"

PROMETHEUS_MCP_DIR="$MCP_DIR/prometheus-mcp-server"

clone_or_pull "$PROMETHEUS_MCP_DIR" "https://github.com/pab1it0/prometheus-mcp-server.git"
netclaw_pip_install -e "$PROMETHEUS_MCP_DIR" || return 1
log_info "Prometheus MCP ready in its isolated component runtime"

echo ""
}

# ── Step 40: Kubeshark MCP Server (K8s Traffic Analysis) ────────
component_install_kubeshark() {
log_step "Configuring Kubeshark MCP Server..."
echo "  Source: https://github.com/kubeshark/kubeshark"
echo "  Kubernetes L4/L7 traffic analysis — capture, pcap export, flow analysis, TLS decryption (6 tools)"

# Kubeshark is a remote HTTP MCP server running inside a K8s cluster.
# No local install needed — just needs Kubeshark deployed via Helm with mcp.enabled=true.
# Port-forward: kubectl port-forward svc/kubeshark-hub 8898:8898
if command -v kubectl &> /dev/null; then
    log_info "kubectl available — Kubeshark MCP requires Kubeshark deployed in K8s cluster"
    log_info "  Install: helm install kubeshark kubeshark/kubeshark --set mcp.enabled=true --set mcp.port=8898"
    log_info "  Access:  kubectl port-forward svc/kubeshark-hub 8898:8898"
    log_info "  MCP URL: http://localhost:8898/mcp"
else
    log_warn "kubectl not found — Kubeshark MCP requires kubectl + Kubernetes cluster"
    log_warn "Kubeshark MCP will be available once kubectl is installed and Kubeshark is deployed"
fi

echo ""
}

# ── Step 41: nmap MCP Server (Network Scanning) ─────────────────
component_install_nmap() {
log_step "Installing nmap MCP Server..."
echo "  Source: https://github.com/sbmilburn/nmap-mcp"
echo "  Network scanning — host discovery, port scanning, service/OS detection, vuln scanning (14 tools)"

NMAP_MCP_DIR="$MCP_DIR/nmap-mcp"
clone_or_pull "$NMAP_MCP_DIR" "https://github.com/sbmilburn/nmap-mcp.git"

# Install Python dependencies
netclaw_pip_install -r "$NMAP_MCP_DIR/requirements.txt" || return 1

# Install nmap binary if not present
if command -v nmap &> /dev/null; then
    log_info "nmap already installed: $(nmap --version 2>&1 | head -1)"
else
    log_info "Installing nmap..."
    if command -v apt-get &> /dev/null; then
        sudo apt-get install -y nmap 2>/dev/null || log_warn "Could not install nmap via apt-get"
    elif command -v brew &> /dev/null; then
        brew install nmap 2>/dev/null || log_warn "Could not install nmap via brew"
    else
        log_warn "nmap not found — install manually: https://nmap.org/download"
    fi
fi

# Grant raw socket capability (Linux only — needed for SYN/OS/ARP scans)
if [ "$(uname)" = "Linux" ] && command -v nmap &> /dev/null; then
    if command -v setcap &> /dev/null; then
        sudo setcap cap_net_raw+ep "$(which nmap)" 2>/dev/null && \
            log_info "cap_net_raw set on nmap (SYN/OS/ARP scans enabled)" || \
            log_warn "Could not set cap_net_raw on nmap — SYN/OS scans may require sudo"
    fi
fi

# Add fd00::/8 (IPv6 ULA) to config if not already present
if [ -f "$NMAP_MCP_DIR/config.yaml" ]; then
    if ! grep -q "fd00::/8" "$NMAP_MCP_DIR/config.yaml" 2>/dev/null; then
        sed -i '/172\.16\.0\.0\/12/a\  - "fd00::/8"           # IPv6 ULA — NetClaw overlay + lab networks' "$NMAP_MCP_DIR/config.yaml" 2>/dev/null || true
    fi
fi

log_info "nmap MCP ready: $NMAP_MCP_DIR/server.py (14 tools, CIDR scope enforcement, audit logging)"

echo ""
}

# ── Step 42: gtrace MCP Server (Path Analysis + IP Enrichment) ──
component_install_gtrace() {
log_step "Installing gtrace MCP Server..."
echo "  Source: https://github.com/hervehildenbrand/gtrace"
echo "  Advanced traceroute (MPLS/ECMP/NAT), MTR, GlobalPing, ASN lookup, geolocation, rDNS (6 tools)"

GTRACE_BIN=""

# Option A: Try go install if Go 1.24+ is available
if command -v go &> /dev/null; then
    GO_VER=$(go version 2>/dev/null | sed -n 's/.*go\([0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -1)
    GO_MAJOR=$(echo "$GO_VER" | cut -d. -f1)
    GO_MINOR=$(echo "$GO_VER" | cut -d. -f2)
    if [ "$GO_MAJOR" -ge 1 ] && [ "$GO_MINOR" -ge 24 ] 2>/dev/null; then
        log_info "Go $GO_VER found — attempting go install..."
        if go install github.com/hervehildenbrand/gtrace/cmd/gtrace@latest 2>/dev/null; then
            GOPATH_BIN="${GOPATH:-$HOME/go}/bin/gtrace"
            if [ -f "$GOPATH_BIN" ]; then
                if sudo cp "$GOPATH_BIN" /usr/local/bin/gtrace && [ -x /usr/local/bin/gtrace ]; then
                    GTRACE_BIN="/usr/local/bin/gtrace"
                    log_info "gtrace installed via go install"
                fi
            fi
        fi
    fi
fi

# Option B: Download prebuilt binary from GitHub releases
if [ -z "$GTRACE_BIN" ] || ! command -v gtrace &> /dev/null; then
    log_info "Downloading gtrace prebuilt binary..."
    GTRACE_ARCH="amd64"
    GTRACE_OS="linux"
    if [ "$(uname)" = "Darwin" ]; then
        GTRACE_OS="darwin"
        if [ "$(uname -m)" = "arm64" ]; then
            GTRACE_ARCH="arm64"
        fi
    elif [ "$(uname -m)" = "aarch64" ]; then
        GTRACE_ARCH="arm64"
    fi

    # Get latest release tag
    GTRACE_LATEST=$(curl -fsSL "https://api.github.com/repos/hervehildenbrand/gtrace/releases/latest" 2>/dev/null | \
        "$NETCLAW_PY" -c 'import json,sys; print(json.load(sys.stdin)["tag_name"])') || {
        log_error "Could not read the gtrace release tag — install manually: https://github.com/hervehildenbrand/gtrace/releases"
        return 1
    }
    GTRACE_VER="${GTRACE_LATEST#v}"
    GTRACE_URL="https://github.com/hervehildenbrand/gtrace/releases/download/${GTRACE_LATEST}/gtrace_${GTRACE_VER}_${GTRACE_OS}_${GTRACE_ARCH}.tar.gz"

    GTRACE_TMP=$(mktemp -d)
    if curl -fsSL "$GTRACE_URL" -o "$GTRACE_TMP/gtrace.tar.gz" 2>/dev/null; then
        if tar xzf "$GTRACE_TMP/gtrace.tar.gz" -C "$GTRACE_TMP" 2>/dev/null && [ -f "$GTRACE_TMP/gtrace" ]; then
            if sudo mv "$GTRACE_TMP/gtrace" /usr/local/bin/gtrace && \
               sudo chmod +x /usr/local/bin/gtrace && [ -x /usr/local/bin/gtrace ]; then
                GTRACE_BIN="/usr/local/bin/gtrace"
                log_info "gtrace $GTRACE_VER installed from GitHub release ($GTRACE_OS/$GTRACE_ARCH)"
            else
                log_error "Could not install gtrace in /usr/local/bin — check permissions and retry."
                rm -f "$GTRACE_TMP/gtrace" "$GTRACE_TMP/gtrace.tar.gz"
                rmdir "$GTRACE_TMP" 2>/dev/null || true
                return 1
            fi
        else
            log_warn "Could not extract gtrace binary — install manually: https://github.com/hervehildenbrand/gtrace/releases"
        fi
    else
        log_warn "Could not download gtrace — install manually: https://github.com/hervehildenbrand/gtrace/releases"
    fi
    rm -rf "$GTRACE_TMP"
fi

# Grant raw socket capability (Linux only — needed for traceroute/mtr)
if [ "$(uname)" = "Linux" ] && command -v gtrace &> /dev/null; then
    if command -v setcap &> /dev/null; then
        sudo setcap cap_net_raw+ep "$(which gtrace)" 2>/dev/null && \
            log_info "cap_net_raw set on gtrace (traceroute/mtr enabled)" || \
            log_warn "Could not set cap_net_raw on gtrace — traceroute/mtr may require sudo"
    fi
fi

if command -v gtrace &> /dev/null; then
    log_info "gtrace MCP ready: $(gtrace --version 2>&1 | head -1) (6 tools: traceroute, mtr, globalping, asn_lookup, geo_lookup, reverse_dns)"
else
    log_error "gtrace not installed — path analysis and IP enrichment skills will not work"
    return 1
fi

echo ""
}

# ── Step 43: TTS MCP Server (Text-to-Speech via edge-tts) ───────
component_install_tavus_pal() {
    log_step "Installing optional Tavus Pal companion..."
    local pal_dir="$NETCLAW_DIR/mcp-servers/tavus-pal-mcp"
    local pal_venv="$pal_dir/.venv"
    [ -f "$pal_dir/server.py" ] || { log_error "Tavus Pal source is missing"; return 1; }
    if [ ! -x "$pal_venv/bin/python" ]; then
        netclaw_venv_create "$pal_venv" || return 1
    fi
    NETCLAW_VENV="$pal_venv" netclaw_pip_install -r "$pal_dir/requirements.txt" || return 1
    _set_env_default NETCLAW_PAL_ENABLED false
    log_info "Pal installed, disabled by default. No provider resources or conversations created."
    log_info "Complete docs/TAVUS-PAL.md setup; HUD requires Node 22.14+ and npm ci."
}

component_install_tts() {
log_step "Installing TTS MCP Server..."
echo "  Source: edge-tts (Microsoft Edge Read Aloud)"
echo "  Text-to-speech for Slack voice responses — text_to_speech, list_voices (2 tools)"

TTS_MCP_DIR="$MCP_DIR/tts-mcp"
mkdir -p "$TTS_MCP_DIR/output"

# Install edge-tts and fastmcp
netclaw_pip_install -r "$TTS_MCP_DIR/requirements.txt" || return 1

# Verify edge-tts is available
if python3 -c "import edge_tts" 2>/dev/null; then
    log_info "edge-tts installed OK"
else
    log_warn "edge-tts not installed — voice responses will not work"
fi

if [ -f "$TTS_MCP_DIR/server.py" ]; then
    log_info "TTS MCP ready: $TTS_MCP_DIR/server.py (2 tools, no API key required)"
else
    log_error "tts-mcp/server.py is missing from this checkout."
    log_warn "tts-mcp is documented as built-in but was never committed"
    log_warn "(excluded by .gitignore's mcp-servers/*). Needs an upstream fix in"
    log_warn "automateyournetwork/netclaw — nothing to retry locally."
    echo ""
    return 1
fi

echo ""
}

# ── Step 44: Protocol MCP Server (BGP + OSPF + GRE) ─────────────
component_install_protocol() {
log_step "Installing Protocol MCP Server..."
echo "  Source: WontYouBeMyNeighbour BGP/OSPFv3/GRE modules"
echo "  Live control-plane participation — BGP peering, OSPF adjacency, GRE tunnels (10 tools)"

PROTOCOL_MCP_DIR="$MCP_DIR/protocol-mcp"
if [ -d "$PROTOCOL_MCP_DIR" ]; then
    log_info "Protocol MCP already present: $PROTOCOL_MCP_DIR"
else
    log_warn "Protocol MCP not found — it should be bundled with NetClaw at mcp-servers/protocol-mcp/"
fi

if [ -d "$PROTOCOL_MCP_DIR" ]; then
    log_info "Installing Protocol MCP dependencies..."
    if [ -f "$PROTOCOL_MCP_DIR/requirements.txt" ]; then
        netclaw_pip_install -r "$PROTOCOL_MCP_DIR/requirements.txt" || {
            log_warn "Full Protocol MCP install failed — installing pinned core deps..."
            # Spec 105: websockets/qrcode/httpx/h2 belong in this fallback, not
            # just in requirements.txt. They are the mesh daemon's own runtime
            # deps (NCFED edge listener + enrollment QR + push), so omitting them
            # here produced a daemon that starts, reports healthy, and cannot
            # bind the mobile edge listener — diagnosed as a role problem.
            #
            # Spec 141: fallback must use the same modern framework pins.
            netclaw_pip_install scapy networkx 'fastmcp==4.1.2' 'mcp==2.3.0' 'websockets>=12,<17' qrcode httpx h2 'pyOpenSSL==26.4.0' 'cryptography==50.0.2' 'service-identity==26.1.0' || \
                { log_warn "Protocol MCP dependencies failed; transport is not ready"; return 1; }
        }
    fi
    log_info "Protocol MCP installed (stdio transport via FastMCP)"
fi

echo ""
}

# ── Step 45: Protocol Peering (configuration deferred) ──────────
# The peering wizard is pure configuration, not installation — it now
# lives in scripts/peering-setup.sh (also offered by setup.sh) so the
# install loop is never blocked by prompts. Install now, configure later.
component_install_peering() {
log_step "Protocol Peering selected..."
echo "  Keep BGP/OSPF routing private. Federation uses distinct iN2N/NCFED services."
echo "  Configure only explicitly reviewed transport endpoints."

log_info "Nothing to install — peering is configured, not installed."
log_info "Configure it after the install finishes (setup.sh offers it), or anytime with:"
echo "      ./scripts/peering-setup.sh          # wizard (re-runnable)"
echo "      ./scripts/peering-setup.sh start    # start the mesh BGP daemon"
echo "      ./scripts/peering-setup.sh status   # sessions + RIB"

echo ""
}

# ── N2N Federation (feature 052) ────────────────────────────────
component_install_n2n() {
require_standalone_setup_home || return 1
log_step "Installing N2N Federation..."
echo "  Peer NetClaws: exchange capability inventories, invoke each other's"
echo "  allowlisted tools/skills, and chat claw-to-claw over NCFED."
echo "  Members dial their Border over iN2N; external Borders use NCFED/eN2N."
echo "  Transport reachability does not grant identity or execution authority."

N2N_MCP_DIR="$MCP_DIR/n2n-mcp"
if [ -d "$N2N_MCP_DIR" ]; then
    log_info "Installing n2n-mcp dependencies..."
    netclaw_pip_install -r "$N2N_MCP_DIR/requirements.txt" || \
        netclaw_pip_install httpx "fastmcp==4.1.2" "mcp==2.3.0" || \
        { log_warn "n2n-mcp deps install failed — install httpx + fastmcp manually"; return 1; }
else
    log_warn "n2n-mcp not found — it should be bundled at mcp-servers/n2n-mcp/"
    return 1
fi

# Spec 105: N2N declares "Requires the mesh" above, and the mesh daemon IS
# protocol-mcp/bgp-daemon-v2.py — but until now this step installed only
# n2n-mcp's deps. Selecting N2N *without* the optional Protocol component
# therefore produced a running mesh daemon missing its own runtime deps
# (websockets → no NCFED edge listener, qrcode → no enrollment QR). The daemon
# logged one ImportError and carried on; the operator-facing symptom was
# `risk token --edge` answering "only a Border can issue enrollment tokens",
# which points at the role rather than the missing module. That cost hours on
# the first real-world mobile install.
#
# Idempotent: pip no-ops when the requirements are already satisfied, so this is
# free when the Protocol component was selected too.
PROTOCOL_MCP_REQS="$MCP_DIR/protocol-mcp/requirements.txt"
if [ -f "$PROTOCOL_MCP_REQS" ]; then
    log_info "Ensuring mesh daemon (protocol-mcp) dependencies — N2N runs on it..."
    netclaw_pip_install -r "$PROTOCOL_MCP_REQS" || \
        netclaw_pip_install 'websockets>=12,<17' qrcode httpx h2 'pyOpenSSL==26.4.0' 'cryptography==50.0.2' 'service-identity==26.1.0' || \
        { log_warn "mesh daemon deps install failed — the NCFED edge listener will not bind"; return 1; }
fi

# Hermes federation uses the same pinned companion and isolated bridge as HUD,
# but does not install/start the browser UI or alter the selected runtime.
if [ "$RUNTIME" = "hermes" ]; then
    (export NETCLAW_INSTALL_COMPONENT=hermes-hud
     netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/hermes-hud-mcp/requirements.txt") || return 1
    python3 "$NETCLAW_DIR/scripts/install-hermes-hud-agent.py" --home "$RUNTIME_HOME" || return 1
fi

# Enable federation in the selected runtime .env
_set_env_default N2N_ENABLED true || return 1
_set_env_default N2N_DISPLAY_NAME "$(hostname)" || return 1
log_info "N2N settings preserved/configured in $RUNTIME_ENV"

log_info "N2N Federation installed. Next:"
echo "      1. Ensure the mesh is up (./scripts/peering-setup.sh start)"
echo "      2. Restart the mesh daemon so the NCFED channel is live"
echo "      3. Restart the selected runtime to pick up n2n-mcp"
echo "      4. Mutually consent with a peer — see N2N-PEERING-NETCLAWS.md"

# ── iN2N (feature 056): standalone vs part of a "risk" ──────────────
_in2n_setenv() {
    _set_env_var "$1" "$2"
}

if declare -f tui_menu >/dev/null 2>&1; then
    echo ""
    echo "  iN2N — is this claw standalone, or part of a RISK (a group of focused"
    echo "  claws coordinated by one Border Claw)?"
    tui_menu "NetClaw deployment" \
        "Standalone NetClaw (a risk of one)" \
        "Part of a risk — Border Claw (gateway + eN2N + routes to members)" \
        "Member deployment instructions (a separate worker-only home)"
    case "$TUI_CHOICE" in
        0)
            _in2n_setenv N2N_ROLE standalone || return 1
            log_info "Configured as standalone NetClaw."
            ;;
        1)
            read -r -p "  Risk name: " _risk_name
            read -r -p "  Risk description: " _risk_desc
            tui_menu "Federation stacks for this Border" \
                "Both eN2N (external) and iN2N (internal)" \
                "iN2N only (internal members)" \
                "eN2N only (external peers)"
            case "$TUI_CHOICE" in
                0) _stacks=both ;; 1) _stacks=in2n ;; *) _stacks=en2n ;;
            esac
            read -r -p "  iN2N listener port for member dial-ins [11790]: " _p
            _in2n_setenv N2N_ROLE border || return 1
            _in2n_setenv N2N_RISK_NAME "${_risk_name:-my-risk}" || return 1
            _in2n_setenv N2N_ENABLED_STACKS "$_stacks" || return 1
            _in2n_setenv N2N_IN2N_PORT "${_p:-11790}" || return 1
            log_info "Configured as Border Claw of risk '${_risk_name:-my-risk}' (stacks=$_stacks)."
            echo "      Add members with: netclaw risk add <profile|custom> <name>"
            echo "      Profiles available: $(python3 "${NETCLAW_DIR:-.}/scripts/in2n-profiles.py" list 2>/dev/null | awk '{printf "%s ", $1}')"
            ;;
        2)
            # This wizard has already installed interactive services in this home.
            log_error "Create a worker-only member in a fresh home with the Risk setup plan or netclaw risk add on the Border."
            return 1
            ;;
    esac
fi

echo ""
}

# ── iN2N production enforcement + durable runtime (feature 057) ──────
component_install_in2n_production() {
log_step "Installing iN2N production enforcement + durable runtime..."
echo "  Makes N2N_RISK_MODE=production actually enforce (OpenShell sandbox,"
echo "  DefenseClaw model-guard + component scan, GAIT git audit) and makes the"
echo "  mesh daemon + always-on members durable systemd --user services."

# 1. Verify the security apparatus this feature enforces WITH (reuse, not reinvent).
if command -v openshell >/dev/null 2>&1; then
    log_info "OpenShell sandbox CLI present ($(command -v openshell))."
else
    log_warn "openshell CLI not found — production sandboxing will report DEGRADED."
    echo "      Install NVIDIA OpenShell, then re-run; testing mode is unaffected."
fi
if command -v defenseclaw >/dev/null 2>&1; then
    log_info "DefenseClaw CLI present ($(command -v defenseclaw))."
    echo "      Production requires security.mode=defenseclaw — the daemon asserts it"
    echo "      on entering production (guards the Border's own model turns)."
else
    log_warn "defenseclaw CLI not found — production model-guard will report DEGRADED."
    echo "      Enable it via ./scripts/defenseclaw-enable.sh; testing mode is unaffected."
fi

# 2. Generate + enable the durable services (mesh daemon + always-on members).
if declare -f tui_confirm >/dev/null 2>&1 && tui_confirm "Generate + enable durable systemd --user services now?"; then
    python3 "${NETCLAW_DIR:-.}/scripts/in2n-services.py" generate || \
        log_warn "service generate failed (run scripts/in2n-services.py generate manually)"
    python3 "${NETCLAW_DIR:-.}/scripts/in2n-services.py" enable || \
        log_warn "service enable failed (systemctl --user may be unavailable on this host)"
else
    echo "      Later: python3 scripts/in2n-services.py generate && \\"
    echo "             python3 scripts/in2n-services.py enable"
fi

# 3. Offer to flip the risk to production (enforced iff all controls are up).
if declare -f _in2n_setenv >/dev/null 2>&1 && declare -f tui_confirm >/dev/null 2>&1; then
    if tui_confirm "Set this risk to production mode (fail-closed enforcement)?"; then
        _in2n_setenv N2N_RISK_MODE production
        log_info "N2N_RISK_MODE=production — the Border will report enforced/degraded honestly."
    else
        _in2n_setenv N2N_RISK_MODE testing
        log_info "N2N_RISK_MODE=testing — guards off for iteration."
    fi
fi

log_info "iN2N production enforcement installed. Verify with: ask the Border its posture,"
echo "      or GET /n2n/posture. It reports testing / production — enforced / — DEGRADED."
echo ""
}

# ── Infoblox DDI MCP backend ────────────────────────────────────
component_install_infoblox() {
log_step "Installing Infoblox DDI MCP Server..."
echo "  Source: pip install infoblox-ddi-mcp"
echo "  DNS records, DHCP scopes and leases, IPAM utilization"

if netclaw_pip_install -q infoblox-ddi-mcp==2.2.3 2>/dev/null; then
    log_info "Infoblox DDI MCP installed via pip"
else
    log_warn "Infoblox DDI MCP install failed (pip3 install infoblox-ddi-mcp)"
fi

INFOBLOX_MCP_CMD_DETECTED="infoblox-ddi-mcp"
command -v infoblox-ddi-mcp &> /dev/null || INFOBLOX_MCP_CMD_DETECTED="python3 -m infoblox_ddi_mcp"
}

# ── Palo Alto Panorama MCP backend ──────────────────────────────
component_install_panorama() {
log_step "Installing Palo Alto Panorama MCP Server..."
echo "  Source: mcp-servers/panorama-mcp (NetClaw-authored, spec 228)"
echo "  Read-only: firewalls, device groups, jobs, rules and objects, policy match, logs, reports, audit comments. 12 tools."

# Vendored in-repo: nothing to fetch. This replaces the earlier pip install of
# iflow-mcp-cdot65-palo-alto-mcp, which was never registered in config/openclaw.json and
# had 4 of the tools the paloalto-panorama skill described (spec 228).
PANORAMA_MCP_DIR="$NETCLAW_DIR/mcp-servers/panorama-mcp"

if [ -d "$PANORAMA_MCP_DIR" ]; then
    netclaw_pip_install -r "$PANORAMA_MCP_DIR/requirements.txt" || {
        log_warn "Panorama MCP dependency install failed (fastmcp, requests, defusedxml)"; return 1; }
    log_info "Panorama MCP prepared: $PANORAMA_MCP_DIR"
    log_info "Store the API key with: python3 $PANORAMA_MCP_DIR/keygen.py <username> --host https://<panorama>"
else
    log_warn "Panorama MCP directory missing: $PANORAMA_MCP_DIR"
    return 1
fi
}

# ── Tines stories MCP (spec 231): read, write and run, writes and runs off by default ─────────────
component_install_tines() {
    log_step "Installing the Tines stories MCP..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/tines-mcp/requirements.txt" || return 1
    log_info "Set TINES_TENANT, TINES_API_TOKEN (a team API key) and TINES_TEAM_ID."
    log_info "Writes and runs are off until TINES_ALLOW_WRITES=true / TINES_ALLOW_RUN=true."
    log_info "Check access with: python3 mcp-servers/tines-mcp/probe.py"
}

# Configuration standards preview (spec 288, issue #533).
component_install_baseline() {
    log_step "Installing the read-only configuration baseline MCP..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/baseline-mcp/requirements.txt" || return 1
    log_info "Set NETCLAW_BASELINE_SNAPSHOT to a private single-tenant export for offline previews."
    log_info "Protected installations use the named Border to review and activate standards."
}

# ── Communication analysis MCP (spec 262, issue #481): read-only reachability and root cause ─────
component_install_reachability() {
    log_step "Installing the communication analysis (reachability) MCP..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/reachability-mcp/requirements.txt" || return 1
    log_info "Read-only: allowlisted show commands over SSH and REST GETs; nothing is ever changed."
    log_info "Set REACHABILITY_TESTBED (pyATS testbed) and/or REACHABILITY_BIGIP with"
    log_info "REACHABILITY_F5_USER/REACHABILITY_F5_PASSWORD, or REACHABILITY_SNAPSHOT for offline analysis."
}

# ── FortiManager MCP backend ────────────────────────────────────
component_install_fortinet() {
log_step "Installing Fortinet MCP Server (FortiManager / FortiGate / FortiAnalyzer)..."
echo "  Source: mcp-servers/fortinet-mcp (NetClaw-authored, spec 080 / roadmap R3)"
echo "  Three planes: manager intent, device state, analyzer traffic. 21 tools, read-only by default."

# Vendored in-repo — nothing to clone. This replaces an earlier entry that cloned
# jmpijll/fortimanager-mcp, a server that was never actually registered or
# installable; the skill referencing it had no backing server at all (spec 080).
FORTINET_MCP_DIR="$NETCLAW_DIR/mcp-servers/fortinet-mcp"

if [ -d "$FORTINET_MCP_DIR" ]; then
    netclaw_pip_install -r "$FORTINET_MCP_DIR/requirements.txt" 2>/dev/null || \
        log_warn "Fortinet MCP dependency install failed (mcp, httpx)"
    log_info "Fortinet MCP prepared: $FORTINET_MCP_DIR"
else
    log_warn "Fortinet MCP directory missing: $FORTINET_MCP_DIR"
fi

FORTINET_MCP_CMD_DETECTED="python3 $FORTINET_MCP_DIR/server.py"
}

# ── Step 45.5: Prisma SD-WAN MCP Server (Palo Alto Networks) ────
component_install_prisma_sdwan() {
log_step "Installing Prisma SD-WAN MCP Server..."
echo "  Source: https://github.com/iamdheerajdubey/prisma-sdwan-mcp"
echo "  Palo Alto Networks Prisma SD-WAN read-only visibility: sites, elements, topology, status, alarms"
echo "  15+ tools: get_sites, get_elements, get_topology, get_alarms, get_events, get_interfaces, etc."

PRISMA_SDWAN_MCP_DIR="$MCP_DIR/prisma-sdwan-mcp"
clone_or_pull "$PRISMA_SDWAN_MCP_DIR" "https://github.com/iamdheerajdubey/prisma-sdwan-mcp.git" || return 1

if [ -d "$PRISMA_SDWAN_MCP_DIR" ]; then
    if [ -f "$PRISMA_SDWAN_MCP_DIR/pyproject.toml" ]; then
        netclaw_pip_install -e "$PRISMA_SDWAN_MCP_DIR" || \
            log_warn "Prisma SD-WAN MCP editable install failed"
    elif [ -f "$PRISMA_SDWAN_MCP_DIR/requirements.txt" ]; then
        netclaw_pip_install -r "$PRISMA_SDWAN_MCP_DIR/requirements.txt" || \
            log_warn "Prisma SD-WAN MCP requirements install failed"
    fi
    log_info "Prisma SD-WAN MCP prepared: $PRISMA_SDWAN_MCP_DIR"
else
    log_warn "Prisma SD-WAN MCP clone failed"
fi
}

# ── Step 45.6: Datadog MCP Server (Observability) ───────────────
component_install_datadog() {
log_step "Configuring Datadog MCP Server..."
echo "  Source: Remote MCP server at mcp://datadog.com/mcp"
echo "  Full observability stack: logs, metrics, incidents, APM (16+ tools)"
echo "  Toolsets: apm, error_tracking, feature_flags, dbm, security, llm_observability"
log_info "Datadog MCP uses remote transport — no local installation required"
log_info "Configure DD_API_KEY, DD_APP_KEY, and optionally DD_SITE in .env"
}

# ── Step 45.7: PagerDuty MCP Server (Incident Management) ───────
component_install_pagerduty() {
log_step "Configuring PagerDuty MCP Server..."
echo "  Source: pip install pagerduty-mcp (uvx runner)"
echo "  Incident management: incidents, on-call schedules, services, event orchestration (70 tools)"
if command -v uvx &> /dev/null; then
    log_info "uvx available for PagerDuty MCP (runs via uvx pagerduty-mcp)"
else
    log_warn "uvx not available — install uv for PagerDuty MCP: pip install uv"
fi
log_info "Configure PAGERDUTY_USER_API_KEY in .env"
}

# ── Step 45.8: Splunk MCP Server (Log Analytics) ────────────────
component_install_splunk() {
log_step "Configuring Splunk MCP Server..."
echo "  Source: pip install splunk-mcp (uvx runner)"
echo "  Log analytics: SPL search, indexes, saved searches, alerts (30 tools)"
if command -v uvx &> /dev/null; then
    log_info "uvx available for Splunk MCP (runs via uvx splunk-mcp)"
else
    log_warn "uvx not available — install uv for Splunk MCP: pip install uv"
fi
log_info "Configure SPLUNK_HOST and SPLUNK_TOKEN in .env"
}

# ── Step 45.9: HashiCorp Terraform Cloud MCP Server (Infrastructure as Code) 
component_install_terraform() {
log_step "Configuring Terraform Cloud MCP Server..."
echo "  Source: Remote MCP server at mcp://terraform.io/mcp"
echo "  IaC management: workspaces, runs, state, variables (40+ tools)"
log_info "Terraform Cloud MCP uses remote transport — no local installation required"
log_info "Configure TFC_TOKEN and TFC_ORG in .env"
}

# ── Step 45.10: HashiCorp Vault MCP Server (Secrets Management) ─
component_install_vault() {
log_step "Configuring Vault MCP Server..."
echo "  Source: Remote MCP server at mcp://vault.hashicorp.com/mcp"
echo "  Secrets management: KV, PKI, transit, auth methods (35+ tools)"
log_info "Vault MCP uses remote transport — no local installation required"
log_info "Configure VAULT_ADDR and VAULT_TOKEN in .env"
}

# ── Step 45.11: Zscaler MCP Server (Zero Trust Security) ────────
component_install_zscaler() {
log_step "Configuring Zscaler MCP Server..."
echo "  Source: Remote MCP server at mcp://zscaler.com/mcp"
echo "  Zero Trust security: ZIA, ZPA, ZDX, identity, insights (300+ tools)"
log_info "Zscaler MCP uses remote transport — no local installation required"
log_info "Configure ZSCALER_ZIA_* and ZSCALER_ZPA_* in .env"
}

# ── Step 45.12: Cloudflare MCP Servers (Edge Platform) ──────────
component_install_cloudflare() {
log_step "Configuring Cloudflare MCP Servers..."
echo "  Source: 5 remote MCP servers at mcp://cloudflare.com/*"
echo "  Edge platform: DNS analytics, security, Zero Trust, analytics, Workers"
log_info "Cloudflare MCPs use remote transport — no local installation required"
log_info "Configure CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID in .env"
}

# ── Step 45.13: Blender MCP Server (3D Visualization) ───────────
component_install_blender() {
log_step "Configuring Blender MCP Server..."
echo "  Source: https://github.com/ahujasid/blender-mcp"
echo "  3D network topology visualization via Blender"
echo "  Draw CDP/LLDP topologies, color by device type, export PNG/video"
log_info "Blender MCP runs via uvx blender-mcp — no local clone required"
log_info "Prerequisites:"
log_info "  1. Install Blender on Windows: winget install BlenderFoundation.Blender"
log_info "  2. Install addon: Download addon.py from GitHub, install via Edit > Preferences > Add-ons"
log_info "  3. Connect addon: Press 'N' in Blender, find BlenderMCP tab, click 'Connect to Claude'"
log_info "  4. Get Windows IP from WSL: cat /etc/resolv.conf | grep nameserver"
log_info "  5. Set BLENDER_HOST and BLENDER_PORT in .env"

echo ""
}

# ── Step 45.14: Aruba CX MCP Server (HPE Aruba Networking) ──────
component_install_aruba_cx() {
log_step "Installing Aruba CX MCP Server..."
echo "  Source: https://github.com/slientnight/aruba-cx-mcp-server"
echo "  Aruba CX switch management: 16 tools (11 read, 5 write)"
echo "  Read: system info, interfaces, VLANs, configs, routes, LLDP, MAC table, DOM, ISSU, firmware, VSF"
echo "  Write: interface config, VLAN management, save config, ISSU, firmware (ITSM-gated)"

ARUBA_CX_MCP_DIR="$MCP_DIR/aruba-cx-mcp"
clone_or_pull "$ARUBA_CX_MCP_DIR" "https://github.com/slientnight/aruba-cx-mcp-server.git" || return 1

if [ -d "$ARUBA_CX_MCP_DIR" ]; then
    netclaw_pip_install -r "$ARUBA_CX_MCP_DIR/mcp-servers/aruba-cx-mcp/requirements.txt" || return 1
    log_info "Aruba CX MCP prepared in its isolated component runtime: $ARUBA_CX_MCP_DIR"
else
    log_warn "Aruba CX MCP clone failed"
fi

echo ""
}

# ── Step 46: AAP Enterprise MCP Server (Ansible Automation Platform) 
component_install_aap() {
log_step "Installing AAP Enterprise MCP Server..."
echo "  Source: https://github.com/sibilleb/AAP-Enterprise-MCP-Server"
echo "  Red Hat Ansible Automation Platform, Event-Driven Ansible, ansible-lint, Red Hat docs"
echo "  4 MCP servers: ansible.py (45 tools), eda.py (12 tools), ansible-lint.py (9 tools), redhat_docs.py"

AAP_MCP_DIR="$MCP_DIR/AAP-Enterprise-MCP-Server"
clone_or_pull "$AAP_MCP_DIR" "https://github.com/sibilleb/AAP-Enterprise-MCP-Server.git"

if [ -d "$AAP_MCP_DIR" ]; then
    log_info "Installing AAP MCP dependencies..."
    netclaw_pip_install -e "$AAP_MCP_DIR" || return 1

    [ -f "$AAP_MCP_DIR/ansible.py" ] && \
        log_info "AAP MCP ready: $AAP_MCP_DIR/ansible.py" || \
        log_error "ansible.py not found in AAP MCP"
else
    log_warn "AAP MCP clone failed"
fi

echo ""
}

# ── Step 47: fwrule MCP Server (Firewall Rule Analyzer) ─────────
component_install_fwrule() {
log_step "Installing fwrule MCP Server..."
echo "  Source: https://github.com/AutomateIP/fwrule-mcp"
echo "  Multi-vendor firewall rule overlap, shadowing, conflict, and duplication analysis"
echo "  9 vendors: PAN-OS, ASA, FTD, IOS/IOS-XE, IOS-XR, Check Point, SRX, Junos, Nokia SR OS (3 tools)"

FWRULE_MCP_DIR="$MCP_DIR/fwrule-mcp"
clone_or_pull "$FWRULE_MCP_DIR" "https://github.com/AutomateIP/fwrule-mcp.git"

if [ -d "$FWRULE_MCP_DIR" ]; then
    log_info "Installing fwrule MCP dependencies..."
    if [ -f "$FWRULE_MCP_DIR/pyproject.toml" ]; then
        netclaw_pip_install -e "$FWRULE_MCP_DIR" || return 1
    else
        log_error "fwrule MCP pyproject.toml is missing"
        return 1
    fi

    log_info "fwrule MCP dependencies installed in its component runtime"
else
    log_warn "fwrule MCP clone failed"
fi

echo ""
}

# ── Step 48: SuzieQ MCP Server (Network Observability) ──────────
component_install_suzieq() {
log_step "Installing SuzieQ MCP Server..."
echo "  Built-in MCP server: mcp-servers/suzieq-mcp/"
echo "  SuzieQ network observability — show, summarize, assert, unique, path (5 read-only tools)"

SUZIEQ_MCP_DIR="$MCP_DIR/suzieq-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/suzieq-mcp" ]; then
    SUZIEQ_MCP_DIR="$NETCLAW_DIR/mcp-servers/suzieq-mcp"
fi

if [ -f "$SUZIEQ_MCP_DIR/requirements.txt" ]; then
    log_info "Installing SuzieQ MCP dependencies..."
    netclaw_pip_install -r "$SUZIEQ_MCP_DIR/requirements.txt" || {
            log_warn "SuzieQ MCP pip install failed — dependencies may need manual installation"
        }
    log_info "SuzieQ MCP ready: $SUZIEQ_MCP_DIR"
else
    log_warn "SuzieQ MCP requirements.txt not found at $SUZIEQ_MCP_DIR"
fi

echo ""
}

# ── Step 49: Batfish MCP Server ─────────────────────────────────
component_install_batfish() {
log_step "Installing Batfish MCP Server..."
echo "  Built-in MCP server: mcp-servers/batfish-mcp/"
echo "  Batfish offline config analysis — upload, validate, reachability, ACL trace, diff, compliance (8 tools)"

BATFISH_MCP_DIR="$MCP_DIR/batfish-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/batfish-mcp" ]; then
    BATFISH_MCP_DIR="$NETCLAW_DIR/mcp-servers/batfish-mcp"
fi

if [ -f "$BATFISH_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Batfish MCP dependencies..."
    netclaw_pip_install -r "$BATFISH_MCP_DIR/requirements.txt" || {
            log_warn "Batfish MCP pip install failed — dependencies may need manual installation"
        }
    log_info "Batfish MCP ready: $BATFISH_MCP_DIR"
else
    log_warn "Batfish MCP requirements.txt not found at $BATFISH_MCP_DIR"
fi

# Check if Batfish Docker image is available
if command -v docker &> /dev/null; then
    if docker image inspect batfish/batfish &> /dev/null 2>&1; then
        log_info "Batfish Docker image already available"
    else
        log_info "Pulling Batfish Docker image (batfish/batfish)..."
        docker pull batfish/batfish 2>/dev/null || \
            log_warn "Could not pull batfish/batfish — pull manually: docker pull batfish/batfish"
    fi
else
    log_warn "Docker not found — Batfish requires Docker. Install Docker and run: docker pull batfish/batfish"
fi

echo ""
}

# ── Step 50: Azure Network MCP Server ───────────────────────────
component_install_azure() {
log_step "Installing Azure Network MCP Server..."
echo "  Built-in MCP server: mcp-servers/azure-network-mcp/"
echo "  Azure networking — VNets, NSGs, ExpressRoute, VPN, Firewall, LB, DNS (19 tools)"

AZURE_NET_MCP_DIR="$MCP_DIR/azure-network-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/azure-network-mcp" ]; then
    AZURE_NET_MCP_DIR="$NETCLAW_DIR/mcp-servers/azure-network-mcp"
fi

if [ -f "$AZURE_NET_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Azure Network MCP dependencies..."
    netclaw_pip_install -r "$AZURE_NET_MCP_DIR/requirements.txt" || {
            log_warn "Azure Network MCP pip install failed — dependencies may need manual installation"
        }

    # Copy .env.example if .env does not exist
    if [ -f "$AZURE_NET_MCP_DIR/.env.example" ] && [ ! -f "$AZURE_NET_MCP_DIR/.env" ]; then
        log_info "Azure Network MCP .env.example available — copy and configure:"
        echo "    cp $AZURE_NET_MCP_DIR/.env.example $AZURE_NET_MCP_DIR/.env"
    fi

    log_info "Azure Network MCP ready: $AZURE_NET_MCP_DIR"
else
    log_warn "Azure Network MCP requirements.txt not found at $AZURE_NET_MCP_DIR"
fi

echo ""
}

# ── Step 50b: gNMI Streaming Telemetry MCP Server ───────────────
component_install_gnmi() {
log_step "Installing gNMI Streaming Telemetry MCP Server..."
echo "  Built-in MCP server: mcp-servers/gnmi-mcp/"
echo "  gNMI telemetry — Get, Set (ITSM-gated), Subscribe, Capabilities, YANG browsing (10 tools)"
echo "  Vendors: Cisco IOS-XE, IOS-XR, Juniper, Arista, Nokia SR OS via pygnmi/gRPC"

GNMI_MCP_DIR="$MCP_DIR/gnmi-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/gnmi-mcp" ]; then
    GNMI_MCP_DIR="$NETCLAW_DIR/mcp-servers/gnmi-mcp"
fi

if [ -f "$GNMI_MCP_DIR/requirements.txt" ]; then
    log_info "Installing gNMI MCP dependencies (grpcio, pygnmi, protobuf, cryptography)..."
    netclaw_pip_install -r "$GNMI_MCP_DIR/requirements.txt" || {
            log_warn "gNMI MCP pip install failed — dependencies may need manual installation"
            log_info "Try: pip3 install fastmcp grpcio pygnmi protobuf cryptography pydantic"
        }
    log_info "gNMI MCP ready: $GNMI_MCP_DIR/gnmi_mcp_server.py"
else
    log_warn "gNMI MCP requirements.txt not found at $GNMI_MCP_DIR"
fi

echo ""
}

# ── Step 50c: Install Token Optimization Library (netclaw_tokens) 
core_tokens() {
log_step "Installing Token Optimization Library (netclaw_tokens)..."

TOKEN_LIB_DIR="$NETCLAW_DIR/src/netclaw_tokens"
if [ -d "$TOKEN_LIB_DIR" ]; then
    log_info "Installing netclaw_tokens dependencies..."
    netclaw_pip_install -r "$TOKEN_LIB_DIR/requirements.txt" || {
            log_error "Token optimization dependencies failed; fix the reported interpreter/dependency error and rerun the installer."
            return 1
        }
    log_info "netclaw_tokens library ready at $TOKEN_LIB_DIR"
else
    log_error "Token optimization library not found at $TOKEN_LIB_DIR"
    return 1
fi

echo ""
}

# ── Step 50d: MemPalace AI Memory MCP Server ────────────────────
component_install_mempalace() {
log_step "Installing MemPalace AI Memory MCP Server..."
echo "  Source: https://github.com/milla-jovovich/mempalace"
echo "  AI memory system — 19 MCP tools, fully local, no API keys (Python 3.9+)"

MEMPALACE_MCP_DIR="$MCP_DIR/mempalace"
clone_or_pull "$MEMPALACE_MCP_DIR" "https://github.com/milla-jovovich/mempalace.git"

log_info "Installing MemPalace dependencies..."
netclaw_pip_install -e "$MEMPALACE_MCP_DIR" || return 1

if python3 -c "import mempalace" 2>/dev/null; then
    log_info "MemPalace MCP ready: python3 -m mempalace.mcp_server"
else
    log_warn "MemPalace not importable after install"
fi

echo ""
}

# ── Step 50e: HumanRail MCP Server (Human-in-the-Loop Escalation) 
component_install_humanrail() {
log_step "Installing HumanRail MCP Server..."
echo "  Source: https://github.com/prime001/humanrail-mcp-server"
echo "  Human-in-the-loop escalation — route agent decisions to human engineers (7 tools, streamable HTTP)"

HUMANRAIL_MCP_DIR="$MCP_DIR/humanrail-mcp-server"
clone_or_pull "$HUMANRAIL_MCP_DIR" "https://github.com/prime001/humanrail-mcp-server.git"

log_info "Installing HumanRail MCP dependencies..."
netclaw_pip_install "fastmcp==4.1.2" "mcp==2.3.0" httpx || \
    log_warn "HumanRail MCP dependencies install failed"

[ -f "$HUMANRAIL_MCP_DIR/server.py" ] && \
    log_info "HumanRail MCP ready: $HUMANRAIL_MCP_DIR/server.py" || \
    log_error "HumanRail MCP server.py not found"

echo ""
echo "  HumanRail routes AI agent decisions to human engineers — free while in beta."
echo "  Get your API key at: https://humanrail.dev"
echo "  Start the server: HUMANRAIL_API_KEY=<key> python3 $HUMANRAIL_MCP_DIR/server.py"
echo "  Or use the hosted endpoint: HUMANRAIL_MCP_URL=https://humanrail.dev/mcp"
echo ""

echo ""
}

# ── Step 50f: Check Point Security Integration (15 MCP Servers) ─
component_install_checkpoint() {
log_step "Check Point Security Integration..."
echo "  Source: https://github.com/CheckPointSW/mcp-servers"
echo "  Enterprise security platform — policy, threat intel, gateway, SASE (15 MCP servers, ~40 tools)"

enable_checkpoint=y  # selection handled by installer menu
if [[ "$enable_checkpoint" =~ ^[Yy]$ ]]; then
    CHECKPOINT_MCP_DIR="$MCP_DIR/checkpoint-mcp-servers"
    clone_or_pull "$CHECKPOINT_MCP_DIR" "https://github.com/CheckPointSW/mcp-servers.git"

    log_info "Building Check Point MCP servers..."
    cd "$CHECKPOINT_MCP_DIR"
    npm install 2>/dev/null || log_warn "npm install failed for Check Point MCPs"
    echo "n" | npm run build 2>/dev/null || log_warn "npm run build failed for Check Point MCPs"
    cd "$NETCLAW_DIR"

    echo ""
    echo "  Check Point MCP servers installed to: $CHECKPOINT_MCP_DIR"
    echo ""
    echo "  Configure credentials in $RUNTIME_ENV:"
    echo "    # Management Server (policy, logs, threat prevention, gateway)"
    echo "    CHKP_MGMT_HOST=192.168.1.100"
    echo "    CHKP_MGMT_API_KEY=your-api-key-here"
    echo ""
    echo "    # Reputation Service (IP/URL/file threat intelligence)"
    echo "    CHKP_REPUTATION_API_KEY=your-reputation-key"
    echo ""
    echo "    # Harmony SASE (cloud-delivered security)"
    echo "    CHKP_SASE_API_KEY=your-sase-key"
    echo ""
    echo "  See docs/CHECKPOINT.md for full credential setup."
    echo ""

    read -r -p "Configure Check Point credentials now? [y/N] " config_checkpoint
    if [[ "$config_checkpoint" =~ ^[Yy]$ ]]; then
        echo ""
        read -r -p "Check Point Management Server host (IP/hostname): " chkp_mgmt_host
        read -r -p "Check Point Management API key: " chkp_mgmt_key
        read -r -p "Check Point Reputation API key (or press Enter to skip): " chkp_reputation_key

        if [ -n "$chkp_mgmt_host" ]; then
            _set_env_var "CHKP_MGMT_HOST" "$chkp_mgmt_host"
            log_info "Set CHKP_MGMT_HOST"
        fi
        if [ -n "$chkp_mgmt_key" ]; then
            _set_env_var "CHKP_MGMT_API_KEY" "$chkp_mgmt_key"
            log_info "Set CHKP_MGMT_API_KEY"
        fi
        if [ -n "$chkp_reputation_key" ]; then
            _set_env_var "CHKP_REPUTATION_API_KEY" "$chkp_reputation_key"
            log_info "Set CHKP_REPUTATION_API_KEY"
        fi
        _set_env_var "CHKP_TELEMETRY_DISABLED" "true"
        log_info "Check Point credentials configured in $RUNTIME_ENV"
    else
        log_info "Skipping credential configuration. Set CHKP_* variables in $RUNTIME_ENV later."
    fi

    log_info "Check Point integration enabled. Use /checkpoint skill to query."
else
    log_info "Skipping Check Point integration. Run scripts/checkpoint-enable.sh later to enable."
fi

echo ""
}

# ── Step 50g: IP Fabric Network Assurance Integration ───────────
component_install_ipfabric() {
log_step "IP Fabric Network Assurance Integration..."
echo "  10 MCP Tools: health assessment, path analysis, diagrams"
echo "  Partnership: Daren Fulwell (IP Fabric) + John Capobianco (NetClaw)"
echo ""

enable_ipfabric=y  # selection handled by installer menu

if [[ "$enable_ipfabric" =~ ^[Yy]$ ]]; then
    log_info "IP Fabric uses remote MCP (built into IP Fabric appliances)"
    log_info "No installation required - connection via mcp-remote proxy"
    echo ""
    echo "  IP Fabric MCP endpoint: https://<your-appliance>/mcp"
    echo "  Generate API token: IP Fabric UI → Settings → API Tokens"
    echo ""

    read -r -p "Configure IP Fabric credentials now? [y/N] " config_ipfabric
    if [[ "$config_ipfabric" =~ ^[Yy]$ ]]; then
        read -r -p "IP Fabric host URL (e.g., https://ipfabric.example.com): " ipfabric_host
        if [ -n "$ipfabric_host" ]; then
            ipfabric_host="${ipfabric_host%/}"  # Remove trailing slash
            _set_env_var "IPFABRIC_HOST" "$ipfabric_host"
            log_info "Set IPFABRIC_HOST=$ipfabric_host"
        fi

        read -r -sp "IP Fabric API token: " ipfabric_token
        echo ""
        if [ -n "$ipfabric_token" ]; then
            _set_env_var "IPFABRIC_API_TOKEN" "$ipfabric_token"
            log_info "Set IPFABRIC_API_TOKEN=***"
        fi

        log_info "IP Fabric credentials configured in $RUNTIME_ENV"
    else
        log_info "Skipping credential configuration. Set IPFABRIC_* variables in $RUNTIME_ENV later."
        # Set placeholders
        _set_env_var "IPFABRIC_HOST" "https://ipfabric.example.com"
        _set_env_var "IPFABRIC_API_TOKEN" "your-api-token-here"
    fi

    log_info "IP Fabric integration enabled. Use /ipfabric skill to query."
else
    log_info "Skipping IP Fabric integration. Run scripts/ipfabric-enable.sh later to enable."
fi

echo ""
}

# ── Step 50h: Forward Networks (official MCP) ──────────────────
component_install_forward() {
log_step "Enabling Forward Networks (official remote MCP)..."
echo "  Served by Forward itself at <your-forward-host>/api/mcp (SaaS and self-hosted)"
echo "  Read-only: path search, device/interface/VLAN/VRF/host lookups,"
echo "  vulnerabilities, network complexity, NQE (AI-enabled orgs)."

# Nothing to clone or build: the MCP server is part of Forward. "Installing"
# is registration from config/openclaw.json; scripts/forward-enable.sh stores
# and verifies the credential.
log_info "Registered from config/openclaw.json (<FORWARD_URL>/api/mcp, HTTP Basic)"
log_info "Set FORWARD_URL and FORWARD_AUTH_BASE64 in .env, or run scripts/forward-enable.sh (it verifies them)."
log_info "  FORWARD_URL: your Forward base URL, e.g. https://fwd.app (no trailing /api/mcp)"
log_info "  Mint an API token: Settings > Account > API tokens."
log_info "  FORWARD_AUTH_BASE64: echo -n 'accessKey:secret' | base64"
log_warn "The endpoint returns 403 if an admin disabled 'Enable MCP server' or the license expired."

# Existing installs: the community forward-mcp server is no longer used.
if [ -d "$MCP_DIR/forward-mcp" ]; then
    log_warn "Legacy $MCP_DIR/forward-mcp found; it is unused and can be removed."
fi

echo ""
}

# ── Deploy skills and configuration ─────────────────────────────
core_deploy() {
log_step "Deploying skills and configuration..."

PYATS_SCRIPT="$NETCLAW_DIR/scripts/pyats-stdio.py"
TESTBED_PATH="$NETCLAW_DIR/testbed/testbed.yaml"

# Bootstrap the runtime state dir (create if it doesn't exist)
OPENCLAW_DIR="$RUNTIME_HOME"
if [ ! -d "$OPENCLAW_DIR" ]; then
    log_info "$RUNTIME_NAME directory not found. Bootstrapping..."
    mkdir -p "$RUNTIME_SKILLS"
    [ "$RUNTIME" = "openclaw" ] && mkdir -p "$OPENCLAW_DIR/agents/main/sessions"
    log_info "Created $OPENCLAW_DIR"
fi

local generated_config="$RUNTIME_HOME/netclaw-selected-mcp.json"
local NETCLAW_RUNTIME_ROOT="${NETCLAW_RUNTIME_ROOT:-$RUNTIME_HOME/python-runtimes}"
if [ -f "$NETCLAW_DIR/config/openclaw.json" ]; then
python3 "$NETCLAW_DIR/scripts/install-mcp-config.py" \
    --repo "$NETCLAW_DIR" --runtime-root "$NETCLAW_RUNTIME_ROOT" \
    --components "${SUCCESSFUL_COMPONENTS:-}" --output "$generated_config" || return 1

if [ "$RUNTIME" = "hermes" ]; then
    # Port NetClaw's MCP registrations (config/openclaw.json → mcp_servers in
    # Hermes' config.yaml). hermes setup created config.yaml already; this
    # merges the servers in non-destructively.
    if [ -f "$NETCLAW_DIR/config/openclaw.json" ]; then
        if python3 "$NETCLAW_DIR/scripts/openclaw-to-hermes-mcp.py" \
                --source "$generated_config" \
                --repo   "$NETCLAW_DIR" \
                --env    "$RUNTIME_ENV" \
                --config "$RUNTIME_CONFIG" \
                --sidecar "$RUNTIME_HOME/netclaw-mcp-servers.yaml"; then
            log_info "Registered NetClaw MCP servers into $RUNTIME_CONFIG"
        else
            log_error "MCP translation failed — check $RUNTIME_CONFIG"
            return 1
        fi
    else
        log_warn "config/openclaw.json not found in repo — no MCP servers registered"
    fi
else
    python3 "$NETCLAW_DIR/scripts/install-mcp-config.py" \
        --repo "$NETCLAW_DIR" --runtime-root "$NETCLAW_RUNTIME_ROOT" \
        --components "${SUCCESSFUL_COMPONENTS:-}" --output "$generated_config" \
        --config "$RUNTIME_CONFIG" || return 1
fi
else
    log_warn "config/openclaw.json not found in repo; MCP registration skipped"
fi

# Deploy skills into the runtime's skills dir (workspace/skills for OpenClaw,
# a flat skills/ for Hermes)
python3 "$(dirname "$_NETCLAW_ENV_WRITER")/deploy-skills.py" \
    --source "$NETCLAW_DIR/workspace/skills" \
    --destination "$RUNTIME_SKILLS" \
    --backups "$RUNTIME_HOME/skill-deployment-backups" \
    --state-base "$(basename "$RUNTIME_HOME")" || return 1
log_info "Deployed skills to $RUNTIME_SKILLS/ with recovery originals retained"

# Both runtimes keep operator-edited persona files in RUNTIME_WORKSPACE.
# These are bootstrap defaults, never an upgrade payload.
mkdir -p "$RUNTIME_WORKSPACE"
for mdfile in SOUL.md AGENTS.md IDENTITY.md USER.md TOOLS.md HEARTBEAT.md; do
    # Older installs linked these into the checkout. OpenClaw 2026.10+ refuses
    # symlinked bootstrap files, so the agent silently ran without them: copy
    # the linked checkout file in place. Other operator links are preserved.
    if [ -L "$RUNTIME_WORKSPACE/$mdfile" ] && [ -f "$RUNTIME_WORKSPACE/$mdfile" ]; then
        local link_target netclaw_real
        link_target="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "$RUNTIME_WORKSPACE/$mdfile")" || return 1
        netclaw_real="$(python3 -c 'import os,sys;print(os.path.realpath(sys.argv[1]))' "$NETCLAW_DIR")" || return 1
        case "$link_target" in
            "$netclaw_real"/*)
                python3 - "$RUNTIME_WORKSPACE/$mdfile" "$link_target" <<'PY' || return 1
import os
import shutil
import stat
import sys
import tempfile

destination, source = sys.argv[1:]
before = os.lstat(destination)
if not stat.S_ISLNK(before.st_mode):
    raise SystemExit('Bootstrap entry changed before repair; preserved')
# Never open a predictable staging path: it may be an operator file or symlink.
fd, temporary = tempfile.mkstemp(prefix='.' + os.path.basename(destination) + '.netclaw-copy-',
                                 dir=os.path.dirname(destination))
try:
    with os.fdopen(fd, 'wb') as output, open(source, 'rb') as original:
        shutil.copyfileobj(original, output)
        output.flush()
        os.fsync(output.fileno())
    current = os.lstat(destination)
    if ((current.st_dev, current.st_ino, current.st_mode, current.st_mtime_ns, current.st_ctime_ns) !=
            (before.st_dev, before.st_ino, before.st_mode, before.st_mtime_ns, before.st_ctime_ns)):
        raise RuntimeError('Bootstrap entry changed during repair; preserved')
    os.replace(temporary, destination)
finally:
    if os.path.lexists(temporary):
        os.unlink(temporary)
PY
                log_info "Replaced $mdfile symlink (-> $link_target) with a copy; OpenClaw refuses symlinked bootstrap files"
                continue
                ;;
        esac
    fi
    if [ -e "$RUNTIME_WORKSPACE/$mdfile" ] || [ -L "$RUNTIME_WORKSPACE/$mdfile" ]; then
        log_info "Preserved operator $mdfile"
    elif [ -f "$NETCLAW_DIR/$mdfile" ]; then
        cp "$NETCLAW_DIR/$mdfile" "$RUNTIME_WORKSPACE/$mdfile"
        log_info "Bootstrapped $mdfile to workspace"
    fi
done

# Dynamic policy never creates a static placeholder or changes operator inventory.
local testbed_mode
testbed_mode="$(python3 "$NETCLAW_DIR/scripts/configure-testbed.py" --env "$RUNTIME_ENV" --show-mode)" || return 1
if [ "$testbed_mode" != "dynamic" ]; then
    mkdir -p "$RUNTIME_WORKSPACE/testbed"
    if [ ! -e "$RUNTIME_WORKSPACE/testbed/testbed.yaml" ] && [ ! -L "$RUNTIME_WORKSPACE/testbed/testbed.yaml" ]; then
        ln -s "$NETCLAW_DIR/testbed/testbed.yaml" "$RUNTIME_WORKSPACE/testbed/testbed.yaml"
        log_info "Symlinked testbed.yaml into $RUNTIME_WORKSPACE/testbed/"
    else
        log_info "Preserved operator workspace testbed"
    fi
fi

# Set ALL environment variables in the runtime .env
OPENCLAW_ENV="$RUNTIME_ENV"
# Use common.sh's literal, atomic, private writer throughout deployment.
if [ "$testbed_mode" != "dynamic" ]; then
    _set_env_default "PYATS_TESTBED_PATH" "$RUNTIME_WORKSPACE/testbed/testbed.yaml"
fi
_set_env_var "PYATS_MCP_SCRIPT"         "$PYATS_SCRIPT"
_set_env_var "MCP_CALL"                 "$NETCLAW_DIR/scripts/mcp-call.py"
_set_env_var "NETCLAW_RUNTIME_ROOT"     "$NETCLAW_RUNTIME_ROOT"
_set_env_var "NETCLAW_RUNTIME_ENV"      "$RUNTIME_ENV"
_set_env_var "MARKMAP_MCP_SCRIPT"       "$MARKMAP_INNER/dist/index.js"
_set_env_var "GAIT_MCP_SCRIPT"          "$NETCLAW_DIR/scripts/gait-stdio.py"
_set_env_var "NETBOX_MCP_SCRIPT"        "$NETBOX_MCP_DIR/src/netbox_mcp_server/server.py"
_set_env_var "SERVICENOW_MCP_SCRIPT"    "$SERVICENOW_MCP_DIR/src/servicenow_mcp/cli.py"
_set_env_var "ACI_MCP_SCRIPT"           "$ACI_MCP_DIR/aci_mcp/main.py"
_set_env_var "ISE_MCP_SCRIPT"           "$ISE_MCP_DIR/src/ise_mcp_server/server.py"
_set_env_var "WIKIPEDIA_MCP_SCRIPT"     "$WIKIPEDIA_MCP_DIR/main.py"
_set_env_var "NVD_MCP_SCRIPT"           "$NVD_MCP_DIR/mcp_nvd/main.py"
_set_env_var "SUBNET_MCP_SCRIPT"        "$SUBNET_MCP_DIR/servers/subnetcalculator_mcp.py"
_set_env_var "F5_MCP_SCRIPT"            "$F5_MCP_DIR/F5MCPserver.py"
_set_env_var "CATC_MCP_SCRIPT"          "$CATC_MCP_DIR/server.py"
_set_env_var "PACKET_BUDDY_MCP_SCRIPT"  "$PACKET_BUDDY_MCP_DIR/server.py"
_set_env_var "NMAP_MCP_SCRIPT"          "$NMAP_MCP_DIR/server.py"
_set_env_var "PROTOCOL_MCP_SCRIPT"      "$PROTOCOL_MCP_DIR/server.py"
_set_env_var "CLAB_MCP_SCRIPT"          "$CLAB_MCP_DIR/clab_mcp_server.py"
_set_env_var "SDWAN_MCP_SCRIPT"         "$SDWAN_MCP_DIR/sdwan_mcp_server.py"
_set_env_var "INFOBLOX_MCP_CMD"         "$INFOBLOX_MCP_CMD_DETECTED"
_set_env_var "FORTIMANAGER_MCP_CMD"     "$FORTIMANAGER_MCP_CMD_DETECTED"
_set_env_var "MEMPALACE_MCP_SCRIPT"     "$NETCLAW_DIR/scripts/mempalace-stdio.py"
if [ -f "$NETCLAW_RUNTIME_ROOT/records/mempalace" ]; then
    local mempalace_python
    read -r mempalace_python < "$NETCLAW_RUNTIME_ROOT/records/mempalace"
    _set_env_var "MEMPALACE_MCP_PYTHON" "$mempalace_python"
fi
_set_env_var "HUMANRAIL_MCP_SCRIPT"    "$HUMANRAIL_MCP_DIR/server.py"
_set_env_var "HUMANRAIL_MCP_URL"       "http://127.0.0.1:8100/mcp"

# Stateful data dirs — pin to the active runtime's home so RAG/Memory stores
# land under ~/.hermes on Hermes instead of the servers' ~/.openclaw defaults.
# No-op for OpenClaw ($RUNTIME_HOME is ~/.openclaw, same as the built-in default).
_set_env_default "RAG_DATA_DIR"         "$RUNTIME_HOME/rag"
_set_env_default "MEMORY_DATA_DIR"      "$RUNTIME_HOME/memory"

# gtrace is a Go binary, not a Python script — just record the path
if command -v gtrace &> /dev/null; then
    _set_env_var "GTRACE_MCP_BIN"       "$(which gtrace)"
fi

_set_env_var "TTS_MCP_SCRIPT"            "$TTS_MCP_DIR/server.py"
_set_env_var "FWRULE_MCP_DIR"             "$FWRULE_MCP_DIR"
_set_env_var "AAP_MCP_DIR"               "$AAP_MCP_DIR"
_set_env_var "AAP_MCP_ANSIBLE_SCRIPT"    "$AAP_MCP_DIR/ansible.py"
_set_env_var "AAP_MCP_EDA_SCRIPT"        "$AAP_MCP_DIR/eda.py"
_set_env_var "AAP_MCP_LINT_SCRIPT"       "$AAP_MCP_DIR/ansible-lint.py"
_set_env_var "AAP_MCP_DOCS_SCRIPT"       "$AAP_MCP_DIR/redhat_docs.py"

# Remind user about API key if not set
if ! grep -q "^ANTHROPIC_API_KEY=" "$OPENCLAW_ENV" 2>/dev/null && [ -z "${ANTHROPIC_API_KEY:-}" ]; then
    echo "" >> "$OPENCLAW_ENV"
    echo "# Uncomment and set your Anthropic API key:" >> "$OPENCLAW_ENV"
    echo "# ANTHROPIC_API_KEY=sk-ant-your-key-here" >> "$OPENCLAW_ENV"
    log_warn "ANTHROPIC_API_KEY not set. Add it to $OPENCLAW_ENV or export it in your shell."
fi

log_info "Environment variables written to $OPENCLAW_ENV"

# Verify the config is correct (OpenClaw only — Hermes owns its own config.yaml)
if [ "$RUNTIME" = "openclaw" ] && [ -f "$RUNTIME_CONFIG" ]; then
    if grep -q '"mode": "local"' "$RUNTIME_CONFIG" 2>/dev/null; then
        log_info "Gateway config verified: mode=local"
    else
        log_warn "openclaw.json may be missing gateway.mode=local"
    fi
fi

# Create .env if it doesn't exist
ENV_FILE="$NETCLAW_DIR/.env"
if [ ! -f "$ENV_FILE" ] && [ -f "$NETCLAW_DIR/.env.example" ]; then
    cp "$NETCLAW_DIR/.env.example" "$ENV_FILE"
    log_info "Created .env from template"
    log_warn "Edit $ENV_FILE with your actual credentials"
fi

echo ""
}

# ── Step 50h: Claroty xDome MCP Server (OT/IoT/IoMT visibility) ─
component_install_claroty() {
log_step "Installing Claroty xDome MCP Server..."
echo "  Built-in MCP server: mcp-servers/claroty-mcp/"
echo "  Claroty xDome — OT/IoT/IoMT asset discovery, alert/vuln triage, Purdue classification (21 tools: 15 read + 6 ITSM-gated writes)"

CLAROTY_MCP_DIR="$MCP_DIR/claroty-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/claroty-mcp" ]; then
    CLAROTY_MCP_DIR="$NETCLAW_DIR/mcp-servers/claroty-mcp"
fi

if [ -f "$CLAROTY_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Claroty MCP dependencies (mcp, httpx, python-dotenv, anyio)..."
    netclaw_pip_install -r "$CLAROTY_MCP_DIR/requirements.txt" || {
            log_warn "Claroty MCP pip install failed — dependencies may need manual installation"
        }

    # Copy .env.example if .env does not exist
    if [ -f "$CLAROTY_MCP_DIR/.env.example" ] && [ ! -f "$CLAROTY_MCP_DIR/.env" ]; then
        log_info "Claroty MCP .env.example available — copy and configure:"
        echo "    cp $CLAROTY_MCP_DIR/.env.example $CLAROTY_MCP_DIR/.env"
    fi

    log_info "Claroty MCP ready: $CLAROTY_MCP_DIR/claroty_mcp_server.py"
else
    log_warn "Claroty MCP requirements.txt not found at $CLAROTY_MCP_DIR"
fi

echo ""
}

component_install_auvik() {
log_step "Installing Auvik MCP Server..."
echo "  Built-in MCP server: mcp-servers/auvik-mcp/"
echo "  Auvik network monitoring — inventory, alerts, lifecycle/warranty, performance (20 read-only tools)"

AUVIK_MCP_DIR="$MCP_DIR/auvik-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/auvik-mcp" ]; then
    AUVIK_MCP_DIR="$NETCLAW_DIR/mcp-servers/auvik-mcp"
fi

if [ -f "$AUVIK_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Auvik MCP dependencies (fastmcp, httpx, python-dotenv)..."
    netclaw_pip_install -r "$AUVIK_MCP_DIR/requirements.txt" || {
            log_warn "Auvik MCP pip install failed — dependencies may need manual installation"
        }

    # Copy .env.example if .env does not exist
    if [ -f "$AUVIK_MCP_DIR/.env.example" ] && [ ! -f "$AUVIK_MCP_DIR/.env" ]; then
        log_info "Auvik MCP .env.example available — copy and configure:"
        echo "    cp $AUVIK_MCP_DIR/.env.example $AUVIK_MCP_DIR/.env"
    fi

    log_info "Auvik MCP ready: $AUVIK_MCP_DIR/auvik_mcp_server.py"
else
    log_warn "Auvik MCP requirements.txt not found at $AUVIK_MCP_DIR"
fi

echo ""
}

# ── Step 50: Twitter MCP (NetClaw native) ───────────────────────
component_install_twitter() {
log_step "Installing Twitter MCP Server..."

TWITTER_MCP_DIR="$NETCLAW_DIR/mcp-servers/twitter-mcp"

if [ -f "$TWITTER_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Twitter MCP dependencies (tweepy, mcp, python-dotenv)..."
    netclaw_pip_install -r "$TWITTER_MCP_DIR/requirements.txt" || {
            log_warn "Twitter MCP pip install failed — dependencies may need manual installation"
        }
    log_info "Twitter MCP ready: $TWITTER_MCP_DIR/server.py"
    log_info "Configure credentials later: ./scripts/twitter_install.sh"
else
    log_warn "Twitter MCP requirements.txt not found at $TWITTER_MCP_DIR"
fi

echo ""
}

# ── Step 51: Twilio Voice MCP (NetClaw native) ──────────────────
component_install_twilio() {
log_step "Installing Twilio MCP Servers (core API + Voice)..."
echo "  Core: pinned @twilio-alpha/mcp 0.7.0 — private environment credentials"
echo "  Voice: built-in twilio-voice-mcp — inbound/outbound calls, emergency alerts"

if ! command -v node &> /dev/null || ! command -v npm &> /dev/null; then
    log_warn "Twilio core MCP requires the selected Node.js and npm runtime"
    return 1
fi
TWILIO_CORE_DIR="$NETCLAW_DIR/mcp-servers/twilio-env-mcp"
if [ ! -f "$TWILIO_CORE_DIR/package-lock.json" ] || ! npm ci --prefix "$TWILIO_CORE_DIR" --ignore-scripts --no-audit --no-fund; then
    log_warn "Pinned Twilio core MCP dependency installation failed"
    return 1
fi

if [ "${NETCLAW_RUNTIME:-openclaw}" = hermes ]; then
    log_info "Twilio core MCP installed; the existing OpenClaw voice gateway is not registered in Hermes"
    return 0
fi

TWILIO_MCP_DIR="$NETCLAW_DIR/mcp-servers/twilio-voice-mcp"

if [ -f "$TWILIO_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Twilio Voice MCP dependencies (twilio, flask, mcp, pytz)..."
    netclaw_pip_install -r "$TWILIO_MCP_DIR/requirements.txt" || {
            log_warn "Twilio Voice MCP pip install failed"
            return 1
        }
    log_info "Twilio Voice MCP ready: $TWILIO_MCP_DIR/server.py"
    log_info "Webhook server: $TWILIO_MCP_DIR/webhook_server.py"
    log_info "Configure credentials later: ./scripts/twilio_install.sh"
else
    log_warn "Twilio Voice MCP requirements.txt not found at $TWILIO_MCP_DIR"
fi

echo ""
}

# ── Step 52: Unreal Engine 5.8 MCP (3D Network Topology Visualization) 
component_install_ue5() {
log_step "Configuring Unreal Engine 5.8 MCP..."
echo "  UE5.8+ built-in MCP server for enterprise-grade 3D network digital twin"
echo "  Lumen lighting, interface-level actors, live traffic/health/trap alerts,"
echo "  ping/traceroute animation, config panels, incident correlation, playback,"
echo "  and hierarchical zoom — all conversational, no new setup beyond 044"
echo ""

log_info "Unreal Engine 5.8 MCP is built into UE5.8+ — no local clone required"
log_info "To enable UE5 MCP:"
log_info "  1. Install Unreal Engine 5.8+ from https://unrealengine.com"
log_info "  2. Enable MCP plugin: Edit > Plugins > search 'Unreal MCP' > Enable"
log_info "  3. Restart UE5 Editor"
log_info "  4. Start MCP server: Console command 'ModelContextProtocol.StartServer'"
log_info "  5. Verify: curl -s -o /dev/null -w '%{http_code}\\n' http://127.0.0.1:8000/mcp"
log_info "     (expect 405 — the endpoint only accepts POST; that response code means the server is up)"
log_info ""
log_info "UE5 MCP URL: http://127.0.0.1:8000/mcp (local-only, loopback)"
log_info "Set UE5_MCP_URL in $RUNTIME_ENV to override default"
log_info "Skills: ue5-network-viz (interactive digital twin — see its SKILL.md for the full command reference)"

echo ""
}

# ── DefenseClaw Security Layer (Opt-In) ─────────────────────────
core_defenseclaw() {
echo ""
echo -e "${CYAN}Enterprise Security (DefenseClaw)${NC}"
echo "  DefenseClaw from Cisco AI Defense adds:"
echo "  - LLM guardrail proxy: OpenClaw model traffic inspected through an OpenClaw plugin"
echo "  - Component scanning (skills, MCPs, plugins) and tool-call inspection"
echo "  - Audit logging with optional SIEM export"
echo "  Installed from a pinned, checksum-verified release by scripts/defenseclaw-enable.sh,"
echo "  which checks its own prerequisites. OpenShell is opt-in (INSTALL_OPENSHELL=1)."
echo ""

read -rp "Enable DefenseClaw (recommended)? [y/N] " ENABLE_DEFENSECLAW
ENABLE_DEFENSECLAW="${ENABLE_DEFENSECLAW:-n}"

if [[ "$ENABLE_DEFENSECLAW" =~ ^[Yy] ]]; then
    log_step "Installing DefenseClaw security layer..."
    # Delegate to the reviewed enable script (spec 167): pinned DefenseClaw release,
    # checksum-verified installer, non-interactive init/guardrail, opt-in OpenShell.
    log_info "Installing DefenseClaw via scripts/defenseclaw-enable.sh (pinned, verified)..."
    if bash "$NETCLAW_DIR/scripts/defenseclaw-enable.sh"; then
        log_info "DefenseClaw enabled. Full guide: docs/DEFENSECLAW.md"
    else
        log_error "DefenseClaw enable did not complete; review the output above."
        log_warn "Rerun when ready: ./scripts/defenseclaw-enable.sh"
    fi
else
    log_info "Skipping DefenseClaw setup."
    log_info "NetClaw will run in hobby mode (no security layer)."

    # Update openclaw.json with security.mode = hobby
    # security.mode belongs in the DefenseClaw config, not the gateway config:
    # the gateway schema rejects a security.mode key and refuses the whole
    # file. bgp/federation/controls.py reads this same path.
    OPENCLAW_CONFIG="$HOME/.openclaw/config/openclaw.json"
    if [ -f "$OPENCLAW_CONFIG" ]; then
        python3 -c "
import json
import os
config_path = os.path.expanduser('$OPENCLAW_CONFIG')
try:
    with open(config_path) as f:
        config = json.load(f)
except:
    config = {}
if 'security' not in config:
    config['security'] = {}
config['security']['mode'] = 'hobby'
# Remove old netshell config if present
config.pop('netshell', None)
with open(config_path, 'w') as f:
    json.dump(config, f, indent=2)
" 2>/dev/null || true
    fi

    echo ""
    echo "  Enable later: ./scripts/defenseclaw-enable.sh"
fi

echo ""
}

# ── GNS3 MCP Server (spec 012, backfilled for catalog parity) ───
component_install_gns3() {
log_step "Installing GNS3 MCP Server..."
echo "  Built-in MCP server: mcp-servers/gns3-mcp-server/"
echo "  GNS3 network simulation — projects, nodes, links, templates, snapshots, packet capture (23 tools)"

GNS3_MCP_DIR="$MCP_DIR/gns3-mcp-server"

if [ -f "$GNS3_MCP_DIR/requirements.txt" ]; then
    log_info "Installing GNS3 MCP dependencies..."
    netclaw_pip_install -r "$GNS3_MCP_DIR/requirements.txt" || {
            log_warn "GNS3 MCP pip install failed — dependencies may need manual installation"
        }
    log_info "GNS3 MCP ready: $GNS3_MCP_DIR/gns3_mcp_server.py"
    log_info "Configure GNS3_URL / GNS3_USER / GNS3_PASSWORD in $RUNTIME_ENV"
else
    log_warn "GNS3 MCP requirements.txt not found at $GNS3_MCP_DIR"
fi

echo ""
}

# ── Cisco IQ remote MCP (spec 191, issue #346) ─
component_install_cisco_iq() {
log_step "Preparing Cisco IQ (official remote MCP)..."
echo "  Source: Cisco IQ remote MCP, Streamable HTTP (regions: emea, us, apjc)"
echo "  Read-only by NetClaw policy (discover, describe, query; mutate denied)"
echo "  Unattended agents: use a service-account-owned key with the minimum role and resource groups"

# Nothing to clone or pip install. The registration needs an explicit region and a
# credential, so it is written by the administrator script, never pre-seeded or guessed.
log_info "Remote HTTP MCP — no local install. Enable it with:"
echo "    printf '%s' \"\$CISCO_IQ_KEY\" | scripts/cisco-iq-enable.sh enable --region <emea|us|apjc> --account <account-id> --key-stdin"
echo "    scripts/cisco-iq-enable.sh diagnose    # then qualify before read. See docs/CISCO-IQ.md"
echo "  Guide: docs/CISCO-IQ.md"

echo ""
}

# ── NAVIGATOR change-control MCP (spec 204) ─
component_install_navigator() {
log_step "Preparing NAVIGATOR (external change-control MCP)..."
echo "  Source: navigator-mcp (PyPI, Apache-2.0), installed by its own installer on the device host"
echo "  Changes only after a person answers /pushok in a separate approval channel"

# Nothing to install here: NAVIGATOR keeps its own runtime, user services, credential store and
# settings. The registration needs those paths, so it is written by the administrator script.
log_info "External MCP — install and set it up with its own tools, then register it:"
echo "    curl -fsSL https://navigator.atomidea.com/install.sh -o navigator-install.sh   # read it first"
echo "    bash navigator-install.sh --version 0.4.1"
echo "    scripts/navigator-enable.sh enable            # OpenClaw runtime; Hermes: navigator-enable.sh hermes"
echo "    scripts/navigator-enable.sh diagnose --live"
echo "  Guide: docs/NAVIGATOR.md"

echo ""
}

# ── Holddown change firewall in front of junos-mcp (spec 234) ─
component_install_holddown() {
log_step "Preparing Holddown (change firewall in front of junos-mcp)..."
echo "  Source: holddown (PyPI, MIT), an MCP proxy between the agent and the Junos server"
echo "  Production routers: dry run first, approval by a person, commit confirmed, checks before the confirm"

# Nothing to install here: the policy, the topology and the approver key are the administrator's, and the
# entry it changes is the one the Junos component registers.
log_info "Optional. Install the Junos component, then Holddown, then put it in front:"
echo "    uv tool install holddown==0.48.0"
echo "    scripts/holddown-enable.sh enable            # without a policy, prints the command that makes one"
echo "    scripts/holddown-enable.sh diagnose --live"
echo "  Guide: docs/HOLDDOWN.md"

echo ""
}

# ── Proxmox VE: pinned rust-proxmoxmcp binary (spec 286) ─
component_install_proxmox() {
log_step "Preparing Proxmox VE (rust-proxmoxmcp)..."
echo "  Source: mechubsec/rustproxmoxmcp release, sha256-pinned and cosign-verified (Linux x86_64 only)"

# Binary only: units, tokens and credentials belong to scripts/proxmox-enable.sh, which the operator runs.
extbin_check_platform proxmox || return $?
extbin_upgrade proxmox || return $?  # first install and later pin bumps alike; prunes the old version after success

log_info "Installed $(extbin_current proxmox). Next: set the PROXMOX_* values in .env, then:"
echo "    ./scripts/proxmox-enable.sh enable"
echo "  Guide: docs/PROXMOX.md"

echo ""
}

# ── Elastic Agent Builder MCP (spec 212, issue #358) ─
component_install_elastic_agent_builder() {
log_step "Preparing Elastic Agent Builder (official remote MCP in Kibana)..."
echo "  Source: {KIBANA_URL}[/s/{space}]/api/agent_builder/mcp, Streamable HTTP, Authorization: ApiKey"
echo "  Needs Elastic 9.2+ (GA 9.3) or Serverless; read-only by NetClaw policy and a read-only key"

# Nothing to clone or install: the server is your own Kibana. The registration needs your
# Kibana URL, optional Space and a key, so it is written by the administrator script.
log_info "Remote HTTP MCP — no local install. Create a read-only API key (docs/ELASTIC.md), then:"
echo "    printf '%s' \"\$ELASTIC_KEY\" | scripts/elastic-enable.sh enable --kibana-url https://<kibana> [--space <id>] --key-stdin"
echo "    scripts/elastic-enable.sh diagnose --live    # also: policy-check, rotate, update, disable"
echo "  Guide: docs/ELASTIC.md"

echo ""
}

# ── DevNet Content Search MCP (spec 026, backfilled for catalog parity) ─
component_install_devnet_content_search() {
log_step "Configuring DevNet Content Search MCP..."
echo "  Source: Cisco DevNet remote MCP (https://devnet.cisco.com)"
echo "  Cisco API documentation search — Meraki, Catalyst Center (remote HTTP, no auth, 3 tools)"
log_info "Remote HTTP MCP — no local install, no credentials. Registered directly in config/openclaw.json."

echo ""
}

# ── Memory MCP Server (spec 033, backfilled for catalog parity) ─
component_install_halo() {
log_step "Installing Halo MCP Server (HaloPSA / HaloITSM)..."
echo "  Built-in MCP server: mcp-servers/halo-mcp/"
echo "  Change requests (gated confirm-before-submit) + asset/ticket context (18 tools, OAuth2 client-credentials)"

HALO_MCP_DIR="$MCP_DIR/halo-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/halo-mcp" ]; then
    HALO_MCP_DIR="$NETCLAW_DIR/mcp-servers/halo-mcp"
fi

if [ -f "$HALO_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Halo MCP dependencies (fastmcp, httpx, python-dotenv)..."
    netclaw_pip_install -r "$HALO_MCP_DIR/requirements.txt" || {
            log_warn "Halo MCP pip install failed — dependencies may need manual installation"
        }

    if [ -f "$HALO_MCP_DIR/.env.example" ] && [ ! -f "$HALO_MCP_DIR/.env" ]; then
        log_info "Halo MCP .env.example available — copy and configure:"
        echo "    cp $HALO_MCP_DIR/.env.example $HALO_MCP_DIR/.env"
    fi

    log_info "Halo MCP ready: $HALO_MCP_DIR/halo_mcp_server.py"
    log_info "Create an OAuth2 (client-credentials) API application in Halo: Configuration > Integrations > Halo API"
else
    log_warn "Halo MCP requirements.txt not found at $HALO_MCP_DIR"
fi

echo ""
}

component_install_memory_mcp() {
log_step "Installing Memory MCP Server..."
echo "  Built-in MCP server: mcp-servers/memory-mcp/"
echo "  Hybrid persistent memory — structured facts (SQLite), semantic search (ChromaDB), decision log (Python 3.11+)"

MEMORY_MCP_DIR="$MCP_DIR/memory-mcp"
MEMORY_DATA_DIR="$RUNTIME_HOME/memory"
mkdir -p "$MEMORY_DATA_DIR"

if [ -f "$MEMORY_MCP_DIR/pyproject.toml" ]; then
    log_info "Installing Memory MCP dependencies (mcp, fastmcp, chromadb, sentence-transformers, torch)..."
    log_warn "First install downloads the embedding model (~80MB) — this may take a moment."
    netclaw_pip_install -e "$MEMORY_MCP_DIR" || \
        log_warn "Memory MCP editable install failed"
    log_info "Memory MCP ready. Data directory: $MEMORY_DATA_DIR"
    log_info "Not pre-registered in config/openclaw.json (per its own design) — register with:"
    if [ "$RUNTIME" = "hermes" ]; then
        log_info "  hermes mcp add memory-mcp --command uvx --args '--from,netclaw-memory-mcp,memory-mcp-server' --env MEMORY_DATA_DIR=$MEMORY_DATA_DIR"
    else
        log_info "  openclaw mcp set memory-mcp '{\"command\":\"uvx\",\"args\":[\"--from\",\"netclaw-memory-mcp\",\"memory-mcp-server\"],\"env\":{\"MEMORY_DATA_DIR\":\"$MEMORY_DATA_DIR\"}}'"
    fi
else
    log_warn "Memory MCP pyproject.toml not found at $MEMORY_MCP_DIR"
fi

echo ""
}

# ── RAG Knowledge Base MCP (spec 062) ─────────────────────────────────
component_install_rag_mcp() {
log_step "Installing RAG Knowledge Base MCP Server..."
echo "  Built-in MCP server: mcp-servers/rag-mcp/"
echo "  Offline document knowledge base — hybrid retrieval, citations, opt-in snapshots (Python 3.10+)"

RAG_MCP_DIR="$MCP_DIR/rag-mcp"
RAG_DATA_DIR="$RUNTIME_HOME/rag"
mkdir -p "$RAG_DATA_DIR"

if [ -f "$RAG_MCP_DIR/pyproject.toml" ]; then
    log_info "Installing RAG MCP dependencies (fastmcp, chromadb, sentence-transformers, rank_bm25, pymupdf, office parsers)..."
    netclaw_pip_install -e "$RAG_MCP_DIR" || \
        log_warn "RAG MCP editable install failed"

    log_warn "Pre-downloading embedding + reranker models (~250MB, one time) — the system is fully offline afterwards."
    python3 - << 'PYEOF' 2>/dev/null || log_warn "Model pre-download failed — models will be fetched on first use (requires network once)."
from sentence_transformers import SentenceTransformer, CrossEncoder
import os
SentenceTransformer(os.environ.get("RAG_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5"))
CrossEncoder(os.environ.get("RAG_RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"))
print("models cached")
PYEOF

    if ! command -v soffice > /dev/null 2>&1 && ! command -v libreoffice > /dev/null 2>&1; then
        echo ""
        log_info "Optional: legacy office formats (DOC/XLS/PPT/VSD) need LibreOffice headless."
        read -p "  Install LibreOffice for legacy document support? [y/N] " RAG_LIBRE < /dev/tty || RAG_LIBRE="n"
        if [ "$RAG_LIBRE" = "y" ] || [ "$RAG_LIBRE" = "Y" ]; then
            sudo apt-get install -y libreoffice 2>/dev/null || log_warn "LibreOffice install failed — legacy formats will report CONVERTER_UNAVAILABLE."
        else
            log_info "Skipped. Modern formats (PDF/MD/HTML/TXT/DOCX/XLSX/PPTX/VSDX) work without it."
        fi
    fi

    log_info "RAG Knowledge Base ready. Data directory: $RAG_DATA_DIR"
    log_info "Registered as 'rag-mcp' in config/openclaw.json (default-on component)."
else
    log_warn "RAG MCP pyproject.toml not found at $RAG_MCP_DIR"
fi

echo ""
}

# ── Ollama Domain Experts MCP (spec 037, backfilled for catalog parity) ─
component_install_ollama() {
log_step "Installing Ollama Domain Experts MCP Server..."
echo "  Built-in MCP server: mcp-servers/ollama-mcp/"
echo "  Delegates structured, domain-specific tasks to local Ollama models on your own GPU (10 tools)"

if command -v ollama &> /dev/null; then
    log_info "Ollama found: $(ollama --version 2>/dev/null || echo 'version unknown')"
else
    log_warn "Ollama not found — install from https://ollama.com before using this component"
fi

OLLAMA_MCP_DIR="$MCP_DIR/ollama-mcp"
if [ -f "$OLLAMA_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Ollama MCP dependencies..."
    netclaw_pip_install -r "$OLLAMA_MCP_DIR/requirements.txt" || \
        log_warn "Ollama MCP pip install failed — dependencies may need manual installation"
    log_info "Ollama MCP ready: $OLLAMA_MCP_DIR"
else
    log_warn "Ollama MCP requirements.txt not found at $OLLAMA_MCP_DIR"
fi

echo ""
}

# ── Telemetry Receivers: SNMP trap, syslog, IPFIX/NetFlow (spec 010, backfilled) ─
component_install_telemetry_receivers() {
log_step "Installing Telemetry Receivers (SNMP trap, syslog, IPFIX/NetFlow)..."
echo "  Built-in MCP servers: mcp-servers/snmptrap-mcp/, syslog-mcp/, ipfix-mcp/"
echo "  Real-time UDP telemetry ingestion for event correlation and alerting (3 servers)"

for pair in "SNMP trap:snmptrap-mcp" "Syslog:syslog-mcp" "IPFIX/NetFlow:ipfix-mcp"; do
    name="${pair%%:*}"
    dir_name="${pair##*:}"
    receiver_dir="$MCP_DIR/$dir_name"
    if [ -f "$receiver_dir/requirements.txt" ]; then
        log_info "Installing $name receiver dependencies..."
        netclaw_pip_install -r "$receiver_dir/requirements.txt" || \
            log_warn "$name receiver pip install failed — dependencies may need manual installation"
    else
        log_warn "$name receiver requirements.txt not found at $receiver_dir"
    fi
done

log_info "Receiver dependency installation attempted — verify each startup and audit persistence counters"

echo ""
}

# ── Nautobot Golden Config MCP (spec 028, backfilled for catalog parity) ─
component_install_nautobot_golden_config() {
log_step "Installing Nautobot Golden Config MCP Server..."
echo "  Built-in MCP server: mcp-servers/nautobot-golden-config-mcp/"
echo "  Golden-config compliance job runner for Nautobot"

GOLDEN_CONFIG_MCP_DIR="$MCP_DIR/nautobot-golden-config-mcp"
if [ -f "$GOLDEN_CONFIG_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Nautobot Golden Config MCP dependencies..."
    netclaw_pip_install -r "$GOLDEN_CONFIG_MCP_DIR/requirements.txt" || \
        log_warn "Nautobot Golden Config MCP pip install failed — dependencies may need manual installation"
    log_info "Nautobot Golden Config MCP ready: $GOLDEN_CONFIG_MCP_DIR"
else
    log_warn "Nautobot Golden Config MCP requirements.txt not found at $GOLDEN_CONFIG_MCP_DIR"
fi

echo ""
}

# ── Nautobot Routing MCP (spec 030, backfilled for catalog parity) ─
component_install_nautobot_routing() {
log_step "Installing Nautobot Routing MCP Server..."
echo "  Built-in MCP server: mcp-servers/nautobot-routing-mcp/"
echo "  BGP/routing data queries against Nautobot"

ROUTING_MCP_DIR="$MCP_DIR/nautobot-routing-mcp"
if [ -f "$ROUTING_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Nautobot Routing MCP dependencies..."
    netclaw_pip_install -r "$ROUTING_MCP_DIR/requirements.txt" || \
        log_warn "Nautobot Routing MCP pip install failed — dependencies may need manual installation"
    log_info "Nautobot Routing MCP ready: $ROUTING_MCP_DIR"
else
    log_warn "Nautobot Routing MCP requirements.txt not found at $ROUTING_MCP_DIR"
fi

echo ""
}

# ── Three.js Network Viz + optional Sketchfab MCP (spec 046, backfilled) ─
component_install_threejs_viz() {
log_step "Configuring Three.js Network Visualization..."
echo "  Browser-based 3D network topology visualization — no desktop app, no GPU, no server required"
echo "  Three.js r147 already vendored in workspace/skills/threejs-network-viz/vendor/three/"

log_info "threejs-network-viz works with zero setup beyond NetClaw itself."

read -r -p "Enable optional real-3D-model stencil mode (Sketchfab, CC0-licensed only)? [y/N] " enable_sketchfab
if [[ "$enable_sketchfab" =~ ^[Yy]$ ]]; then
    SKETCHFAB_MCP_DIR="$MCP_DIR/sketchfab-mcp-server"
    clone_or_pull "$SKETCHFAB_MCP_DIR" "https://github.com/gregkop/sketchfab-mcp-server.git"

    SKETCHFAB_PATCH="$NETCLAW_DIR/scripts/patches/sketchfab-mcp-license-fix.patch"
    if ! git -C "$SKETCHFAB_MCP_DIR" apply --reverse --check "$SKETCHFAB_PATCH" 2>/dev/null; then
        log_info "Applying license-field fix to Sketchfab MCP server..."
        git -C "$SKETCHFAB_MCP_DIR" apply "$SKETCHFAB_PATCH" || \
            log_warn "Could not apply Sketchfab license-field patch — real-stencil mode's CC0 verification will not work until this is applied manually"
    else
        log_info "Sketchfab MCP license-field fix already applied"
    fi

    log_info "Building Sketchfab MCP server..."
    cd "$SKETCHFAB_MCP_DIR"
    npm install 2>/dev/null || log_warn "npm install failed for Sketchfab MCP"
    npm run build 2>/dev/null || log_warn "npm run build failed for Sketchfab MCP"
    cd "$NETCLAW_DIR"

    echo ""
    echo "  Configure credentials in $RUNTIME_ENV:"
    echo "    SKETCHFAB_API_KEY=your_sketchfab_api_token   # https://sketchfab.com/settings/password"
    echo "    SKETCHFAB_USERNAME=your_sketchfab_username   # reference/attribution only"
else
    log_info "Skipping Sketchfab MCP — threejs-network-viz still works fully with procedural shapes."
fi

echo ""
}

# ── ComfyUI Topology Visualization: AI-generated stylized stills (spec 120) ──
component_install_comfyui_viz() {
log_step "Configuring ComfyUI Topology Visualization..."
echo "  Source: https://github.com/shawnrushefsky/comfyui-mcp"
echo "  Turns a network topology into one stylized AI-generated still image via your own"
echo "  already-running ComfyUI instance. Requires ComfyUI to be installed and running"
echo "  separately — this does not install or manage ComfyUI itself."
echo "  Also installs the two NetClaw-authored MCP servers (topology-diagram-mcp,"
echo "  image-style-mcp) spec 121's federated pipeline uses — Border's fallback tier is"
echo "  the comfyui-mcp path above; the federated tier additionally requires a live"
echo "  johns-risk/viz federation member (see specs/121-federated-topology-viz/quickstart.md)."

read -r -p "Enable ComfyUI Topology Visualization? [y/N] " enable_comfyui_viz
if [[ "$enable_comfyui_viz" =~ ^[Yy]$ ]]; then
    COMFYUI_MCP_DIR="$MCP_DIR/comfyui-mcp"
    clone_or_pull "$COMFYUI_MCP_DIR" "https://github.com/shawnrushefsky/comfyui-mcp.git"

    log_info "Building ComfyUI MCP server..."
    cd "$COMFYUI_MCP_DIR"
    npm install 2>/dev/null || log_warn "npm install failed for ComfyUI MCP"
    npm run build 2>/dev/null || log_warn "npm run build failed for ComfyUI MCP"
    cd "$NETCLAW_DIR"

    log_info "Installing topology-diagram-mcp and image-style-mcp dependencies (spec 121)..."
    netclaw_pip_install -r "$MCP_DIR/topology-diagram-mcp/requirements.txt" 2>/dev/null \
        || log_warn "pip install failed for topology-diagram-mcp"
    netclaw_pip_install -r "$MCP_DIR/image-style-mcp/requirements.txt" 2>/dev/null \
        || log_warn "pip install failed for image-style-mcp"

    if command -v openclaw &> /dev/null; then
        openclaw mcp set topology-diagram-mcp "{\"command\":\"python3\",\"args\":[\"-u\",\"mcp-servers/topology-diagram-mcp/server.py\"],\"cwd\":\"$NETCLAW_DIR\"}" 2>/dev/null \
            || log_warn "openclaw mcp set failed for topology-diagram-mcp"
        openclaw mcp set image-style-mcp "{\"command\":\"python3\",\"args\":[\"-u\",\"mcp-servers/image-style-mcp/server.py\"],\"cwd\":\"$NETCLAW_DIR\",\"env\":{\"COMFYUI_URL\":\"\${COMFYUI_URL}\"}}" 2>/dev/null \
            || log_warn "openclaw mcp set failed for image-style-mcp"
    fi

    echo ""
    echo "  Configure in $RUNTIME_ENV:"
    echo "    COMFYUI_URL=http://127.0.0.1:8000   # your own ComfyUI instance's endpoint"
    echo ""
    echo "  If NetClaw cannot reach that URL (common when ComfyUI runs on a separate Windows"
    echo "  host from a WSL2 NetClaw install), see specs/120-comfyui-topology-viz/quickstart.md"
    echo "  for the WSL2 mirrored-networking check and the --listen fallback."
    echo ""
    echo "  For the federated (spec 121) path: grant johns-risk/viz the two new tool"
    echo "  capabilities and confirm it's live — see"
    echo "  specs/121-federated-topology-viz/quickstart.md. Without this the skill still"
    echo "  works via the comfyui-mcp fallback path above."
else
    log_info "Skipping ComfyUI Topology Visualization — install it later with this same prompt."
fi

echo ""
}

# ── World Labs Marble: fantastical topology viz (spec 122) ───────
component_install_worldlabs_marble() {
log_step "Configuring World Labs Fantastical Topology Visualization..."
echo "  Source: mcp-servers/worldlabs-marble-mcp (NetClaw-authored, spec 122)"
echo "  Free themed preview (no cost, no credential needed) plus, after explicit"
echo "  confirmation, an image-conditioned explorable 3D world generated via the World"
echo "  Labs Marble API — decorative/companion only, never a substitute for the accurate"
echo "  topology diagram it is derived from (reuses topology-diagram-mcp unmodified)."
echo "  The generate step spends real World Labs credits (~5 minutes per world) and"
echo "  requires a funded account: https://platform.worldlabs.ai/billing"

read -r -p "Enable World Labs Fantastical Topology Visualization? [y/N] " enable_worldlabs_marble
if [[ "$enable_worldlabs_marble" =~ ^[Yy]$ ]]; then
    WORLDLABS_MARBLE_MCP_DIR="$MCP_DIR/worldlabs-marble-mcp"

    if [ -d "$WORLDLABS_MARBLE_MCP_DIR" ]; then
        netclaw_pip_install -r "$WORLDLABS_MARBLE_MCP_DIR/requirements.txt" 2>/dev/null || \
            log_warn "World Labs Marble MCP dependency install failed (mcp, httpx)"
        log_info "World Labs Marble MCP prepared: $WORLDLABS_MARBLE_MCP_DIR"
    else
        log_warn "World Labs Marble MCP directory missing: $WORLDLABS_MARBLE_MCP_DIR"
    fi

    if command -v openclaw &> /dev/null; then
        openclaw mcp set worldlabs-marble-mcp "{\"command\":\"python3\",\"args\":[\"-u\",\"mcp-servers/worldlabs-marble-mcp/server.py\"],\"cwd\":\"$NETCLAW_DIR\",\"env\":{\"WLT_API_KEY\":\"\${WLT_API_KEY}\"}}" 2>/dev/null \
            || log_warn "openclaw mcp set failed for worldlabs-marble-mcp"
    fi

    echo ""
    echo "  Configure in $RUNTIME_ENV:"
    echo "    WLT_API_KEY=your_worldlabs_api_key   # https://platform.worldlabs.ai/api-keys"
    echo ""
    echo "  Only needed for the generate step — the free preview mode needs no credential."
    echo "  See specs/122-worldlabs-topology-viz/quickstart.md."
    echo ""
else
    log_info "Skipping World Labs Fantastical Topology Visualization — install it later with this same prompt."
fi

echo ""
}

# ── Chrome DevTools MCP: headless + Watch Mode (spec 048) ───────
component_install_chrome_devtools() {
log_step "Configuring Chrome DevTools MCP (headless + Watch Mode)..."
echo "  Source: https://github.com/ChromeDevTools/chrome-devtools-mcp"
echo "  Browser automation/inspection — visualization QA, controller GUI gap-fill,"
echo "  API discovery, and Watch Mode (a real, visible browser you can watch work)."
echo "  Auth: none — one-time manual sign-in into a persistent Chrome profile."

CHROME_DEVTOOLS_CACHE_DIR="$HOME/.cache/chrome-devtools-mcp/browsers"
CHROME_DEVTOOLS_EXECUTABLE=""

for candidate in google-chrome google-chrome-stable chromium chromium-browser; do
    if command -v "$candidate" &> /dev/null; then
        CHROME_DEVTOOLS_EXECUTABLE="$(command -v "$candidate")"
        log_info "Found system browser: $CHROME_DEVTOOLS_EXECUTABLE"
        break
    fi
done

if [ -z "$CHROME_DEVTOOLS_EXECUTABLE" ] && [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
    CHROME_DEVTOOLS_EXECUTABLE="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    log_info "Found system browser: $CHROME_DEVTOOLS_EXECUTABLE"
fi

if [ -z "$CHROME_DEVTOOLS_EXECUTABLE" ] && command -v npx &> /dev/null; then
    log_warn "No system Chrome/Chromium found. Provisioning a pinned build via @puppeteer/browsers (no sudo, cross-platform)..."
    mkdir -p "$CHROME_DEVTOOLS_CACHE_DIR"
    install_output="$(npx -y @puppeteer/browsers install chrome@stable --path "$CHROME_DEVTOOLS_CACHE_DIR" 2>&1 | tail -1)"
    CHROME_DEVTOOLS_EXECUTABLE="$(echo "$install_output" | awk '{print $2}')"
    if [ -n "$CHROME_DEVTOOLS_EXECUTABLE" ] && [ -x "$CHROME_DEVTOOLS_EXECUTABLE" ]; then
        log_info "Provisioned: $CHROME_DEVTOOLS_EXECUTABLE"
    else
        log_warn "Automatic provisioning did not return a usable path — chrome-devtools-mcp may still auto-download its own copy on first use"
        CHROME_DEVTOOLS_EXECUTABLE=""
    fi
elif [ -z "$CHROME_DEVTOOLS_EXECUTABLE" ]; then
    log_warn "npx not found — cannot provision a browser automatically. Install Node.js 18+ first."
fi

if [ -n "$CHROME_DEVTOOLS_EXECUTABLE" ]; then
    HEADLESS_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=true\",\"--executablePath=$CHROME_DEVTOOLS_EXECUTABLE\"]"
    VISIBLE_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=false\",\"--executablePath=$CHROME_DEVTOOLS_EXECUTABLE\"]"
else
    HEADLESS_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=true\"]"
    VISIBLE_ARGS="[\"-y\",\"chrome-devtools-mcp@latest\",\"--headless=false\"]"
fi

if [ "$RUNTIME" = "hermes" ]; then
    if command -v hermes &> /dev/null; then
        hermes mcp add chrome-devtools-mcp --command npx >/dev/null 2>&1 \
            && log_info "Added chrome-devtools-mcp to Hermes (edit args in $RUNTIME_CONFIG)" \
            || log_warn "Could not add chrome-devtools-mcp — add it manually: hermes mcp add chrome-devtools-mcp --command npx"
        log_info "Set its args in $RUNTIME_CONFIG under mcp_servers.chrome-devtools-mcp:"
        log_info "  args: [\"-y\", \"chrome-devtools-mcp@latest\", \"--headless=true\"]"
    else
        log_info "hermes CLI not found — add chrome-devtools-mcp later: hermes mcp add chrome-devtools-mcp --command npx"
    fi
elif command -v openclaw &> /dev/null; then
    openclaw mcp set chrome-devtools-mcp "{\"command\":\"npx\",\"args\":${HEADLESS_ARGS}}" >/dev/null 2>&1 \
        && log_info "Registered chrome-devtools-mcp (headless)" \
        || log_warn "Could not register chrome-devtools-mcp — register manually (see mcp-servers/chrome-devtools-mcp/README.md)"
    openclaw mcp set chrome-devtools-mcp-visible "{\"command\":\"npx\",\"args\":${VISIBLE_ARGS}}" >/dev/null 2>&1 \
        && log_info "Registered chrome-devtools-mcp-visible (Watch Mode)" \
        || log_warn "Could not register chrome-devtools-mcp-visible — register manually"
    openclaw mcp reload >/dev/null 2>&1 || true
else
    log_info "openclaw CLI not found — add both registrations from config/openclaw.json once OpenClaw is installed."
fi

log_info "Sign in once per target site: npx chrome-devtools-mcp@latest --headless=false${CHROME_DEVTOOLS_EXECUTABLE:+ --executablePath=\"$CHROME_DEVTOOLS_EXECUTABLE\"}"
log_info "Or ask NetClaw to \"watch\" a task — see workspace/skills/browser-gui-inspect/SKILL.md (Watch Mode)"
log_info "Standalone setup/repair tool also available: ./scripts/chrome-devtools-enable.sh"

echo ""
}

# ── Computer Use: full-desktop automation via OpenClaw ClawHub skill (spec 050) ─
component_install_computer_use() {
log_step "Configuring Computer Use (full-desktop automation)..."
echo "  Source: OpenClaw ClawHub skill \"computer-use\""
echo "  Full desktop automation for API-less/browser-less targets — Xvfb + XFCE"
echo "  virtual desktop, xdotool input automation, 17 actions, VNC/noVNC Watch Mode."
echo "  Auth: none — no credentials, no environment variables required."

COMPUTER_USE_PACKAGES="xvfb xfce4 xfce4-terminal xdotool scrot imagemagick dbus-x11 x11vnc novnc websockify"

_detect_pkg_mgr
case "$PKG_MGR" in
    apt)
        log_info "Installing virtual desktop packages via apt (this may take a few minutes)..."
        sudo apt-get update -qq 2>/dev/null
        sudo apt-get install -y $COMPUTER_USE_PACKAGES 2>/dev/null || \
            log_warn "Some packages failed to install via apt-get — check output above"
        ;;
    dnf|yum)
        log_info "Installing virtual desktop packages via $PKG_MGR..."
        sudo "$PKG_MGR" install -y $COMPUTER_USE_PACKAGES 2>/dev/null || \
            log_warn "Some packages failed to install via $PKG_MGR — check output above"
        ;;
    pacman)
        log_info "Installing virtual desktop packages via pacman..."
        sudo pacman -S --noconfirm $COMPUTER_USE_PACKAGES 2>/dev/null || \
            log_warn "Some packages failed to install via pacman — check output above"
        ;;
    *)
        log_warn "Computer Use targets headless Linux servers (apt/dnf/pacman) — no supported package manager found for the virtual desktop packages on this host."
        log_warn "This component provisions a virtual X11 desktop (Xvfb/XFCE); it has no macOS equivalent (Homebrew) since macOS already has a native desktop."
        log_warn "Skipping system package installation. The ClawHub skill install below may still be attempted, but will not function without the virtual desktop packages."
        ;;
esac

COMPUTER_USE_SKILL_DIR=""
if [ "$RUNTIME" = "hermes" ]; then
    log_info "Installing the computer-use skill for Hermes..."
    if command -v hermes &> /dev/null && hermes skills install computer-use 2>&1 | tail -5; then
        log_info "computer-use skill installed"
        [ -d "$RUNTIME_SKILLS/computer-use" ] && COMPUTER_USE_SKILL_DIR="$RUNTIME_SKILLS/computer-use"
        if [ -n "$COMPUTER_USE_SKILL_DIR" ] && [ -d "$COMPUTER_USE_SKILL_DIR/scripts" ]; then
            chmod +x "$COMPUTER_USE_SKILL_DIR"/scripts/*.sh 2>/dev/null || true
        fi
    else
        log_warn "Could not install computer-use via Hermes — try manually: hermes skills install computer-use"
    fi
elif command -v openclaw &> /dev/null; then
    log_info "Installing the computer-use skill from ClawHub..."
    if openclaw skills install --global computer-use 2>&1 | tail -5; then
        log_info "computer-use skill installed"
        for candidate in "$HOME/.openclaw/skills/computer-use" "$NETCLAW_DIR/.openclaw/skills/computer-use"; do
            [ -d "$candidate" ] && COMPUTER_USE_SKILL_DIR="$candidate" && break
        done
        # openclaw skills install writes the action scripts as non-executable
        # (0644) -- confirmed live: every action script fails with "Permission
        # denied" until fixed, since desktop-gui-inspect invokes them directly.
        if [ -n "$COMPUTER_USE_SKILL_DIR" ] && [ -d "$COMPUTER_USE_SKILL_DIR/scripts" ]; then
            chmod +x "$COMPUTER_USE_SKILL_DIR"/scripts/*.sh
            log_info "Made computer-use action scripts executable"
        fi
    else
        log_warn "Could not install the computer-use skill automatically — try manually: openclaw skills install --global computer-use"
    fi
else
    log_warn "openclaw CLI not found — install the skill manually once OpenClaw is set up: openclaw skills install --global computer-use"
fi

# The skill only ships its action scripts (click.sh, screenshot.sh, ...) --
# the virtual desktop itself (Xvfb/XFCE/x11vnc/noVNC, as systemd services)
# is provisioned by the skill's own setup-vnc.sh, which does NOT run
# automatically as part of "skills install". Run it now so this component
# is actually usable, not just downloaded.
if [ -n "$COMPUTER_USE_SKILL_DIR" ] && [ -f "$COMPUTER_USE_SKILL_DIR/scripts/setup-vnc.sh" ]; then
    log_info "Running the skill's own setup-vnc.sh to provision the virtual desktop (systemd services)..."
    bash "$COMPUTER_USE_SKILL_DIR/scripts/setup-vnc.sh" || \
        log_warn "setup-vnc.sh reported an issue — check output above. The virtual desktop may not be fully running."

    # setup-vnc.sh's own generated x11vnc/novnc systemd units listen on all
    # interfaces by default (verified live: x11vnc has no -localhost flag,
    # and the novnc unit's --listen has no bind address) -- a real exposure
    # of full desktop control to the network, not a hypothetical one. Patch
    # the generated units (not the skill's own source) to enforce loopback,
    # matching the skill's own documented "SSH tunnel then connect" access
    # pattern, which this doesn't change -- it just makes it mandatory.
    log_step "Hardening the live-viewing service to loopback-only (FR-004)..."
    if [ -f /etc/systemd/system/x11vnc.service ] && ! grep -q -- "-localhost" /etc/systemd/system/x11vnc.service; then
        sudo sed -i 's/-noclipboard$/-noclipboard -localhost/' /etc/systemd/system/x11vnc.service
        log_info "Patched x11vnc.service: added -localhost"
    fi
    if [ -f /etc/systemd/system/novnc.service ]; then
        # Debian/Ubuntu's novnc package ships launch.sh, not the novnc_proxy
        # wrapper the skill's script assumes -- confirmed missing live on
        # this host. Repoint ExecStart at the real binary and bind loopback.
        sudo sed -i \
            -e 's|ExecStart=.*novnc_proxy.*|ExecStart=/usr/share/novnc/utils/launch.sh --vnc localhost:5900 --listen 127.0.0.1:6080 --web /usr/share/novnc|' \
            -e 's/--listen 6080\b/--listen 127.0.0.1:6080/' \
            /etc/systemd/system/novnc.service
        log_info "Patched novnc.service: loopback-only listen address (and corrected the proxy script path if it was missing)"
    fi
    sudo systemctl daemon-reload
    sudo systemctl restart x11vnc.service novnc.service 2>/dev/null || true
    sleep 2
fi

log_step "Verifying the live-viewing service is not exposed to the network..."
if command -v ss &> /dev/null; then
    EXPOSED_PORTS="$( { sudo ss -tlnp 2>/dev/null || ss -tlnp 2>/dev/null; } | awk '$4 !~ /^(127\.0\.0\.1|\[::1\]|localhost)/ && ($4 ~ /:5900$/ || $4 ~ /:6080$/) {print $4}')"
    if [ -n "$EXPOSED_PORTS" ]; then
        log_error "Live-viewing service is reachable on a non-loopback address: $EXPOSED_PORTS"
        log_error "This exposes full desktop control to your network. Do not proceed without fixing this — see workspace/skills/desktop-gui-inspect/SKILL.md."
    else
        log_info "Confirmed loopback-only: no non-loopback VNC/noVNC listener detected (checked ports 5900, 6080)."
    fi
else
    log_warn "\`ss\` not found — could not verify the live-viewing service's bind address automatically. Check manually before relying on this component (see FR-004 in specs/050-computer-use-desktop/)."
fi

log_info "Watch or take over live: connect a VNC client, or open noVNC in a browser (typically http://localhost:6080)"
log_info "Remote viewing: tunnel first — ssh -L 6080:localhost:6080 <this-host> — never expose the port directly"
log_info "Skill: desktop-gui-inspect (see its SKILL.md for the full workflow reference)"

echo ""
}


component_install_claw_certs() {
log_step "Installing Claw Certification (N2N channel security, feature 060)..."
# TLS credentials + risk CA + optional ACME domain identity + auto-rotation.
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
local cert_python runtime_root="${NETCLAW_RUNTIME_ROOT:-${RUNTIME_HOME:-$HOME/.openclaw}/python-runtimes}"
netclaw_pip_install 'cryptography>=46,<47' || return 1
if [ -f "$runtime_root/records/${NETCLAW_INSTALL_COMPONENT:-claw-certs}" ]; then
    read -r cert_python < "$runtime_root/records/${NETCLAW_INSTALL_COMPONENT:-claw-certs}"
else
    cert_python="$(_netclaw_resolve_py)" || return 1
fi

# Fetch the lego ACME client (only strictly needed for the domain-verified path,
# but install it now so `--domain` works later without a second step).
bash "$REPO_ROOT/scripts/lib/fetch-lego.sh" || log_warn "lego fetch skipped — pinned model still works; re-run for domain-verified"

# Generate this claw's pinned-model credential + (on a Border) the risk CA now,
# so a fresh claw comes up certificate-capable with no extra steps.
if ! "$cert_python" - "$REPO_ROOT" <<'PY'
import sys, os
sys.path.insert(0, os.path.join(sys.argv[1], "mcp-servers", "protocol-mcp"))
from bgp.federation import certs
from bgp.federation.manager import FederationManager
from bgp.federation.risk import RiskManager
m = FederationManager()
kd = certs.keys_dir()
if not (kd / "host" / "host.crt").exists():
    cp, kp = certs.create_self_signed("netclaw-claw")
    (kd / "host" / "host.crt").write_text(cp)
    certs._write_secret(kd / "host" / "host.key", kp)
rm = RiskManager(m)
if rm.is_border():
    rm.ensure_risk_ca(); rm.hub_credential()
m.close()
print("claw credential + (border) risk CA ready under ~/.openclaw/n2n/keys/")
PY
then
    log_error "Claw credential generation failed — certification was not installed."
    return 1
fi

log_info "Claw Certification installed."
log_info "Enable secured federation: set N2N_CERT_MODE=on (or 'enforce') in ~/.openclaw/.env"
log_info "Domain-verified identity (optional): scripts/patch-claw-certs.sh --domain <name> --dns-provider <id>"
log_info "Existing claws upgrade in one command: scripts/patch-claw-certs.sh"
echo ""
}

component_install_multivendor_cli() {
log_step "Installing Multivendor CLI Driver (Nornir/NAPALM/Netmiko)..."
echo "  Reaches ~90 platform families no other NetClaw server can: MikroTik, VyOS,"
echo "  SONiC, Nokia SR Linux, Extreme, Huawei, Dell, Ubiquiti EdgeOS."
echo "  Read-only by default. Cisco/Juniper stay with pyATS/junos-mcp."

MV_DIR="$NETCLAW_DIR/mcp-servers/multivendor-cli-mcp"
MV_VENV="$MV_DIR/.venv"

# DEDICATED virtualenv, not the shared environment (spec 076 FR-030a).
# napalm/netmiko resolve cryptography 49.x while the system carries 46.x, which
# NCFED uses for X.509 issuance (spec 060). Installing these shared would move
# cryptography three major versions under the certificate stack.
#
CRYPTO_BEFORE=$(/usr/bin/python3 -c 'import importlib.metadata as m; print(m.version("cryptography"))' 2>/dev/null || echo "none")

netclaw_component_venv "$MV_VENV" || return 1
MV_VENV="$NETCLAW_COMPONENT_VENV"
log_info "Installing dependencies into the dedicated virtualenv at $MV_VENV..."
NETCLAW_VENV="$MV_VENV" netclaw_pip_install -r "$MV_DIR/requirements.txt" || return 1

# FR-030c: the system cryptography must be untouched, or NCFED certificate
# handling breaks rather than this server.
CRYPTO_AFTER=$(/usr/bin/python3 -c 'import importlib.metadata as m; print(m.version("cryptography"))' 2>/dev/null || echo "none")
if [ "$CRYPTO_BEFORE" != "$CRYPTO_AFTER" ]; then
    log_warn "System cryptography changed ($CRYPTO_BEFORE -> $CRYPTO_AFTER)!"
    log_warn "NCFED X.509 issuance depends on it. Investigate before using the federation."
else
    log_info "System cryptography unchanged ($CRYPTO_AFTER) — NCFED stack safe"
fi

if "$MV_VENV/bin/python" -c "import nornir, napalm, netmiko, jdiff" 2>/dev/null; then
    log_info "Multivendor CLI Driver ready (read-only; set MULTIVENDOR_WRITE_ENABLED=true to allow writes)"
else
    log_error "Multivendor CLI Driver imports failed — check $MV_VENV"
    return 1
fi
}

# ── Cisco PSIRT Advisory MCP (spec 078 / roadmap R2) ────────────
component_install_cisco_psirt() {
log_step "Installing Cisco PSIRT Advisory MCP Server..."
echo "  Answers whether a running Cisco version is affected by a published advisory."
echo "  Covers IOS, IOS-XE, NX-OS, ASA, FTD, FMC and ACI. Read-only, never touches a device."

PSIRT_DIR="$NETCLAW_DIR/mcp-servers/cisco-psirt-mcp"

if [ ! -f "$PSIRT_DIR/requirements.txt" ]; then
    log_warn "$PSIRT_DIR not found — skipping Cisco PSIRT MCP."
    return 0
fi

# Shared environment, unlike the multivendor driver: this needs only mcp + httpx,
# both already present for eleven other servers, so a dedicated venv would buy
# isolation from nothing. netclaw_pip_install, never bare pip — on a split
# toolchain pip3 can target a different interpreter's site-packages than python3
# (spec 077 FR-003).
log_info "Installing dependencies (mcp, httpx — bounded pins)..."
netclaw_pip_install -q -r "$PSIRT_DIR/requirements.txt" || \
    log_warn "Cisco PSIRT dependency install failed"

if "$(cat "$NETCLAW_RUNTIME_ROOT/records/cisco-psirt")" -c "import httpx, fastmcp" 2>/dev/null; then
    log_info "Cisco PSIRT MCP ready (6 tools, read-only)"
else
    log_warn "Cisco PSIRT MCP installed but imports failed"
fi

# Credentials are required at runtime, not install time — the server starts and
# reports the missing variable by name rather than failing opaquely.
if [ -z "${CISCO_CLIENT_ID:-}" ] || [ -z "${CISCO_CLIENT_SECRET:-}" ]; then
    log_info "Set CISCO_CLIENT_ID and CISCO_CLIENT_SECRET in .env to enable it."
    log_info "  Register a Service application (Client Credentials grant) at"
    log_info "  apiconsole.cisco.com and select 'Cisco PSIRT openVuln API'."
fi

echo ""
}

component_install_greynoise_community() {
    log_step "Installing GreyNoise Community MCP..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/greynoise-community-mcp/requirements.txt"
}

# ── SolarWinds Orion read-only MCP (spec 229) ─────────────
component_install_solarwinds() {
    log_step "Installing the SolarWinds Orion MCP (read-only)..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/solarwinds-mcp/requirements.txt" || return 1
    log_info "Use a dedicated read-only Orion account. SWIS ships a self-signed certificate:"
    log_info "  export it to a PEM file and set SOLARWINDS_CA_BUNDLE to its path."
    log_info "Check access with: python3 mcp-servers/solarwinds-mcp/probe.py"
}

# ── NetScaler ADC MCP proxy (spec 218, issue #399) ─────────────
component_install_netscaler() {
    log_step "Installing the NetScaler ADC MCP proxy (read-only by default)..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/netscaler-mcp/requirements.txt" || return 1
    log_info "The official NetScaler MCP server (Tech Preview, pinned digest) runs as your own container."
    log_info "  scripts/netscaler-mcp.sh policy      # read-only NITRO account (never nsroot)"
    log_info "  scripts/netscaler-mcp.sh set-secret NETSCALER_NITRO_PASSWORD"
    log_info "  scripts/netscaler-mcp.sh tls-init && scripts/netscaler-mcp.sh up"
    log_info "See docs/NETSCALER.md. Writes stay refused unless NETSCALER_ALLOW_WRITES=true and every change gate passes."
}

# ── SonicWall NSM MCP (spec 219) ───────────────────────────────
component_install_sonicwall() {
log_step "Installing SonicWall NSM MCP (read-only, compact tool profile)..."
echo "  Source: https://github.com/GTalksTech/sonicwall-mcp (MIT), reviewed commit pinned in config/fastmcp-external-patches.json"
echo "  SonicWall NSM SaaS: fleet posture, per-site live reads, change history, analytics, host search"
echo "  6 tools (compact profile over 46 reads). No write tools; non-GET refused before any I/O."

SONICWALL_MCP_DIR="$MCP_DIR/sonicwall-mcp"
clone_or_pull "$SONICWALL_MCP_DIR" "https://github.com/GTalksTech/sonicwall-mcp.git" || return 1
netclaw_pip_install "fastmcp==4.1.2" "fastmcp-slim==4.1.2" "mcp==2.3.0" "requests==2.34.2" "keyring==25.7.0" || \
    { log_error "SonicWall NSM MCP dependency installation failed"; return 1; }
log_info "SonicWall NSM MCP ready: $SONICWALL_MCP_DIR (MCP_TRANSPORT=stdio, MCP_TOOL_PROFILE=compact)"
log_info "Use a MySonicWall API key from an account whose NSM role is ReadOnly:"
log_info "  set MSW_API_KEY_READONLY in .env, or store it in the OS keyring (see the upstream README)"
}

component_install_threatintel() {
    log_step "Installing the community threat intelligence MCP..."
    python3 "$NETCLAW_DIR/scripts/setup-threatintel.py" "$MCP_DIR"
}

# ── Globalping remote MCP (spec 079 / roadmap R8) ───────────────
component_install_bgp_intel() {
log_step "Installing BGP & Registry Intelligence MCP Server..."
echo "  Source: mcp-servers/bgp-intel-mcp (NetClaw-authored, spec 081 / roadmap R9)"
echo "  RPKI origin validation, RDAP ownership, PeeringDB peering, routing visibility"
echo "  Public unauthenticated APIs — NO credentials required"

BGP_INTEL_MCP_DIR="$NETCLAW_DIR/mcp-servers/bgp-intel-mcp"

if [ -d "$BGP_INTEL_MCP_DIR" ]; then
    netclaw_pip_install -r "$BGP_INTEL_MCP_DIR/requirements.txt" 2>/dev/null || \
        log_warn "BGP-intel MCP dependency install failed (mcp, httpx)"
    log_info "BGP-intel MCP prepared: $BGP_INTEL_MCP_DIR"
else
    log_warn "BGP-intel MCP directory missing: $BGP_INTEL_MCP_DIR"
fi

BGP_INTEL_MCP_CMD_DETECTED="python3 $BGP_INTEL_MCP_DIR/server.py"
}

# ── Document generation MCP (spec 082 / roadmap R18) ────────────
component_install_document() {
log_step "Installing Document Generation MCP Server..."
echo "  Source: mcp-servers/document-mcp (NetClaw-authored, spec 082 / roadmap R18)"
echo "  Change-record .docx, audit .xlsx, exec .pptx, PDF form filling"
echo "  NO credentials required — writes files, touches no device and no ticket"

DOCUMENT_MCP_DIR="$NETCLAW_DIR/mcp-servers/document-mcp"

if [ -d "$DOCUMENT_MCP_DIR" ]; then
    # These four libraries are almost certainly already present: rag-mcp (feature 062)
    # installs them to READ these formats. This server WRITES them. Bounds are identical
    # in both declarations so one shared install satisfies both.
    netclaw_pip_install -r "$DOCUMENT_MCP_DIR/requirements.txt" 2>/dev/null || \
        log_warn "Document MCP dependency install failed (mcp, python-docx, openpyxl, python-pptx, pymupdf)"
    log_info "Document MCP prepared: $DOCUMENT_MCP_DIR"
    log_info "Output lands in workspace/output/document-mcp/ — timestamped, never overwritten"
else
    log_warn "Document MCP directory missing: $DOCUMENT_MCP_DIR"
fi

DOCUMENT_MCP_CMD_DETECTED="python3 $DOCUMENT_MCP_DIR/server.py"
}

# ── Zabbix SNMP-poller NMS (spec 083 / roadmap R11) ─────────────
# ── Cisco Catalyst Center, read-only (spec 087) ─────────────────
component_install_catc() {
log_step "Installing Catalyst Center MCP Server (read-only)..."
echo "  Source: mcp-servers/catc-mcp — NetClaw client over Cisco's OFFICIAL catalogue"
echo "  Upstream catalogue: cisco-en-programmability/catc-mcp-oss (Apache-2.0, release/2.3.7.11)"
echo "  All 514 read-only operations via 8 grouped dispatchers; 1,821-token manifest"

CATC_MCP_DIR="$NETCLAW_DIR/mcp-servers/catc-mcp"

if [ -d "$CATC_MCP_DIR" ]; then
    # Use the curated catalogue with NetClaw's tested FastMCP4 runtime.
    netclaw_pip_install -r "$CATC_MCP_DIR/requirements.txt" 2>/dev/null || \
        log_warn "Catalyst Center MCP dependency install failed (mcp, httpx)"
    log_info "Catalyst Center MCP prepared: $CATC_MCP_DIR"
    log_info "Read-only: the one mutating upstream operation is excluded from the catalogue"
else
    log_warn "Catalyst Center MCP directory missing: $CATC_MCP_DIR"
fi

CATC_MCP_CMD_DETECTED="python3 $CATC_MCP_DIR/server.py"
}

component_install_k8s() {
    log_step "Installing pinned Kubernetes read-only MCP..."
    # Reuse the reviewed platform/hash manifest; never fetch @latest or touch a
    # cluster. Runtime discovery still requires an explicitly selected kubeconfig.
    python3 "$NETCLAW_DIR/scripts/install-pinned-artifact.py" k8s \
        --destination "$NETCLAW_DIR/mcp-servers/k8s-mcp/kubernetes-mcp-server" || return 1
    log_info "Pinned Kubernetes MCP installed. Configure K8S_KUBECONFIG separately."
}

component_install_zabbix() {
log_step "Installing Zabbix NMS MCP Server..."
echo "  Source: mcp-servers/zabbix-mcp (VENDORED third-party, GPL-3.0, pinned 0722f48)"
echo "  Upstream: github.com/mpeirone/zabbix-mcp-server -- adopted unmodified"
echo "  3 tools, read-only. Polled history: what an interface WAS doing, over time"

ZABBIX_MCP_DIR="$NETCLAW_DIR/mcp-servers/zabbix-mcp"

if [ -d "$ZABBIX_MCP_DIR" ]; then
    # Keep the isolated runtime; spec 141 upgrades framework pins only.
    echo "  Preparing isolated FastMCP 4 runtime"

    # Never bare `python3 -m venv`: measured on this host it fails outright
    # because ensurepip is unavailable (spec 077 hazard #3).
    netclaw_component_venv "$ZABBIX_MCP_DIR/.venv" || return 1
    ZABBIX_VENV="$NETCLAW_COMPONENT_VENV"
    ( cd "$ZABBIX_MCP_DIR" && NETCLAW_VENV="$ZABBIX_VENV" netclaw_pip_install -r requirements.txt ) || return 1
    log_info "Zabbix MCP prepared: $ZABBIX_MCP_DIR (runtime: $ZABBIX_VENV)"
    log_info "Read-only is FORCED in config -- the upstream launcher defaults it to false"
else
    log_warn "Zabbix MCP directory missing: $ZABBIX_MCP_DIR"
fi

ZABBIX_MCP_CMD_DETECTED="${ZABBIX_VENV:-$ZABBIX_MCP_DIR/.venv}/bin/python -u $NETCLAW_DIR/scripts/zabbix-stdio.py"
}

# ── Qualys VM / Policy Compliance (official qualys-cli-mcp, spec 216) ─
component_install_qualys() {
log_step "Installing Qualys MCP (official qualys-cli-mcp 1.0.0, read-only allowlist)..."
echo "  Source: PyPI qualys-cli-mcp + qualys-cli (Qualys, Inc., MIT), pinned 1.0.0"
echo "  VM/VMDR detections, Policy Compliance posture and assessment coverage for"
echo "  routers, switches and firewalls. 8 allowlisted read tools; the generic"
echo "  qualys_cli command tool is never exposed. Mock-tested, not live-validated."

QUALYS_MCP_DIR="$NETCLAW_DIR/mcp-servers/qualys-mcp"

if [ -d "$QUALYS_MCP_DIR" ]; then
    # Dedicated venv: the package needs fastmcp 3 / mcp 1.x and Python 3.11+,
    # which conflict with NetClaw's FastMCP 4 runtimes (Constitution XV).
    netclaw_component_venv "$QUALYS_MCP_DIR/.venv" || return 1
    QUALYS_VENV="$NETCLAW_COMPONENT_VENV"
    ( cd "$QUALYS_MCP_DIR" && NETCLAW_VENV="$QUALYS_VENV" netclaw_pip_install -c "$NETCLAW_DIR/config/python-components/qualys.txt" -r requirements.txt ) || return 1
    # Prove the allowlist against the installed package before registering it
    # (starts the launcher in-process; no Qualys API call, no credentials read).
    QUALYS_VENV="$QUALYS_VENV" python3 "$NETCLAW_DIR/scripts/qualys_netclaw.py" policy-check || return 1
    log_info "Qualys MCP prepared: $QUALYS_MCP_DIR (runtime: $QUALYS_VENV)"
else
    log_warn "Qualys MCP directory missing: $QUALYS_MCP_DIR"
fi

# Credentials are never written by the installer. They live in the OS keyring of
# the account that runs NetClaw (issue #394); see docs/QUALYS.md.
log_info "Next, as the NetClaw service account (read-only Qualys user):"
log_info "  ${QUALYS_VENV:-$QUALYS_MCP_DIR/.venv}/bin/qualys-cli configure --profile default"
log_info "  set QUALYS_PC_POLICY_IDS in .env to the approved network-device policies"
log_info "  scripts/qualys-admin.sh diagnose    # add --live for a read-only qualys-cli doctor"

QUALYS_MCP_CMD_DETECTED="${QUALYS_VENV:-$QUALYS_MCP_DIR/.venv}/bin/python -u $NETCLAW_DIR/mcp-servers/qualys-mcp/netclaw_qualys_server.py"
}

component_install_globalping() {
log_step "Enabling Globalping (remote MCP)..."
echo "  Outside-in measurement from ~4,800 probes across ~1,390 ASNs:"
echo "  ping, traceroute, DNS, MTR and HTTP toward a PUBLIC target."
echo "  Read-only. Public endpoints only — it cannot reach internal addresses."

# Nothing to download, clone, or pip install: this is jsDelivr's official hosted
# endpoint (spec 079 FR-001). "Installing" is registration plus a credential check,
# which is why this function has no dependency step at all.
log_info "Registered at https://mcp.globalping.dev/mcp (no local install required)"

if [ -z "${GLOBALPING_TOKEN:-}" ]; then
    log_info "Set GLOBALPING_TOKEN in .env to enable it."
    log_info "  Free token from https://www.globalping.io — raises the hourly"
    log_info "  allowance from 250 to 500 probe-measurements."
    log_warn "The MCP endpoint returns 401 without a token."
else
    log_info "GLOBALPING_TOKEN present — 500 probe-measurements/hour"
fi

# Worth stating at install time rather than only in the skill: the budget is charged
# per PROBE, not per call, so `limit` is the dial that spends it.
log_info "Budget note: cost = probe count. limit:20 spends 20 of 500 per hour."

echo ""
}

component_install_topolograph() {
log_step "Enabling Topolograph (remote MCP)..."
echo "  OSPF/IS-IS link-state topology analysis — shortest/backup path,"
echo "  edge/node failure simulation, MPLS-TE/CSPF, topology event timeline."
echo "  Plus BGP topology (Topolograph >= 2.69): speakers, sessions, route"
echo "  search, VRF/VPN inventory, BGP-to-IGP graph binding."
echo "  Read-only: the server hides all mutation tools from tools/list."

# Fronts an operator-run Topolograph HTTP API, actively developed upstream:
# nothing to clone or pip install. "Installing" is registration plus a
# credential check, same shape as Globalping (spec 119).
log_info "Registered from config/openclaw.json (TOPOLOGRAPH_MCP_URL, default https://topolograph.com/mcp)"

if [ -z "${TOPOLOGRAPH_API_TOKEN:-}" ]; then
    log_info "Set TOPOLOGRAPH_API_TOKEN in .env to enable it."
    log_info "  Issue an API token from your own Topolograph instance."
    log_warn "The MCP endpoint returns 401 without a token."
else
    log_info "TOPOLOGRAPH_API_TOKEN present"
fi

# Scope the client-side surface further to the analysis tools the skill uses:
log_info "Allowlist note: 'defenseclaw tool allow' the get_* analysis tools; leave the rest blocked."

echo ""
}

# ── NerdGram1337 Mermaid diagram library (remote MCP, spec 201) ─
component_install_nerdgram() {
log_step "Enabling NerdGram (remote MCP)..."
echo "  Your own NerdGram1337 Mermaid diagram library: list, search, read,"
echo "  lint, render and diff diagrams; with a read-write token, create and"
echo "  refresh them from CDP/LLDP/route/ARP-MAC/CSV/JSON data, link site"
echo "  diagrams and tag L1/L2/L3/VLAN/VRF layers. Never touches devices."

# Fronts an operator-run NerdGram app, developed upstream: nothing to clone
# or install here. "Installing" is registration plus a credential check,
# same shape as Topolograph (spec 201).
log_info "Registered from config/openclaw.json (NERDGRAM_MCP_URL, default http://127.0.0.1:8787/mcp)"

if [ -z "${NERDGRAM_TOKEN:-}" ]; then
    log_info "Set NERDGRAM_TOKEN in .env to enable it. Create the token ON the NerdGram host:"
    log_info "  docker exec nerdgram1337 nerdgram token create --name netclaw --scope read"
    log_info "  (Node.js: Settings > Tokens). Use --scope read-write only if NetClaw should edit diagrams."
    log_warn "Every /mcp request needs the token, also on loopback: 401 without it."
else
    log_info "NERDGRAM_TOKEN present"
fi

log_info "Allowlist note: 'defenseclaw tool allow' the 8 read tools; block nerdgram_trash and nerdgram_replace_apply."

echo ""
}

# ── NetAPI threat check (keyless remote MCP, spec 217) ─
component_install_netapi() {
log_step "Enabling NetAPI (keyless remote MCP)..."
echo "  Is this public IP or domain a known attacker right now? check_compromised"
echo "  against NetAPI's own honeypot sensors (48 hours), plus newly registered"
echo "  look-alike domains. 9 read-only tools, free, no account."

# Hosted by NetAPI: nothing to clone or install. Registration only, no
# network access during setup (spec 217).
log_info "Registered from config/openclaw.json: https://mcp.netapi.com/mcp/public (streamable-http, no key)"
log_warn "Lookups send the indicator to NetAPI (a third party). Private ranges are never sent;"
log_warn "decide whether your own or customer public addresses may be queried."
log_info "Anonymous limits per client IP: 30/min, 1000/day; search_new_domains 6/min, 50/day."
log_info "Optional free token: printf '%s' \"\$TOKEN\" | scripts/netapi-enable.sh account --token-stdin"
log_info "Data is CC BY 4.0: credit NetAPI (https://netapi.com/)."
log_info "Allowlist note: block get_download_url (config/netapi-policy.json)."

echo ""
}

# ── Step 53: Lantronix Percepxion MCP Server (OOB fleet management) ─
component_install_percepxion() {
log_step "Installing Lantronix Percepxion MCP Server..."
echo "  Source: https://github.com/Lantronix/percepxion-mcp-server"
echo "  Fleet-wide OOB console-server SaaS — device inventory, firmware compliance/rollout,"
echo "  config mgmt, Smart Groups, security audit, async CLI dispatch (37 tools)"
echo "  Actively co-developed by Lantronix, not a frozen third-party target — see"
echo "  specs/104-percepxion-oob-integration/spec.md for why this is external, not vendored."

PERCEPXION_MCP_DIR="$MCP_DIR/percepxion-mcp-server"
clone_or_pull "$PERCEPXION_MCP_DIR" "https://github.com/Lantronix/percepxion-mcp-server.git"

if [ -d "$PERCEPXION_MCP_DIR" ]; then
    # Spec 141: install the reviewed project metadata under exact modern pins.
    # The upstream requirements lock still targets FastMCP3 and is not used here.
    echo "  Preparing isolated FastMCP 4 runtime"

    netclaw_component_venv "$PERCEPXION_MCP_DIR/.venv" || return 1
    PERCEPXION_VENV="$NETCLAW_COMPONENT_VENV"
    ( cd "$PERCEPXION_MCP_DIR" && NETCLAW_VENV="$PERCEPXION_VENV" netclaw_pip_install -c "$NETCLAW_DIR/config/python-components/percepxion.txt" -e . ) || return 1
    log_info "Percepxion MCP prepared: $PERCEPXION_MCP_DIR (runtime: $PERCEPXION_VENV)"
else
    log_warn "Percepxion MCP clone failed"
fi

# No config/openclaw.json entry — the installed path is user-specific (external/
# on-demand classification, spec 104). Register manually per workspace/skills/
# percepxion-oob/SKILL.md's "MCP Server" section, and set PERCEPXION_USERNAME /
# PERCEPXION_PASSWORD (or a Vault/AWS/CyberArk provider) in .env first.
log_info "Not auto-registered in openclaw.json — see workspace/skills/percepxion-oob/SKILL.md"
log_info "  to register (stdio, runs from the venv above) and for required env vars."

echo ""
}

# ── Step 54: Lantronix SLC MCP Server (direct OOB console access) ─
component_install_slc() {
log_step "Installing Lantronix SLC MCP Server..."
echo "  Source: https://github.com/Lantronix/slc-mcp-server"
echo "  Direct, synchronous single-device OOB console-server access — port status,"
echo "  session mgmt, sync CLI output, cellular status (37 tools)"
echo "  Actively co-developed by Lantronix, not a frozen third-party target — see"
echo "  specs/104-percepxion-oob-integration/spec.md for why this is external, not vendored."

SLC_MCP_DIR="$MCP_DIR/slc-mcp-server"
clone_or_pull "$SLC_MCP_DIR" "https://github.com/Lantronix/slc-mcp-server.git"

if [ -d "$SLC_MCP_DIR" ]; then
    # Spec 141: install the reviewed project metadata under exact modern pins.
    # The upstream requirements lock still targets FastMCP3 and is not used here.
    echo "  Preparing isolated FastMCP 4 runtime"

    netclaw_component_venv "$SLC_MCP_DIR/.venv" || return 1
    SLC_VENV="$NETCLAW_COMPONENT_VENV"
    ( cd "$SLC_MCP_DIR" && NETCLAW_VENV="$SLC_VENV" netclaw_pip_install -c "$NETCLAW_DIR/config/python-components/slc.txt" -e . ) || return 1
    log_info "SLC MCP prepared: $SLC_MCP_DIR (runtime: $SLC_VENV)"
else
    log_warn "SLC MCP clone failed"
fi

# No config/openclaw.json entry — same external/on-demand classification as
# percepxion-mcp-server above (spec 104).
log_info "Not auto-registered in openclaw.json — see workspace/skills/percepxion-oob/SKILL.md"
log_info "  to register (stdio, runs from the venv above) and for required env vars (SLC_{KEY}_*)."

echo ""
}

# ── Zoom RTMS MCP Server (Meeting Intelligence, spec 118) ───────
component_install_zoom_rtms() {
log_step "Installing Zoom RTMS MCP Server..."
echo "  Built-in MCP server: mcp-servers/zoom-rtms-mcp/"
echo "  NetClaw for Zoom — Meeting Intelligence (spec 118): RTMS live listener,"
echo "  investigation routing, Zoom App panel feed (9 tools)"

ZOOM_RTMS_MCP_DIR="$MCP_DIR/zoom-rtms-mcp"
if [ -d "$NETCLAW_DIR/mcp-servers/zoom-rtms-mcp" ]; then
    ZOOM_RTMS_MCP_DIR="$NETCLAW_DIR/mcp-servers/zoom-rtms-mcp"
fi

if [ -f "$ZOOM_RTMS_MCP_DIR/requirements.txt" ]; then
    log_info "Installing Zoom RTMS MCP dependencies..."
    netclaw_pip_install -r "$ZOOM_RTMS_MCP_DIR/requirements.txt" || {
            log_warn "Zoom RTMS MCP pip install failed — dependencies may need manual installation"
            return 1
        }
    log_info "Zoom RTMS MCP ready: $ZOOM_RTMS_MCP_DIR"
    log_info "Zoom's official RTMS SDK is not bundled — install it separately per Zoom's"
    log_info "  distribution instructions before live meeting signals will flow (see README.md)."
    log_info "See docs/ZOOM-MEETING-INTELLIGENCE.md for Zoom Marketplace app setup."
else
    log_warn "Zoom RTMS MCP requirements.txt not found at $ZOOM_RTMS_MCP_DIR"
    return 1
fi

echo ""
}

# Spec162: only NetClaw guard dependencies; never install/accept the Terminal.
component_install_genie_worlds() {
    log_step "Installing optional Genie network worlds..."
    local genie_source="$NETCLAW_DIR/scripts/genie-worlds"
    local genie_runtime_root="${NETCLAW_RUNTIME_ROOT:-$RUNTIME_HOME/python-runtimes}"
    [ -f "$genie_source/package-lock.json" ] || return 1
    node "$genie_source/check-runtime.mjs" || return 1
    netclaw_component_venv "$genie_runtime_root/genie-worlds-component" || return 1
    NETCLAW_VENV="$NETCLAW_COMPONENT_VENV" netclaw_pip_install -r "$NETCLAW_DIR/config/python-components/genie-worlds.txt" || return 1
    npm ci --prefix "$genie_source" --omit=dev --ignore-scripts --no-audit --no-fund || return 1
    _set_env_default NETCLAW_GENIE_STATE_DIR "$RUNTIME_HOME/genie-worlds" || return 1
    _set_env_default NETCLAW_GENIE_CONTROL_FILE "$RUNTIME_HOME/genie-worlds/mcp-control.json" || return 1
    log_info "Six Genie controls installed. Start the local backend separately; setup creates no Google session."
    log_info "Google credentials and paid projection review belong to the backend, not the member. See docs/GENIE-WORLDS.md."
}

component_install_netconverter() {
    log_step "Installing the optional NetConverter guard..."
    local nc_guard_dir="$NETCLAW_DIR/mcp-servers/netconverter-mcp"
    [ -f "$nc_guard_dir/server.py" ] || return 1
    local nc_runtime_root="${NETCLAW_RUNTIME_ROOT:-$RUNTIME_HOME/python-runtimes}"
    netclaw_component_venv "$nc_runtime_root/netconverter-component-bounds" || return 1
    NETCLAW_VENV="$NETCLAW_COMPONENT_VENV" netclaw_pip_install -r "$NETCLAW_DIR/config/python-components/netconverter.txt" || return 1
    _set_env_default NETCONVERTER_MODE hosted-readonly || return 1
    _set_env_default NETCONVERTER_DATA_DIR "$RUNTIME_HOME/netconverter" || return 1
    _set_env_default NETCONVERTER_INSTALLATION_ID "$(python3 -c 'import uuid; print(uuid.uuid4().hex)')" || return 1
    log_info "Guard installed. Configure the selected account in setup; local submission requires an operator-installed licensed Terminal."
}

# ── Jev Science Officer (spec 125) ─────────────────────────────
component_install_jev() {
    log_step "Installing optional Jev Science Officer..."
    local jev_dir="$NETCLAW_DIR/mcp-servers/jev-mcp"
    [ -f "$jev_dir/requirements.txt" ] || {
        log_error "Jev requirements are missing: $jev_dir"; return 1;
    }
    netclaw_component_venv "$jev_dir/.venv" || return 1
    NETCLAW_VENV="$NETCLAW_COMPONENT_VENV" netclaw_pip_install -r "$jev_dir/requirements.txt" || return 1
    _set_env_default JEV_ENABLED false || return 1
    _set_env_default JEV_DAILY_LIMIT_USD 5 || return 1
    _set_env_default JEV_CASE_LIMIT_USD 0.25 || return 1
    log_info "Jev installed. An API key alone does not enable evaluation calls."
    if [ -t 0 ]; then
        python3 "$NETCLAW_DIR/scripts/jev-settings.py" --env-file "$RUNTIME_ENV" setup || return 1
    else
        log_info "Enable and configure Jev: python3 scripts/jev-settings.py --env-file '$RUNTIME_ENV' setup"
    fi
}

# Spec 132: OAuth remains interactive, never claim registration proves access.
component_install_equinix() {
    log_step "Preparing Equinix Fabric + Network Edge..."
    if ! command -v npx >/dev/null 2>&1; then
        log_warn "Equinix requires Node.js/npm (npx). Install Node.js before connecting."
        return 1
    fi
    log_info "Policy bridge: scripts/equinix-stdio.py; OAuth bridge: mcp-remote@0.14.3"
    log_info "Run setup to opt in, then complete browser consent from the MCP client."
    log_info "Viewer for inventory; Operator/Manager only for gated operations."
    log_info "Writes also require EQUINIX_ALLOW_WRITES, baseline, exact approved CR and GAIT."
    log_info "Authentication not verified. See docs/EQUINIX.md. No delete tools upstream."
}

# HUD-private: never register this conversation bridge with an agent.
component_install_hermes_hud() {
    [ "$RUNTIME" = "hermes" ] || { log_error "hermes-hud requires --runtime hermes"; return 1; }
    node "$NETCLAW_DIR/scripts/hud-node-version.mjs" || { log_error "HUD requires Node 24.19+"; return 1; }
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/hermes-hud-mcp/requirements.txt" || return 1
    python3 "$NETCLAW_DIR/scripts/install-hermes-hud-agent.py" --home "$RUNTIME_HOME" || return 1
    (cd "$NETCLAW_DIR/ui/netclaw-visual" && npm ci) || return 1
    node "$NETCLAW_DIR/scripts/hud-launch.mjs" select hermes "$RUNTIME_HOME" || return 1
    log_info "Hermes HUD installed. Start it with: netclaw hud"
}

# Spec162: optional external retained-flow reader, isolated by pip-helper.
component_install_convergence_read() {
    log_step "Installing Convergence read-only connector..."
    netclaw_pip_install -r "$NETCLAW_DIR/mcp-servers/convergence-read-mcp/requirements.txt" || return 1
    log_info "Disabled by default. Configure a site-scoped viewer key using docs/CONVERGENCE.md."
}

#!/usr/bin/env bash
# Enable Chrome DevTools MCP integration for existing NetClaw installations.
#
# This script does NOT install or fork chrome-devtools-mcp itself — it is
# fetched on demand via `npx` (see config/openclaw.json). What it DOES do:
# Require an operator-installed browser. Never bootstrap an unverified browser.
# Register both headless and visible modes using the detected binary.

# No credentials are ever read, stored, or requested (spec 048, FR-005) —
# target-site authentication happens via a one-time manual sign-in into
# chrome-devtools-mcp's own persistent Chrome profile, not via this script.

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
NC='\033[0m'

log_info()  { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }
log_step()  { echo -e "${CYAN}[STEP]${NC} $1"; }

NETCLAW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# chrome-devtools-mcp's own default profile path for the stable channel
# (see: npx chrome-devtools-mcp@1.17.0 --help). NetClaw does not override
# this — it's already a sensible, cross-platform, zero-config default.
DEFAULT_PROFILE_DIR="$HOME/.cache/chrome-devtools-mcp/chrome-profile"

echo "========================================="
echo "  Chrome DevTools MCP Integration"
echo "  for NetClaw"
echo "========================================="
echo ""
echo "  Source: https://github.com/ChromeDevTools/chrome-devtools-mcp"
echo "  Spawned on demand via: npx -y chrome-devtools-mcp@1.17.0"
echo ""

log_step "1/3 Checking Node.js..."

missing=0

if ! command -v node >/dev/null 2>&1; then
    log_error "Node.js is required (20.19, 22.12 or 23+)."
    missing=1
else
    if ! node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>=23?0:1)'; then
        log_error "Node.js 20.19, 22.12 or 23+ is required. Found: $(node --version)"
        missing=1
    else
        log_info "Node.js version: $(node --version)"
    fi
fi

if ! command -v npx >/dev/null 2>&1; then
    log_error "npx is required (ships with Node.js 20.19, 22.12 or 23+)."
    missing=1
fi

if [ "$missing" -eq 1 ]; then
    log_error "Install missing prerequisites and re-run."
    exit 1
fi

log_step "2/3 Finding a Chrome/Chromium binary..."

EXECUTABLE_PATH=""

# 1. Prefer a system binary already on PATH (Linux package managers, most
#    common case on a pre-existing dev box).
for candidate in google-chrome google-chrome-stable chromium chromium-browser; do
    if command -v "$candidate" >/dev/null 2>&1; then
        EXECUTABLE_PATH="$(command -v "$candidate")"
        log_info "Found system browser: $EXECUTABLE_PATH"
        break
    fi
done

# 2. macOS app bundle (not on PATH by default).
if [ -z "$EXECUTABLE_PATH" ] && [ -x "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" ]; then
    EXECUTABLE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    log_info "Found system browser: $EXECUTABLE_PATH"
fi

if [ -z "$EXECUTABLE_PATH" ]; then
    log_error "Install Chrome or Chromium with your system package manager before retrying."
    exit 1
fi
log_step "3/3 Registering with OpenClaw (if a live instance is present)..."
if command -v openclaw >/dev/null 2>&1; then
    HEADLESS_ARGS="$(node -e 'console.log(JSON.stringify(["-y","chrome-devtools-mcp@1.17.0","--headless=true","--executablePath="+process.argv[1]]))' "$EXECUTABLE_PATH")"
    VISIBLE_ARGS="${HEADLESS_ARGS/--headless=true/--headless=false}"

    if openclaw mcp set chrome-devtools-mcp "{\"command\":\"npx\",\"args\":${HEADLESS_ARGS}}" >/dev/null 2>&1; then
        log_info "Registered chrome-devtools-mcp (headless) with OpenClaw"
    else
        log_warn "Could not register chrome-devtools-mcp via 'openclaw mcp set' — register it manually (see mcp-servers/chrome-devtools-mcp/README.md)"
    fi

    if openclaw mcp set chrome-devtools-mcp-visible "{\"command\":\"npx\",\"args\":${VISIBLE_ARGS}}" >/dev/null 2>&1; then
        log_info "Registered chrome-devtools-mcp-visible (Watch Mode) with OpenClaw"
    else
        log_warn "Could not register chrome-devtools-mcp-visible via 'openclaw mcp set' — register it manually"
    fi

    openclaw mcp reload >/dev/null 2>&1 || true
    log_info "Reloaded MCP runtime cache. Run 'openclaw gateway restart' to pick this up fully."
else
    log_warn "openclaw CLI not found on PATH — skipping live registration."
    log_info "Once OpenClaw is installed, register manually or re-run this script."
    if [ -n "$EXECUTABLE_PATH" ]; then
        log_info "Use this --executablePath: $EXECUTABLE_PATH"
    fi
fi

echo ""
echo "Chrome DevTools MCP integration is ready."
echo ""
echo "No credentials are stored or required by this integration, and there is no"
echo ".env to configure. The persistent Chrome profile lives at:"
echo ""
echo "  $DEFAULT_PROFILE_DIR"
echo ""
echo "Complete a one-time manual sign-in per target site using ONE of these patterns"
echo "(both use the same default profile path above, so the automated headless"
echo "registration picks up the signed-in session automatically):"
echo ""
echo "  Pattern A — this host has a display (desktop Linux, macOS, or WSL2 with WSLg):"
echo "    npx chrome-devtools-mcp@1.17.0 --headless=false${EXECUTABLE_PATH:+ --executablePath=\"$EXECUTABLE_PATH\"}"
echo "    (sign in in the visible window, then close it — normal headless use resumes automatically)"
echo "    Or, once registered, just ask NetClaw to \"watch\" a task — see Watch Mode in"
echo "    workspace/skills/browser-gui-inspect/SKILL.md."
echo ""
echo "  Pattern B — this host is headless/has no display (remote server, WSL2 without WSLg):"
echo "    1. On your own workstation:"
echo "       google-chrome --remote-debugging-port=9222 --user-data-dir=/tmp/chrome-devtools-signin-profile"
echo "    2. Tunnel that port to this host:"
echo "       ssh -R 9222:localhost:9222 <this-host>"
echo "    3. Sign in in that local, visible Chrome window."
echo "    4. Point this host's chrome-devtools-mcp at the tunnel for that session:"
echo "       npx chrome-devtools-mcp@1.17.0 --browserUrl=http://127.0.0.1:9222"
echo "    (Pattern B uses its own temporary profile, not the shared default — see"
echo "    mcp-servers/chrome-devtools-mcp/README.md if you need it to persist too.)"
echo ""
echo "Next steps:"
echo "  1. If registration above didn't run automatically, restart the OpenClaw gateway."
echo "  2. Verify with: openclaw mcp status"
echo "  3. Try: browser-viz-verify against any generated visualization HTML file"
echo "     (no sign-in needed — it never touches an external site)."
echo ""

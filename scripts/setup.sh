#!/usr/bin/env bash
# NetClaw Platform Setup
# Configures network platform credentials (runs after openclaw onboard)
#
# This handles the NetClaw-specific stuff that openclaw onboard doesn't:
# - Network platform credentials (NetBox, ServiceNow, ACI, ISE, F5, CatC, NVD)
# - pyATS testbed editing
# - Slack channel mapping / WebEx space mapping
# - USER.md personalization
#
# AI provider, gateway, and channel connections are handled by:
#   openclaw onboard        (first time)
#   openclaw configure      (reconfigure)

set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
CYAN='\033[0;36m'
BOLD='\033[1m'
DIM='\033[2m'
NC='\033[0m'

NETCLAW_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT_DIR="$NETCLAW_DIR/scripts"

# Shared helpers: logo (tui.sh) + component manifest awareness (common.sh).
# common.sh resolves the runtime (OpenClaw/Hermes) and its state-dir paths.
source "$SCRIPT_DIR/lib/common.sh"
source "$SCRIPT_DIR/lib/tui.sh"
# Spec 315 FR-007: point new installations at `netclaw setup`.
source "$SCRIPT_DIR/lib/plan-cli.sh"
netclaw_setup_notice

# Spec 210: `setup.sh --enterprise [--answers FILE]` runs only the NetClaw 2.0 multi-user section.
# With an answers file it is non-interactive (secrets by private file path only).
ENTERPRISE_ONLY=0
ENTERPRISE_ANSWERS=""
if [ "${1:-}" = "--enterprise" ]; then
    ENTERPRISE_ONLY=1
    if [ "${2:-}" = "--answers" ]; then
        [ -n "${3:-}" ] || { echo "setup.sh --enterprise --answers FILE" >&2; exit 2; }
        ENTERPRISE_ANSWERS="$3"
    fi
fi
if [ -n "$ENTERPRISE_ANSWERS" ]; then
    exec "${NETCLAW_PYTHON:-python3}" -B "$SCRIPT_DIR/enterprise-setup.py" run --answers "$ENTERPRISE_ANSWERS"
fi
source "$SCRIPT_DIR/lib/setup-enterprise.sh"

# Credentials land in the selected runtime's .env (~/.openclaw or ~/.hermes).
OPENCLAW_DIR="$RUNTIME_HOME"
OPENCLAW_ENV="$RUNTIME_ENV"
require_standalone_setup_home || exit 1

# ───────────────────────────────────────────
# Helpers
# ───────────────────────────────────────────

prompt() {
    local var="$1" prompt_text="$2" default="${3:-}" input
    if [ -n "$default" ]; then
        echo -ne "${CYAN}${prompt_text}${NC} ${DIM}[${default}]${NC}: "
    else
        echo -ne "${CYAN}${prompt_text}${NC}: "
    fi
    read -r input
    printf -v "$var" '%s' "${input:-$default}"
}

prompt_secret() {
    local var="$1" prompt_text="$2" input
    echo -ne "${CYAN}${prompt_text}${NC}: "
    read -rs input
    echo ""
    printf -v "$var" '%s' "$input"
}

yesno() {
    local prompt_text="$1" default="${2:-n}"
    local yn
    if [ "$default" = "y" ]; then
        echo -ne "${CYAN}${prompt_text}${NC} ${DIM}[Y/n]${NC}: "
    else
        echo -ne "${CYAN}${prompt_text}${NC} ${DIM}[y/N]${NC}: "
    fi
    read -r yn
    yn="${yn:-$default}"
    [[ "$yn" =~ ^[Yy] ]]
}

# want "<id> [id...]" "<question>" — ask only if at least one of the
# components was installed (per ~/.openclaw/netclaw-components.conf).
# With no manifest (pre-TUI install), every platform is offered.
want() {
    local ids="$1" question="$2" id found=1
    for id in $ids; do
        component_selected "$id" && { found=0; break; }
    done
    [ "$found" -eq 0 ] || return 1
    yesno "$question"
}

set_env() {
    local key="$1" value="$2"
    [ -z "$value" ] && return
    _set_env_var "$key" "$value"
}

section() {
    echo ""
    echo -e "${BOLD}═══════════════════════════════════════════${NC}"
    echo -e "${BOLD}  $1${NC}"
    echo -e "${BOLD}═══════════════════════════════════════════${NC}"
    echo ""
}

ok()   { echo -e "  ${GREEN}✓${NC} $1"; }
skip() { echo -e "  ${DIM}– $1 (skipped)${NC}"; }

# ───────────────────────────────────────────
# Preflight
# ───────────────────────────────────────────

if [ "$(id -u)" = "0" ] && [ -n "${SUDO_USER:-}" ] && [ "${NETCLAW_ALLOW_ROOT:-0}" != "1" ]; then
    log_error "Do not run setup with sudo — credentials would be written to /root/.openclaw/.env,"
    log_error "where openclaw run as $SUDO_USER cannot read them. Re-run as your normal user."
    exit 1
fi

if [ ! -d "$OPENCLAW_DIR" ]; then
    echo -e "${RED}Error: $OPENCLAW_DIR not found. Run install.sh first.${NC}"
    exit 1
fi

if [ "${1:-}" != "--testbed-only" ]; then _import_runtime_env; fi
[ -f "$OPENCLAW_ENV" ] || (umask 077; touch "$OPENCLAW_ENV")

# ───────────────────────────────────────────
# Welcome
# ───────────────────────────────────────────

netclaw_logo
echo -e "${BOLD}    NetClaw Platform Setup${NC}"
echo ""
echo -e "  Configure your network platform credentials."
if [ "$RUNTIME" = "hermes" ]; then
    echo -e "  AI provider and channels were set up by ${BOLD}hermes setup${NC}."
else
    echo -e "  AI provider and channels (Slack, WebEx, etc.) were set up by ${BOLD}openclaw onboard${NC}."
fi
echo -e "  Re-run anytime: ${BOLD}./scripts/setup.sh${NC}"
echo ""
echo -e "  ${DIM}All credentials are stored in $OPENCLAW_ENV (never committed to git)${NC}"
echo "  Filled checkout .env settings were imported above; existing runtime values win."
echo "  Skip platforms already configured. Blank credential answers keep stored values."
if [ -f "$NETCLAW_MANIFEST" ]; then
    echo -e "  ${DIM}Only platforms selected during install are offered below — re-run ./scripts/install.sh to add more.${NC}"
fi

# Spec 210: choose what to set up. Without a terminal the first entry is chosen, which keeps
# the 1.x behaviour for scripted runs; --testbed-only skips the question.
SETUP_CHOICE=0
if [ "$ENTERPRISE_ONLY" = "1" ]; then
    enterprise_setup
    exit 0
fi
if [ "${1:-}" != "--testbed-only" ]; then
    tui_menu "What would you like to set up?" \
        "Network platforms and credentials" \
        "NetClaw 2.0: multi-user and SSO" \
        "Both (platforms first)" || exit 0
    SETUP_CHOICE="$TUI_CHOICE"
    if [ "$SETUP_CHOICE" = "1" ]; then
        enterprise_setup
        exit 0
    fi
fi

# ═══════════════════════════════════════════
# Step 1: Network Devices (pyATS)
# ═══════════════════════════════════════════

section "Step 1: Network Devices"

echo "  pyATS can use a static file or dynamic inventory composed from selected sources."
echo "  Selected runtime: $RUNTIME_HOME"
echo "  Setup configures the choice; it does not fetch, activate or connect to devices."
echo ""
testbed_current="$(python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --show-mode)"
while true; do
    prompt testbed_choice "Testbed mode: keep / static / dynamic (current: $testbed_current)" "keep"
    case "$testbed_choice" in
        keep) skip "Testbed policy unchanged"; break ;;
        static)
            testbed_path="$(python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --show-path)"
            prompt testbed_path "Absolute static testbed path" "${testbed_path:-$RUNTIME_WORKSPACE/testbed/testbed.yaml}"
            python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --mode static --static-path "$testbed_path" || continue
            if yesno "Open this static testbed in your editor now?"; then
                "${EDITOR:-nano}" "$testbed_path"
            fi
            ok "Static testbed selected"; break ;;
        dynamic)
            python3 "$SCRIPT_DIR/configure-testbed.py" --list-sources
            prompt testbed_sources "Source IDs, separated by spaces (cancel to keep current policy)" "cancel"
            [ "$testbed_sources" = "cancel" ] && { skip "Testbed policy unchanged"; break; }
            python3 "$SCRIPT_DIR/configure-testbed.py" --mode dynamic --sources "$testbed_sources" --validate || continue
            if yesno "Save these dynamic sources for this runtime?"; then
                python3 "$SCRIPT_DIR/configure-testbed.py" --env "$OPENCLAW_ENV" --mode dynamic --sources "$testbed_sources"
                ok "Dynamic policy saved. Configure source readers separately; compose, validate and activate through MCP."
            else
                skip "Testbed policy unchanged"
            fi
            break ;;
        *) echo "  Choose keep, static or dynamic." ;;
    esac
done
[ "${1:-}" = "--testbed-only" ] && exit 0

if want "netconverter" "Configure NetConverter for this runtime?"; then
    python3 "$SCRIPT_DIR/configure-netconverter.py" --env "$OPENCLAW_ENV" --home "$RUNTIME_HOME" --interactive
fi

if want "genie-worlds" "Configure the local Genie worlds backend binding?"; then
    echo "  This connects six controls to an owner-run local backend. It does not generate a world."
    echo "  Keep the Google key in the backend's private credential file, not in a Risk member."
    genie_control="${NETCLAW_GENIE_CONTROL_FILE:-$RUNTIME_HOME/genie-worlds/mcp-control.json}"
    prompt genie_control "Absolute backend control-file path" "$genie_control"
    if [[ "$genie_control" = /* && "$genie_control" != *$'\n'* && "$genie_control" != *$'\r'* ]]; then
        set_env NETCLAW_GENIE_CONTROL_FILE "$genie_control"
        _set_env_default NETCLAW_GENIE_STATE_DIR "$RUNTIME_HOME/genie-worlds"
        ok "Binding saved. Start and review the backend separately; see docs/GENIE-WORLDS.md."
    else
        skip "Invalid path; Genie binding unchanged"
    fi
fi

# ═══════════════════════════════════════════
# Step 2: Network Platforms
# ═══════════════════════════════════════════

section "Step 2: Network Platforms"

echo "  Which platforms do you have? NetClaw will only enable what you select."
echo "  You can always re-run this to add more later."
echo ""

# --- NetBox ---
if want "netbox" "Do you have a NetBox instance?"; then
    echo ""
    prompt NETBOX_URL "NetBox URL (https://netbox.example.com)" ""
    prompt_secret NETBOX_TOKEN "NetBox API Token"
    [ -n "$NETBOX_URL" ] && set_env "NETBOX_URL" "$NETBOX_URL"
    [ -n "$NETBOX_TOKEN" ] && set_env "NETBOX_TOKEN" "$NETBOX_TOKEN"
    ok "NetBox configured"
else
    skip "NetBox"
fi
echo ""

# --- Nautobot ---
if want "nautobot" "Do you have a Nautobot instance? (alternative to NetBox for source of truth)"; then
    echo ""
    echo -e "  Nautobot MCP answers IPAM and inventory queries (IP addresses, prefixes, VRF/tenant/site)."
    echo -e "  Writes and golden-config jobs are refused by default (spec 211). They need either"
    echo -e "  ${BOLD}ITSM_ENABLED=true${NC} with ServiceNow (an approved CR in Implement), or ${BOLD}ITSM_LAB_MODE=true${NC} (lab only)."
    echo -e "  Get your API token from: ${BOLD}Nautobot → Admin → API Tokens${NC}"
    echo ""
    prompt NAUTOBOT_URL_VAL "Nautobot URL (https://nautobot.example.com)" ""
    prompt_secret NAUTOBOT_KEY "Nautobot API Token (read permissions; write permissions only if you allow writes)"
    [ -n "$NAUTOBOT_URL_VAL" ] && set_env "NAUTOBOT_URL" "$NAUTOBOT_URL_VAL"
    [ -n "$NAUTOBOT_KEY" ] && set_env "NAUTOBOT_TOKEN" "$NAUTOBOT_KEY"
    echo -e "  ${DIM}ITSM_LAB_MODE=true lets Nautobot writes and jobs run with no change record. The setting is${NC}"
    echo -e "  ${DIM}shared: it also lifts the change gate for Aruba CX writes. Use it only against a lab.${NC}"
    if yesno "Is this a lab Nautobot? Allow writes without change control (ITSM_LAB_MODE=true)?" "n"; then
        set_env "ITSM_LAB_MODE" "true"
        ok "ITSM_LAB_MODE=true written (lab: Nautobot writes allowed without a change record)"
    else
        skip "Nautobot writes stay refused until ITSM_ENABLED=true + ServiceNow, or ITSM_LAB_MODE=true"
    fi
    ok "Nautobot configured"
else
    skip "Nautobot"
fi
echo ""

# --- OpsMill Infrahub ---
if want "infrahub" "Do you have an OpsMill Infrahub instance? (schema-driven infrastructure source of truth)"; then
    echo ""
    echo -e "  Infrahub MCP provides schema-driven infrastructure queries and safe, branch-isolated changes."
    echo -e "  10 tools: nodes, search, schema, read-only GraphQL, plus writes that land on an auto-created"
    echo -e "  session branch and are submitted as a Proposed Change for human review."
    echo -e "  Tip: pair with the infrahub-skills plugin (npx skills add opsmill/infrahub-skills) for authoring"
    echo -e "  schemas, checks, transforms, and generators."
    echo -e "  Get your API token from: ${BOLD}Infrahub UI → Settings → API Tokens${NC}"
    echo ""
    prompt INFRAHUB_ADDR "Infrahub URL (http://infrahub.example.com:8000)" ""
    prompt_secret INFRAHUB_KEY "Infrahub API Token"
    [ -n "$INFRAHUB_ADDR" ] && set_env "INFRAHUB_ADDRESS" "$INFRAHUB_ADDR"
    [ -n "$INFRAHUB_KEY" ] && set_env "INFRAHUB_API_TOKEN" "$INFRAHUB_KEY"
    ok "OpsMill Infrahub configured"
else
    skip "OpsMill Infrahub"
fi
echo ""

# --- Infoblox DDI ---
if want "infoblox" "Do you have an Infoblox DDI platform? (DNS, DHCP, IPAM)"; then
    echo ""
    echo -e "  Infoblox MCP covers DNS records, DHCP scopes and leases, and IPAM utilization."
    echo ""
    prompt INFOBLOX_URL_VAL "Infoblox URL (https://infoblox.example.com)" ""
    prompt_secret INFOBLOX_KEY "Infoblox API Key / Token"
    [ -n "$INFOBLOX_URL_VAL" ] && set_env "INFOBLOX_URL" "$INFOBLOX_URL_VAL"
    [ -n "$INFOBLOX_KEY" ] && set_env "INFOBLOX_API_KEY" "$INFOBLOX_KEY"
    ok "Infoblox DDI configured"
else
    skip "Infoblox DDI"
fi
echo ""

# --- Itential Automation Platform ---
if want "itential" "Do you have an Itential Automation Platform (IAP) instance? (network automation orchestration)"; then
    echo ""
    echo -e "  Itential MCP provides 65+ tools: config mgmt, compliance, workflows, golden config, lifecycle."
    echo ""
    prompt ITENTIAL_HOST "IAP hostname (itential.example.com)" ""
    prompt ITENTIAL_USER "IAP Username" ""
    prompt_secret ITENTIAL_PASS "IAP Password"
    [ -n "$ITENTIAL_HOST" ] && set_env "ITENTIAL_MCP_PLATFORM_HOST" "$ITENTIAL_HOST"
    [ -n "$ITENTIAL_USER" ] && set_env "ITENTIAL_MCP_PLATFORM_USER" "$ITENTIAL_USER"
    [ -n "$ITENTIAL_PASS" ] && set_env "ITENTIAL_MCP_PLATFORM_PASSWORD" "$ITENTIAL_PASS"
    ok "Itential IAP configured"
else
    skip "Itential IAP"
fi
echo ""

# --- Juniper JunOS ---
if want "junos" "Do you have Juniper JunOS devices? (PyEZ/NETCONF automation)"; then
    echo ""
    echo -e "  JunOS MCP provides 10 tools: CLI execution, config management, Jinja2 templates, device facts, batch operations."
    echo -e "  Devices are defined in a JSON inventory file (not environment variables)."
    echo ""
    prompt JUNOS_DEVICES "Path to devices.json inventory file" "devices.json"
    [ -n "$JUNOS_DEVICES" ] && set_env "JUNOS_DEVICES_FILE" "$JUNOS_DEVICES"
    ok "Juniper JunOS configured"
else
    skip "Juniper JunOS"
fi
echo ""

# --- Arista CloudVision ---
if want "arista-cvp" "Do you have an Arista CloudVision Portal (CVP) instance? (Arista network management)"; then
    echo ""
    echo -e "  CVP MCP provides 4 tools: device inventory, events, connectivity monitoring, tag management."
    echo -e "  Generate a service account token from: ${BOLD}CVP → Settings → Service Accounts${NC}"
    echo ""
    prompt CVP_HOST "CloudVision hostname (e.g., www.arista.io)" ""
    prompt_secret CVP_TOKEN_VAL "CVP Service Account Token"
    [ -n "$CVP_HOST" ] && set_env "CVP" "$CVP_HOST"
    [ -n "$CVP_TOKEN_VAL" ] && set_env "CVPTOKEN" "$CVP_TOKEN_VAL"
    ok "Arista CloudVision configured"
else
    skip "Arista CloudVision"
fi
echo ""

# --- ServiceNow ---
if want "servicenow" "Do you have a ServiceNow instance?"; then
    echo ""
    prompt SNOW_URL "ServiceNow Instance URL (https://xxx.service-now.com)" ""
    prompt SNOW_USER "ServiceNow Username" ""
    prompt_secret SNOW_PASS "ServiceNow Password"
    [ -n "$SNOW_URL" ] && set_env "SERVICENOW_INSTANCE_URL" "$SNOW_URL"
    [ -n "$SNOW_USER" ] && set_env "SERVICENOW_USERNAME" "$SNOW_USER"
    [ -n "$SNOW_PASS" ] && set_env "SERVICENOW_PASSWORD" "$SNOW_PASS"
    ok "ServiceNow configured"
else
    skip "ServiceNow"
fi
echo ""

# --- Cisco ACI ---
if want "aci" "Do you have a Cisco ACI fabric (APIC)?"; then
    echo ""
    prompt APIC_URL "APIC URL (https://apic.example.com)" ""
    prompt APIC_USER "APIC Username" "admin"
    prompt_secret APIC_PASS "APIC Password"
    [ -n "$APIC_URL" ] && set_env "APIC_URL" "$APIC_URL"
    [ -n "$APIC_USER" ] && set_env "APIC_USERNAME" "$APIC_USER"
    [ -n "$APIC_PASS" ] && set_env "APIC_PASSWORD" "$APIC_PASS"
    ok "Cisco ACI configured"
else
    skip "Cisco ACI"
fi
echo ""

# --- Cisco ISE ---
if want "ise" "Do you have Cisco ISE with ERS API enabled?"; then
    echo ""
    prompt ISE_BASE "ISE Base URL (https://ise.example.com)" ""
    prompt ISE_USER "ISE ERS Username" ""
    prompt_secret ISE_PASS "ISE ERS Password"
    [ -n "$ISE_BASE" ] && set_env "ISE_BASE" "$ISE_BASE"
    [ -n "$ISE_USER" ] && set_env "ISE_USERNAME" "$ISE_USER"
    [ -n "$ISE_PASS" ] && set_env "ISE_PASSWORD" "$ISE_PASS"
    ok "Cisco ISE configured"
else
    skip "Cisco ISE"
fi
echo ""

# --- F5 BIG-IP ---
if want "f5" "Do you have an F5 BIG-IP load balancer?"; then
    echo ""
    prompt F5_IP "F5 Management IP/Hostname" ""
    prompt F5_USER "F5 Username" "admin"
    prompt_secret F5_PASS "F5 Password"
    if [ -n "$F5_IP" ]; then
        set_env "F5_IP_ADDRESS" "$F5_IP"
    fi
    if [ -n "$F5_USER" ] && [ -n "$F5_PASS" ]; then
        F5_AUTH=$(echo -n "${F5_USER}:${F5_PASS}" | base64)
        set_env "F5_AUTH_STRING" "$F5_AUTH"
        ok "F5 BIG-IP configured (auth string base64-encoded)"
    fi
else
    skip "F5 BIG-IP"
fi
echo ""

# --- Catalyst Center ---
if want "catalyst-center" "Do you have Cisco Catalyst Center (DNA Center)?"; then
    echo ""
    prompt CCC_HOST "Catalyst Center Hostname/IP" ""
    prompt CCC_USER "Catalyst Center Username" "admin"
    prompt_secret CCC_PWD "Catalyst Center Password"
    [ -n "$CCC_HOST" ] && set_env "CCC_HOST" "$CCC_HOST"
    [ -n "$CCC_USER" ] && set_env "CCC_USER" "$CCC_USER"
    [ -n "$CCC_PWD" ] && set_env "CCC_PWD" "$CCC_PWD"
    ok "Catalyst Center configured"
else
    skip "Catalyst Center"
fi
echo ""

# --- NVD CVE ---
if want "nvd-cve" "Do you want CVE vulnerability scanning? (free NVD API key)"; then
    echo ""
    echo -e "  Get a free API key from: ${BOLD}https://nvd.nist.gov/developers/request-an-api-key${NC}"
    echo ""
    prompt_secret NVD_KEY "NVD API Key"
    if [ -n "$NVD_KEY" ]; then
        set_env "NVD_API_KEY" "$NVD_KEY"
        ok "NVD CVE scanning configured"
    else
        skip "NVD API key (CVE scanning will work without it, just rate-limited)"
    fi
else
    skip "NVD CVE scanning"
fi

# --- Microsoft Graph (Office 365) ---
if want "msgraph" "Do you have a Microsoft 365 tenant? (Visio, SharePoint, Teams, OneDrive)"; then
    echo ""
    echo -e "  Microsoft Graph MCP requires an Azure AD app registration."
    echo -e "  Register at: ${BOLD}https://portal.azure.com → Azure Active Directory → App registrations${NC}"
    echo ""
    echo -e "  Required API permissions (Application type):"
    echo -e "    ${DIM}Files.ReadWrite.All${NC}   — Visio files on OneDrive/SharePoint"
    echo -e "    ${DIM}Sites.ReadWrite.All${NC}   — SharePoint document libraries"
    echo -e "    ${DIM}ChannelMessage.Send${NC}   — Post to Teams channels"
    echo -e "    ${DIM}User.Read${NC}             — Basic profile"
    echo ""
    prompt AZURE_TENANT "Azure Tenant ID" ""
    prompt AZURE_CLIENT "Azure Client ID (Application ID)" ""
    prompt_secret AZURE_SECRET "Azure Client Secret"
    [ -n "$AZURE_TENANT" ] && set_env "AZURE_TENANT_ID" "$AZURE_TENANT"
    [ -n "$AZURE_CLIENT" ] && set_env "AZURE_CLIENT_ID" "$AZURE_CLIENT"
    [ -n "$AZURE_SECRET" ] && set_env "AZURE_CLIENT_SECRET" "$AZURE_SECRET"
    ok "Microsoft Graph (Office 365) configured"
else
    skip "Microsoft Graph (Office 365)"
fi
echo ""

# --- GitHub ---
if want "github" "Do you have a GitHub account? (issues, PRs, config-as-code)"; then
    echo ""
    echo -e "  Create a Personal Access Token at: ${BOLD}https://github.com/settings/tokens${NC}"
    echo -e "  Recommended scopes: ${DIM}repo, read:org, read:user, workflow${NC}"
    echo ""
    prompt_secret GH_PAT "GitHub Personal Access Token (ghp_...)"
    if [ -n "$GH_PAT" ]; then
        set_env "GITHUB_PERSONAL_ACCESS_TOKEN" "$GH_PAT"
        ok "GitHub configured"
    else
        skip "GitHub PAT (no token provided)"
    fi
else
    skip "GitHub"
fi
echo ""

# --- Cisco Modeling Labs (CML) ---
if want "cml" "Do you have a Cisco Modeling Labs (CML) server?"; then
    echo ""
    echo -e "  CML MCP lets you build and manage network labs via natural language."
    echo -e "  Requires CML 2.9+ with API access."
    echo ""
    prompt CML_URL "CML Server URL (https://cml.example.com)" ""
    prompt CML_USER "CML Username" "admin"
    prompt_secret CML_PASS "CML Password"
    if yesno "Verify SSL certificate?" "y"; then
        CML_VERIFY="true"
    else
        CML_VERIFY="false"
    fi
    [ -n "$CML_URL" ] && set_env "CML_URL" "$CML_URL"
    [ -n "$CML_USER" ] && set_env "CML_USERNAME" "$CML_USER"
    [ -n "$CML_PASS" ] && set_env "CML_PASSWORD" "$CML_PASS"
    set_env "CML_VERIFY_SSL" "$CML_VERIFY"
    ok "Cisco CML configured"
else
    skip "Cisco CML"
fi
echo ""

# --- Cisco NSO ---
if want "nso" "Do you have a Cisco NSO (Network Services Orchestrator) server?"; then
    echo ""
    echo -e "  NSO MCP connects via RESTCONF API for device config, sync, and services."
    echo ""
    prompt NSO_URL "NSO URL (e.g., https://sandbox-nso-1.cisco.com)" ""
    prompt NSO_USER "NSO username" "admin"
    prompt_secret NSO_PASS "NSO password"
    if [ -n "$NSO_URL" ]; then
        # Parse scheme, host, port from URL
        NSO_SCHEME=$(echo "$NSO_URL" | sed -n 's|^\(https\?\)://.*|\1|p')
        NSO_HOST=$(echo "$NSO_URL" | sed -n 's|^https\?://\([^:/]*\).*|\1|p')
        NSO_PORT_NUM=$(echo "$NSO_URL" | sed -n 's|^https\?://[^:]*:\([0-9]*\).*|\1|p')
        [ -z "$NSO_SCHEME" ] && NSO_SCHEME="https"
        [ -z "$NSO_PORT_NUM" ] && { [ "$NSO_SCHEME" = "https" ] && NSO_PORT_NUM="443" || NSO_PORT_NUM="8080"; }
        set_env "NSO_SCHEME" "$NSO_SCHEME"
        set_env "NSO_ADDRESS" "$NSO_HOST"
        set_env "NSO_PORT" "$NSO_PORT_NUM"
    fi
    [ -n "$NSO_USER" ] && set_env "NSO_USERNAME" "$NSO_USER"
    [ -n "$NSO_PASS" ] && set_env "NSO_PASSWORD" "$NSO_PASS"
    ok "Cisco NSO configured"
else
    skip "Cisco NSO"
fi
echo ""

# --- Equinix Fabric + Network Edge ---
if want "equinix" "Enable Equinix Fabric + Network Edge MCP?"; then
    set_env "EQUINIX_ENABLED" "true"
    echo "  Browser OAuth is completed on first MCP use; choose fabricViewer for reads."
    echo "  No Equinix password or API key belongs in .env."
    if yesno "Enable gated Equinix writes (approved ServiceNow CR still required)?" "n"; then
        set_env "EQUINIX_ALLOW_WRITES" "true"
        prompt EQUINIX_SN_URL "ServiceNow HTTPS URL for read-only CR verification" ""
        prompt EQUINIX_SN_USER "ServiceNow verifier username" ""
        prompt_secret EQUINIX_SN_PASS "ServiceNow verifier password"
        set_env "EQUINIX_SERVICENOW_URL" "$EQUINIX_SN_URL"
        set_env "EQUINIX_SERVICENOW_USERNAME" "$EQUINIX_SN_USER"
        set_env "EQUINIX_SERVICENOW_PASSWORD" "$EQUINIX_SN_PASS"
        echo "  Re-consent with Operator/Manager only as needed; see docs/EQUINIX.md."
    else
        set_env "EQUINIX_ALLOW_WRITES" "false"
    fi
    ok "Equinix configured; browser authentication and live verification still required"
else
    skip "Equinix"
fi
echo ""

# --- AWS Cloud ---
if want "aws" "Do you have an AWS account? (VPC, Transit GW, CloudWatch, IAM, costs)"; then
    echo ""
    echo "  Use a named AWS CLI profile with read-only permissions (SSO, role or temporary session)."
    echo "  Configure the profile in the runtime home. Remove obsolete keys from .env after migration."
    prompt AWS_PROFILE_VAL "AWS profile" ""
    prompt AWS_REGION_VAL "AWS region" "us-east-1"
    if [[ "$AWS_PROFILE_VAL" =~ ^[A-Za-z0-9_][A-Za-z0-9_.@+-]{0,127}$ && "$AWS_REGION_VAL" =~ ^[a-z]{2}(-[a-z0-9]+)+-[0-9]+$ ]]; then
        set_env "AWS_PROFILE" "$AWS_PROFILE_VAL"
        set_env "AWS_REGION" "$AWS_REGION_VAL"
        ok "AWS profile selected"
    else
        echo "Invalid AWS profile or region. No AWS settings saved." >&2
        exit 1
    fi
else
    skip "AWS"
fi
echo ""

# --- Google Cloud Platform ---
if want "gcp" "Do you have a GCP project? (Compute Engine, Cloud Monitoring, Cloud Logging)"; then
    echo ""
    echo -e "  GCP MCP servers are remote HTTP endpoints hosted by Google."
    echo -e "  Auth via service account key or gcloud application-default credentials."
    echo ""
    prompt GCP_PROJECT "GCP Project ID (e.g., my-project-123)" ""
    prompt GCP_SA_KEY "Path to service account key JSON (or leave blank for gcloud auth)" ""
    [ -n "$GCP_PROJECT" ] && set_env "GCP_PROJECT_ID" "$GCP_PROJECT"
    if [ -n "$GCP_SA_KEY" ]; then
        if [ -f "$GCP_SA_KEY" ]; then
            set_env "GOOGLE_APPLICATION_CREDENTIALS" "$GCP_SA_KEY"
            ok "GCP configured (service account key)"
        else
            echo -e "  ${YELLOW}File not found: $GCP_SA_KEY${NC}"
            ok "GCP project set — configure auth later"
        fi
    else
        ok "GCP project set — using gcloud auth (run: gcloud auth application-default login)"
    fi
else
    skip "GCP"
fi
echo ""

# --- Cisco Meraki ---
if want "meraki" "Do you have a Cisco Meraki Dashboard? (wireless, switching, security, cameras)"; then
    echo ""
    echo -e "  Meraki Magic MCP connects to the Meraki Dashboard API (~804 endpoints)."
    echo -e "  Get your API key from: ${BOLD}Dashboard → Organization → Settings → Dashboard API access${NC}"
    echo -e "  Get your Org ID from: ${BOLD}Dashboard → Organization → Overview (URL contains org ID)${NC}"
    echo ""
    # Spec 089: the official remote MCP needs only a key. Org/network IDs are discovered
    # at runtime via getOrganizations, and there is no read-only toggle because writes are
    # structurally absent from the upstream capability catalogue.
    echo "    Use a READ-ONLY key (Dashboard > My Profile > API access)."
    prompt_secret MERAKI_KEY "Meraki Dashboard API Key (read-only)"
    [ -n "$MERAKI_KEY" ] && set_env "MERAKI_DASHBOARD_API_KEY" "$MERAKI_KEY"
    ok "Cisco Meraki configured"
else
    skip "Cisco Meraki"
fi
echo ""

# --- Cisco FMC (Secure Firewall) ---
if want "fmc" "Do you have a Cisco Secure Firewall Management Center (FMC)?"; then
    echo ""
    echo -e "  FMC MCP connects via HTTP to the FMC REST API for firewall policy search."
    echo -e "  Requires FMC with API access enabled."
    echo ""
    prompt FMC_URL "FMC Base URL (https://fmc.example.com)" ""
    prompt FMC_USER "FMC API Username" ""
    prompt_secret FMC_PASS "FMC API Password"
    if yesno "Verify SSL certificate?" "y"; then
        FMC_VERIFY="true"
    else
        FMC_VERIFY="false"
    fi
    [ -n "$FMC_URL" ] && set_env "FMC_BASE_URL" "$FMC_URL"
    [ -n "$FMC_USER" ] && set_env "FMC_USERNAME" "$FMC_USER"
    [ -n "$FMC_PASS" ] && set_env "FMC_PASSWORD" "$FMC_PASS"
    set_env "FMC_VERIFY_SSL" "$FMC_VERIFY"
    ok "Cisco FMC configured"
else
    skip "Cisco FMC"
fi
echo ""

# --- Palo Alto Panorama ---
if want "panorama" "Do you have a Palo Alto Panorama instance?"; then
    echo ""
    echo -e "  Panorama MCP (read-only): firewalls, device groups, rules and objects, policy match, logs, audit comments."
    echo -e "  Use a Panorama admin role with XML API Report, Log, Configuration and Operational Requests only."
    echo -e "  To make the API key from a password instead: python3 mcp-servers/panorama-mcp/keygen.py <username>"
    echo ""
    prompt PANORAMA_HOST "Panorama URL (https://panorama.example.com)" ""
    prompt_secret PANORAMA_KEY "Panorama API Key"
    [ -n "$PANORAMA_HOST" ] && set_env "PANORAMA_HOST" "$PANORAMA_HOST"
    [ -n "$PANORAMA_KEY" ] && set_env "PANORAMA_API_KEY" "$PANORAMA_KEY"
    ok "Palo Alto Panorama configured"
else
    skip "Palo Alto Panorama"
fi
echo ""

# --- FortiManager ---
if want "fortimanager" "Do you have a FortiManager instance?"; then
    echo ""
    echo -e "  FortiManager MCP covers ADOM inventory, policy packages, object search, and install preview."
    echo ""
    prompt FORTIMANAGER_HOST_VAL "FortiManager Hostname (fortimanager.example.com)" ""
    prompt_secret FORTIMANAGER_TOKEN_VAL "FortiManager API Token"
    [ -n "$FORTIMANAGER_HOST_VAL" ] && set_env "FORTIMANAGER_HOST" "$FORTIMANAGER_HOST_VAL"
    [ -n "$FORTIMANAGER_TOKEN_VAL" ] && set_env "FORTIMANAGER_API_TOKEN" "$FORTIMANAGER_TOKEN_VAL"
    ok "FortiManager configured"
else
    skip "FortiManager"
fi
echo ""

# --- Ansible Automation Platform (AAP) ---
if want "aap" "Do you have a Red Hat Ansible Automation Platform instance?"; then
    echo ""
    echo -e "  AAP MCP provides 4 servers: Controller (45 tools), EDA (12 tools), ansible-lint (9 tools), Red Hat docs."
    echo -e "  Get your API token from: ${BOLD}AAP → Settings → Tokens → Create (Write scope)${NC}"
    echo ""
    prompt AAP_URL_VAL "AAP Controller API URL (https://aap.example.com/api/controller/v2)" ""
    prompt_secret AAP_TOKEN_VAL "AAP API Token"
    prompt EDA_URL_VAL "EDA API URL (https://aap.example.com/api/eda/v1)" ""
    prompt_secret EDA_TOKEN_VAL "EDA API Token (or same as AAP token)"
    [ -n "$AAP_URL_VAL" ] && set_env "AAP_URL" "$AAP_URL_VAL"
    [ -n "$AAP_TOKEN_VAL" ] && set_env "AAP_TOKEN" "$AAP_TOKEN_VAL"
    [ -n "$EDA_URL_VAL" ] && set_env "EDA_URL" "$EDA_URL_VAL"
    [ -n "$EDA_TOKEN_VAL" ] && set_env "EDA_TOKEN" "$EDA_TOKEN_VAL"
    ok "Ansible Automation Platform configured"
else
    skip "Ansible Automation Platform"
fi
echo ""

# --- Cisco ThousandEyes ---
if want "te-community te-official" "Do you have a Cisco ThousandEyes account? (network monitoring, path visualization, BGP)"; then
    echo ""
    echo -e "  ThousandEyes uses two MCP servers:"
    echo -e "    Community (local, 9 tools) — tests, agents, path vis, dashboards"
    echo -e "    Official (remote, ~20 tools) — alerts, outages, BGP, instant tests, endpoint agents"
    echo -e "  Both use the same API token."
    echo -e "  Get your token from: ${BOLD}ThousandEyes → Account Settings → Users & Roles → OAuth Bearer Token${NC}"
    echo ""
    prompt_secret TE_KEY "ThousandEyes API v7 OAuth Bearer Token"
    [ -n "$TE_KEY" ] && set_env "TE_TOKEN" "$TE_KEY"
    ok "Cisco ThousandEyes configured (both community and official servers)"
else
    skip "Cisco ThousandEyes"
fi
echo ""

# --- Cisco RADKit ---
if want "radkit" "Do you have a Cisco RADKit service instance? (cloud-relayed remote device access)"; then
    echo ""
    echo -e "  RADKit provides cloud-relayed access to on-premises network devices."
    echo -e "  Your RADKit service must be running and devices onboarded."
    echo -e "  Auth: certificate-based identity (generated during RADKit onboarding)."
    echo ""
    prompt RADKIT_ID "RADKit Identity (your email address)" ""
    prompt RADKIT_SERIAL "RADKit Service Serial (service instance identifier)" ""
    [ -n "$RADKIT_ID" ] && set_env "RADKIT_IDENTITY" "$RADKIT_ID"
    [ -n "$RADKIT_SERIAL" ] && set_env "RADKIT_DEFAULT_SERVICE_SERIAL" "$RADKIT_SERIAL"
    ok "Cisco RADKit configured"
    echo -e "  ${DIM}Note: Certificate files are auto-detected from ~/.radkit/identities/${NC}"
    echo -e "  ${DIM}For container deployment, set RADKIT_CERT_B64, RADKIT_KEY_B64, RADKIT_CA_B64${NC}"
else
    skip "Cisco RADKit"
fi
echo ""

# --- ContainerLab ---
if want "containerlab" "Do you have a ContainerLab API server running?"; then
    echo ""
    echo -e "  ContainerLab MCP lets NetClaw deploy and manage containerized network labs."
    echo -e "  Requires a running ContainerLab API server (clab-api-server)."
    echo ""
    echo -e "  ${BOLD}Prerequisite:${NC} A Linux user must exist on the ContainerLab host."
    echo -e "  The API server authenticates via PAM. Run this on the clab host first:"
    echo ""
    echo -e "    ${DIM}sudo groupadd -f clab_admins && sudo groupadd -f clab_api${NC}"
    echo -e "    ${DIM}sudo useradd -m -s /bin/bash netclaw 2>/dev/null || true${NC}"
    echo -e "    ${DIM}sudo usermod -aG clab_admins netclaw && sudo passwd netclaw${NC}"
    echo ""
    echo -e "  ${BOLD}If clab-api-server runs in Docker:${NC} restart it after creating the user:"
    echo -e "    ${DIM}docker restart clab-api-server${NC}"
    echo ""
    prompt CLAB_URL "ContainerLab API Server URL" "http://localhost:8080"
    prompt CLAB_USER "ContainerLab Username" "netclaw"
    prompt_secret CLAB_PASS "ContainerLab Password"
    [ -n "$CLAB_URL" ] && set_env "CLAB_API_SERVER_URL" "$CLAB_URL"
    [ -n "$CLAB_USER" ] && set_env "CLAB_API_USERNAME" "$CLAB_USER"
    [ -n "$CLAB_PASS" ] && set_env "CLAB_API_PASSWORD" "$CLAB_PASS"
    ok "ContainerLab configured"
else
    skip "ContainerLab"
fi
echo ""

# --- HumanRail ---
if want "humanrail" "Do you have a HumanRail account? (human-in-the-loop escalation for AI agents — free while in beta)"; then
    echo ""
    echo -e "  HumanRail routes agent decisions to human engineers when confidence is low,"
    echo -e "  a destructive operation needs sign-off, or an ambiguous ticket needs triage."
    echo -e "  Workers are paid via Lightning Network. Free while building the network."
    echo -e "  Get your API key at: ${BOLD}https://humanrail.dev${NC}"
    echo ""
    prompt_secret HR_KEY "HumanRail API Key (ek_live_... or ek_test_...)"
    prompt HR_URL "HumanRail MCP URL" "http://127.0.0.1:8100/mcp"
    [ -n "$HR_KEY" ] && set_env "HUMANRAIL_API_KEY" "$HR_KEY"
    [ -n "$HR_URL" ] && set_env "HUMANRAIL_MCP_URL" "$HR_URL"
    ok "HumanRail configured"
else
    skip "HumanRail"
fi
echo ""

# --- Cisco WebEx ---
if yesno "Do you have a Cisco WebEx account? (alerts, incidents, reports via WebEx spaces)"; then
    echo ""
    echo -e "  WebEx skills let NetClaw post alerts, manage incidents, and deliver reports to WebEx spaces."
    echo -e "  Create a Bot at: ${BOLD}https://developer.webex.com/my-apps${NC} → Create a New App → Bot"
    echo -e "  The bot token is long-lived (does not expire)."
    echo ""
    prompt_secret WEBEX_TOKEN "WebEx Bot Access Token"
    [ -n "$WEBEX_TOKEN" ] && set_env "WEBEX_BOT_TOKEN" "$WEBEX_TOKEN"
    echo ""
    echo -e "  ${DIM}Optional: Pre-configure default WebEx spaces for alert routing.${NC}"
    echo -e "  ${DIM}Get Room IDs from: WebEx Developer API → Rooms → List Rooms${NC}"
    echo ""
    prompt WEBEX_ALERTS "Alerts Space Room ID (for CRITICAL/HIGH alerts)" ""
    prompt WEBEX_REPORTS "Reports Space Room ID (for scheduled reports)" ""
    [ -n "$WEBEX_ALERTS" ] && set_env "WEBEX_ALERTS_ROOM_ID" "$WEBEX_ALERTS"
    [ -n "$WEBEX_REPORTS" ] && set_env "WEBEX_REPORTS_ROOM_ID" "$WEBEX_REPORTS"
    echo ""
    echo -e "  ${BOLD}Bidirectional WebEx (inbound @mentions):${NC}"
    echo -e "  To receive messages FROM WebEx, you need a public webhook URL."
    echo -e "  Development: ${BOLD}ngrok http 18789${NC} → copy the https URL"
    echo -e "  Production:  your public HTTPS domain"
    echo -e "  The webhook path is: {base_url}/webhooks/webex/default"
    echo ""
    prompt WEBEX_WEBHOOK "Webhook URL (e.g. https://abc123.ngrok-free.app/webhooks/webex/default)" ""
    [ -n "$WEBEX_WEBHOOK" ] && set_env "WEBEX_WEBHOOK_URL" "$WEBEX_WEBHOOK"
    prompt WEBEX_SECRET "Webhook Secret (optional, for HMAC signature verification)" ""
    [ -n "$WEBEX_SECRET" ] && set_env "WEBEX_WEBHOOK_SECRET" "$WEBEX_SECRET"
    ok "Cisco WebEx configured (outbound + inbound)"
else
    skip "Cisco WebEx"
fi
echo ""

# ───────────────────────────────────────────
# Twilio Voice
# ───────────────────────────────────────────

echo -e "${BOLD}Twilio Voice Integration${NC}"
echo "  Bidirectional voice calling: emergency alerts, on-demand status, inbound commands"
echo ""
if want "twilio" "Configure Twilio Voice?"; then
    echo ""
    echo -e "  Get credentials from ${CYAN}https://console.twilio.com${NC}"
    echo "  1. Account → Account SID (starts with AC)"
    echo "  2. Account → API Keys → Create Key"
    echo "     - Save API Key SID (starts with SK)"
    echo "     - Save API Key Secret"
    echo "  3. Phone Numbers → Buy a number (for inbound calls)"
    echo ""
    prompt TWILIO_SID "Account SID (ACxxxxxxxx)" ""
    set_env "TWILIO_ACCOUNT_SID" "$TWILIO_SID"
    prompt TWILIO_KEY "API Key SID (SKxxxxxxxx)" ""
    set_env "TWILIO_API_KEY_SID" "$TWILIO_KEY"
    prompt_secret TWILIO_SECRET "API Key Secret"
    set_env "TWILIO_API_SECRET" "$TWILIO_SECRET"
    prompt TWILIO_PHONE "Twilio Phone Number (+1XXXXXXXXXX)" ""
    set_env "TWILIO_PHONE_NUMBER" "$TWILIO_PHONE"
    echo ""
    echo -e "  For inbound calls, you need a public webhook URL."
    echo -e "  Development: ${CYAN}ngrok http 5001${NC}"
    echo -e "  Production:  your public HTTPS domain"
    echo -e "  The webhook path is: {base_url}/webhooks/twilio/voice"
    echo ""
    prompt TWILIO_WEBHOOK "Webhook URL (e.g. https://abc123.ngrok-free.app/webhooks/twilio/voice)" ""
    [ -n "$TWILIO_WEBHOOK" ] && set_env "TWILIO_WEBHOOK_URL" "$TWILIO_WEBHOOK"
    echo ""
    echo -e "  ${BOLD}Claude AI Integration (Full Agentic Mode)${NC}"
    echo "  For intelligent voice commands, provide your Anthropic API key."
    echo -e "  Get one from ${CYAN}https://console.anthropic.com/settings/keys${NC}"
    echo ""
    prompt_secret ANTHROPIC_KEY "Anthropic API Key (sk-ant-...) [optional]"
    [ -n "$ANTHROPIC_KEY" ] && set_env "ANTHROPIC_API_KEY" "$ANTHROPIC_KEY"
    echo ""
    echo -e "  ${BOLD}Whitelist Configuration${NC}"
    echo "  Only whitelisted numbers can receive/make calls."
    prompt TWILIO_WHITELIST_PHONE "Your mobile number (+1XXXXXXXXXX)" ""
    prompt TWILIO_WHITELIST_NAME "Label for this number" "John Mobile"
    if [ -n "$TWILIO_WHITELIST_PHONE" ]; then
        # Create config directory if needed
        mkdir -p "$NETCLAW_DIR/config"
        TWILIO_CONFIG="$NETCLAW_DIR/config/twilio-voice.json"
        printf '%s\0' "$TWILIO_WHITELIST_PHONE" "$TWILIO_WHITELIST_NAME" | \
            python3 "$SCRIPT_DIR/setup-profile.py" voice "$TWILIO_CONFIG" \
                --template "$NETCLAW_DIR/config/twilio-voice.json.example"
        ok "Whitelist configured: $TWILIO_WHITELIST_NAME ($TWILIO_WHITELIST_PHONE)"
    fi
    ok "Twilio Voice configured"
else
    skip "Twilio Voice"
fi
echo ""

# ───────────────────────────────────────────
# Protocol Peering & NetClaw Mesh
# ───────────────────────────────────────────

echo -e "${BOLD}Protocol Peering (BGP/OSPF) & NetClaw Mesh${NC}"
echo "  Configure private BGP/OSPF routing and existing NetClaw peering."
echo "  Keep routing listeners private; transport setup requires explicit review."
echo ""
if want "peering protocol" "Configure protocol peering now?"; then
    bash "$SCRIPT_DIR/peering-setup.sh"
    ok "Protocol peering configured"
else
    skip "Protocol peering (configure anytime: ./scripts/peering-setup.sh)"
fi
echo ""

# ═══════════════════════════════════════════
# Step 3: Your Identity
# ═══════════════════════════════════════════

section "Step 3: About You"

echo "  Help NetClaw work better by telling it about yourself."
echo "  This goes into USER.md (never leaves your machine)."
echo ""

prompt USER_NAME "Your name" ""
prompt USER_ROLE "Your role (e.g., Network Engineer, NetOps Lead)" "Network Engineer"
prompt USER_TZ "Your timezone (e.g., US/Eastern, UTC)" ""

USER_MD="$RUNTIME_WORKSPACE/USER.md"
if [ -n "$USER_NAME" ] || [ -n "$USER_ROLE" ] || [ -n "$USER_TZ" ]; then
    mkdir -p "$RUNTIME_WORKSPACE"
    printf '%s\0' "$USER_NAME" "$USER_ROLE" "$USER_TZ" | \
        python3 "$SCRIPT_DIR/setup-profile.py" identity "$USER_MD"
    ok "USER.md personalized"
fi

# ═══════════════════════════════════════════
# Summary
# ═══════════════════════════════════════════

section "Setup Complete"

echo "  Platform credentials saved to: $OPENCLAW_ENV"
echo ""
echo "  What's configured:"

grep -q "^NETBOX_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "NetBox" || skip "NetBox"
grep -q "^NAUTOBOT_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Nautobot" || skip "Nautobot"
grep -q "^INFRAHUB_ADDRESS=" "$OPENCLAW_ENV" 2>/dev/null && ok "OpsMill Infrahub" || skip "OpsMill Infrahub"
grep -q "^INFOBLOX_API_KEY=" "$OPENCLAW_ENV" 2>/dev/null && ok "Infoblox DDI" || skip "Infoblox DDI"
grep -q "^ITENTIAL_MCP_PLATFORM_HOST=" "$OPENCLAW_ENV" 2>/dev/null && ok "Itential IAP" || skip "Itential IAP"
grep -q "^JUNOS_DEVICES_FILE=" "$OPENCLAW_ENV" 2>/dev/null && ok "Juniper JunOS" || skip "Juniper JunOS"
grep -q "^CVP=" "$OPENCLAW_ENV" 2>/dev/null && ok "Arista CloudVision" || skip "Arista CloudVision"
grep -q "^SERVICENOW_INSTANCE_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "ServiceNow" || skip "ServiceNow"
grep -q "^APIC_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco ACI" || skip "Cisco ACI"
grep -q "^ISE_BASE=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco ISE" || skip "Cisco ISE"
grep -q "^F5_IP_ADDRESS=" "$OPENCLAW_ENV" 2>/dev/null && ok "F5 BIG-IP" || skip "F5 BIG-IP"
grep -q "^CCC_HOST=" "$OPENCLAW_ENV" 2>/dev/null && ok "Catalyst Center" || skip "Catalyst Center"
grep -q "^NVD_API_KEY=" "$OPENCLAW_ENV" 2>/dev/null && ok "NVD CVE Scanning" || skip "NVD CVE Scanning"
grep -q "^AZURE_TENANT_ID=" "$OPENCLAW_ENV" 2>/dev/null && ok "Microsoft Graph (Office 365)" || skip "Microsoft Graph (Office 365)"
grep -q "^GITHUB_PERSONAL_ACCESS_TOKEN=" "$OPENCLAW_ENV" 2>/dev/null && ok "GitHub" || skip "GitHub"
grep -q "^CML_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco CML" || skip "Cisco CML"
grep -q "^NSO_ADDRESS=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco NSO" || skip "Cisco NSO"
grep -q "^AWS_PROFILE=." "$OPENCLAW_ENV" 2>/dev/null && ok "AWS Cloud" || skip "AWS Cloud"
grep -q "^GCP_PROJECT_ID=" "$OPENCLAW_ENV" 2>/dev/null && ok "Google Cloud" || skip "Google Cloud"
grep -q "^MERAKI_DASHBOARD_API_KEY=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco Meraki" || skip "Cisco Meraki"
grep -q "^FMC_BASE_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco FMC" || skip "Cisco FMC"
grep -q "^PANOS_API_KEY=" "$OPENCLAW_ENV" 2>/dev/null && ok "Palo Alto Panorama" || skip "Palo Alto Panorama"
grep -q "^FORTIMANAGER_API_TOKEN=" "$OPENCLAW_ENV" 2>/dev/null && ok "FortiManager" || skip "FortiManager"
grep -q "^AAP_TOKEN=" "$OPENCLAW_ENV" 2>/dev/null && ok "Ansible Automation Platform" || skip "Ansible Automation Platform"
grep -q "^TE_TOKEN=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco ThousandEyes" || skip "Cisco ThousandEyes"
grep -q "^RADKIT_IDENTITY=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco RADKit" || skip "Cisco RADKit"
[ -d "$NETCLAW_DIR/mcp-servers/uml-mcp" ] && ok "UML Diagrams (Kroki — no credentials required)" || skip "UML Diagrams"
grep -q "^CLAB_API_SERVER_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "ContainerLab" || skip "ContainerLab"
grep -q "^VMANAGE_IP=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco SD-WAN" || skip "Cisco SD-WAN"
grep -q "^GRAFANA_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Grafana" || skip "Grafana"
grep -q "^PROMETHEUS_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Prometheus" || skip "Prometheus"
grep -q "^KUBESHARK_MCP_URL=" "$OPENCLAW_ENV" 2>/dev/null && ok "Kubeshark" || skip "Kubeshark"
grep -q "^NETCLAW_ROUTER_ID=" "$OPENCLAW_ENV" 2>/dev/null && ok "Protocol Participation (BGP/OSPF/GRE)" || skip "Protocol Participation"
grep -q "^HUMANRAIL_API_KEY=" "$OPENCLAW_ENV" 2>/dev/null && ok "HumanRail (human-in-the-loop escalation)" || skip "HumanRail"
grep -q "^WEBEX_BOT_TOKEN=" "$OPENCLAW_ENV" 2>/dev/null && ok "Cisco WebEx" || skip "Cisco WebEx"
grep -q "^TWILIO_ACCOUNT_SID=" "$OPENCLAW_ENV" 2>/dev/null && ok "Twilio Voice" || skip "Twilio Voice"

echo ""
echo -e "  ${BOLD}Ready to go:${NC}"
echo ""
if [ "$RUNTIME" = "hermes" ]; then
    echo -e "    ${CYAN}hermes gateway start${NC}      # background service"
    echo -e "    ${CYAN}hermes chat${NC}              # or: hermes --tui"
    echo ""
    echo -e "  Reconfigure anytime:"
    echo -e "    ${CYAN}hermes setup${NC}             # AI provider, gateway, channels"
    echo -e "    ${CYAN}./scripts/setup.sh${NC}        # Network platform credentials"
else
    echo -e "    ${CYAN}openclaw gateway${NC}          # Terminal 1"
    echo -e "    ${CYAN}openclaw chat --new${NC}       # Terminal 2"
    echo ""
    echo -e "  Reconfigure anytime:"
    echo -e "    ${CYAN}openclaw configure${NC}        # AI provider, gateway, channels"
    echo -e "    ${CYAN}./scripts/setup.sh${NC}        # Network platform credentials"
fi
echo ""

if [ "$SETUP_CHOICE" = "2" ]; then
    enterprise_setup
fi

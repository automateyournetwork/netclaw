#!/usr/bin/env bash
# NetClaw 2.0 guided enterprise setup (spec 210 FR-007): multi-user, SSO, first admin, retention,
# DefenseClaw. Sourced by scripts/setup.sh; the work is done by scripts/enterprise-setup.py so the
# interactive menu and the answers-file mode (`setup.sh --enterprise --answers FILE`) share one path.
#
# Every step can be re-run. Secrets are read with `read -rs`, piped to the helper on standard input,
# and never echoed, logged or stored in configuration (only a 0600 file path is).

ENTERPRISE_PY="${NETCLAW_PYTHON:-python3}"
ENTERPRISE_HELPER="$SCRIPT_DIR/enterprise-setup.py"

_ent() { "$ENTERPRISE_PY" -B "$ENTERPRISE_HELPER" "$@"; }

# _ent_field JSON KEY: print one top-level string field from a JSON object.
_ent_field() { "$ENTERPRISE_PY" -c 'import json,sys; v=json.loads(sys.argv[1]).get(sys.argv[2]); print("" if v is None else v)' "$1" "$2"; }

_ent_error() {
    local out="$1" code
    code="$(_ent_field "$out" error 2>/dev/null)"
    [ -n "$code" ] || return 1
    echo -e "  ${RED}✗${NC} refused: ${BOLD}${code}${NC}"
    return 0
}

_ent_secret() {
    # _ent_secret VAR "Prompt": read without echo; never printed.
    local __var="$1" __prompt="$2" __value
    echo -ne "${CYAN}${__prompt}${NC} ${DIM}(input hidden)${NC}: "
    IFS= read -rs __value
    echo ""
    printf -v "$__var" '%s' "$__value"
}

enterprise_add_provider() {
    local home="$1" origin="$2" kinds=(entra google github apple oidc) kind pid label client issuer="" tenant=""
    local allow="" out secret keyfile keyid teamid cafile=""
    tui_menu "Identity provider" "Microsoft Entra ID" "Google" "GitHub" "Sign in with Apple" "Generic OIDC (Keycloak, Okta, …)" || return 0
    kind="${kinds[$TUI_CHOICE]}"
    prompt pid "Short id for this provider (a-z, 0-9, - _)" "$kind"
    out="$(_ent steps --kind "$kind" --origin "$origin" --id "$pid")"
    _ent_error "$out" && return 1
    echo ""
    echo -e "  ${BOLD}Register NetClaw at the provider:${NC}"
    "$ENTERPRISE_PY" -c 'import json,sys; [print("   ", i+1, s) for i, s in enumerate(json.loads(sys.argv[1])["steps"])]' "$out"
    echo ""
    echo -e "  Callback URL (copy exactly): ${BOLD}$(_ent_field "$out" callback)${NC}"
    echo ""
    prompt label "Button label" "$kind"
    prompt client "Client ID"
    case "$kind" in
        entra) prompt tenant "Directory (tenant) ID";
               prompt allow "Allowed group object IDs, comma separated (blank: whole tenant)" "" ;;
        google) prompt allow "Allowed Google Workspace domains, comma separated" "" ;;
        github) prompt allow "Allowed GitHub organization ids (numeric), comma separated" "" ;;
        oidc) prompt issuer "Issuer URL (https://…)"; prompt allow "Allowed groups, comma separated" ""
              prompt cafile "CA certificate for a private issuer (blank: system roots)" "" ;;
    esac
    local allow_json=""
    if [ -n "$allow" ]; then
        local key=groups
        [ "$kind" = google ] && key=domains
        [ "$kind" = github ] && key=organizations
        allow_json="$("$ENTERPRISE_PY" -c 'import json,sys; print(json.dumps({sys.argv[1]: [v.strip() for v in sys.argv[2].split(",") if v.strip()]}))' "$key" "$allow")"
    fi
    local args=(add-provider --home "$home" --kind "$kind" --id "$pid" --label "$label" --client-id "$client")
    [ -n "$issuer" ] && args+=(--issuer "$issuer")
    [ -n "$tenant" ] && args+=(--tenant "$tenant")
    [ -n "$cafile" ] && args+=(--ca-file "$cafile")
    [ -n "$allow_json" ] && args+=(--allow "$allow_json")
    if [ "$kind" = apple ]; then
        prompt keyid "Key ID (10 characters)"
        prompt teamid "Team ID (10 characters)"
        prompt keyfile "Path to the downloaded .p8 key (must be readable only by you: chmod 600)"
        out="$(_ent "${args[@]}" --key-id "$keyid" --team-id "$teamid" --private-key-file "$keyfile")"
    else
        _ent_secret secret "Client secret"
        out="$(printf '%s' "$secret" | _ent "${args[@]}" --secret-stdin)"
        secret=""; unset secret
    fi
    _ent_error "$out" && return 1
    ok "Provider ${pid} saved (secret stored 0600; config holds only its path)"
}

enterprise_setup() {
    section "NetClaw 2.0: multi-user and SSO"
    echo "  This sets up a protected Border: named accounts, single sign-on, roles and audit."
    echo "  A Border is control-only, so it gets its own home, separate from $RUNTIME_HOME."
    echo ""
    tui_menu "Role for this machine" \
        "Single-user (keep today's behaviour)" \
        "Border (multi-user: accounts, SSO, roles, audit)" \
        "Member (enroll into an existing Border)" || return 0
    case "$TUI_CHOICE" in
        0) skip "Multi-user (single-user kept)"; return 0 ;;
        2) echo ""
           echo "  Ask the Border administrator for an enrollment packet, then run:"
           echo -e "    ${CYAN}python3 -I -B $SCRIPT_DIR/protected-enroll.py --help${NC}"
           "$ENTERPRISE_PY" -B "$SCRIPT_DIR/netclaw-upgrade.py" --home "$RUNTIME_HOME" record --role member >/dev/null 2>&1 || true
           return 0 ;;
    esac

    local home origin out
    prompt home "Border home" "$HOME/.netclaw/border"
    prompt origin "Public HTTPS origin users will open (https://host[:port])"
    out="$(_ent provision-border --home "$home" --origin "$origin")"
    _ent_error "$out" && return 1
    ok "Border home ready: $home"

    while yesno "Add a single sign-on provider?" "y"; do
        enterprise_add_provider "$home" "$origin" || true
    done

    local name display pwfile
    if yesno "Create the first administrator now?" "y"; then
        prompt name "Administrator username" "admin"
        prompt display "Display name" "$name"
        echo "  Password: at least 15 characters (hidden)."
        if "$ENTERPRISE_PY" -B "$SCRIPT_DIR/protected-owner.py" --home "$home" bootstrap-local \
            --name "$name" --display-name "$display"; then
            ok "Administrator ${name} created"
        else
            skip "administrator not created (already initialized or refused)"
        fi
    fi

    local days
    prompt days "Retention for conversations, memory, knowledge and audit (days)" "90"
    if "$ENTERPRISE_PY" -B "$SCRIPT_DIR/retention-config.py" write --home "$home" --days "$days" >/dev/null; then
        ok "Retention: ${days} days (audit exported before any prune)"
    else
        echo -e "  ${RED}✗${NC} retention refused (1-3650 days, audit at least 7)"
    fi

    out="$(_ent hud-config --home "$home")"
    if [ -n "$(_ent_field "$out" hud_config)" ]; then ok "Protected HUD configured"; else
        skip "Protected HUD config (build the HUD first: $(_ent_field "$out" build))"; fi

    if yesno "Enable the DefenseClaw security layer (recommended)?" "y"; then
        if [ -x "$SCRIPT_DIR/integrations/defenseclaw-enable.sh" ]; then "$SCRIPT_DIR/integrations/defenseclaw-enable.sh" || true; fi
    fi

    "$ENTERPRISE_PY" -B "$SCRIPT_DIR/netclaw-upgrade.py" --home "$RUNTIME_HOME" record --role border \
        --multi-user --border-home "$home" >/dev/null 2>&1 || true

    section "Multi-user summary"
    _ent summary --home "$home" | "$ENTERPRISE_PY" -c '
import json, sys
s = json.load(sys.stdin)
print("  Open:", s["origin"])
for pid, url in s["callbacks"].items():
    print("  Callback to register for", pid + ":", url)
print("\n  Next steps:")
for line in s["next"]:
    print("   -", line)'
}

#!/usr/bin/env bash
# CatClaw installer (NetClaw 2.2): one guided script for the Cisco DevNet Catalyst 9300 sandbox OR your own Catalyst 9300.
#
#   scripts/catclaw-install.sh                 interactive (arrow-key menu)
#   scripts/catclaw-install.sh --check         read-only: tools, .env names, switch reachability; changes nothing
#   scripts/catclaw-install.sh --mode sandbox|device [--with-frr|--no-frr] [--yes]
#
# What it does for you: checks your workstation, makes a private Python environment, writes a private .env (secrets are typed
# hidden and never printed), builds the image, runs the gated install (scripts/catalyst_edge_rebuild.py), starts the tunnel,
# and prints the dashboard address. The FRR lab router is optional and off unless you ask for it.
# It never reloads the switch and never touches any app except netclaw_edge (and frr_lab if you chose it).
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 1
# shellcheck source=lib/tui.sh
. "$ROOT/scripts/lib/tui.sh"

MODE=""; FRR=""; ASSUME_YES=0; CHECK=0
while [ $# -gt 0 ]; do
  case "$1" in
    --check) CHECK=1 ;;
    --mode) MODE="${2:-}"; shift ;;
    --with-frr) FRR=1 ;;
    --no-frr) FRR=0 ;;
    --yes|-y) ASSUME_YES=1 ;;
    -h|--help) sed -n 2,13p "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

VENV="$ROOT/.venv-catclaw"
ENVF="$ROOT/.env"
say()  { printf "  %b\n" "$*"; }
ok()   { printf "  ${T_CYAN}✔${T_NC} %b\n" "$*"; }
warn() { printf "  ${T_YELLOW}!${T_NC} %b\n" "$*"; }
bad()  { printf "  ${T_PINK}✘${T_NC} %b\n" "$*"; }
step() { printf "\n${T_BOLD}${T_CYAN}== %b ==${T_NC}\n" "$*"; }
ask()  { local p="$1" d="${2:-}" v; if [ "$ASSUME_YES" = 1 ] && [ -n "$d" ]; then echo "$d"; return; fi
         printf "  ${T_CYAN}%s${T_NC}%s: " "$p" "${d:+ [$d]}" >&2; read -r v; echo "${v:-$d}"; }

env_has()  { [ -f "$ENVF" ] && grep -Eq "^(export )?$1=." "$ENVF"; }
env_set()  { printf '%s' "$2" | "$PY" "$ROOT/scripts/write-env.py" "$ENVF" "$1"; }   # value comes from stdin: never in argv or logs
ask_secret() {                       # ask_secret NAME "prompt"  (hidden input; skipped if the name already exists and you press Enter)
  local name="$1" prompt="$2" v=""
  if env_has "$name"; then printf "  ${T_DIM}%s is already set; press Enter to keep it, or type a new value${T_NC}\n" "$name"; fi
  printf "  ${T_CYAN}%s${T_NC} (hidden): " "$prompt" >&2; read -rs v; echo >&2
  [ -n "$v" ] && env_set "$name" "$v"
  env_has "$name"
}

pick_python() {
  for c in python3.12 python3.11 python3.10 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)' 2>/dev/null; then echo "$c"; return; fi
  done
}

# ------------------------------------------------------------------------------------------------------------------------------
check_tools() {
  step "1. Your workstation"
  local fail=0
  BASEPY="$(pick_python)"
  if [ -n "$BASEPY" ]; then ok "Python: $($BASEPY --version 2>&1)"; else bad "Python 3.10 or newer is needed (3.12 is best): https://www.python.org/downloads/"; fail=1; fi
  if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then ok "Docker is running (needed once, to build the image)"
  else bad "Docker is not running. Install/start Docker Desktop (or docker engine): it builds the 170 MB image"; fail=1; fi
  if command -v docker >/dev/null 2>&1 && docker buildx version >/dev/null 2>&1; then ok "docker buildx present (the build scripts create their own builder if it is missing)"
  else bad "docker buildx is missing: the image build cannot run (Docker Desktop includes it; on Linux install docker-buildx-plugin)"; fail=1; fi
  if command -v rsync >/dev/null 2>&1; then ok "rsync present"; else bad "rsync is missing (the image build stages files with it): install it with your package manager"; fail=1; fi
  if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
    nmaj="$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0)"
    if [ "${nmaj:-0}" -ge 22 ]; then ok "Node.js $(node --version) and npm present (the kit builds the HUD with them)"
    else bad "Node.js 22 or newer is needed to build the HUD (found $(node --version)); or build the kit with --no-hud and have no HUD page"; fail=1; fi
  else bad "Node.js 22+ and npm are missing (the kit builds the HUD with npm ci); install Node, or run scripts/catalyst-edge/catclaw_kit.py --no-hud"; fail=1; fi
  if command -v git >/dev/null 2>&1; then ok "git present"; else bad "git is missing (the kit fetches four pinned upstream servers with it)"; fail=1; fi
  if command -v ssh >/dev/null 2>&1; then ok "ssh present"; else warn "ssh not found"; fi
  if [ -f "$ENVF" ]; then
    local perm; perm="$(stat -f '%Lp' "$ENVF" 2>/dev/null || stat -c '%a' "$ENVF" 2>/dev/null)"
    if [ "$perm" = "600" ]; then ok ".env exists with private permissions (600)"; else warn ".env mode is $perm; I will set it to 600"; chmod 600 "$ENVF" 2>/dev/null || true; fi
  else
    say "${T_DIM}no .env yet; the next step creates it${T_NC}"
  fi
  return $fail
}

make_venv() {
  step "2. Private Python environment ($VENV)"
  if [ ! -x "$VENV/bin/python" ]; then "$BASEPY" -m venv "$VENV" || { bad "could not create the virtual environment"; return 1; }; fi
  PY="$VENV/bin/python"
  if "$PY" -c 'import paramiko, scp, websockets, pygnmi, httpx, cryptography' 2>/dev/null; then ok "packages already installed"
  else
    say "installing: paramiko scp websockets pygnmi httpx cryptography"
    "$PY" -m pip install --quiet --upgrade pip >/dev/null 2>&1
    "$PY" -m pip install --quiet paramiko scp websockets pygnmi httpx cryptography || { bad "pip install failed"; return 1; }
    ok "packages installed"
  fi
}

# ------------------------------------------------------------------------------------------------------------------------------
sandbox_help() {
  step "Cisco DevNet Catalyst 9300 sandbox"
  say "1. Reserve (or open) the ${T_BOLD}Catalyst 9300${T_NC} sandbox in the Cisco DevNet Sandbox catalogue and wait for it to be ready."
  say "2. Connect your workstation to its ${T_BOLD}VPN${T_NC} (Cisco Secure Client) and ${T_BOLD}keep it connected${T_NC} for the whole install and while you use CatClaw."
  say "3. DevNet shows the switch address, username and password for ${T_BOLD}your${T_NC} session: have them ready."
  say "   ${T_DIM}Check it is a C9300 (a C9200 cannot host apps); the installer refuses anything else. Do not reload a sandbox.${T_NC}"
  [ "$ASSUME_YES" = 1 ] || { printf "\n  Press Enter when the VPN is up... "; read -r _; }
}
device_help() {
  step "Your own Catalyst 9300"
  say "You need: a ${T_BOLD}Catalyst 9300${T_NC} with IOS XE 17.x+ (IOx supported), an ${T_BOLD}SSD${T_NC} installed, and ${T_BOLD}AppGigabitEthernet${T_NC} cabling per the guide;"
  say "a privilege-15 account; SSH + NETCONF/RESTCONF reachable from this workstation. The installer checks all of this (read-only) before changing anything."
  say "${T_DIM}Production device? Start with a lab switch. CatClaw is lab-mode software: see docs/catclaw/README.md, limits.${T_NC}"
  [ "$ASSUME_YES" = 1 ] || { printf "\n  Press Enter to continue... "; read -r _; }
}

write_env() {
  step "3. Your settings (.env, private, never printed)"
  touch "$ENVF"; chmod 600 "$ENVF"
  local host user
  if env_has C9K_HOST; then host="$("$PY" "$ROOT/scripts/write-env.py" --get "$ENVF" C9K_HOST)"; else host=""; fi
  host="$(ask "Switch management address" "$host")"; [ -n "$host" ] && env_set C9K_HOST "$host"
  if env_has C9K_USERNAME; then user="$("$PY" "$ROOT/scripts/write-env.py" --get "$ENVF" C9K_USERNAME)"; else user=""; fi
  user="$(ask "Switch username" "$user")"; [ -n "$user" ] && env_set C9K_USERNAME "$user"
  ask_secret C9K_PASSWORD "Switch password" || { bad "the switch password is required"; return 1; }
  if ! env_has C9K_TUNNEL_SECRET; then
    env_set C9K_TUNNEL_SECRET "$("$PY" -c 'import secrets; print(secrets.token_urlsafe(48))')"; ok "generated a tunnel secret (C9K_TUNNEL_SECRET)"
  else ok "tunnel secret already present"; fi
  ask_secret ANTHROPIC_API_KEY "Anthropic API key (the agent's model)" || warn "no model key: the dashboard works, chat and members will not"
  say "${T_DIM}Optional keys (NVD, Cisco PSIRT, NetBox, Slack) can be added later: docs/catclaw/README.md section 3.4, docs/EDGE-SLACK.md${T_NC}"
  env_has C9K_HOST && env_has C9K_USERNAME && env_has C9K_PASSWORD
}

reach_switch() {
  step "4. Can I reach the switch? (read-only)"
  local host; host="$("$PY" "$ROOT/scripts/write-env.py" --get "$ENVF" C9K_HOST)"
  [ -n "$host" ] || { bad "no switch address"; return 1; }
  if "$PY" - "$host" <<'PYEOF'
import socket, sys
try:
    socket.create_connection((sys.argv[1], 22), 8).close()
except OSError as e:
    print("  cannot open SSH to", sys.argv[1], "-", type(e).__name__); sys.exit(1)
PYEOF
  then ok "SSH port answers on $host"; else bad "no SSH to $host. Sandbox: is the VPN connected? Own switch: routing / ACL / address?"; return 1; fi
  "$PY" scripts/catalyst_edge.py preflight >/tmp/catclaw-preflight.$$ 2>&1; local rc=$?
  if [ $rc -eq 0 ]; then ok "preflight passed (C9300, IOx, free SSD and memory)"; else
    warn "preflight reports problems (IOx off is fine: the installer turns it on). Details:"; sed -n 1,40p /tmp/catclaw-preflight.$$ | sed 's/^/     /'; fi
  rm -f /tmp/catclaw-preflight.$$
  return 0
}

choose_frr() {
  [ -n "$FRR" ] && return
  if [ "$ASSUME_YES" = 1 ]; then FRR=0; return; fi
  step "5. Optional: the FRR lab router"
  say "FRR is a small second app that gives the switch BGP/OSPF/IS-IS/EIGRP neighbours to watch. It needs extra memory on the switch."
  say "${T_BOLD}Most people do not need it.${T_NC} You can add it later."
  if tui_yesno "Install the FRR lab router too?" n; then FRR=1; else FRR=0; fi
}

run_install() {
  step "6. Build and install (about 40 minutes the first time; the VPN must stay up)"
  say "${T_DIM}the image push is slow over a VPN (9 to 15 min); the Risk phase takes about 25 min. Each phase has a check; a failure stops the run and you can resume.${T_NC}"
  deploy/catalyst-edge/build.sh || { bad "image build failed"; return 1; }
  [ "$FRR" = 1 ] && { deploy/frr-lab/build.sh || { bad "FRR image build failed (the Border can still be installed without it: run again with --no-frr)"; return 1; }; }
  "$PY" scripts/catalyst_edge_rebuild.py || { bad "install stopped at a failed gate. Fix the cause, then resume: $PY scripts/catalyst_edge_rebuild.py --from <phase>"; return 1; }
  if [ "$FRR" = 1 ]; then
    step "6b. FRR lab router"
    "$PY" scripts/catalyst_edge.py install --with-frr || { bad "FRR install failed (the Border is installed and unaffected)"; return 1; }
  fi
  ok "installed"
}

finish() {
  local host app; host="$("$PY" "$ROOT/scripts/write-env.py" --get "$ENVF" C9K_HOST)"; app="$("$PY" "$ROOT/scripts/write-env.py" --get "$ENVF" C9K_APP_IP)"; app="${app:-10.10.20.182}"
  step "Done"
  say "Dashboard:  ${T_BOLD}https://$app:8443/edge${T_NC}   (sign in with the switch username and password; accept the self-signed certificate)"
  say "Health:     curl -k https://$app:8443/healthz"
  say "Tunnel:     the model and feeds need the workstation tunnel running: ${T_DIM}$PY scripts/edge_egress_proxy.py --allow-host api.anthropic.com ...${T_NC} (the install started it; see docs/catclaw/README.md 4.3 to restart it)"
  say "Changing a setting later?  Edit .env, run '$PY scripts/catalyst_edge.py settings', then a ${T_BOLD}full${T_NC} app stop and start: '$PY scripts/catalyst_edge.py restart'."
  say "                           ${T_DIM}(a process restart does not re-read edge.env: this is the most common 'nothing happened')${T_NC}"
  say "Slack:      docs/EDGE-SLACK.md      Guide: docs/catclaw/README.md"
}

# ------------------------------------------------------------------------------------------------------------------------------
if [ "$CHECK" = 1 ]; then
  check_tools; rc=$?
  PY="$( [ -x "$VENV/bin/python" ] && echo "$VENV/bin/python" || echo "${BASEPY:-python3}" )"
  step "Settings present in .env (names only)"
  for k in C9K_HOST C9K_USERNAME C9K_PASSWORD C9K_TUNNEL_SECRET ANTHROPIC_API_KEY; do if env_has "$k"; then ok "$k"; else warn "$k missing"; fi; done
  exit $rc
fi

netclaw_logo 2>/dev/null || true
if [ -z "$MODE" ]; then
  tui_menu "CatClaw 2.2: how do you want to install?" \
    "Cisco DevNet sandbox (reserve it, connect the VPN, run: easiest)" \
    "My own Catalyst 9300 (you plug in your device)" \
    "Check my workstation and settings (read-only)" \
    "Quit"
  case "$TUI_CHOICE" in 0) MODE=sandbox ;; 1) MODE=device ;; 2) exec "$0" --check ;; *) exit 0 ;; esac
fi
case "$MODE" in sandbox) sandbox_help ;; device) device_help ;; *) echo "--mode must be sandbox or device" >&2; exit 2 ;; esac

check_tools || { bad "fix the items above, then run this script again"; exit 1; }
make_venv   || exit 1
write_env   || exit 1
reach_switch || { warn "fix the connection, then run this script again (your .env is kept)"; exit 1; }
choose_frr
if [ "$ASSUME_YES" != 1 ] && ! tui_yesno "Ready to install CatClaw on this switch now?" y; then say "Nothing was changed on the switch."; exit 0; fi
run_install || exit 1
finish

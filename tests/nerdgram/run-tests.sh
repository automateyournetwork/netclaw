#!/usr/bin/env bash
# Offline test harness for the NerdGram integration (spec 201).
#
# TWO RULES
#
# 1. **No network, no NerdGram.** The default run needs no token and no running
#    NerdGram. Live checks live in `live-api.sh`, opt-in.
#
# 2. **Exit codes are captured DIRECTLY, never through a pipe.**
#
# NerdGram is a remote MCP, so the assertions cover the registration, the
# catalog/installer/HUD joins and the SKILL.md content. For a remote MCP the
# skill is the implementation: prose carries the safety semantics.

set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PY="${NETCLAW_PY:-/usr/bin/python3}"
SKILL="$REPO_ROOT/workspace/skills/nerdgram-diagrams/SKILL.md"
CONFIG="$REPO_ROOT/config/openclaw.json"
CONTRACT="$REPO_ROOT/specs/201-nerdgram-skill/contracts/mcp-tools.md"
PASS=0
FAIL=0

check() {  # check <label> <rc>
    if [ "$2" -eq 0 ]; then
        echo "  ok   $1"; PASS=$((PASS + 1))
    else
        echo "  FAIL $1"; FAIL=$((FAIL + 1))
    fi
}

READ_TOOLS="list search get export lint render history diff"
WRITE_TOOLS="create put mkdir rename move duplicate trash generate upsert refresh replace_preview replace_apply baseline"

echo "### Registration (FR-001, FR-002, FR-003) ###"

"$PY" -c "
import json
e = json.load(open('$CONFIG'))['mcpServers']['nerdgram-mcp']
assert e['url'] == '\${NERDGRAM_MCP_URL}', e['url']
" >/dev/null 2>&1
check "registered by URL variable" $?

"$PY" -c "
import json
e = json.load(open('$CONFIG'))['mcpServers']['nerdgram-mcp']
assert e.get('transport') == 'streamable-http', e.get('transport')
" >/dev/null 2>&1
check "Streamable HTTP transport (OpenClaw defaults a bare url to legacy SSE)" $?

"$PY" -c "
import json
e = json.load(open('$CONFIG'))['mcpServers']['nerdgram-mcp']
assert e['headers'] == {'Authorization': 'Bearer \${NERDGRAM_TOKEN}'}, e['headers']
assert e['env'] == {'NERDGRAM_TOKEN': '\${NERDGRAM_TOKEN}'}, e['env']
" >/dev/null 2>&1
check "bearer auth by variable reference" $?

"$PY" -c "
import json
e = json.load(open('$CONFIG'))['mcpServers']['nerdgram-mcp']
assert 'command' not in e and 'args' not in e, e
" >/dev/null 2>&1
check "remote entry has no local command/args" $?

[ ! -d "$REPO_ROOT/mcp-servers/nerdgram-mcp" ]
check "no vendored server directory (research R1)" $?

"$PY" -c "
import json
d = json.load(open('$REPO_ROOT/config/mcp-env-defaults.json'))['servers']['nerdgram-mcp']
assert d == {'NERDGRAM_MCP_URL': 'http://127.0.0.1:8787/mcp'}, d
" >/dev/null 2>&1
check "default URL is loopback /mcp (FR-002)" $?

grep -qE '^NERDGRAM_TOKEN=$' "$REPO_ROOT/.env.example"
check ".env.example names NERDGRAM_TOKEN with no value (FR-003)" $?
grep -qE '^# NERDGRAM_MCP_URL=$' "$REPO_ROOT/.env.example"
check ".env.example names NERDGRAM_MCP_URL with no value" $?

! grep -rqE 'Bearer [A-Za-z0-9_-]{16,}' "$CONFIG" "$SKILL" "$REPO_ROOT/.env.example"
check "no literal token in config, skill or .env.example" $?
echo

echo "### Catalog, installer and HUD joins (FR-010) ###"
"$PY" -c "
import json
c = json.load(open('$REPO_ROOT/config/components/catalog.json'))
comp = {x['id']: x for x in c['components']}['nerdgram']
assert comp['servers'] == ['nerdgram-mcp'] and comp['skills'] == ['nerdgram-diagrams']
assert comp['installer']['function'] == 'component_install_nerdgram'
assert {s['key'] for s in comp['settings']} == {'NERDGRAM_TOKEN', 'NERDGRAM_MCP_URL'}
assert [s for s in comp['settings'] if s['key'] == 'NERDGRAM_TOKEN'][0]['classification'] == 'secret'
assert 'nerdgram' in {p['id']: p for p in c['profiles']}['full']['components']
" >/dev/null 2>&1
check "catalog component, settings and full profile" $?

grep -q '^component_install_nerdgram() {' "$REPO_ROOT/scripts/lib/install-steps.sh"
check "install function present" $?
grep -q 'nerdgram) function_name=component_install_nerdgram ;;' "$REPO_ROOT/scripts/lib/plan-steps.sh"
check "plan-steps route present" $?
grep -q '"nerdgram|Analysis & Diagrams|NerdGram|' "$REPO_ROOT/scripts/lib/catalog.sh"
check "generated catalog.sh row present" $?
grep -q "id: 'nerdgram'.*prefixes: \['nerdgram-'\]" "$REPO_ROOT/ui/netclaw-visual/server.js"
check "HUD node maps the nerdgram- skill prefix" $?

# The installer must never print the token value.
! awk '/^component_install_nerdgram\(\) \{/,/^}/' "$REPO_ROOT/scripts/lib/install-steps.sh" | grep -q '\$NERDGRAM_TOKEN\b\|\${NERDGRAM_TOKEN}'
check "installer checks the token without echoing it" $?
echo

echo "### The skill documents the 21-tool contract (FR-004, SC-003) ###"
[ -f "$SKILL" ]
check "SKILL.md present" $?
grep -q '^name: nerdgram-diagrams$' "$SKILL"
check "frontmatter name matches the directory" $?
for t in $READ_TOOLS $WRITE_TOOLS; do
    grep -q "\`nerdgram_$t\`" "$SKILL"
    check "skill documents nerdgram_$t" $?
    grep -q "\`nerdgram_$t\`" "$CONTRACT"
    check "contract lists nerdgram_$t" $?
done
"$PY" -c "
import re
s = open('$SKILL').read()
names = set(re.findall(r'\bnerdgram_[a-z_]+\b', s))
known = set('nerdgram_' + t for t in '''$READ_TOOLS $WRITE_TOOLS'''.split())
extra = names - known
assert not extra, extra
assert len(known) == 21
" >/dev/null 2>&1
check "skill names no tool outside the 21 (no invented tools)" $?
grep -q '8 tools' "$SKILL" && grep -q '21 tools' "$SKILL"
check "states the scope tool counts (read 8, read-write 21)" $?
echo

echo "### Safety semantics (FR-005 to FR-009) ###"
grep -q 'expectedHash' "$SKILL"
check "read-before-write with expectedHash (FR-005)" $?
grep -q 'gait-session-tracking' "$SKILL"
check "GAIT record of writes (FR-005)" $?
grep -q 'defenseclaw tool block nerdgram-mcp nerdgram_trash' "$SKILL" && grep -q 'defenseclaw tool block nerdgram-mcp nerdgram_replace_apply' "$SKILL"
check "trash and replace_apply blocked by default (FR-006)" $?
grep -qi 'approval first' "$SKILL"
check "approval before trash and bulk replace (FR-006)" $?
grep -qi 'Recommend a `read` token' "$SKILL"
check "read token by default (FR-007)" $?
grep -qi 'never logs in to a device' "$SKILL"
check "states NerdGram never touches devices (FR-008)" $?
grep -q 'pyats-topology' "$SKILL"
check "routes neighbor collection to pyats-topology (FR-008)" $?
grep -q '%% nerdgram:tag' "$SKILL" && grep -q 'click Atlanta' "$SKILL" && grep -q '%% nerdgram:generated' "$SKILL"
check "documents links, layers and the generated block (FR-009)" $?
grep -qi 'also on loopback' "$SKILL"
check "states the token is required on loopback too" $?
grep -qi 'Never ask the user to paste a token' "$SKILL"
check "never asks for a token in chat (XIII)" $?
echo

echo "### No literal token anywhere in tracked files ###"
if [ -n "${NERDGRAM_TOKEN:-}" ]; then
    ! git -C "$REPO_ROOT" grep -qF "$NERDGRAM_TOKEN" -- . 2>/dev/null
    check "the real token appears in no tracked file" $?
else
    echo "  ok   NERDGRAM_TOKEN unset — nothing to leak in this shell"
    PASS=$((PASS + 1))
fi
echo

echo "======================================"
echo " PASS: $PASS   FAIL: $FAIL"
echo "======================================"
[ "$FAIL" -eq 0 ] || exit 1
exit 0

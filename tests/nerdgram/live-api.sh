#!/usr/bin/env bash
# OPT-IN live test for the NerdGram remote MCP (spec 201).
#
# Read-only: it sends MCP initialize and tools/list, plus one request with no
# token to confirm the 401. It calls no tool and changes no diagram.
# Never run this in CI or from `run-tests.sh`.
#
# Usage:
#   set -a && . ./.env && set +a
#   ./tests/nerdgram/live-api.sh
#
# The token is read from the environment and never printed.

set -uo pipefail

PY="${NETCLAW_PY:-/usr/bin/python3}"

if [ -z "${NERDGRAM_TOKEN:-}" ]; then
    echo "SKIP: NERDGRAM_TOKEN not set." >&2
    echo "  Opt-in script; load credentials with: set -a && . ./.env && set +a" >&2
    exit 2
fi

"$PY" - <<'PY'
import json, os, sys, urllib.error, urllib.request

URL = os.environ.get("NERDGRAM_MCP_URL") or "http://127.0.0.1:8787/mcp"
TOKEN = os.environ["NERDGRAM_TOKEN"]
READ = {f"nerdgram_{t}" for t in "list search get export lint render history diff".split()}
WRITE = {f"nerdgram_{t}" for t in (
    "create put mkdir rename move duplicate trash generate upsert refresh "
    "replace_preview replace_apply baseline").split()}
fails = 0


def check(label, ok):
    global fails
    print(("  ok   " if ok else "  FAIL ") + label)
    fails += 0 if ok else 1


def post(body, token=None, session=None):
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = "Bearer " + token
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(URL, json.dumps(body).encode(), headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            raw = r.read().decode()
            sid = r.headers.get("Mcp-Session-Id")
            status = r.status
    except urllib.error.HTTPError as e:
        return e.code, None, None
    text = raw.strip()
    if text.startswith("event:") or text.startswith("data:"):
        datas = [l[5:].strip() for l in text.splitlines() if l.startswith("data:")]
        text = datas[-1] if datas else ""
    return status, (json.loads(text) if text else None), sid


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "netclaw-live-test", "version": "1"}}}

print(f"### NerdGram live check against {URL} ###")
status, _, _ = post(INIT)
check(f"no token -> 401 (got {status})", status == 401)

status, body, sid = post(INIT, TOKEN)
check(f"initialize with token -> 200 (got {status})", status == 200 and body and "result" in body)
if status != 200:
    print("Stopping: check NERDGRAM_MCP_URL and that the token is valid.")
    sys.exit(1)
post({"jsonrpc": "2.0", "method": "notifications/initialized"}, TOKEN, sid)
status, body, _ = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, TOKEN, sid)
names = {t["name"] for t in (body or {}).get("result", {}).get("tools", [])}
check(f"tools/list -> {len(names)} tools", status == 200 and bool(names))
if names == READ:
    print("  info read token: 8 read tools")
elif names == READ | WRITE:
    print("  info read-write token: 21 tools")
check("tool set is exactly the read 8 or the read-write 21", names in (READ, READ | WRITE))
unknown = names - READ - WRITE
if unknown:
    print("  info tools not in the spec 201 contract: " + ", ".join(sorted(unknown)))

print(f"\nFAIL: {fails}")
sys.exit(1 if fails else 0)
PY
exit $?

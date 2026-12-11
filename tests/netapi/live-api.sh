#!/usr/bin/env bash
# OPT-IN live test for the NetAPI remote MCP (spec 217).
#
# Read-only and deliberately tiny, far inside the anonymous limits (30
# requests a minute, 1,000 a day per client IP). Against the public, keyless
# endpoint it sends, in order:
#   initialize, notifications/initialized, tools/list,
#   check_compromised 8.8.8.8, check_compromised example.com
# plus one initialize to the account endpoint WITHOUT a token, to confirm it
# answers 401. No other value is ever sent: no internal, customer or private
# address, and no search_new_domains call.
#
# With NETAPI_TOKEN set (opt-in, never printed) it also sends initialize and
# tools/list to the account endpoint. It calls no account tool.
#
# Never run this in CI or from run-tests.sh.
#
# Usage:
#   NETAPI_LIVE=1 ./tests/netapi/live-api.sh
#   NETAPI_LIVE=1 ./tests/netapi/live-api.sh --transcript FILE   # redacted JSON transcript

set -uo pipefail

PY="${NETCLAW_PY:-/usr/bin/python3}"

if [ "${NETAPI_LIVE:-}" != "1" ]; then
    echo "SKIP: set NETAPI_LIVE=1 to send the public requests to mcp.netapi.com." >&2
    exit 2
fi

"$PY" -I - "$@" <<'PY'
import json, os, re, sys, time, urllib.error, urllib.request

PUBLIC = "https://mcp.netapi.com/mcp/public"
ACCOUNT = "https://mcp.netapi.com/mcp"
TOKEN = os.environ.get("NETAPI_TOKEN") or ""
FREE = {"check_compromised", "search_new_domains", "tld_stats", "domain_rank", "top_websites",
        "top_1m", "registrar_info", "dns_provider_info", "list_zones"}
ACCOUNT_ONLY = {"account_info", "lookup_domain", "lookup_ip", "get_download_url"}
BENIGN = ("8.8.8.8", "example.com")          # the only values ever sent to a tool
transcript_path = None
if len(sys.argv) >= 3 and sys.argv[1] == "--transcript":
    transcript_path = sys.argv[2]
transcript = []
fails = 0


def redact(text):
    text = str(text)
    if TOKEN:
        text = text.replace(TOKEN, "[REDACTED]")
    return re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._~+/=-]+", r"\1[REDACTED]", text)


def check(label, ok):
    global fails
    print(("  ok   " if ok else "  FAIL ") + redact(label))
    fails += 0 if ok else 1


def post(url, body, token=None):
    headers = {"Content-Type": "application/json",
               "Accept": "application/json, text/event-stream",
               "MCP-Protocol-Version": "2025-06-18",
               "User-Agent": "netclaw-live-test/1"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")
    started = time.time()
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw, status, ctype = r.read().decode(), r.status, r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        raw, status, ctype = e.read().decode(errors="replace"), e.code, e.headers.get("Content-Type", "")
    text = raw.strip()
    if text.startswith("event:") or text.startswith("data:"):
        datas = [l[5:].strip() for l in text.splitlines() if l.startswith("data:")]
        text = datas[-1] if datas else ""
    try:
        parsed = json.loads(text) if text else None
    except ValueError:
        parsed = None
    transcript.append({"url": url, "auth": "bearer [REDACTED]" if token else "none",
                       "request": body, "status": status, "content_type": ctype,
                       "ms": int((time.time() - started) * 1000),
                       "response": json.loads(redact(json.dumps(parsed))) if parsed is not None
                       else redact(raw[:500])})
    return status, parsed


def tool_json(body):
    """Parse the JSON text a tool returns. It is untrusted data: parsed, never acted on."""
    try:
        content = body["result"]["content"]
        return json.loads(content[0]["text"]), bool(body["result"].get("isError"))
    except (KeyError, IndexError, TypeError, ValueError):
        return None, True


INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "netclaw-live-test", "version": "1"}}}

print(f"### NetAPI live check against {PUBLIC} (keyless) ###")
status, body = post(PUBLIC, INIT)
res = (body or {}).get("result", {})
check(f"initialize -> 200 (got {status})", status == 200 and bool(res))
print(f"  info protocolVersion={res.get('protocolVersion')} serverInfo={json.dumps(res.get('serverInfo'))}")
if status != 200:
    sys.exit(1)
post(PUBLIC, {"jsonrpc": "2.0", "method": "notifications/initialized"})
status, body = post(PUBLIC, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
tools = (body or {}).get("result", {}).get("tools", [])
names = {t.get("name") for t in tools}
check(f"tools/list -> {len(names)} tools", status == 200 and bool(names))
print("  info tools: " + ", ".join(sorted(names)))
check("public tool set is exactly the 9 free tools", names == FREE)
check("no account-only tool on the public endpoint", not (names & ACCOUNT_ONLY))
ro = [t["name"] for t in tools if (t.get("annotations") or {}).get("readOnlyHint") is True]
check(f"every tool is annotated readOnlyHint ({len(ro)}/{len(tools)})", len(ro) == len(tools))

for i, value in enumerate(BENIGN, start=3):
    status, body = post(PUBLIC, {"jsonrpc": "2.0", "id": i, "method": "tools/call",
                                 "params": {"name": "check_compromised", "arguments": {"value": value}}})
    data, is_error = tool_json(body or {})
    check(f"check_compromised {value} -> 200, parseable JSON (got {status})",
          status == 200 and data is not None and not is_error)
    if isinstance(data, dict):
        print(f"  info {value}: keys={sorted(data.keys())}")
        print(f"  info {value}: listed_now={data.get('listed_now')} listed_ever={data.get('listed_ever')}")

print(f"\n### Account endpoint {ACCOUNT} ###")
status, _ = post(ACCOUNT, INIT)
check(f"initialize without a token -> 401 (got {status})", status == 401)
if TOKEN:
    status, body = post(ACCOUNT, INIT, TOKEN)
    check(f"initialize with NETAPI_TOKEN -> 200 (got {status})", status == 200)
    post(ACCOUNT, {"jsonrpc": "2.0", "method": "notifications/initialized"}, TOKEN)
    status, body = post(ACCOUNT, {"jsonrpc": "2.0", "id": 9, "method": "tools/list"}, TOKEN)
    acct = {t.get("name") for t in (body or {}).get("result", {}).get("tools", [])}
    check(f"account tools/list -> {len(acct)} tools, a superset of the free 9", FREE <= acct)
    print("  info account tools: " + ", ".join(sorted(acct)))
else:
    print("  info NETAPI_TOKEN unset: account tools/list not exercised")

if transcript_path:
    with open(transcript_path, "w") as fh:
        json.dump(transcript, fh, indent=2)
    print(f"\n  info redacted transcript written ({len(transcript)} exchanges)")
print(f"\nFAIL: {fails}")
sys.exit(1 if fails else 0)
PY
exit $?

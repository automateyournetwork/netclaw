"""Loopback Streamable-HTTP mock of an MCP endpoint. No network, no credentials.

`status_override`, `override_headers` and `override_body` reproduce the documented
HTTP status table (issue #391): 400 region signal, 401 with WWW-Authenticate, 403.

`tool_results` maps a tool name to the MCP `result` returned by `tools/call` (spec 215).
Error results built from `fixtures/tool-error-*.json` follow the documented problem members
(issue #393) but their wire nesting is **unverified-wire-shape**: the guide does not say whether
`problems` arrives in `structuredContent` or in a JSON text block, and no real error response
has been captured (no live key). Both nestings are exercised.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

GOOD_KEY = "test-canary-key-0123456789"
WWW_INVALID = 'Bearer realm="Cisco IQ", error="invalid_token"'
REGION_400 = {"error": "Missing required region signal"}
FIXTURES = Path(__file__).parent / "fixtures"
# Tool-specific inputs (spec 226): discover requires `intent`, describe requires `name`, query takes a
# structured request. Shapes follow the guide's documented inputs (issue #445); not captured traffic.
DOCUMENTED = [
    {"name": "discover", "inputSchema": {"type": "object", "properties": {"intent": {"type": "string"}},
                                         "required": ["intent"]}},
    {"name": "describe", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}},
                                         "required": ["name"]}},
    {"name": "query", "inputSchema": {"type": "object", "properties": {"from": {"type": "string"}},
                                      "required": ["from"]}},
]
REQUIRED = {t["name"]: t["inputSchema"]["required"] for t in DOCUMENTED}


def fixture(name):
    """Load a tool-error fixture (unverified-wire-shape) without its metadata members."""
    data = json.loads((FIXTURES / name).read_text())
    return {k: v for k, v in data.items() if not k.startswith("_")}


def as_text_block(result):
    """Same error, nested as a JSON text content block instead of structuredContent."""
    return {"isError": True, "content": [{"type": "text", "text": json.dumps(result["structuredContent"])}]}


def make(tools=None, sse=False, require_key=GOOD_KEY, status_override=None,
         override_headers=None, override_body=None, www_authenticate=WWW_INVALID,
         tool_results=None, rpc_errors=None, method_errors=None, raw_replies=None, tool_pages=None,
         sse_notification_first=False, protocol="2025-03-26", session_id="sess-1"):
    """method_errors: {method: JSON-RPC error} for initialize / tools/list.
    raw_replies: {method or tool name: exact body dict} sent instead of a normal reply (malformed tests).
    tool_pages: list of (tools, nextCursor) pages served in order of the `cursor` param.
    sse_notification_first: with sse, send a notification event before the matching response."""
    seen = {"auth": [], "methods": [], "headers": [], "calls": []}
    tools = [] if tools is None else tools
    tool_results = tool_results or {}
    rpc_errors = rpc_errors or {}
    method_errors = method_errors or {}
    raw_replies = raw_replies or {}
    seen["cursors"] = []
    seen["ids"] = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, data=b"", ctype="application/json", headers=None):
            self.send_response(code)
            if data:
                self.send_header("Content-Type", ctype)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if data:
                self.wfile.write(data)

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            seen["ids"].append(body.get("id"))
            seen["auth"].append(self.headers.get("Authorization"))
            seen["methods"].append(body.get("method"))
            seen["headers"].append(dict(self.headers.items()))
            if status_override:
                data = json.dumps(override_body).encode() if override_body is not None else b""
                self._send(status_override, data, headers=override_headers); return
            if self.headers.get("Authorization") != "Bearer " + require_key:
                data = json.dumps({"title": "unauthenticated", "echo": self.headers.get("Authorization")}).encode()
                self._send(401, data, "application/problem+json", {"WWW-Authenticate": www_authenticate}); return
            method = body.get("method")
            if "id" not in body:
                self._send(202); return
            reply = {"jsonrpc": "2.0", "id": body["id"]}
            params = body.get("params") or {}
            name = params.get("name") if method == "tools/call" else None
            if method in method_errors:
                reply["error"] = method_errors[method]
            elif (name or method) in raw_replies:
                reply = raw_replies[name or method]
                if callable(reply):
                    reply = reply(body)
                if method == "tools/call":
                    seen["calls"].append(params)
            elif method == "initialize":
                reply["result"] = {"protocolVersion": protocol, "capabilities": {"tools": {}},
                                   "serverInfo": {"name": "synthetic-iq", "version": "1"}}
            elif method == "tools/call":
                seen["calls"].append(params)
                missing = [k for k in REQUIRED.get(name, []) if k not in (params.get("arguments") or {})]
                if name in rpc_errors:
                    reply["error"] = rpc_errors[name]
                elif missing:
                    reply["error"] = {"code": -32602, "message": "Invalid params: missing " + ", ".join(missing)}
                else:
                    reply["result"] = tool_results.get(name, {"content": [{"type": "text", "text": "{}"}],
                                                              "structuredContent": {}})
                    if callable(reply["result"]):
                        reply["result"] = reply["result"](params["arguments"])
            elif tool_pages is not None:
                cursor = params.get("cursor")
                seen["cursors"].append(cursor)
                index = 0 if cursor is None else int(str(cursor).rsplit("-", 1)[-1])
                page_tools, nxt = tool_pages[min(index, len(tool_pages) - 1)]
                reply["result"] = {"tools": page_tools, **({"nextCursor": nxt} if nxt else {})}
            else:
                reply["result"] = {"tools": tools}
            payload = json.dumps(reply)
            if sse:
                note = json.dumps({"jsonrpc": "2.0", "method": "notifications/message",
                                   "params": {"level": "info", "data": "synthetic"}})
                events = ("event: message\ndata: " + note + "\n\n" if sse_notification_first else "")
                data = (events + "event: message\ndata: " + payload + "\n\n").encode(); ctype = "text/event-stream"
            else:
                data = payload.encode(); ctype = "application/json"
            self._send(200, data, ctype, {"Mcp-Session-Id": session_id} if session_id else {})

    class LocalServer(HTTPServer):
        def shutdown(self):
            super().shutdown()
            self.server_close()

    srv = LocalServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, args=(0.01,), daemon=True).start()
    return srv, "http://127.0.0.1:%d/mcp" % srv.server_address[1], seen

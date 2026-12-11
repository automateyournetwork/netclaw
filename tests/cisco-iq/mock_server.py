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
DOCUMENTED = [{"name": n, "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}}}
              for n in ("discover", "describe", "query")]


def fixture(name):
    """Load a tool-error fixture (unverified-wire-shape) without its metadata members."""
    data = json.loads((FIXTURES / name).read_text())
    return {k: v for k, v in data.items() if not k.startswith("_")}


def as_text_block(result):
    """Same error, nested as a JSON text content block instead of structuredContent."""
    return {"isError": True, "content": [{"type": "text", "text": json.dumps(result["structuredContent"])}]}


def make(tools=None, sse=False, require_key=GOOD_KEY, status_override=None,
         override_headers=None, override_body=None, www_authenticate=WWW_INVALID,
         tool_results=None, rpc_errors=None):
    seen = {"auth": [], "methods": [], "headers": [], "calls": []}
    tools = [] if tools is None else tools
    tool_results = tool_results or {}
    rpc_errors = rpc_errors or {}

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
            if method == "initialize":
                reply["result"] = {"protocolVersion": "2025-03-26", "capabilities": {}}
            elif method == "tools/call":
                params = body.get("params") or {}
                seen["calls"].append(params)
                name = params.get("name")
                if name in rpc_errors:
                    reply["error"] = rpc_errors[name]
                else:
                    reply["result"] = tool_results.get(name, {"content": [{"type": "text", "text": "{}"}],
                                                              "structuredContent": {}})
            else:
                reply["result"] = {"tools": tools}
            payload = json.dumps(reply)
            if sse:
                data = ("event: message\ndata: " + payload + "\n\n").encode(); ctype = "text/event-stream"
            else:
                data = payload.encode(); ctype = "application/json"
            self._send(200, data, ctype, {"Mcp-Session-Id": "sess-1"})

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d/mcp" % srv.server_address[1], seen

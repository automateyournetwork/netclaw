"""Loopback Streamable-HTTP mock of an MCP endpoint. No network, no credentials.

`status_override`, `override_headers` and `override_body` reproduce the documented
HTTP status table (issue #391): 400 region signal, 401 with WWW-Authenticate, 403.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

GOOD_KEY = "test-canary-key-0123456789"
WWW_INVALID = 'Bearer realm="Cisco IQ", error="invalid_token"'
REGION_400 = {"error": "Missing required region signal"}


def make(tools=None, sse=False, require_key=GOOD_KEY, status_override=None,
         override_headers=None, override_body=None, www_authenticate=WWW_INVALID):
    seen = {"auth": [], "methods": [], "headers": []}
    tools = [] if tools is None else tools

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
            result = {"protocolVersion": "2025-03-26", "capabilities": {}} if method == "initialize" else {"tools": tools}
            payload = json.dumps({"jsonrpc": "2.0", "id": body["id"], "result": result})
            if sse:
                data = ("event: message\ndata: " + payload + "\n\n").encode(); ctype = "text/event-stream"
            else:
                data = payload.encode(); ctype = "application/json"
            self._send(200, data, ctype, {"Mcp-Session-Id": "sess-1"})

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d/mcp" % srv.server_address[1], seen

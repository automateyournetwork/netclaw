#!/usr/bin/env python3
"""HTTPS NITRO REST mock for the spec 218 Docker lab (stdlib only).

Used only when a real NetScaler (VPX/MPX/CPX) is not available: it lets the REAL
upstream `netscaler/netscaler-mcp-server` image log in and run NITRO GETs over
verified TLS. It emulates a read-only command policy: every POST/PUT/DELETE other
than login/logout is answered "Not authorized" and counted, so the lab can show
that NetClaw sent no write. `GET /mock/stats` returns the counters.

    python3 mock_nitro_server.py --cert server.crt --key server.key --port 9443
Env: MOCK_NITRO_USER, MOCK_NITRO_PASSWORD (the account the upstream must use).
"""
from __future__ import annotations

import argparse
import json
import os
import ssl
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mock_nitro import MockNitro  # noqa: E402

NITRO = MockNitro()
STATS = {"logins": 0, "failed_logins": 0, "gets": [], "write_attempts": []}
SESSION = "mock-nitro-session-token"


class Handler(BaseHTTPRequestHandler):
    server_version = "MockNITRO/218"

    def log_message(self, fmt, *args):
        sys.stderr.write("mock-nitro %s %s\n" % (self.command, urlsplit(self.path).path))

    def _send(self, status, body, cookie=None):
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        if cookie:
            self.send_header("Set-Cookie", f"NITRO_AUTH_TOKEN={cookie}; Path=/nitro/v1; Secure; HttpOnly")
        self.end_headers()
        self.wfile.write(data)

    def _authed(self):
        return f"NITRO_AUTH_TOKEN={SESSION}" in (self.headers.get("Cookie") or "")

    def _body(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(min(length, 1_000_000)) if length else b""
        try:
            return json.loads(raw or b"{}")
        except ValueError:
            return {}

    def do_GET(self):
        parts = urlsplit(self.path)
        if parts.path == "/mock/stats":
            return self._send(200, {**STATS, "gets": STATS["gets"][-50:]})
        if not self._authed():
            return self._send(401, {"errorcode": 354, "message": "Invalid username or password", "severity": "ERROR"})
        segs = [unquote(s) for s in parts.path.split("/") if s]
        if len(segs) < 4 or segs[:2] != ["nitro", "v1"] or segs[2] not in ("config", "stat"):
            return self._send(404, {"errorcode": 1, "message": "unsupported", "severity": "ERROR"})
        endpoint, resource = segs[2], segs[3]
        name = segs[4] if len(segs) > 4 else ""
        query = parse_qs(parts.query)
        STATS["gets"].append(f"{endpoint}/{resource}{'/' + name if name else ''}")
        try:
            result = NITRO.get(endpoint, resource, name, (query.get("filter") or [""])[0])
        except LookupError:
            return self._send(404, {"errorcode": 258, "message": f"No such resource [name, {name}]", "severity": "ERROR"})
        if result is None:
            return self._send(404, {"errorcode": 1, "message": f"mock has no data for {endpoint}/{resource}",
                                    "severity": "ERROR"})
        return self._send(200, {"errorcode": 0, "message": "Done", "severity": "NONE", **result})

    def _write(self):
        path = urlsplit(self.path).path
        body = self._body()
        if path == "/nitro/v1/config/login" and self.command == "POST":
            login = body.get("login", {})
            if login.get("username") == os.environ.get("MOCK_NITRO_USER") and \
                    login.get("password") == os.environ.get("MOCK_NITRO_PASSWORD"):
                STATS["logins"] += 1
                return self._send(201, {"errorcode": 0, "message": "Done", "severity": "NONE", "sessionid": SESSION},
                                  cookie=SESSION)
            STATS["failed_logins"] += 1
            return self._send(401, {"errorcode": 354, "message": "Invalid username or password", "severity": "ERROR"})
        if path == "/nitro/v1/config/logout":
            return self._send(201, {"errorcode": 0, "message": "Done", "severity": "NONE"})
        STATS["write_attempts"].append(f"{self.command} {path}")
        return self._send(400, {"errorcode": 1, "message": "Not authorized to execute this command [mock read-only policy]",
                                "severity": "ERROR"})

    do_POST = do_PUT = do_DELETE = _write


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cert", required=True)
    parser.add_argument("--key", required=True)
    parser.add_argument("--port", type=int, default=9443)
    a = parser.parse_args()
    httpd = ThreadingHTTPServer(("0.0.0.0", a.port), Handler)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(a.cert, a.key)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    print(f"mock NITRO on :{a.port}", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()

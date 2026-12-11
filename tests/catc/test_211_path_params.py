"""Spec 211 F-073: catc-mcp path parameters stay inside the catalogued operation.

Runs the real _call() against a fake Catalyst Center on 127.0.0.1 that issues a
token and records the raw request path of every GET. Set CATC_211_SERVER_DIR to
point at another copy of the server (used for the before/after evidence).
"""
from __future__ import annotations

import http.server
import json
import os
import sys
import threading

from _harness import REPO, check, run, skip

SERVER_DIR = os.environ.get("CATC_211_SERVER_DIR") or os.path.join(REPO, "mcp-servers", "catc-mcp")
OP = ("compliance", "api_complianceDetailsOfDevice")  # /dna/intent/api/v1/compliance/{deviceUuid}/detail
PREFIX = "/dna/intent/api/v1/compliance/"


def _fake_appliance():
    seen: list[str] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def _json(self, body):
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            self._json({"Token": "fixture-token"})

        def do_GET(self):
            seen.append(self.path)
            self._json({"response": [{"ok": True}]})

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, seen


def _server():
    try:
        import httpx  # noqa: F401
        import fastmcp  # noqa: F401
    except ModuleNotFoundError:
        return None
    sys.path.insert(0, SERVER_DIR)
    import server
    return server


def test_path_params_are_one_encoded_segment():
    server = _server()
    if server is None:
        skip("path parameter containment", "httpx/fastmcp not installed here")
        return
    srv, seen = _fake_appliance()
    os.environ.update(CATALYST_CENTER_HOST=f"http://127.0.0.1:{srv.server_address[1]}",
                      CATALYST_CENTER_USERNAME="u", CATALYST_CENTER_PASSWORD="p",
                      CATALYST_CENTER_VERIFY_SSL="false")
    try:
        r = server._call(*OP, {"deviceUuid": "6f1c2b8e-1d2a-4b4e-9c55-0a1b2c3d4e5f"})
        check("a normal UUID still dispatches", r["outcome"] == "ok" and
              seen[-1] == PREFIX + "6f1c2b8e-1d2a-4b4e-9c55-0a1b2c3d4e5f/detail", f"{r} {seen}")
        for hostile in ("../../../../system/api/v1/users", "x/../../../../../api/system/v1/auth",
                        "abc?category=X#", "a b/c"):
            before = len(seen)
            server._call(*OP, {"deviceUuid": hostile})
            path = seen[-1] if len(seen) > before else None
            check(f"{hostile!r} stays one segment under the catalogued prefix",
                  path is None or (path.startswith(PREFIX) and path.endswith("/detail")
                                   and path[len(PREFIX):-len("/detail")].count("/") == 0
                                   and "?" not in path),
                  f"appliance saw {path!r}")
        for dots in ("..", "."):
            before = len(seen)
            r = server._call(*OP, {"deviceUuid": dots})
            check(f"{dots!r} is refused without a request", len(seen) == before and
                  r["outcome"] == "refused", f"{r} {seen[before:]}")
    finally:
        srv.shutdown()


if __name__ == "__main__":
    sys.exit(run([test_path_params_are_one_encoded_segment], "catc-mcp path parameters (spec 211)"))

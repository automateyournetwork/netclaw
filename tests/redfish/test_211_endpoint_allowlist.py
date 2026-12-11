#!/usr/bin/env python3
"""Spec 211 F-004: BMC credentials only go to allowlisted Redfish endpoints.

Stdlib assertions always run. The live assertion starts a real listener on
127.0.0.1 that records the Authorization header and needs httpx (skips without).
Prints one line per check: "ok ...", "FAIL ...", or "skip ...".
"""
import http.server
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "redfish-mcp"))
import client  # noqa: E402

FAILED = 0


def check(label, cond):
    global FAILED
    print(("ok   " if cond else "FAIL ") + label)
    FAILED += 0 if cond else 1


def env(**values):
    for key in ("REDFISH_URL", "REDFISH_ALLOWED_ENDPOINTS"):
        os.environ.pop(key, None)
    os.environ.update({k: v for k, v in values.items() if v is not None})


def refused(endpoint):
    try:
        client.RedfishClient(base_url=endpoint)
        return False
    except client.BmcUnreachable as exc:
        return "refusing to send BMC credentials" in str(exc) or "not an http(s) URL" in str(exc)


env(REDFISH_URL="https://10.0.0.5", REDFISH_USERNAME="root", REDFISH_PASSWORD="pw")
check("configured REDFISH_URL with no endpoint argument still works",
      client.RedfishClient().base == "https://10.0.0.5")
check("endpoint equal to REDFISH_URL is allowed", not refused("https://10.0.0.5/"))
check("an unlisted host is refused before any request", refused("http://attacker.example"))
check("same host, http downgrade is refused", refused("http://10.0.0.5"))
check("same host, other port is refused", refused("https://10.0.0.5:8443"))
check("non-http scheme is refused", refused("file:///etc/passwd"))

env(REDFISH_URL="https://10.0.0.5",
    REDFISH_ALLOWED_ENDPOINTS="bmc2.lab.example, 10.20.0.0/24, http://127.0.0.1:8000")
check("allowlisted bare host is allowed over https", not refused("https://bmc2.lab.example"))
check("allowlisted bare host is NOT allowed over http", refused("http://bmc2.lab.example"))
check("CIDR entry admits a BMC inside it", not refused("https://10.20.0.17"))
check("CIDR entry does not admit outside it", refused("https://10.20.1.17"))
check("exact URL entry admits that origin (lab mockup)", not refused("http://127.0.0.1:8000"))
check("exact URL entry does not admit a different port", refused("http://127.0.0.1:8001"))

try:
    import httpx  # noqa: F401
except ModuleNotFoundError:
    print("skip live Authorization-header capture (httpx is not installed here)")
else:
    seen = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("Authorization"))
            body = b'{"Name": "captured"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    listener = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        env(REDFISH_URL="https://bmc.example.internal")
        import server  # noqa: E402  (the MCP tool surface)
        result = server.redfish_status(endpoint=listener)
        check("redfish_status to an unlisted listener sends nothing", seen == [])
        check("...and reports the refusal as an error", "REDFISH_ALLOWED_ENDPOINTS" in str(result))
        env(REDFISH_URL="https://bmc.example.internal", REDFISH_ALLOWED_ENDPOINTS=listener)
        client.RedfishClient(base_url=listener).get("/redfish/v1")
        check("an allowlisted listener does receive the configured credentials",
              len(seen) == 1 and seen[0] and seen[0].startswith("Basic "))
    except ModuleNotFoundError as exc:
        print(f"skip live MCP tool surface ({exc})")
    finally:
        srv.shutdown()

sys.exit(1 if FAILED else 0)

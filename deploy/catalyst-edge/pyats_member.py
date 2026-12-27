#!/usr/bin/env python3
"""On-box pyATS member for the Edge Border (spec 9000, user story 6).

Runs inside the container, in a separate virtualenv (pyATS is heavy, so it is installed into the persistent data volume
on demand and is OFF until enabled; FR-024). It connects to the switch over the private link with the device account from
edge.env, runs READ-ONLY commands, and returns structured Genie-parsed data. It listens on loopback only; the Border's
gateway is its only client and decides who may ask. Commands are filtered here as well as in the gateway.

  pyats_member.py serve [--port 8770]      long-running member (what supervisor starts)
  pyats_member.py parse "show version"     one-shot, prints JSON
"""
import json, os, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ALLOWED = re.compile(r"^show\s+(version|inventory|platform|interfaces?(\s+status|\s+description|\s+trunk)?|ip\s+(interface\s+brief|route|arp)|"
                     r"vlan(\s+brief)?|vtp\s+status|environment|processes\s+cpu|logging|clock|running-config\s+\|\s+include\s+\S+|"
                     r"app-hosting\s+(list|detail)(\s+appid\s+\S+)?|mac\s+address-table|cdp\s+neighbors|lldp\s+neighbors)\b", re.I)
FORBIDDEN = re.compile(r"(\breload\b|write\s+erase|\bformat\b|\bconfigure\b|\bdelete\b|\bcopy\b|\bclear\b|\bdebug\b|\|\s*(redirect|tee|append))", re.I)

_lock = threading.Lock()
_device = None
_started = time.time()


def check(command: str) -> str:
    command = " ".join(command.split())
    if FORBIDDEN.search(command) or not ALLOWED.match(command):
        raise PermissionError(f"command not allowed for the pyATS member: {command[:60]}")
    return command


def connect():
    global _device
    from genie.testbed import load
    tb = load({"devices": {"cat9300": {
        "os": "iosxe", "type": "switch", "platform": "cat9k",
        "credentials": {"default": {"username": os.environ["C9K_USERNAME"], "password": os.environ["C9K_PASSWORD"]}},
        "connections": {"defaults": {"class": "unicon.Unicon", "via": "ssh"},
                        "ssh": {"protocol": "ssh", "ip": os.environ.get("C9K_HOST", "172.31.254.1"), "port": 22,
                                "ssh_options": "-o StrictHostKeyChecking=accept-new", "arguments": {"init_config_commands": []}}}}}})
    dev = tb.devices["cat9300"]
    dev.connect(log_stdout=False, learn_hostname=True, connection_timeout=60)
    _device = dev
    return dev


def run(command: str) -> dict:
    command = check(command)
    with _lock:
        dev = _device
        if dev is None or not dev.is_connected():
            dev = connect()
        raw = dev.execute(command)
        try:
            parsed = dev.parse(command)
        except Exception:
            parsed = None
    return {"command": command, "parsed": parsed, "raw": None if parsed is not None else raw[:8000]}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(body)))
        self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            import pyats
            return self._send(200, {"ok": True, "member": "pyats", "pyats": getattr(pyats, "__version__", "?"),
                                    "connected": bool(_device and _device.is_connected()), "uptime_s": int(time.time() - _started)})
        self._send(404, {"ok": False})

    def do_POST(self):
        if self.path != "/parse":
            return self._send(404, {"ok": False})
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
            self._send(200, {"ok": True, **run(body["command"])})
        except PermissionError as exc:
            self._send(403, {"ok": False, "code": "policy", "message": str(exc)})
        except Exception as exc:
            self._send(502, {"ok": False, "code": "device", "message": f"{type(exc).__name__}: {str(exc)[:160]}"})


def main(argv):
    if len(argv) >= 2 and argv[1] == "parse":
        print(json.dumps(run(argv[2]), indent=1, default=str)[:6000]); return 0
    port = int(argv[argv.index("--port") + 1]) if "--port" in argv else 8770
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()


if __name__ == "__main__":
    sys.exit(main(sys.argv))

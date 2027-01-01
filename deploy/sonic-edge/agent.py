#!/usr/bin/env python3
"""HTTP coordinator for the SONiC edge container.

Serves health, the latest host snapshot, and a short list of read-only tools.
The large model stays outside the switch: this process records the provider
settings and never loads weights. The API key, if present, is read from the
environment and is never written to a response or a log line.
"""
from __future__ import annotations

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from policy import READ_COMMANDS, refuse_write

STALE_S = 120
DATA_DIR = Path(os.environ.get("NETCLAW_SONIC_DATA", "/data"))
SNAPSHOT = Path(os.environ.get("NETCLAW_SONIC_SNAPSHOT", "/samples/snapshot.json"))
LISTEN = os.environ.get("NETCLAW_SONIC_LISTEN", "0.0.0.0")
PORT = int(os.environ.get("NETCLAW_SONIC_PORT", "9108"))
MODE = os.environ.get("NETCLAW_SONIC_MODE", "read-only")


def _read_snapshot():
    if not SNAPSHOT.is_file():
        return None, "snapshot is not present yet"
    try:
        payload = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, "snapshot could not be read: " + type(exc).__name__
    return payload, ""


def snapshot_age(payload):
    finished = payload.get("finished") if payload else None
    if not isinstance(finished, (int, float)):
        return None
    return max(0.0, time.time() - float(finished))


def model_status():
    provider = os.environ.get("NETCLAW_MODEL_PROVIDER", "").strip()
    name = os.environ.get("NETCLAW_MODEL_NAME", "").strip()
    base = os.environ.get("NETCLAW_MODEL_API_BASE", "").strip()
    key_set = bool(
        os.environ.get("NETCLAW_MODEL_API_KEY", "").strip()
        or os.environ.get("ANTHROPIC_API_KEY", "").strip()
        or os.environ.get("OPENAI_API_KEY", "").strip()
    )
    return {
        "external": True,
        "configured": bool(provider and key_set),
        "provider": provider or None,
        "name": name or None,
        "api_base": base or None,
        "key_present": key_set,
    }


def health_payload():
    payload, error = _read_snapshot()
    age = snapshot_age(payload) if payload else None
    snapshot_ok = bool(payload) and bool(payload.get("ok")) and age is not None and age <= STALE_S
    body = {
        "ok": snapshot_ok,
        "phase": "ready" if snapshot_ok else "waiting-for-snapshot",
        "mode": "read-only",
        "platform": "sonic",
        "snapshot_ok": snapshot_ok,
        "snapshot_age_s": None if age is None else round(age, 1),
        "snapshot_error": error,
        "model": model_status(),
        "lab_only": True,
    }
    if MODE != "read-only":
        body["note"] = "lab mode is recorded, but writes stay refused in this release"
    return body


def tool_list():
    tools = []
    for key, argv in READ_COMMANDS.items():
        tools.append({
            "name": "sonic_" + key,
            "read_only": True,
            "command": " ".join(argv),
        })
    tools.append({
        "name": "sonic_snapshot",
        "read_only": True,
        "command": "read the latest host snapshot",
    })
    return tools


def call_tool(name):
    payload, error = _read_snapshot()
    if name == "sonic_snapshot":
        if payload is None:
            return {"ok": False, "error": error}
        return {"ok": True, "snapshot": payload, "age_s": snapshot_age(payload)}
    prefix = "sonic_"
    if not name.startswith(prefix):
        return refuse_write("unknown tool")
    key = name[len(prefix):]
    if key not in READ_COMMANDS:
        return refuse_write("unknown tool")
    if payload is None:
        return {"ok": False, "error": error}
    command = (payload.get("commands") or {}).get(key)
    if not command:
        return {"ok": False, "error": "snapshot has no " + key + " read"}
    return {
        "ok": bool(command.get("ok")),
        "command": " ".join(READ_COMMANDS[key]),
        "stdout": command.get("stdout", ""),
        "error": command.get("error", ""),
        "age_s": snapshot_age(payload),
    }


def audit(line):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        path = DATA_DIR / "audit.log"
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        with path.open("a", encoding="utf-8") as handle:
            handle.write(stamp + " " + line + "\n")
    except OSError:
        # A refused write still returns 403 if the data volume is not writable.
        return


class Handler(BaseHTTPRequestHandler):
    server_version = "sonic-edge"
    sys_version = ""

    def log_message(self, fmt, *args):
        return

    def _send(self, code, body):
        raw = json.dumps(body, indent=2, sort_keys=True).encode("utf-8") + b"\n"
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/healthz":
            self._send(200, health_payload())
            return
        if path == "/v1/tools":
            self._send(200, {"ok": True, "mode": "read-only", "tools": tool_list()})
            return
        if path == "/v1/model":
            self._send(200, {"ok": True, "model": model_status()})
            return
        if path == "/v1/snapshot":
            self._send(200, call_tool("sonic_snapshot"))
            return
        self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"ok": False, "error": "JSON body required"})
            return
        if path == "/v1/tools/call":
            name = str(body.get("name") or "")
            result = call_tool(name)
            self._send(200 if result.get("ok") else 409, result)
            return
        if path in ("/v1/write", "/v1/config", "/v1/tools/write"):
            audit("refused write " + path)
            self._send(403, refuse_write())
            return
        audit("refused POST " + path)
        self._send(403, refuse_write("only read-only tool calls are accepted"))

    def do_PUT(self):
        audit("refused PUT " + urlparse(self.path).path)
        self._send(403, refuse_write())

    def do_DELETE(self):
        audit("refused DELETE " + urlparse(self.path).path)
        self._send(403, refuse_write())


def main():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    httpd = ThreadingHTTPServer((LISTEN, PORT), Handler)
    httpd.serve_forever()


if __name__ == "__main__":
    main()

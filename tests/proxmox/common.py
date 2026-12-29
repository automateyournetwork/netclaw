"""Shared helpers for the Proxmox VE integration tests (spec 286). Stdlib only, no network.

Fakes: `cosign` and `curl` and `uname` on PATH (no real download or signature check),
synthetic release tarballs, and a stand-in streamable-HTTP MCP server.
"""
import hashlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HELPER = ROOT / "scripts" / "lib" / "external-binary.sh"
REAL_PINS = ROOT / "config" / "external-binaries.json"

VERSION = "1.1.2"
ASSET = f"rust-proxmoxmcp_{VERSION}_amd64.tar.gz"
TOP = f"rust-proxmoxmcp_{VERSION}_amd64"
RELEASE_URL = f"https://github.com/mechubsec/rustproxmoxmcp/releases/download/v{VERSION}"

FAKE_COSIGN = """#!/bin/sh
# FAKE_COSIGN_FAIL=1 makes verification fail; FAKE_COSIGN_VERSION sets the reported version.
echo "$@" >> "$FAKE_LOG_DIR/cosign.log"
case "$1" in
  version) echo "GitVersion:    v${FAKE_COSIGN_VERSION:-3.1.3}"; exit 0;;
  verify-blob) [ -z "$FAKE_COSIGN_FAIL" ] && { echo "Verified OK" >&2; exit 0; }; echo "signature invalid" >&2; exit 1;;
esac
exit 2
"""

FAKE_CURL = """#!/bin/sh
# Serves $FAKE_RELEASE_DIR/<basename of url>; refuses anything that is not https. Logs every url.
out=""; url=""
while [ $# -gt 0 ]; do
  case "$1" in -o) out="$2"; shift;; --*|-*) ;; *) url="$1";; esac
  shift
done
echo "$url" >> "$FAKE_LOG_DIR/curl.log"
case "$url" in https://*) ;; *) exit 1;; esac
src="$FAKE_RELEASE_DIR/$(basename "$url")"
[ -f "$src" ] || exit 22
cp "$src" "$out"
"""

FAKE_UNAME = """#!/bin/sh
case "$1" in -s) echo "${FAKE_UNAME_S:-Linux}";; -m) echo "${FAKE_UNAME_M:-x86_64}";; *) echo "${FAKE_UNAME_S:-Linux}";; esac
"""

FAKE_BINARY = '#!/bin/sh\necho "rust-proxmoxmcp %s"\n' % VERSION


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_tarball(path, extra=None, with_binary=True, binary_text=FAKE_BINARY):
    """Write a release tarball; `extra` is a list of (name, TarInfo-tweaks dict, bytes) members."""
    with tarfile.open(path, "w:gz") as tar:
        if with_binary:
            data = binary_text.encode()
            info = tarfile.TarInfo(f"{TOP}/rust-proxmoxmcp")
            info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data))
        for name, attrs, data in extra or []:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            for key, value in attrs.items():
                setattr(info, key, value)
            tar.addfile(info, io.BytesIO(data))


def executable(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)
    return path


class Case(unittest.TestCase):
    """A home, a fake tool PATH, a release directory and a pin file with a real hash for the synthetic tarball."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nc286-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.runtime = self.home / ".openclaw"
        self.bin = self.tmp / "fakebin"
        self.logs = self.tmp / "logs"
        self.release = self.tmp / "release"
        for d in (self.logs, self.release):
            d.mkdir()
        executable(self.bin / "cosign", FAKE_COSIGN)
        executable(self.bin / "curl", FAKE_CURL)
        executable(self.bin / "uname", FAKE_UNAME)
        self.pins = self.tmp / "external-binaries.json"
        self.publish()

    def publish(self, tarball_kwargs=None, pin_sha=None, published_sha=None):
        """(Re)build the fake release and a pin file; the keyword arguments inject one fault."""
        tarball = self.release / ASSET
        build_tarball(tarball, **(tarball_kwargs or {}))
        real = sha256(tarball)
        (self.release / f"{ASSET}.sha256").write_text(f"{published_sha or real}  {ASSET}\n")
        (self.release / f"{ASSET}.cosign.bundle").write_text("{}")
        pins = json.loads(REAL_PINS.read_text())
        pins["servers"]["proxmox"]["sha256"] = real if pin_sha is None else pin_sha
        self.pins.write_text(json.dumps(pins))
        return real

    def env(self, **extra):
        base = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "RUNTIME_HOME": str(self.runtime),
                "NETCLAW_EXTBIN_PINS": str(self.pins), "FAKE_LOG_DIR": str(self.logs),
                "FAKE_RELEASE_DIR": str(self.release)}
        base.update(extra)
        return base

    def call(self, snippet, **env):
        """Run shell `snippet` with the helper sourced; return CompletedProcess (never raises)."""
        return subprocess.run(["bash", "-c", f'source "{HELPER}"; {snippet}'], capture_output=True, text=True,
                              env=self.env(**env), timeout=60)

    def curl_urls(self):
        log = self.logs / "curl.log"
        return log.read_text().split() if log.exists() else []

    def proxmox_root(self):
        return self.runtime / "proxmox"

    def assert_nothing_installed(self):
        """Invariant 1: no binary, version directory, symlink or installed.json exists."""
        self.assertFalse(self.proxmox_root().exists(), list(self.runtime.rglob("*")))
        leftovers = [p.name for p in self.runtime.glob(".extbin*")] if self.runtime.exists() else []
        self.assertEqual(leftovers, [], "temp directory not cleaned up")

    @staticmethod
    def mode(path):
        return stat.S_IMODE(os.stat(path).st_mode)


CHANGE_SET_TOOLS = {"get_proxmox_change_set", "approve_proxmox_change_set", "get_firewall_change_set",
                    "approve_firewall_change", "get_ha_rule_change_set", "approve_ha_rule_change"}
MCP_TOOLS = ["get_cluster_status", "get_vms", "get_proxmox_change_set", "approve_proxmox_change_set"]


class _McpHandler(BaseHTTPRequestHandler):
    """Streamable-HTTP MCP: initialize issues a session id, later calls must carry it."""

    def log_message(self, *args):
        pass

    def _reply(self, body, status=200, session=None):
        raw = ("event: message\ndata: " + json.dumps(body) + "\n\n").encode() if body is not None else b""
        self.send_response(status)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(raw)))
        if session:
            self.send_header("mcp-session-id", session)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):  # a followed redirect arrives as a GET; record it and refuse
        self.server.requests.append({"method": "GET", "auth": self.headers.get("Authorization")})
        self._reply(None, 405)

    def do_POST(self):
        srv = self.server
        msg = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        srv.requests.append({"method": msg.get("method"), "auth": self.headers.get("Authorization"),
                             "session": self.headers.get("mcp-session-id"), "params": msg.get("params")})
        method = msg.get("method")
        if srv.token and self.headers.get("Authorization") != f"Bearer {srv.token}":
            return self._reply({"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32001, "message": "unauthorized"}}, 401)
        if method == "initialize":
            result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                      "serverInfo": {"name": "rust-proxmoxmcp", "version": srv.server_version}}
            return self._reply({"jsonrpc": "2.0", "id": msg["id"], "result": result}, session="sess-1")
        if self.headers.get("mcp-session-id") != "sess-1":
            return self._reply({"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32002, "message": "no session"}}, 400)
        if method == "notifications/initialized":
            return self._reply(None, 202)
        if method == "tools/list":
            result = {"tools": [{"name": n, "inputSchema": {"type": "object"}} for n in srv.tools]}
        elif method == "tools/call":
            name, args = msg["params"]["name"], msg["params"].get("arguments", {})
            record = srv.change_sets.get(args.get("change_set_id"))
            result = {"content": [{"type": "text", "text": json.dumps(record)}]}
            srv.calls.append((name, args))
            if name in srv.change_set_tools and record is None:
                result = {"content": [{"type": "text", "text": "unknown change set"}], "isError": True}
            elif name in srv.change_set_tools and "approve" in name and record.get("approve_error"):
                result = {"content": [{"type": "text", "text": record["approve_error"]}], "isError": True}
            if name == "get_cluster_status":
                error = srv.cluster_errors.get(args.get("cluster"))
                result = {"content": [{"type": "text", "text": error or "{}"}], "isError": bool(error)}
            if "approve" in name and name in srv.change_set_tools and not result.get("isError"):
                record["state"] = "Approved"
                time.sleep(record.get("approve_delay", 0))  # lets a test interrupt the client mid-approval
                result = {"content": [{"type": "text", "text": record.get("approve_reply") or json.dumps(record)}]}
        else:
            result = {}
        self._reply({"jsonrpc": "2.0", "id": msg["id"], "result": result})


def start_mcp_server(token="agent-secret", server_version=VERSION, tools=None, change_sets=None,
                     change_set_tools=CHANGE_SET_TOOLS):
    """Start the stand-in on 127.0.0.1:<free port>; returns the server (`.url`, `.requests`, `.shutdown()`)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _McpHandler)
    server.token, server.server_version = token, server_version
    server.tools = MCP_TOOLS if tools is None else tools
    server.change_sets = {} if change_sets is None else change_sets
    server.change_set_tools = change_set_tools  # names answered by change_set_id; "approve" in a name approves
    server.cluster_errors = {}  # cluster name -> error text; get_cluster_status then answers isError
    server.requests = []
    server.calls = []  # (tool name, arguments) of every tools/call
    server.url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


SCRIPT = ROOT / "scripts" / "integrations" / "proxmox-enable.sh"
FAKE_SERVER = """#!/bin/sh
echo "$@" >> "$FAKE_LOG_DIR/server.log"
case "$1" in
  --version) echo "rust-proxmoxmcp ${FAKE_SERVER_VERSION:-1.1.2}";;
  token) echo "pmcp_fake_agent_token_0123456789";;
esac
exit 0
"""
FAKE_SYSTEMCTL = '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\nexit 0\n'
BASE_ENV = {"PROXMOX_CLUSTER_NAME": "lab", "PROXMOX_ENDPOINT": "https://pve.example.org:8006",
            "PROXMOX_TOKEN_ID": "netclaw@pve!agent", "PROXMOX_TOKEN_SECRET": "s3cr3t-value"}




class ScriptCase(Case):
    """A case with the pinned fake server installed, a fake `systemctl` and helpers to run proxmox-enable.sh."""

    def setUp(self):
        super().setUp()
        self.publish(tarball_kwargs={"binary_text": FAKE_SERVER})
        self.assertEqual(self.call("extbin_install proxmox").returncode, 0)
        executable(self.bin / "systemctl", FAKE_SYSTEMCTL)
        self.runtime.mkdir(exist_ok=True)

    def write_env(self, **values):
        merged = {**BASE_ENV, **values}
        (self.runtime / ".env").write_text("".join(f"{k}={v}\n" for k, v in merged.items() if v is not None))

    def run_script(self, *args, code=0, **env):
        done = subprocess.run([shutil.which("bash"), str(SCRIPT), *args], capture_output=True, text=True, env=self.env(**env), timeout=60)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def units(self):
        return list((self.home / ".config" / "systemd" / "user").glob("*proxmox*.service"))

    def fake_tokens_file(self):
        """The fake server binary mints nothing; stand in for the file the real one writes (0600)."""
        (self.proxmox_root() / "tokens.json").write_text('{"version":1,"tokens":[]}')
        (self.proxmox_root() / "tokens.json").chmod(0o600)

    def server_log(self):
        log = self.logs / "server.log"
        return log.read_text() if log.exists() else ""

    def active_systemctl(self):
        """A fake manager that reports the unit active, so reload paths run."""
        executable(self.bin / "systemctl", '#!/bin/sh\necho "$@" >> "$FAKE_LOG_DIR/systemctl.log"\n'
                   '[ "$2" = is-active ] && echo active\nexit 0\n')

    def systemctl_log(self):
        return (self.logs / "systemctl.log").read_text()


def start_redirect_server(target_url):
    """A server that answers every POST with 302 to `target_url`; records whether a bearer came in (`.requests`)."""
    class Redirect(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.server.requests.append(self.headers.get("Authorization"))
            self.send_response(302)
            self.send_header("Location", target_url)
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Redirect)
    server.requests = []
    server.url = f"http://127.0.0.1:{server.server_address[1]}/mcp"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server

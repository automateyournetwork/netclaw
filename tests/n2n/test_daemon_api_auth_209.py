"""Spec 209 FR-001 / audit A-03: the daemon HTTP API is authenticated.

Every refusal in contracts/daemon-api-auth.md is exercised against the real
``handle_http``; for each dangerous route no handler runs and nothing changes.
"""
import asyncio
import importlib.util
import json
import os
import stat
import sys

import pytest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PROTO = os.path.join(REPO, "mcp-servers", "protocol-mcp")
sys.path.insert(0, PROTO)

from bgp.federation import daemon_api_auth as auth

DANGEROUS = [
    ("POST", "/n2n/grants"), ("POST", "/n2n/classifications"), ("POST", "/n2n/approvals/resolve"),
    ("POST", "/n2n/members/add"), ("POST", "/n2n/enroll/token"), ("POST", "/n2n/trust"),
    ("POST", "/route"), ("POST", "/n2n/certs/rotate"), ("GET", "/status"),
]


def _load_daemon():
    spec = importlib.util.spec_from_file_location("bgp_daemon_v2_209", os.path.join(PROTO, "bgp-daemon-v2.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Writer:
    def __init__(self): self.buf = b""
    def write(self, data): self.buf += data
    async def drain(self): pass
    def close(self): pass
    def get_extra_info(self, *a, **k): return None


@pytest.fixture
def daemon(tmp_path):
    mod = _load_daemon()
    mod._daemon_key = auth.DaemonKey(tmp_path / "fed" / auth.FILE_NAME)
    mod._speaker = None
    calls = []

    async def spy(method, path, body):
        calls.append((method, path, body))
        return 200, {"ok": True}
    mod.handle_n2n = spy
    mod.calls = calls
    mod.key = mod._daemon_key.current()
    return mod


def _request(method="POST", path="/n2n/grants", *, host=None, key=..., body=b"{}",
             ctype="application/json", extra=()):
    port = int(os.environ.get("BGP_API_PORT", "8179"))
    lines = [f"{method} {path} HTTP/1.1", f"Host: {host or f'127.0.0.1:{port}'}"]
    if key is not None:
        lines.append(f"X-NetClaw-Daemon-Key: {key}")
    if body:
        if ctype:
            lines.append(f"Content-Type: {ctype}")
        lines.append(f"Content-Length: {len(body)}")
    lines.extend(extra)
    return ("\r\n".join(lines) + "\r\n\r\n").encode() + (body or b"")


def _send(mod, raw):
    async def go():
        reader = asyncio.StreamReader()
        reader.feed_data(raw)
        reader.feed_eof()
        writer = _Writer()
        await mod.handle_http(reader, writer)
        return writer.buf.decode()
    text = asyncio.run(go())
    status = int(text.split(" ", 2)[1])
    return status, json.loads(text.split("\r\n\r\n", 1)[1])


def _ok(mod, **kw):
    kw.setdefault("key", mod.key)
    return _request(**kw)


def test_authenticated_request_reaches_route(daemon):
    status, _ = _send(daemon, _ok(daemon, body=b'{"peer":"x"}'))
    assert status == 200 and daemon.calls == [("POST", "/n2n/grants", {"peer": "x"})]


@pytest.mark.parametrize("case,expected", [
    ("missing_key", (401, "daemon_unauthorized")),
    ("wrong_key", (401, "daemon_unauthorized")),
    ("long_key", (401, "daemon_unauthorized")),
    ("non_ascii_key", (401, "daemon_unauthorized")),
    ("foreign_host", (421, "host_refused")),
    ("no_host", (421, "host_refused")),
    ("wrong_port", (421, "host_refused")),
    ("origin", (403, "browser_refused")),
    ("cookie", (403, "browser_refused")),
    ("sec_fetch", (403, "browser_refused")),
    ("sec_fetch_dest", (403, "browser_refused")),
    ("text_plain", (415, "unsupported_media_type")),
    ("form", (415, "unsupported_media_type")),
    ("not_json", (400, "invalid_json")),
    ("json_array", (400, "invalid_json")),
    ("duplicate_host", (400, "bad_request")),
    ("duplicate_key", (400, "bad_request")),
    ("chunked", (400, "bad_request")),
    ("options", (405, "method_not_allowed")),
    ("too_large", (413, "payload_too_large")),
])
def test_refusals_never_reach_a_handler(daemon, case, expected):
    port = int(os.environ.get("BGP_API_PORT", "8179"))
    k = daemon.key
    raw = {
        "missing_key": lambda: _request(key=None),
        "wrong_key": lambda: _request(key="A" * 43),
        "long_key": lambda: _request(key=k + "A" * 200),
        "non_ascii_key": lambda: _request(key="é" * 43),
        "foreign_host": lambda: _ok(daemon, host="evil.example:8179"),
        "no_host": lambda: _ok(daemon).replace(f"Host: 127.0.0.1:{port}\r\n".encode(), b""),
        "wrong_port": lambda: _ok(daemon, host="127.0.0.1:1"),
        "origin": lambda: _ok(daemon, extra=["Origin: http://evil.example"]),
        "cookie": lambda: _ok(daemon, extra=["Cookie: a=b"]),
        "sec_fetch": lambda: _ok(daemon, extra=["Sec-Fetch-Site: cross-site"]),
        "sec_fetch_dest": lambda: _ok(daemon, extra=["Sec-Fetch-Dest: empty"]),
        "text_plain": lambda: _ok(daemon, ctype="text/plain"),
        "form": lambda: _ok(daemon, ctype="application/x-www-form-urlencoded"),
        "not_json": lambda: _ok(daemon, body=b"{not json"),
        "json_array": lambda: _ok(daemon, body=b"[1]"),
        "duplicate_host": lambda: _ok(daemon, extra=[f"Host: 127.0.0.1:{port}"]),
        "duplicate_key": lambda: _ok(daemon, extra=[f"X-NetClaw-Daemon-Key: {k}"]),
        "chunked": lambda: _ok(daemon, extra=["Transfer-Encoding: chunked"]),
        "options": lambda: _ok(daemon, method="OPTIONS", body=b""),
        "too_large": lambda: _ok(daemon).replace(b"Content-Length: 2", f"Content-Length: {auth.MAX_BODY + 1}".encode()),
    }[case]()
    status, body = _send(daemon, raw)
    assert (status, body.get("error")) == expected
    assert daemon.calls == []


@pytest.mark.parametrize("method,path", DANGEROUS)
def test_dangerous_routes_refused_without_key_and_state_unchanged(tmp_path, daemon, method, path):
    from bgp.federation.manager import FederationManager
    from bgp.federation.service import FederationService
    daemon._federation = FederationService(local_as=65001, router_id="4.4.4.4",
                                           manager=FederationManager(base_dir=str(tmp_path / "n2n")))
    db = tmp_path / "n2n" / "federation.db"
    before = db.read_bytes() if db.exists() else None
    for raw in (_request(method, path, key=None), _request(method, path, key=None, ctype="text/plain"),
                _ok(daemon, method=method, path=path, extra=["Origin: http://evil.example"])):
        status, _ = _send(daemon, raw)
        assert status in (401, 403, 415)
    assert daemon.calls == []
    assert (db.read_bytes() if db.exists() else None) == before


def test_node_fetch_sec_fetch_mode_is_allowed(daemon):
    status, _ = _send(daemon, _ok(daemon, extra=["Sec-Fetch-Mode: cors", "Accept-Language: *"]))
    assert status == 200


def test_compare_is_constant_time(daemon, monkeypatch):
    seen = []
    real = auth.secrets.compare_digest
    monkeypatch.setattr(auth.secrets, "compare_digest", lambda a, b: seen.append((a, b)) or real(a, b))
    _send(daemon, _request(key="B" * 43))
    assert seen and seen[0][0] == b"B" * 43


def test_no_key_loaded_refuses_everything(daemon):
    daemon._daemon_key = None
    status, body = _send(daemon, _ok(daemon))
    assert (status, body["error"]) == (401, "daemon_unauthorized") and daemon.calls == []


def test_key_file_created_private(tmp_path):
    path = tmp_path / "fed" / auth.FILE_NAME
    value = auth.ensure(path)
    info = path.lstat()
    assert stat.S_IMODE(info.st_mode) == 0o600 and stat.S_IMODE(path.parent.lstat().st_mode) == 0o700
    assert len(value) >= 43 and path.read_text() == f"NETCLAW_DAEMON_API_KEY={value}\n"
    assert auth.ensure(path) == value


@pytest.mark.parametrize("unsafe", ["mode", "symlink", "hardlink", "two_lines", "short", "directory"])
def test_unsafe_key_file_stops_startup(tmp_path, unsafe):
    directory = tmp_path / "fed"
    directory.mkdir(mode=0o700)
    path = directory / auth.FILE_NAME
    good = "NETCLAW_DAEMON_API_KEY=" + "a" * 43 + "\n"
    if unsafe == "symlink":
        target = directory / "real"
        target.write_text(good); target.chmod(0o600)
        path.symlink_to(target)
    elif unsafe == "hardlink":
        path.write_text(good); path.chmod(0o600)
        os.link(path, directory / "other")
    elif unsafe == "directory":
        path.mkdir()
    else:
        path.write_text({"mode": good, "two_lines": good + good,
                         "short": "NETCLAW_DAEMON_API_KEY=abc\n"}[unsafe])
        path.chmod(0o644 if unsafe == "mode" else 0o600)
    with pytest.raises(auth.DaemonKeyError):
        auth.DaemonKey(path)


def test_daemon_startup_refuses_unsafe_key(tmp_path, monkeypatch):
    path = tmp_path / auth.FILE_NAME
    path.write_text("NETCLAW_DAEMON_API_KEY=" + "a" * 43 + "\n")
    path.chmod(0o644)
    monkeypatch.setenv(auth.FILE_ENV, str(path))
    from pathlib import Path
    source = Path(PROTO, "bgp-daemon-v2.py").read_text()
    listen = source.index('await asyncio.start_server(handle_http, "127.0.0.1", API_PORT)')
    gate = source.index("_auth.DaemonKey(_auth.default_path(")
    assert gate < listen and "raise SystemExit(2)" in source[gate:listen]
    with pytest.raises(auth.DaemonKeyError):
        auth.DaemonKey(auth.default_path())


def test_rotation_is_picked_up(daemon):
    old = daemon.key
    new = auth.rotate(daemon._daemon_key.path)
    assert new != old
    assert _send(daemon, _request(key=old))[0] == 401
    assert _send(daemon, _request(key=new))[0] == 200


def test_key_made_unsafe_after_start_fails_closed(daemon):
    daemon._daemon_key.path.chmod(0o644)
    os.utime(daemon._daemon_key.path, ns=(1, 1))
    assert _send(daemon, _ok(daemon))[0] == 401


def test_caller_helpers(tmp_path, monkeypatch):
    path = tmp_path / "fed" / auth.FILE_NAME
    value = auth.ensure(path)
    monkeypatch.setenv(auth.FILE_ENV, str(path))
    assert auth.key_for() == value
    assert auth.headers(json_body=True) == {"X-NetClaw-Daemon-Key": value, "Content-Type": "application/json"}
    monkeypatch.delenv(auth.FILE_ENV)
    monkeypatch.setenv("OPENCLAW_STATE_DIR", str(tmp_path / "home"))
    monkeypatch.delenv("HERMES_HOME", raising=False)
    assert auth.default_path() == tmp_path / "home" / "netclaw-federation" / auth.FILE_NAME

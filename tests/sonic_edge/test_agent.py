import json
import os
import threading
import time
from http.client import HTTPConnection
from pathlib import Path

import agent
from collector import collect_once, write_snapshot
from conftest import FIXTURES


def _serve(tmp_path, snapshot=True, stale=False):
    samples = tmp_path / "samples"
    samples.mkdir()
    data = tmp_path / "data"
    data.mkdir()
    snap = samples / "snapshot.json"
    if snapshot:
        payload = collect_once(str(FIXTURES))
        if stale:
            payload["finished"] = time.time() - 1000
        write_snapshot(snap, payload)
    os.environ["NETCLAW_SONIC_SNAPSHOT"] = str(snap)
    os.environ["NETCLAW_SONIC_DATA"] = str(data)
    os.environ["NETCLAW_SONIC_PORT"] = "0"
    agent.SNAPSHOT = Path(snap)
    agent.DATA_DIR = Path(data)
    httpd = agent.ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    return httpd, data


def _get(httpd, path):
    conn = HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
    conn.request("GET", path)
    resp = conn.getresponse()
    body = json.loads(resp.read().decode())
    conn.close()
    return resp.status, body


def _post(httpd, path, payload):
    conn = HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
    raw = json.dumps(payload).encode()
    conn.request("POST", path, body=raw, headers={"Content-Type": "application/json"})
    resp = conn.getresponse()
    body = json.loads(resp.read().decode())
    conn.close()
    return resp.status, body


def test_health_ready_with_fresh_snapshot(tmp_path):
    httpd, _ = _serve(tmp_path)
    try:
        status, body = _get(httpd, "/healthz")
        assert status == 200
        assert body["ok"] is True
        assert body["mode"] == "read-only"
        assert body["lab_only"] is True
        assert body["model"]["external"] is True
        assert "ANTHROPIC" not in json.dumps(body)
    finally:
        httpd.shutdown()


def test_health_waits_without_snapshot(tmp_path):
    httpd, _ = _serve(tmp_path, snapshot=False)
    try:
        status, body = _get(httpd, "/healthz")
        assert status == 200
        assert body["ok"] is False
        assert body["phase"] == "waiting-for-snapshot"
    finally:
        httpd.shutdown()


def test_read_tool_returns_show_version(tmp_path):
    httpd, _ = _serve(tmp_path)
    try:
        status, body = _post(httpd, "/v1/tools/call", {"name": "sonic_version"})
        assert status == 200
        assert body["ok"] is True
        assert "SONiC" in body["stdout"]
        status, tools = _get(httpd, "/v1/tools")
        names = [item["name"] for item in tools["tools"]]
        assert "sonic_platform" in names
        assert all(item["read_only"] for item in tools["tools"])
    finally:
        httpd.shutdown()


def test_audit_failure_still_refuses_write(tmp_path):
    httpd, data = _serve(tmp_path)
    try:
        data.chmod(0o500)
        status, body = _post(httpd, "/v1/write", {"command": "config reload"})
        assert status == 403
        assert body["ok"] is False
    finally:
        data.chmod(0o700)
        httpd.shutdown()


def test_writes_are_refused_and_audited(tmp_path):
    httpd, data = _serve(tmp_path)
    try:
        status, body = _post(httpd, "/v1/write", {"command": "config reload"})
        assert status == 403
        assert body["ok"] is False
        log = (data / "audit.log").read_text()
        assert "refused write" in log
        status, body = _post(httpd, "/v1/tools/call", {"name": "sonic_reload"})
        assert body["ok"] is False
    finally:
        httpd.shutdown()


def test_model_status_never_returns_the_key(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_MODEL_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret-value-do-not-leak")
    httpd, _ = _serve(tmp_path)
    try:
        status, body = _get(httpd, "/v1/model")
        dumped = json.dumps(body)
        assert status == 200
        assert body["model"]["configured"] is True
        assert body["model"]["key_present"] is True
        assert "sk-test-secret-value-do-not-leak" not in dumped
    finally:
        httpd.shutdown()

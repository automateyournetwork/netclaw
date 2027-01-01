"""The shared Edge routes must respect EOS names and the platform's narrower card list."""

import json

from edge_app_main import build_app
from runtime import Runtime
from starlette.testclient import TestClient


def test_shared_routes_keep_the_selected_profile(env, bundle, tmp_path):
    root = tmp_path / "samples"
    root.mkdir()
    (root / "snapshot.json").write_text(json.dumps(bundle))
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "canvas.html").write_text("")
    (dist / "assets" / "brand.js").write_text('const label="NexusClaw on NX-OS";')
    rt = Runtime(dict(env, NETCLAW_EDGE_CHAT_DIST=str(dist)))
    client = TestClient(build_app(rt), base_url="https://example.test", follow_redirects=False)
    assert client.get("/chat/assets/brand.js").status_code == 401
    client.cookies.set(rt.nexus_cookie, rt.sessions.create("owner", 15, "approver", "client"))
    assert client.get("/chat/assets/brand.js").text == 'const label="AristaClaw on EOS";'
    assert client.get("/healthz").json()["platform"] == "eos"
    assert "AristaClaw" in client.get("/edge").text
    assert client.get("/api/runtime").json()["label"] == "AristaClaw"
    snap = rt.nexus_snapshot()
    assert snap["state"] == "current" and snap["platform"] == "eos"
    assert not snap.get("optional_errors")
    assert "MLAG" in rt.nexus_turn(snap, "Check MLAG", [])
    assert "EOS" in rt.nexus_turn(snap, "Check NTP", [])
    assert "EOS" in rt.nexus_context(snap, "Check NTP")

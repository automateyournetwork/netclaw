"""Read-only federation snapshot for the Edge dashboard and the telemetry tab (spec 9000).

Talks to the Border's own daemon API on 127.0.0.1 with the daemon key read from its 0600 file.  The key is never returned,
logged, or placed in an error.  Every call is a GET; nothing here can change federation state.
"""
from __future__ import annotations
import json
import os
import urllib.request
from pathlib import Path

API = os.environ.get("NETCLAW_BGP_API", "http://127.0.0.1:8179")


def _key_file(env) -> Path:
    data = Path(env.get("NETCLAW_DATA", "/var/lib/netclaw"))
    return Path(env.get("NETCLAW_DAEMON_API_KEY_FILE") or data / "border/netclaw-federation/daemon-api.env")


def _read_key(env):
    try:
        for line in _key_file(env).read_text().splitlines():
            if line.startswith("NETCLAW_DAEMON_API_KEY="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return None


def _http_get(path, key, timeout=6):
    req = urllib.request.Request(API.rstrip("/") + path, headers={"X-NetClaw-Daemon-Key": key})
    with urllib.request.urlopen(req, timeout=timeout) as r:   # noqa: S310  (loopback only)
        return json.loads(r.read().decode())


def federation_snapshot(env=None, get=None) -> dict:
    """{"available", "identity", "cert_mode", "peers": [...], "error"}.  `get(path, key)` is injectable for tests."""
    env = os.environ if env is None else env
    get = get or _http_get
    key = _read_key(env)
    if not key:
        return {"available": False, "identity": None, "cert_mode": None, "peers": [], "error": "the Border daemon key is not readable"}
    try:
        health = get("/n2n/health", key)
        certs = get("/n2n/certs", key)
        try:
            grants = get("/n2n/grants", key).get("grants", [])
        except Exception:   # noqa: BLE001  (grants are optional detail)
            grants = []
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "identity": None, "cert_mode": None, "peers": [],
                "error": f"federation daemon not answering ({type(exc).__name__})"}
    trust = {p.get("identity"): p for p in certs.get("peers", [])}
    by_peer = {}
    for g in grants:
        by_peer.setdefault(g.get("peer") or g.get("peer_identity"), []).append(g.get("target_name"))
    peers = []
    for p in health.get("peers", []):
        ident = p.get("identity")
        t = trust.get(ident, {})
        peers.append({"identity": ident, "display_name": p.get("display_name"), "state": p.get("state"),
                      "channel_state": p.get("channel_state"), "last_cause": p.get("last_cause"),
                      "endpoint": p.get("endpoint"), "trust_model": t.get("trust_model"), "verify_state": t.get("verify_state"),
                      "granted": sorted(x for x in by_peer.get(ident, []) if x), "in_flight_tasks": len(p.get("in_flight_tasks") or [])})
    return {"available": True, "identity": health.get("identity"), "cert_mode": certs.get("cert_mode"), "peers": peers, "error": None}

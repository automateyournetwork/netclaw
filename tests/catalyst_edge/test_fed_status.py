import fed_status


def env(tmp_path, key=True):
    f = tmp_path / "k.env"
    if key:
        f.write_text("NETCLAW_DAEMON_API_KEY=sekret-key-123\n")
    return {"NETCLAW_DAEMON_API_KEY_FILE": str(f)}


def test_no_key_is_unavailable(tmp_path):
    d = fed_status.federation_snapshot(env(tmp_path, key=False), get=lambda p, k: {})
    assert d["available"] is False and d["peers"] == []


def test_snapshot_merges_health_certs_grants_and_never_returns_the_key(tmp_path):
    seen = []

    def get(path, key):
        seen.append((path, key))
        return {"/n2n/health": {"identity": "me", "peers": [{"identity": "p1", "display_name": "P", "state": "active", "channel_state": "up", "in_flight_tasks": [1]}]},
                "/n2n/certs": {"cert_mode": "acme", "peers": [{"identity": "p1", "trust_model": "pinned", "verify_state": "ok"}]},
                "/n2n/grants": {"grants": [{"peer": "p1", "target_name": "b"}, {"peer": "p1", "target_name": "a"}]}}[path]
    d = fed_status.federation_snapshot(env(tmp_path), get=get)
    assert d["available"] and d["identity"] == "me" and d["cert_mode"] == "acme"
    p = d["peers"][0]
    assert p["granted"] == ["a", "b"] and p["trust_model"] == "pinned" and p["in_flight_tasks"] == 1
    assert all(k == "sekret-key-123" for _, k in seen) and "sekret" not in repr(d)


def test_grants_failure_is_tolerated_and_daemon_failure_is_unavailable(tmp_path):
    def get(path, key):
        if path == "/n2n/grants":
            raise OSError("x")
        return {"/n2n/health": {"identity": "me", "peers": []}, "/n2n/certs": {"cert_mode": "x", "peers": []}}[path]
    assert fed_status.federation_snapshot(env(tmp_path), get=get)["available"] is True

    def down(path, key):
        raise ConnectionRefusedError("sekret-key-123")
    d = fed_status.federation_snapshot(env(tmp_path), get=down)
    assert d["available"] is False and "sekret" not in repr(d) and "ConnectionRefusedError" in d["error"]

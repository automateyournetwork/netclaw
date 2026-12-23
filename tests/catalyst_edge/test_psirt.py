"""Cisco PSIRT member (spec 9000): verdicts, secrecy, API wiring. HTTP is mocked; no network."""
import psirt
from test_edge_app import make, login


class R:
    def __init__(s, code, js=None, text=""):
        s.status_code, s._j, s.text = code, js, text or str(js)
    def json(s):
        if s._j is None:
            raise ValueError
        return s._j


def fake(adv_resp, token_resp=None, seen=None):
    token_resp = token_resp or R(200, {"access_token": "TOK"})
    class C:
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def post(s, url, data=None, headers=None):
            assert "id.cisco.com" in url and data["grant_type"] == "client_credentials"
            return token_resp
        def get(s, url, params=None, headers=None):
            if seen is not None:
                seen.append((url, params, headers))
            if isinstance(adv_resp, Exception):
                raise adv_resp
            return adv_resp
    return lambda env, timeout=40: C()


ENV = {psirt.ID_KEY: "the-id", psirt.SECRET_KEY: "the-secret-value"}
ADV = {"advisories": [
    {"advisoryId": "a-high", "advisoryTitle": "High one", "sir": "High", "cvssBaseScore": "8.8", "firstFixed": ["17.15.3"], "cves": ["CVE-1"], "publicationUrl": "u"},
    {"advisoryId": "a-crit", "advisoryTitle": "Crit", "sir": "Critical", "cvssBaseScore": "9.8", "firstFixed": [], "cves": []}]}


def test_normalise():
    assert psirt.normalise_release("26.02.01") == "26.2.1" and psirt.normalise_release("17.15.01a") == "17.15.1a"


def test_attention_lists_sorted_with_fixed(monkeypatch):
    seen = []
    monkeypatch.setattr(psirt, "_client", fake(R(200, ADV), seen=seen))
    r = psirt.psirt_check(ENV, "17.15.1")
    assert r["status"] == "attention" and r["advisories"][0]["id"] == "a-crit" and r["advisories"][1]["first_fixed"] == ["17.15.3"]
    assert seen[0][0].endswith("/OSType/iosxe") and seen[0][1] == {"version": "17.15.1"} and seen[0][2]["authorization"] == "Bearer TOK"
    assert "the-secret-value" not in str(r)


def test_healthy_only_on_no_data_found(monkeypatch):
    monkeypatch.setattr(psirt, "_client", fake(R(404, text='{"errorCode":"NO_DATA_FOUND"}')))
    assert psirt.psirt_check(ENV, "26.02.01")["status"] == "healthy"
    monkeypatch.setattr(psirt, "_client", fake(R(404, text="nope")))
    assert psirt.psirt_check(ENV, "26.02.01")["status"] == "unknown"


def test_unknown_never_healthy(monkeypatch):
    import httpx
    assert psirt.psirt_check({}, "1")["code"] == "no_credentials"
    monkeypatch.setattr(psirt, "_client", fake(R(200, ADV), token_resp=R(401, {}, "bad the-secret-value")))
    r = psirt.psirt_check(ENV, "1.1.1")
    assert r["status"] == "unknown" and r["code"] == "auth_rejected" and "the-secret-value" not in str(r)
    monkeypatch.setattr(psirt, "_client", fake(R(406, text="INVALID_IOSXE_VERSION")))
    assert psirt.psirt_check(ENV, "99.9.9")["code"] == "version_not_recognised"
    monkeypatch.setattr(psirt, "_client", fake(httpx.ConnectError("x")))
    assert psirt.psirt_check(ENV, "1.1.1")["code"] == "unreachable"
    monkeypatch.setattr(psirt, "_client", fake(R(200, None)))
    assert psirt.psirt_check(ENV, "1.1.1")["status"] == "unknown"
    monkeypatch.setattr(psirt, "_client", fake(R(500)))
    assert psirt.psirt_check(ENV, "1.1.1")["status"] == "unknown"


def test_unknown_not_cached(monkeypatch):
    psirt._CACHE.clear()
    monkeypatch.setattr(psirt, "_client", fake(R(500)))
    assert psirt.psirt_report(ENV, "5.5.5")["status"] == "unknown" and "5.5.5" not in psirt._CACHE
    monkeypatch.setattr(psirt, "_client", fake(R(200, ADV)))
    psirt.psirt_report(ENV, "5.5.5")
    assert psirt.psirt_report(ENV, "5.5.5")["cached"] is True


def test_member_api_and_card(tmp_path, monkeypatch):
    monkeypatch.setattr(psirt, "psirt_report", lambda env, rel: {"member": "psirt", "ok": True, "release": rel, "status": "healthy"})
    c, rt = make(tmp_path, {"op": 15})
    assert c.post("/edge/api/member/psirt/check", json={}).status_code == 401
    login(c, "op")
    assert c.post("/edge/api/member/psirt/check", json={"release": "26.02.01"}).json()["release"] == "26.02.01"
    assert "PSIRT advisories" in c.get("/edge").text

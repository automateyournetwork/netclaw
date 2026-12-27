"""Production change-request hook: HMAC-signed webhook through the egress proxy, bound to the exact change hash; fails closed."""
import hashlib, hmac, json
import pytest
from change_engine import ChangeEngine
from cr_hook import CrHook, change_hash
from policy import PolicyError
from conftest import session

SECRET = b"cr-shared-secret-0123456789"
URL = "https://cr.example.com/netclaw/approve"


class Approver:
    """A fake CR system. Verifies the request signature and answers per `decision`."""
    def __init__(self, decision="approved", **tweak):
        self.decision, self.tweak, self.calls, self.proxy_seen = decision, tweak, [], None

    def __call__(self, url, body, headers, timeout):
        doc = json.loads(body)
        want = "sha256=" + hmac.new(SECRET, f"{headers['x-netclaw-timestamp']}.{headers['x-netclaw-nonce']}.".encode() + body, hashlib.sha256).hexdigest()
        assert hmac.compare_digest(want, headers["x-netclaw-signature"]), "request signature must verify"
        assert doc["nonce"] == headers["x-netclaw-nonce"]
        self.calls.append((url, doc))
        reply = {"status": self.decision, "change_hash": doc["change_hash"], "nonce": doc["nonce"], "cr_id": "CHG0012345"}
        reply.update(self.tweak.get("reply", {}))
        raw = self.tweak.get("raw") or json.dumps(reply).encode()
        sig = "sha256=" + hmac.new(self.tweak.get("secret", SECRET), f"resp.{doc['nonce']}.".encode() + raw, hashlib.sha256).hexdigest()
        return self.tweak.get("status", 200), {"x-netclaw-response-signature": self.tweak.get("sig", sig)}, raw


def hook(approver, **kw):
    return CrHook(URL, SECRET, post=approver, clock=lambda: 1_000_000, **kw)


def prod(switch, audit, tmp_path, h):
    return ChangeEngine(lambda: switch, audit, tmp_path / "chg", mode="production", cr_hook=h)


def ready(e, s):
    p = e.propose(s, "create", "vlan 999", "+ vlan 999", cli=["vlan 999"], expect_present=["vlan 999"])
    e.approve(p["id"], s)
    return p


def test_change_hash_is_stable_and_covers_what_is_applied():
    a = {"operation": "create", "target": "t", "netconf": None, "cli": ["vlan 9"], "expect_present": ["x"], "expect_absent": []}
    assert change_hash(a) == change_hash(dict(a, diff="a different description"))
    assert len({change_hash(a), change_hash(dict(a, cli=["vlan 10"])), change_hash(dict(a, target="u")), change_hash(dict(a, netconf="<x/>")),
                change_hash(dict(a, expect_absent=["y"]))}) == 5


def test_approved_for_exact_hash_applies_and_is_audited(switch, audit, tmp_path):
    ap = Approver()
    e, s = prod(switch, audit, tmp_path, hook(ap)), session()
    p = ready(e, s)
    out = e.apply(p["id"], s)
    assert out["state"] == "verified" and "vlan 999" in switch.cfg
    (url, doc), = ap.calls
    assert url == URL and doc["change_hash"] == p["change_hash"] == change_hash(e._p[p["id"]])
    assert doc["change_id"] == p["id"] and doc["operation"] == "create" and doc["approver"] == "developer"
    log = open(audit.path).read()
    assert "cr.approved" in log and "CHG0012345" in log and "cr-shared-secret" not in log


@pytest.mark.parametrize("decision", ["denied", "pending", "rejected", "APPROVED", ""])
def test_not_approved_means_not_applied(switch, audit, tmp_path, decision):
    e, s = prod(switch, audit, tmp_path, hook(Approver(decision))), session()
    p = ready(e, s)
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], s)
    assert x.value.code == "cr_not_approved"
    assert switch.cfg == ["hostname cat9300"] and "lock" not in switch.calls and e._p[p["id"]]["state"] == "approved"
    assert "cr_not_approved" in open(audit.path).read()


@pytest.mark.parametrize("tweak,code", [
    ({"reply": {"change_hash": "0" * 64}}, "cr_mismatch"),                 # approval for a different change
    ({"reply": {"nonce": "stale"}}, "cr_mismatch"),                        # replayed answer
    ({"sig": "sha256=" + "0" * 64}, "cr_bad_signature"),
    ({"sig": ""}, "cr_bad_signature"),
    ({"secret": b"someone-elses-secret-xx"}, "cr_bad_signature"),
    ({"status": 500}, "cr_error"), ({"status": 302}, "cr_error"), ({"status": 204}, "cr_error"),
    ({"raw": b"not json"}, "cr_error"),                                    # signed but not JSON
    ({"reply": {"expires_at": 999_999}}, "cr_expired"),
])
def test_every_bad_reply_fails_closed(switch, audit, tmp_path, tweak, code):
    e, s = prod(switch, audit, tmp_path, hook(Approver(**tweak))), session()
    p = ready(e, s)
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], s)
    assert x.value.code == code
    assert switch.cfg == ["hostname cat9300"]


def test_signed_but_malformed_json_is_refused(switch, audit, tmp_path):
    raw = b"[1,2,3]"
    class Fixed(Approver):
        def __call__(self, url, body, headers, timeout):
            n = json.loads(body)["nonce"]
            return 200, {"x-netclaw-response-signature": "sha256=" + hmac.new(SECRET, f"resp.{n}.".encode() + raw, hashlib.sha256).hexdigest()}, raw
    e, s = prod(switch, audit, tmp_path, hook(Fixed())), session()
    p = ready(e, s)
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], s)
    assert x.value.code == "cr_error"


def test_unreachable_cr_system_fails_closed(switch, audit, tmp_path):
    def boom(*a): raise TimeoutError("proxy down")
    e, s = prod(switch, audit, tmp_path, hook(boom)), session()
    p = ready(e, s)
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], s)
    assert x.value.code == "cr_unreachable" and switch.cfg == ["hostname cat9300"]


def test_unconfigured_hook_blocks_writes_in_production(switch, audit, tmp_path):
    for h in (None, CrHook("", b""), CrHook("http://cr.example.com/x", SECRET, post=Approver()),
              CrHook("https://cr.example.com:8443/x", SECRET, post=Approver()), CrHook("https://u:p@cr.example.com/x", SECRET, post=Approver()),
              CrHook(URL, b"short", post=Approver())):
        e, s = prod(switch, audit, tmp_path, h), session()
        with pytest.raises(PolicyError) as x:
            e.propose(s, "create", "v", "+", cli=["vlan 5"])
        assert x.value.code == "mode"


def test_tampering_after_proposal_is_caught(switch, audit, tmp_path):
    ap = Approver()
    e, s = prod(switch, audit, tmp_path, hook(ap)), session()
    p = ready(e, s)
    e._p[p["id"]]["cli"] = ["vlan 999", "no username admin"]       # someone edits the stored proposal after approval
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], s)
    assert x.value.code == "cr_mismatch" and not ap.calls and switch.cfg == ["hostname cat9300"]


def test_legacy_callable_hook_cannot_apply_in_production(switch, audit, tmp_path):
    e, s = prod(switch, audit, tmp_path, lambda: True), session()
    p = ready(e, s)
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], s)
    assert x.value.code == "cr_unconfigured"


def test_lab_mode_never_calls_the_hook(switch, audit, tmp_path):
    ap = Approver("denied")
    e, s = ChangeEngine(lambda: switch, audit, tmp_path / "chg", mode="lab", cr_hook=hook(ap)), session()
    p = ready(e, s)
    assert e.apply(p["id"], s)["state"] == "verified" and not ap.calls


def test_read_only_role_still_cannot_apply(switch, audit, tmp_path):
    e = prod(switch, audit, tmp_path, hook(Approver()))
    with pytest.raises(PolicyError) as x:
        e.propose(session("read-only"), "create", "v", "+", cli=["vlan 5"])
    assert x.value.code == "privilege"


def test_from_env_goes_through_the_egress_proxy(monkeypatch):
    import httpx, cr_hook
    seen = {}
    real = httpx.Client
    def spy(**kw):
        seen.update(kw)
        return real(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"{}")), **{k: v for k, v in kw.items() if k != "proxy"})
    monkeypatch.setattr(httpx, "Client", spy)
    h = CrHook.from_env({"NETCLAW_EDGE_CR_URL": URL, "NETCLAW_EDGE_CR_SECRET": SECRET.decode(), "NETCLAW_EDGE_PROXY_PORT": "3129"})
    assert h.configured
    with pytest.raises(PolicyError):                              # unsigned reply from the mock: refused
        h.check({"id": "c", "operation": "create", "target": "t", "operator": "o", "cli": ["x"]}, session())
    assert seen["proxy"] == "http://127.0.0.1:3129" and seen["follow_redirects"] is False and seen["verify"] is True
    assert CrHook.from_env({"NETCLAW_EDGE_CR_URL": URL}).problem and not CrHook.from_env({}).configured


def test_runtime_builds_hook_only_in_production(tmp_path):
    from runtime import Runtime
    lab = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path / "a")})
    assert lab.cr_hook is None
    prod_rt = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path / "b"), "NETCLAW_EDGE_MODE": "production"})
    assert prod_rt.cr_hook is not None and not prod_rt.cr_hook.configured           # no URL: every write refused
    ok = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path / "c"), "NETCLAW_EDGE_MODE": "production", "NETCLAW_EDGE_CR_URL": URL,
                  "NETCLAW_EDGE_CR_SECRET": SECRET.decode()})
    assert ok.cr_hook.configured and ok.engine.cr_hook is ok.cr_hook

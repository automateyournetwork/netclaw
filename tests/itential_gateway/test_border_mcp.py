"""Spec 222: Border MCP service — auth gate, member-only-through-Border, audit (FR-009..011, SC-004)."""
import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "mcp-servers/netclaw-border-mcp"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(SRC))
    spec.loader.exec_module(module)
    return module


class FakeDaemon:
    def __init__(self):
        self.calls = []
        self.members = [{"member_id": "netclaw/netbox", "state": "active", "specialty": ["netbox-reconcile"]},
                        {"member_id": "netclaw/pyats", "state": "active",
                         "specialty": ["pyats-health-check", "pyats-config-mgmt"]}]

    async def call(self, method, path, body=None, timeout=20.0):
        self.calls.append((method, path, body))
        if path == "/n2n/members":
            return 200, {"members": self.members}
        if path == "/n2n/status":
            return 200, {"enabled": True, "identity": "as65001-4.4.4.4", "peers": []}
        if path == "/n2n/route":
            return 200, {"task_id": "t-1"}
        if path.startswith("/n2n/tasks/"):
            return 200, {"state": "completed", "output_text": "80 devices, 26 sites"}
        return 404, {}


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_BORDER_MCP_AUDIT", str(tmp_path / "audit.jsonl"))
    monkeypatch.setenv("N2N_RISK_NAME", "netclaw")
    module = load("core")
    module.DAEMON_CLIENT = FakeDaemon()
    module.JOBS.clear()
    return module


def audit_rows(tmp_path):
    p = tmp_path / "audit.jsonl"
    return [json.loads(line) for line in p.read_text().splitlines()] if p.exists() else []


def run(coro):
    return asyncio.run(coro)


def test_status_and_members_are_audited_with_platform_ref(core, tmp_path):
    out = run(core.border_status("job-123"))
    assert out["ok"] and out["data"]["risk_name"] == "netclaw"
    assert {m["id"] for m in out["data"]["members"]} == {"netclaw/netbox", "netclaw/pyats"}
    rows = audit_rows(tmp_path)
    assert len(rows) == 1 and rows[0]["platform_ref"] == "job-123" and rows[0]["tool"] == "border_status"
    assert rows[0]["caller"].startswith("itential-gateway:")


def test_member_view_exposes_no_endpoints_or_keys(core):
    core.DAEMON_CLIENT.members[0].update(pinned_key="-----BEGIN CERT", endpoint="127.0.0.1:5001")
    out = run(core.risk_members())
    text = json.dumps(out)
    assert "BEGIN CERT" not in text and "127.0.0.1" not in text


def test_delegate_goes_through_border_route(core, tmp_path):
    out = run(core.delegate("netbox", "netbox-reconcile", "list sites", "session-9"))
    assert out["ok"] and out["data"]["status"] == "running"
    assert ("POST", "/n2n/route", {"capability": "netbox-reconcile", "request_text": "list sites"}) in core.DAEMON_CLIENT.calls
    res = run(core.job_result(out["data"]["job_id"], wait_s=0))
    assert res["data"]["status"] == "done" and res["data"]["result"] == "80 devices, 26 sites"
    rows = audit_rows(tmp_path)
    assert rows[0]["member"] == "netbox" and rows[0]["platform_ref"] == "session-9"


@pytest.mark.parametrize("member,cap,code", [
    ("ghost", "netbox-reconcile", "denied"),              # unknown member
    ("netbox", "pyats-health-check", "denied"),           # capability not in that member's scope
    ("pyats", "pyats-config-mgmt", "denied"),             # write-shaped capability refused until the 2.1 approvals spec
    ("../etc", "x", "invalid_argument"),
])
def test_delegate_refusals_are_audited(core, tmp_path, member, cap, code):
    out = run(core.delegate(member, cap, "do it"))
    assert not out["ok"] and out["error"]["code"] == code
    assert not any(c[1] == "/n2n/route" for c in core.DAEMON_CLIENT.calls)
    rows = audit_rows(tmp_path)
    assert len(rows) == 1 and rows[0]["decision"] == "denied"


def test_every_call_writes_exactly_one_record(core, tmp_path):
    run(core.border_status())
    run(core.risk_members())
    run(core.member_capabilities("netbox"))
    run(core.delegate("ghost", "x", "y"))
    assert len(audit_rows(tmp_path)) == 4


def test_audit_failure_refuses_the_call(core, monkeypatch, tmp_path):
    blocker = tmp_path / "blocked"
    blocker.write_text("")
    monkeypatch.setenv("NETCLAW_BORDER_MCP_AUDIT", str(blocker / "audit.jsonl"))
    out = run(core.border_status())
    assert not out["ok"] and "audit" in out["error"]["message"]


def test_redaction():
    module = load("core")
    assert "s3cr3t" not in module.redact("password=s3cr3t token: abc")


def test_server_refuses_short_token(monkeypatch):
    pytest.importorskip("fastmcp")
    monkeypatch.setenv("NETCLAW_BORDER_MCP_TOKEN", "short")
    server = load("server")
    with pytest.raises(SystemExit):
        server.app()


def test_bearer_gate_rejects_without_token(monkeypatch):
    pytest.importorskip("fastmcp")
    token = "t" * 40
    monkeypatch.setenv("NETCLAW_BORDER_MCP_TOKEN", token)
    server = load("server")
    sent = []

    async def inner(scope, receive, send):
        sent.append("inner")

    async def send(message):
        sent.append(message)

    gate = server.BearerGate(inner, token)
    asyncio.run(gate({"type": "http", "headers": []}, None, send))
    assert sent[0]["status"] == 401 and "inner" not in sent
    sent.clear()
    asyncio.run(gate({"type": "http", "headers": [(b"authorization", f"Bearer {token}".encode())]}, None, send))
    assert sent == ["inner"]


def test_member_tool_specs_skip_writes_and_read_descriptions(core, tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_DATA", str(tmp_path))
    skill = tmp_path / "members/pyats/workspace/skills/pyats-health-check"
    skill.mkdir(parents=True)
    skill.joinpath("SKILL.md").write_text("---\nname: pyats-health-check\ndescription: Run read-only health checks. More text.\n---\n")
    specs = {s["member"]: s for s in run(core.member_tool_specs())}
    assert set(specs) == {"netbox", "pyats"}
    caps = {c["name"]: c["summary"] for c in specs["pyats"]["capabilities"]}
    assert caps == {"pyats-health-check": "Run read-only health checks."}  # pyats-config-mgmt is a write


def test_member_tool_routes_through_border_delegate(core, tmp_path, monkeypatch):
    pytest.importorskip("fastmcp")
    server = load("server")
    server.core = core
    spec = {"member": "netbox", "capabilities": [{"name": "netbox-reconcile", "summary": "Compare NetBox."}]}
    tool = server.member_tool(spec)
    fn = getattr(tool, "fn", tool)
    out = run(fn(capability="netbox-reconcile", request_text="count devices", platform_ref="job-9"))
    assert out["ok"] and out["data"]["member"] == "netbox"
    assert ("POST", "/n2n/route", {"capability": "netbox-reconcile", "request_text": "count devices"}) in core.DAEMON_CLIENT.calls
    assert audit_rows(tmp_path)[-1]["platform_ref"] == "job-9"


def test_hud_page_is_escaped_html_and_audited(core, tmp_path):
    core.DAEMON_CLIENT.members.append({"member_id": "netclaw/<script>", "state": "active", "specialty": ["x"]})
    out = run(core.hud_page("hud-1"))
    assert out["ok"]
    html = out["data"]["html"]
    assert "as65001-4.4.4.4" in html and "netbox-reconcile" in html
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert audit_rows(tmp_path)[-1]["tool"] == "hud_page"


class FakePlatform:
    base = "https://platform.example:443"
    ACCOUNT = "6af3647989982a36b1bf0451"

    def __init__(self, job=None, account=None, groups=None):
        start = 1_800_000_000_000
        self.job = job or {"name": "NetClaw HUD", "status": "running",
                           "metrics": {"start_time": start, "user": self.ACCOUNT}}
        self.account = account or {"_id": self.ACCOUNT, "username": "pat@example.com", "provenance": "CloudAAA",
                                   "inactive": False, "memberOf": [{"groupId": "a" * 24}, {"groupId": "b" * 24}]}
        self.groups = groups or {"a" * 24: "admins", "b" * 24: "users"}

    def get(self, path):
        if path.startswith("/operations-manager/jobs/"):
            return {"data": self.job}
        if path.startswith("/authorization/accounts/"):
            return self.account
        return {"name": self.groups.get(path.rsplit("/", 1)[-1])}


JOB = "70c1b9ba90ab4aadb6d13a79"
NOW_MS = 1_800_000_060_000


def test_signin_identity_comes_from_the_platform_job(core):
    who = core.resolve_signin(FakePlatform(), JOB, now_ms=NOW_MS)
    assert who == {"u": "pat@example.com", "g": ["admins", "users"], "r": "admin", "p": "platform.example", "j": JOB}


@pytest.mark.parametrize("platform,error", [
    (FakePlatform(job={"name": "Something else", "status": "running", "metrics": {"start_time": 1_800_000_000_000, "user": FakePlatform.ACCOUNT}}), ValueError),
    (FakePlatform(job={"name": "NetClaw HUD", "status": "complete", "metrics": {"start_time": 1_800_000_000_000, "user": FakePlatform.ACCOUNT}}), ValueError),
    (FakePlatform(job={"name": "NetClaw HUD", "status": "running", "metrics": {"start_time": 1_700_000_000_000, "user": FakePlatform.ACCOUNT}}), ValueError),
    (FakePlatform(account={"username": "svc", "provenance": "Service Account", "inactive": False, "memberOf": [{"groupId": "a" * 24}]}), ValueError),
    (FakePlatform(account={"username": "gone", "provenance": "CloudAAA", "inactive": True, "memberOf": [{"groupId": "a" * 24}]}), ValueError),
    (FakePlatform(groups={"a" * 24: "users", "b" * 24: "users"}), PermissionError),
])
def test_signin_refuses_wrong_job_old_job_service_inactive_or_group(core, platform, error):
    with pytest.raises(error):
        core.resolve_signin(platform, JOB, now_ms=NOW_MS)


def test_signin_refuses_non_job_refs(core):
    with pytest.raises(ValueError):
        core.resolve_signin(FakePlatform(), "pat@example.com", now_ms=NOW_MS)


def test_hud_signin_mints_bound_link_and_audits_the_person(core, tmp_path, monkeypatch):
    import base64, hashlib, hmac
    access = tmp_path / "local-access.json"
    access.write_text(json.dumps({"schemaVersion": 1, "installationId": "inst-1", "key": "c" * 64}))
    monkeypatch.setenv("NETCLAW_HUD_ACCESS_FILE", str(access))
    monkeypatch.setenv("NETCLAW_HUD_PUBLIC_URL", "http://localhost:3000")
    monkeypatch.setattr(core, "PLATFORM_FACTORY", FakePlatform)
    monkeypatch.setattr(core.time, "time", lambda: NOW_MS / 1000)
    out = run(core.hud_signin(JOB))
    assert out["ok"] and out["data"]["username"] == "pat@example.com"
    nonce, exp, payload, mac = out["data"]["url"].split("?c=")[1].split(".")
    msg = f"netclaw-hud-itential-v1|inst-1|{nonce}|{exp}|{payload}".encode()
    assert mac == hmac.new(bytes.fromhex("c" * 64), msg, hashlib.sha256).hexdigest()
    assert json.loads(base64.urlsafe_b64decode(payload + "=="))["u"] == "pat@example.com"
    row = audit_rows(tmp_path)[-1]
    assert row["tool"] == "hud_signin" and row["platform_user"] == "pat@example.com" and row["outcome"] == "ok"
    assert "c" * 64 not in json.dumps(row)


def test_hud_signin_refusal_is_audited_without_a_link(core, tmp_path, monkeypatch):
    monkeypatch.setattr(core, "PLATFORM_FACTORY", lambda: FakePlatform(groups={"a" * 24: "users", "b" * 24: "users"}))
    monkeypatch.setattr(core.time, "time", lambda: NOW_MS / 1000)
    out = run(core.hud_signin(JOB))
    assert not out["ok"] and out["error"]["code"] == "denied"
    assert "not in a group allowed" in out["data"]["html"] and "http" not in out["data"]["html"]
    assert audit_rows(tmp_path)[-1]["outcome"] == "error:denied"


@pytest.mark.parametrize("cap", ["admin-platform", "operator", "iag", "builder-agent", "flowagent",
                                 "itential-lcm", "itential-devices", "itential-mop", "admin-config"])
def test_platform_changing_capabilities_are_write_even_without_write_words(core, cap):
    # Owner decision 2026-12-14: a "read" capability must not be able to create a Platform group.
    assert core.is_write(cap)


@pytest.mark.parametrize("cap", ["itential-automation", "explore", "documentation", "netbox-reconcile"])
def test_read_capabilities_stay_read(core, cap):
    assert not core.is_write(cap)

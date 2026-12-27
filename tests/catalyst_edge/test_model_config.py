"""The Model card (spec 9000): read-only facts from real files, and the destructive, approver-only, audited model change.
Offline: no network, no switch, no restart. The provider call and the supervisor restart are injected fakes."""
import json
import os
import stat

import pytest

import model_config as mc
from audit import Audit
from policy import PolicyError
from test_chat import setup
from test_edge_app import login

SECRET = "sk-ant-api03-SECRETSECRET1234567890wxyz"
OTHER = "sk-or-v1-OTHERSECRET0987654321abcd"
ADMIN = {"user": "admin", "role": "approver", "id": "s1"}
VIEWER = {"user": "viewer", "role": "read-only", "id": "s2"}
H = {"x-edge-action": "model"}


def box(tmp_path, allow="api.anthropic.com", extra=None, border="anthropic/claude-sonnet-5-5", member="anthropic/claude-haiku-5-5"):
    data = tmp_path
    (data / "risk-enabled").write_text("1")
    (data / "risk-provisioned.json").write_text(json.dumps({"members": ["cve", "pyats"]}))
    (data / "border").mkdir(exist_ok=True)
    (data / "border/openclaw.json").write_text(json.dumps({"agents": {"defaults": {"model": {"primary": border}}}}))
    for m in ("cve", "pyats"):
        (data / "members" / m).mkdir(parents=True, exist_ok=True)
        (data / f"members/{m}/openclaw.json").write_text(json.dumps({"agents": {"defaults": {"model": {"primary": member}}}}))
        (data / f"members/{m}/.env").write_text(f"NVD_API_KEY=member-secret-value-do-not-leak\nN2N_MEMBER_MODEL={member}\n")
    (data / "members-status.json").write_text(json.dumps({"members": {"cve": {"mode": "warm", "state": "ready", "last_run_at": 1700000000}}}))
    env = {"NETCLAW_EDGE_DATA": str(data), "NETCLAW_EDGE_EGRESS_ALLOW": allow, "ANTHROPIC_API_KEY": "sk-ant-ENVKEY-abcdefghijklmnop1234",
           "NETCLAW_EDGE_MODEL": "claude-sonnet-5-5", "NETCLAW_MEMBER_MODEL": member, **(extra or {})}
    return env


class Fake:
    def __init__(self, code=200, boom=None):
        self.calls, self.code, self.boom, self.restarts = [], code, boom, 0

    def post(self, provider, model_id, key):
        self.calls.append((provider, model_id))
        if self.boom:
            raise self.boom
        return self.code

    def restart(self):
        self.restarts += 1
        return {"restarted": True, "owner_command": None, "detail": "restarted (fake)"}


def engine(tmp_path, env=None, mode="lab", cr_hook=None, fake=None):
    env = env or box(tmp_path)
    fake = fake or Fake()
    audit = Audit(tmp_path / "audit")
    return mc.ModelChange(env, audit, mode=mode, cr_hook=cr_hook, restarter=fake.restart, post=fake.post), fake, audit


def full(e, body, who=ADMIN, confirm=None):
    p = e.propose(who, body)
    e.approve(p["id"], who, elevated=True)
    return e.apply(p["id"], who, confirm if confirm is not None else p["confirm_expected"])


# ---- read-only facts ----------------------------------------------------------------------------------------------------------
def test_facts_come_from_the_files_on_the_box(tmp_path):
    env = box(tmp_path, border="anthropic/claude-opus-5-6")
    f = mc.facts(env, tunnel="up", risk_alive=True)
    b = f["border"]
    assert (b["provider"], b["model"], b["staged"]) == ("anthropic", "anthropic/claude-sonnet-5-5", "anthropic/claude-opus-5-6")
    assert b["source"] == "edge.env NETCLAW_EDGE_MODEL" and b["in_effect"] is False and b["state"] == "running"
    rows = {m["name"]: m for m in f["members"]}
    assert set(rows) == {"cve", "pyats"}
    assert rows["cve"]["model"] == "anthropic/claude-haiku-5-5" and rows["cve"]["source"] == "edge.env NETCLAW_MEMBER_MODEL"
    assert rows["cve"]["in_effect"] is True and rows["cve"]["env_model"] == "anthropic/claude-haiku-5-5"
    assert rows["cve"]["state"] == "ready" and rows["cve"]["mode"] == "warm" and rows["pyats"]["state"] == "unreported"
    assert f["egress"]["allow"] == ["api.anthropic.com"] and f["egress"]["tunnel"] == "up" and f["pending_restart"] is True
    assert "member-secret-value" not in json.dumps(f) and "ENVKEY" not in json.dumps(f)       # the member .env is read for ONE key only


def test_overrides_win_and_a_hand_edited_bad_value_is_ignored(tmp_path):
    env = box(tmp_path)
    (tmp_path / mc.SETTINGS_FILE).write_text(json.dumps({"border": "anthropic/claude-opus-5-6", "member_default": "bad value\n;x",
                                                         "members": {"cve": "anthropic/claude-sonnet-5-6", "../x": "anthropic/a"}}))
    f = mc.facts(env)
    assert f["border"]["model"] == "anthropic/claude-opus-5-6" and "set from this page" in f["border"]["source"]
    rows = {m["name"]: m for m in f["members"]}
    assert rows["cve"]["model"] == "anthropic/claude-sonnet-5-6" and "override for cve" in rows["cve"]["source"]
    assert rows["pyats"]["source"] == "edge.env NETCLAW_MEMBER_MODEL"          # the bad shared default was dropped


def test_no_model_data_means_no_card(tmp_path):
    assert mc.facts({"NETCLAW_EDGE_DATA": str(tmp_path)}) is None


def test_capabilities_carry_model_and_the_card_is_gated_on_it(tmp_path):
    env = box(tmp_path)
    c, rt, gw = setup(tmp_path, env={k: v for k, v in env.items() if k != "NETCLAW_EDGE_DATA"})
    login(c, "admin")
    cap = c.get("/edge/api/state").json()["capabilities"]
    assert cap["model"]["border"]["model"] == "anthropic/claude-sonnet-5-5" and len(cap["model"]["members"]) == 2
    assert "key" not in json.dumps(cap["model"]["providers"])                  # key state only in the approver config view
    bare = tmp_path / "bare"
    bare.mkdir()
    c2, rt2, gw2 = setup(bare)
    login(c2, "admin")
    assert not c2.get("/edge/api/state").json()["capabilities"]["model"]


def test_the_model_card_holds_the_model_path_as_a_sub_item(tmp_path):
    from hud_page import PAGE
    card = PAGE.split("id=modelcard")[1].split("</main>")[0]
    assert PAGE.split("id=modelcard")[1].startswith(" data-cap=model.border")
    assert "id=tuncard" in card and "Model path" in card and "id=tunm" in card
    assert 'class="card c4" id=tuncard' not in PAGE                              # no longer a card of its own
    assert "class=scroll" in card and "Configure the model" in card and 'type=password' in PAGE and "role=alert" in card


# ---- validation: injection and shape ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["anthropic/claude\nINJECT=1", "anthropic/claude;rm -rf /", "anthropic/$(id)", "anthropic/a b", "anthropic/`id`",
                                 "anthropic/", "/claude", "claude-sonnet", "other/claude", "anthropic/a/b", "anthropic/\u00e9", "anthropic/" + "a" * 70,
                                 "anthropic/claude\r", "anthropic/claude\x00", "", None, 5, "anthropic/../x"])
def test_model_strings_are_strictly_validated(bad):
    with pytest.raises(PolicyError) as e:
        mc.parse_model(bad)
    assert e.value.code == "bad_model"


def test_good_ids_parse():
    assert mc.parse_model("anthropic/claude-sonnet-5-5") == ("anthropic", "claude-sonnet-5-5")
    assert mc.parse_model("openrouter/anthropic/claude-sonnet-5-5") == ("openrouter", "anthropic/claude-sonnet-5-5")


def test_injection_is_refused_at_propose_and_nothing_is_written(tmp_path):
    e, fake, audit = engine(tmp_path)
    for body in ({"border": "anthropic/x\nN2N_MEMBER_MODEL=evil"}, {"members": {"cve": "anthropic/a;b"}}, {"members": {"nope": "anthropic/a"}},
                 {"border": "anthropic/claude-opus-5-6", "api_keys": {"anthropic": "k\nINJECT=1"}}, {"api_keys": {"bogus": SECRET}}):
        with pytest.raises(PolicyError):
            e.propose(ADMIN, body)
    assert not (tmp_path / mc.SETTINGS_FILE).exists() and not mc.secret_path(e.env).exists() and fake.restarts == 0


# ---- egress allow-list ---------------------------------------------------------------------------------------------------------
def test_a_blocked_provider_cannot_be_proposed_applied_or_tested(tmp_path):
    e, fake, audit = engine(tmp_path)                                           # only api.anthropic.com is allowed
    f = e.facts(with_keys=True)
    assert {p["id"]: p["allowed"] for p in f["providers"]} == {"anthropic": True, "openrouter": False, "openai": False}
    with pytest.raises(PolicyError) as x:
        e.propose(ADMIN, {"border": "openrouter/anthropic/claude-sonnet-5-5", "api_keys": {"openrouter": OTHER}})
    assert x.value.code == "egress_blocked" and "OWNER" in x.value.message and "never widens" in x.value.message
    with pytest.raises(PolicyError) as x:
        e.test(ADMIN, {"model": "openrouter/anthropic/claude-sonnet-5-5", "api_key": OTHER})
    assert x.value.code == "egress_blocked" and fake.calls == []                 # no call is even attempted


def test_egress_is_rechecked_at_apply_if_the_policy_narrowed(tmp_path):
    env = box(tmp_path, allow="api.anthropic.com openrouter.ai")
    e, fake, audit = engine(tmp_path, env)
    p = e.propose(ADMIN, {"border": "openrouter/anthropic/claude-sonnet-5-5", "api_keys": {"openrouter": OTHER}})
    e.approve(p["id"], ADMIN, elevated=True)
    env["NETCLAW_EDGE_EGRESS_ALLOW"] = "api.anthropic.com"
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], ADMIN, p["confirm_expected"])
    assert x.value.code == "egress_blocked" and not (tmp_path / mc.SETTINGS_FILE).exists() and fake.restarts == 0


# ---- roles ---------------------------------------------------------------------------------------------------------------------
def test_viewer_is_refused_everywhere_and_it_is_audited(tmp_path):
    e, fake, audit = engine(tmp_path)
    for call in (lambda: e.view_config(VIEWER), lambda: e.propose(VIEWER, {"border": "anthropic/claude-opus-5-6"}),
                 lambda: e.test(VIEWER, {"model": "anthropic/claude-opus-5-6"}), lambda: e.approve("mdl-x", VIEWER, True),
                 lambda: e.apply("mdl-x", VIEWER, "x"), lambda: e.rollback("mdl-x", VIEWER)):
        with pytest.raises(PolicyError) as x:
            call()
        assert x.value.code == "privilege"
    assert fake.calls == [] and "refused" in (tmp_path / "audit/audit.jsonl").read_text()


def test_http_roles_csrf_and_session(tmp_path):
    env = box(tmp_path)
    c, rt, gw = setup(tmp_path, env={k: v for k, v in env.items() if k != "NETCLAW_EDGE_DATA"})
    fake = Fake()
    rt._model_change = mc.ModelChange(rt.env, rt.audit, restarter=fake.restart, post=fake.post)
    assert c.get("/edge/api/model", headers=H).status_code == 401
    login(c, "viewer")
    assert c.get("/edge/api/model", headers=H).status_code == 403
    assert c.post("/edge/api/model/propose", headers=H, json={"border": "anthropic/claude-opus-5-6"}).status_code == 403
    c.cookies.clear()
    login(c, "admin")
    assert c.get("/edge/api/model").status_code == 403                              # no CSRF header
    assert c.post("/edge/api/model/propose", json={"border": "anthropic/claude-opus-5-6"}).status_code == 403
    assert c.post("/edge/api/model/propose", headers={**H, "origin": "https://evil.example"}, json={}).status_code == 403
    assert c.post("/edge/api/model/propose", headers=H, data="border=x").status_code == 403   # not JSON
    r = c.get("/edge/api/model", headers=H)
    assert r.status_code == 200 and r.json()["facts"]["border"]["model"] == "anthropic/claude-sonnet-5-5"
    assert r.json()["facts"]["providers"][0]["key"]["set"] is True and "sk-ant-ENV" not in r.text   # only the fingerprint, never the key
    log = (tmp_path / "audit/audit.jsonl").read_text()
    assert '"model.view"' in log and '"actor": "admin"' in log


def test_http_full_flow_and_tunnel_state_survive(tmp_path):
    env = box(tmp_path)
    c, rt, gw = setup(tmp_path, env={k: v for k, v in env.items() if k != "NETCLAW_EDGE_DATA"})
    fake = Fake()
    rt._model_change = mc.ModelChange(rt.env, rt.audit, restarter=fake.restart, post=fake.post)
    login(c, "admin")
    p = c.post("/edge/api/model/propose", headers=H, json={"border": "anthropic/claude-opus-5-6"}).json()["change"]
    assert c.post("/edge/api/model/approve", headers=H, json={"id": p["id"]}).status_code == 403     # elevated required
    assert c.post("/edge/api/model/approve", headers=H, json={"id": p["id"], "elevated": True}).json()["change"]["state"] == "approved"
    bad = c.post("/edge/api/model/apply", headers=H, json={"id": p["id"], "confirm": "claude-opus-5-6"})
    assert bad.status_code == 403 and bad.json()["code"] == "confirm_mismatch"
    ok = c.post("/edge/api/model/apply", headers=H, json={"id": p["id"], "confirm": "anthropic/claude-opus-5-6"}).json()
    assert ok["change"]["state"] == "applied" and ok["change"]["restart"]["restarted"] is True and fake.restarts == 1
    assert c.get("/edge/api/state").json()["capabilities"]["model"]["border"]["model"] == "anthropic/claude-opus-5-6"
    assert "egress" in c.get("/edge/api/state").json()                               # tunnel/model path status still reported


# ---- the guarded change --------------------------------------------------------------------------------------------------------
def test_typed_confirmation_must_match_exactly(tmp_path):
    e, fake, audit = engine(tmp_path)
    p = e.propose(ADMIN, {"border": "anthropic/claude-opus-5-6"})
    e.approve(p["id"], ADMIN, elevated=True)
    for wrong in ("", "claude-opus-5-6", "anthropic/claude-opus-5-5", "anthropic/claude-opus-5-6x", None, "ANTHROPIC/CLAUDE-OPUS-5-6", "yes"):
        with pytest.raises(PolicyError) as x:
            e.apply(p["id"], ADMIN, wrong)
        assert x.value.code == "confirm_mismatch"
    assert not (tmp_path / mc.SETTINGS_FILE).exists() and fake.restarts == 0
    assert e.apply(p["id"], ADMIN, "anthropic/claude-opus-5-6")["state"] == "applied"


def test_approval_needs_elevation_and_apply_needs_approval(tmp_path):
    e, fake, audit = engine(tmp_path)
    p = e.propose(ADMIN, {"border": "anthropic/claude-opus-5-6"})
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], ADMIN, p["confirm_expected"])
    assert x.value.code == "not_approved"
    with pytest.raises(PolicyError) as x:
        e.approve(p["id"], ADMIN, elevated=False)
    assert x.value.code == "elevated_required" and p["impact"]["processes"] and "rollback" in p["impact"] and "downtime" in p["impact"]


def test_apply_writes_private_settings_and_asks_for_the_restart(tmp_path):
    e, fake, audit = engine(tmp_path)
    out = full(e, {"border": "anthropic/claude-opus-5-6", "member_default": "anthropic/claude-haiku-5-5", "members": {"cve": "anthropic/claude-sonnet-5-6"}})
    saved = json.loads((tmp_path / mc.SETTINGS_FILE).read_text())
    assert saved["border"] == "anthropic/claude-opus-5-6" and saved["members"] == {"cve": "anthropic/claude-sonnet-5-6"} and saved["changed_by"] == "admin"
    assert stat.S_IMODE((tmp_path / mc.SETTINGS_FILE).stat().st_mode) == 0o600
    assert out["state"] == "applied" and out["restart"]["restarted"] and fake.restarts == 1
    f = mc.facts(e.env)
    assert f["border"]["model"] == "anthropic/claude-opus-5-6" and {m["name"]: m["model"] for m in f["members"]}["cve"] == "anthropic/claude-sonnet-5-6"


def test_when_the_app_cannot_restart_it_says_so_and_gives_the_owner_command(tmp_path):
    env = box(tmp_path)
    e = mc.ModelChange(env, Audit(tmp_path / "audit"), post=Fake().post, restarter=mc.make_restarter(env, lambda: None, lambda: None))
    out = full(e, {"border": "anthropic/claude-opus-5-6"})
    r = out["restart"]
    assert r["restarted"] is False and "NOT applied" in r["detail"] and "catalyst_edge.py restart" in r["owner_command"]


def test_restarter_restarts_only_when_the_supervisor_reads_the_setting_and_is_owned(tmp_path):
    env = box(tmp_path)
    src = tmp_path / "src/deploy/catalyst-edge"
    src.mkdir(parents=True)
    (src / "risk_init.py").write_text("# reads model-settings.json\n")

    class Proc:
        def __init__(self): self.t = 0
        def poll(self): return None if not self.t else 0
        def terminate(self): self.t = 1
        def wait(self, n): return 0
    started = []
    proc = Proc()
    r = mc.make_restarter(env, lambda: proc, lambda: started.append(1))()
    assert r["restarted"] and proc.t == 1 and started == [1]
    (src / "risk_init.py").write_text("# old\n")
    assert mc.make_restarter(env, lambda: Proc(), lambda: started.append(2))()["restarted"] is False and started == [1]


def test_production_needs_the_change_request_hook(tmp_path):
    env = box(tmp_path)
    e, fake, audit = engine(tmp_path, env, mode="production", cr_hook=None)
    with pytest.raises(PolicyError) as x:
        e.propose(ADMIN, {"border": "anthropic/claude-opus-5-6"})
    assert x.value.code == "mode"

    class Hook:
        configured = True
        def __init__(self, ok): self.ok, self.seen = ok, []
        def __call__(self): return True
        def check(self, p, session, h):
            self.seen.append(h)
            if not self.ok:
                raise PolicyError("cr_not_approved", "denied")
            return {"cr_id": "CR1", "change_hash_prefix": h[:24]}
    deny = Hook(False)
    e, fake, audit = engine(tmp_path, env, mode="production", cr_hook=deny)
    p = e.propose(ADMIN, {"border": "anthropic/claude-opus-5-6"})
    e.approve(p["id"], ADMIN, elevated=True)
    with pytest.raises(PolicyError) as x:
        e.apply(p["id"], ADMIN, p["confirm_expected"])
    assert x.value.code == "cr_not_approved" and deny.seen and not (tmp_path / mc.SETTINGS_FILE).exists() and fake.restarts == 0
    yes = Hook(True)
    e, fake, audit = engine(tmp_path, env, mode="production", cr_hook=yes)
    assert full(e, {"border": "anthropic/claude-opus-5-6"})["state"] == "applied" and yes.seen


# ---- rollback ------------------------------------------------------------------------------------------------------------------
def test_rollback_restores_previous_settings_and_key(tmp_path):
    e, fake, audit = engine(tmp_path)
    first = full(e, {"border": "anthropic/claude-opus-5-6", "api_keys": {"anthropic": SECRET}})
    before_key = mc.secret_path(e.env).read_text()
    second = full(e, {"border": "anthropic/claude-haiku-5-5", "api_keys": {"anthropic": "sk-ant-NEWKEYNEWKEYNEWKEY9999"}})
    assert "NEWKEY" in mc.secret_path(e.env).read_text()
    out = e.rollback(second["id"], ADMIN)
    assert out["state"] == "rolled_back" and fake.restarts == 3
    assert mc.facts(e.env)["border"]["model"] == "anthropic/claude-opus-5-6"
    assert mc.secret_path(e.env).read_text() == before_key
    with pytest.raises(PolicyError) as x:
        e.rollback(second["id"], ADMIN)                                          # one step only
    assert x.value.code == "no_rollback"
    with pytest.raises(PolicyError):
        e.rollback(first["id"], ADMIN)


def test_rollback_of_the_first_change_removes_the_override(tmp_path):
    e, fake, audit = engine(tmp_path)
    p = full(e, {"border": "anthropic/claude-opus-5-6"})
    assert (tmp_path / mc.SETTINGS_FILE).exists()
    e.rollback(p["id"], ADMIN)
    assert not (tmp_path / mc.SETTINGS_FILE).exists() and mc.facts(e.env)["border"]["model"] == "anthropic/claude-sonnet-5-5"


# ---- secrets -------------------------------------------------------------------------------------------------------------------
def test_a_key_is_never_in_any_response_audit_log_or_settings_file(tmp_path, capsys):
    env = box(tmp_path)
    c, rt, gw = setup(tmp_path, env={k: v for k, v in env.items() if k != "NETCLAW_EDGE_DATA"})
    fake = Fake(code=401)
    rt._model_change = mc.ModelChange(rt.env, rt.audit, restarter=fake.restart, post=fake.post)
    login(c, "admin")
    seen = []

    def post(path, body):
        r = c.post(path, headers=H, json=body)
        seen.append(r.text)
        return r
    t = post("/edge/api/model/test", {"model": "anthropic/claude-opus-5-6", "api_key": SECRET})
    assert t.json()["test"]["ok"] is False and "rejected the API key" in t.json()["test"]["detail"]
    fake.boom = RuntimeError(f"boom with {SECRET} inside")
    t = post("/edge/api/model/test", {"model": "anthropic/claude-opus-5-6", "api_key": SECRET})
    assert "RuntimeError" in t.json()["test"]["detail"] and SECRET not in t.text
    p = post("/edge/api/model/propose", {"border": "anthropic/claude-opus-5-6", "api_keys": {"anthropic": SECRET}}).json()["change"]
    assert p["keys_changed"] == ["anthropic"]
    post("/edge/api/model/approve", {"id": p["id"], "elevated": True})
    post("/edge/api/model/apply", {"id": p["id"], "confirm": p["confirm_expected"]})
    seen.append(c.get("/edge/api/model", headers=H).text)
    seen.append(c.get("/edge/api/state").text)
    k = c.get("/edge/api/model", headers=H).json()["facts"]["providers"][0]["key"]
    assert k["set"] and k["last4"] == "…wxyz" and k["where"] == "secrets/model.env"
    assert all(SECRET not in s and "SECRETSECRET" not in s for s in seen)
    sp = mc.secret_path(rt.env)
    assert SECRET in sp.read_text() and stat.S_IMODE(sp.stat().st_mode) == 0o600 and stat.S_IMODE(sp.parent.stat().st_mode) == 0o700
    for f in tmp_path.rglob("*"):
        if f.is_file() and f != sp and ".git/" not in str(f) and f.name != "model.env.prev":
            try:
                assert SECRET not in f.read_text(errors="ignore"), f
            except UnicodeDecodeError:
                pass
    out = capsys.readouterr()
    assert SECRET not in out.out + out.err


def test_a_key_that_is_in_memory_is_dropped_after_apply_and_key_only_changes_work(tmp_path):
    e, fake, audit = engine(tmp_path)
    p = e.propose(ADMIN, {"api_keys": {"anthropic": SECRET}})
    assert p["confirm_expected"] == "rotate anthropic key"
    e.approve(p["id"], ADMIN, elevated=True)
    e.apply(p["id"], ADMIN, "rotate anthropic key")
    assert next(iter(e._p.values())).get("_keys") == {} and SECRET in mc.secret_path(e.env).read_text()
    with pytest.raises(PolicyError) as x:
        e.propose(ADMIN, {})
    assert x.value.code == "no_change"


def test_no_key_anywhere_refuses_a_provider_switch(tmp_path):
    env = box(tmp_path, allow="api.anthropic.com openrouter.ai")
    e, fake, audit = engine(tmp_path, env)
    with pytest.raises(PolicyError) as x:
        e.propose(ADMIN, {"border": "openrouter/anthropic/claude-sonnet-5-5"})
    assert x.value.code == "no_key"


# ---- test connection -----------------------------------------------------------------------------------------------------------
def test_test_connection_makes_one_call_and_records_the_result(tmp_path):
    e, fake, audit = engine(tmp_path)
    r = e.test(ADMIN, {"model": "anthropic/claude-opus-5-6"})                    # stored (edge.env) key is used when none is typed
    assert r["ok"] and fake.calls == [("anthropic", "claude-opus-5-6")]
    assert mc.last_tests(e.env)["anthropic/claude-opus-5-6"]["ok"] is True
    p = e.propose(ADMIN, {"border": "anthropic/claude-opus-5-6"})
    assert p["untested"] == [] and not p["impact"]["warnings"]
    q = e.propose(ADMIN, {"border": "anthropic/claude-haiku-5-5"})
    assert q["untested"] == ["anthropic/claude-haiku-5-5"] and q["impact"]["warnings"]
    fake.code = 404
    assert e.test(ADMIN, {"model": "anthropic/claude-nope"})["detail"] == "the provider does not know that model id"


def test_test_connection_is_rate_limited(tmp_path):
    e, fake, audit = engine(tmp_path)
    for _ in range(4):
        e.test(ADMIN, {"model": "anthropic/claude-opus-5-6"})
    with pytest.raises(PolicyError) as x:
        e.test(ADMIN, {"model": "anthropic/claude-opus-5-6"})
    assert x.value.code == "rate_limited" and len(fake.calls) == 4


def test_every_step_is_audited_with_actor_and_session_and_chain_is_intact(tmp_path):
    e, fake, audit = engine(tmp_path)
    full(e, {"border": "anthropic/claude-opus-5-6"})
    e.view_config(ADMIN)
    rows = [json.loads(x) for x in (tmp_path / "audit/audit.jsonl").read_text().splitlines()]
    acts = [r["action"] for r in rows]
    assert acts == ["model.propose", "model.approve", "model.apply", "model.view"]
    assert all(r["session"] == "s1" and "admin" in (r["actor"], r["approver"]) for r in rows) and audit.verify_chain()

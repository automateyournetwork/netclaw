"""Jev as the fifth RISK member (spec 9000): decision-only, cold-started, degrades without a key. Fixtures only: no network, no Jev call."""
import importlib.util
import json
import pathlib
import sqlite3
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "mcp-servers" / "catalyst-edge-mcp"
sys.path.insert(0, str(SRC))
import card_ext  # noqa: E402,F401
import ext_jev  # noqa: E402
import member_delegate as md  # noqa: E402

KEY = "jevkey-" + "x" * 24
SIX = {"jev-change-review", "jev-incident-triage", "jev-diagnostic-advice", "jev-specialist-advice", "jev-answer-review", "jev-evidence-review"}


@pytest.fixture
def ri(tmp_path, monkeypatch):
    monkeypatch.setenv("NETCLAW_DATA", str(tmp_path))
    monkeypatch.setenv("NETCLAW_SOURCE", str(ROOT))
    spec = importlib.util.spec_from_file_location("risk_init_jev", ROOT / "deploy/catalyst-edge/risk_init.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    (tmp_path / "edge.env").write_text("NETCLAW_EDGE_MODEL=claude-sonnet-5-5\nANTHROPIC_API_KEY=a" + "k" * 20 + "\n")
    m.EDGE_ENV = tmp_path / "edge.env"
    return m


def test_jev_is_a_default_member_with_unchanged_models(ri):
    cfg = ri.settings()
    assert cfg["members"] == ["cve", "psirt", "netbox", "pyats", "jev"]
    assert cfg["member_model"] == "anthropic/claude-sonnet-5-5"
    for m in cfg["members"]:
        assert ri.member_env(cfg, m, {}, [])["N2N_MEMBER_MODEL"] == "anthropic/claude-sonnet-5-5"


def test_a_per_member_override_still_works_for_jev(ri, tmp_path):
    (tmp_path / "model-settings.json").write_text(json.dumps({"members": {"jev": "anthropic/claude-haiku-5-5"}}))
    cfg = ri.settings()
    assert ri.member_env(cfg, "jev", {}, [])["N2N_MEMBER_MODEL"] == "anthropic/claude-haiku-5-5"
    assert ri.member_env(cfg, "cve", {}, [])["N2N_MEMBER_MODEL"] == "anthropic/claude-sonnet-5-5"


def test_jev_has_only_its_tools_and_skills_and_no_device_access(ri, tmp_path):
    assert ri.MEMBER_SERVERS["jev"] == ["jev-mcp"] and set(ri.FIXED_SCOPE["jev"]) == SIX
    for s in SIX:
        assert (ROOT / "workspace/skills" / s / "SKILL.md").is_file()
    (tmp_path / "edge.env").write_text((tmp_path / "edge.env").read_text() + "C9K_USERNAME=u\nC9K_PASSWORD=p\nC9K_HOST=h\nNETBOX_TOKEN=t\n")
    env = ri.member_env(ri.settings(), "jev", {}, list(SIX))
    assert not {"NETCLAW_USERNAME", "NETCLAW_PASSWORD", "C9K_HOST", "PYATS_TESTBED_PATH", "NETBOX_TOKEN", "NVD_API_KEY"} & set(env)
    srv = ri.member_servers("jev")
    assert list(srv) == ["jev-mcp"] and srv["jev-mcp"]["args"][1].endswith("mcp-servers/jev-mcp/server.py") and "--env-file" in srv["jev-mcp"]["args"]
    assert KEY not in json.dumps(srv)


def test_without_a_key_jev_is_disabled_not_crashing(ri, tmp_path):
    home, scope = ri.stage_member(ri.settings(), "jev", {})
    env = ri.read_env(home / ".env")
    assert env["JEV_ENABLED"] == "false" and "JEV_API_KEY" not in env
    assert json.loads((home / "member-state.json").read_text()) == {"enabled": False, "reason": "disabled: no key"}
    assert set(scope) == SIX
    assert {p.name for p in (home / "workspace/skills").iterdir()} == SIX
    cfg = json.loads((home / "openclaw.json").read_text())
    assert cfg["agents"]["defaults"]["skills"] == list(scope)


def test_a_key_enables_jev_and_stays_out_of_the_border_and_other_members(ri, tmp_path):
    ri.write_private(tmp_path / "secrets" / "jev.env", f"JEV_API_KEY={KEY}\n")
    (tmp_path / "edge.env").write_text((tmp_path / "edge.env").read_text() + f"JEV_API_KEY={KEY}\n")   # even if the legacy file holds it
    cfg = ri.settings()
    home, _ = ri.stage_member(cfg, "jev", {})
    env = ri.read_env(home / ".env")
    assert env["JEV_API_KEY"] == KEY and env["JEV_ENABLED"] == "true" and env["JEV_DATA_DIR"] == str(home / "jev")
    assert json.loads((home / "member-state.json").read_text())["enabled"] is True
    assert KEY not in ri.dotenv(ri.border_env(cfg, {}, {"openclaw": "o", "border_mcp": "b"}))
    for m in ("cve", "psirt", "netbox", "pyats"):
        assert "JEV_API_KEY" not in ri.member_env(cfg, m, {}, [])
    assert KEY not in json.dumps(ri.member_servers("jev"))


def test_jev_is_started_lazily_like_the_others(ri):
    record = {"members": ri.settings()["members"]}
    specs = ri.member_specs(record)
    assert "jev" in specs and specs["jev"]["env"]["N2N_MEMBER_ENV_FILE"].endswith("members/jev/.env")
    assert "NETCLAW_DATA" in ri.wake_command("jev") or ri.wake_command("jev").endswith("wake jev")


# ---- delegation --------------------------------------------------------------------------------------------------------------
Q = [{"id": "rollback", "type": "noul", "instructions": "Is the rollback plan complete?"}]


def test_a_decision_request_is_typed_and_routed_to_the_purpose_skill():
    cap, text = md.build_request("jev", "decide", {"purpose": "change_review", "topic": "shut Gi1/0/5", "state": "Plan: admin-shut one access port; rollback: no shutdown.", "questions": Q}, {})
    assert cap == "jev-change-review" and "never approve" in text and "REQUEST:" in text and "VERDICT" in text
    assert md.build_request("jev", "decide", {"purpose": "incident_triage", "state": "OSPF neighbour flapping", "questions": Q}, {})[0] == "jev-incident-triage"


@pytest.mark.parametrize("body,why", [
    ({"purpose": "approve_change", "state": "x", "questions": Q}, "purpose"),
    ({"purpose": "change_review", "state": "", "questions": Q}, "evidence"),
    ({"purpose": "change_review", "state": "x", "questions": []}, "questions"),
    ({"purpose": "change_review", "state": "x", "questions": [{"type": "free", "instructions": "go"}]}, "type"),
    ({"purpose": "change_review", "state": "interface Gi1/0/1\n shutdown\ninterface Gi1/0/2\n no shutdown", "questions": Q}, "configuration"),
    ({"purpose": "change_review", "state": "enable secret hunter2", "questions": Q}, "credential"),
    ({"purpose": "change_review", "state": "ok", "questions": [{"type": "noul", "instructions": "use password: abc123"}]}, "credential"),
    ({"purpose": "change_review", "state": "y" * 5000, "questions": Q}, "characters"),
])
def test_config_text_secrets_and_malformed_requests_never_reach_the_member(body, why):
    with pytest.raises(ValueError, match=why):
        md.build_request("jev", "decide", body, {})


def test_the_decision_is_parsed_and_always_advisory():
    text = 'Jev supports it.\nJEV_DECISION_JSON: {"available": true, "assessment_id": "a1", "judgments": [{"id": "rollback", "type": "noul", "probability": 0.9}]}\nVERDICT: pass'
    out = md.shape("jev", "decide", {"ok": True, "text": text, "task_id": "t"}, 1.0)
    assert out["decision"]["assessment_id"] == "a1" and out["advisory_only"] is True and out["status"] == "healthy"
    bad = md.shape("jev", "decide", {"ok": True, "text": "VERDICT: warn"}, 1.0)
    assert bad["decision"] is None and "JEV_DECISION_JSON" in bad["note"]


def test_delegator_sends_jev_nothing_but_a_typed_request(tmp_path):
    sent = []
    d = md.Delegator({"NETCLAW_DATA": str(tmp_path)}, router=lambda req, t: sent.append(req) or {"ok": True, "text": "VERDICT: warn"}, wait_s=5)
    res = d.run("jev", "decide", {"purpose": "answer_review", "state": "Draft says OSPF is up", "questions": Q})
    assert res["ok"] and sent[0]["member"] == "jev" and sent[0]["capability"] == "jev-answer-review"
    assert d.run("jev", "decide", {"purpose": "answer_review", "state": "router ospf 1\nrouter bgp 1", "questions": Q})["code"] == "bad_request"


# ---- card ---------------------------------------------------------------------------------------------------------------------
class RT:
    def __init__(self, data):
        self.env = {"NETCLAW_DATA": str(data)}


def _home(tmp_path, enabled=True, reason=""):
    h = tmp_path / "members" / "jev"
    (h / "jev").mkdir(parents=True)
    (h / "member-state.json").write_text(json.dumps({"enabled": enabled, "reason": reason}))
    return h


def _ledger(h, rows):
    db = sqlite3.connect(h / "jev" / "ledger.sqlite3")
    db.execute("CREATE TABLE calls (id TEXT PRIMARY KEY, day TEXT, task TEXT, cost REAL, parent TEXT UNIQUE, digest TEXT, status TEXT, record TEXT)")
    for i, (cost, rec) in enumerate(rows):
        db.execute("INSERT INTO calls VALUES (?,?,?,?,?,?,?,?)", (f"a{i}", ext_jev.datetime.now(ext_jev.timezone.utc).date().isoformat(), "t", cost, None, "d", "ok", json.dumps(rec)))
    db.commit(); db.close()


def test_card_not_provisioned_disabled_and_ready(tmp_path):
    assert ext_jev.collect(RT(tmp_path)).get("provisioned") is False and ext_jev.collect(RT(tmp_path)).get("available") is True and ext_jev.ISSUES(ext_jev.collect(RT(tmp_path))) == []
    h = _home(tmp_path, enabled=False, reason="disabled: no key")
    d = ext_jev.collect(RT(tmp_path))
    assert d["enabled"] is False and d["reason"] == "disabled: no key"
    assert ext_jev.ISSUES(d)[0]["title"] == "Jev is disabled"


def test_card_shows_spend_and_decisions_without_private_text(tmp_path):
    h = _home(tmp_path)
    rec = {"created_at": "2026-12-24T10:00:00Z", "purpose": "change_review", "status": "ok",
           "questions": {"rollback": {"type": "noul", "instructions": "SECRET PROMPT TEXT about 10.1.1.1"}},
           "answers": {"rollback": {"type": "noul", "noul": 0.91}}}
    _ledger(h, [(0.5, rec)])
    d = ext_jev.collect(RT(tmp_path))
    assert d["enabled"] and d["cap_usd"] == 5.0 and d["spend_today_usd"] == 0.5 and d["over_80"] is False
    assert d["decisions"] == [{"at": "2026-12-24T10:00:00Z", "purpose": "change_review", "status": "ok",
                               "judgments": [{"id": "rollback", "type": "noul", "summary": "P(yes) 0.91"}]}]
    blob = json.dumps(d)
    assert "SECRET PROMPT" not in blob and "10.1.1.1" not in blob and ext_jev.ISSUES(d) == []


def test_card_flags_over_80_percent_of_the_cap(tmp_path):
    h = _home(tmp_path)
    (h / "jev" / "status.json").write_text(json.dumps({"budgets": {"daily_limit_usd": 1.0}}))
    _ledger(h, [(0.85, {"purpose": "incident_triage", "status": "ok"})])
    d = ext_jev.collect(RT(tmp_path))
    assert d["over_80"] and ext_jev.ISSUES(d)[0]["title"].startswith("Jev spend is over 80%")
    nowhere = ext_jev.collect(RT(tmp_path / "nowhere"))
    assert nowhere["available"] is True and nowhere["provisioned"] is False and isinstance(nowhere.get("peers"), list)


def test_card_is_registered_and_well_formed():
    card_ext.reset()
    assert "jev" in card_ext.registry() and not [p for p in card_ext.problems() if "ext_jev" in p]

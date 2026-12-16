"""Spec 230. No real Slack history, Itential calls or credentials in this suite."""

import importlib.util
import json
import shutil
import sqlite3
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "mcp-servers/netclaw-border-mcp/slack_ops"
sys.path.insert(0, str(SRC))
from connections import VIEW, Binding, Denied, Platform, RateLimited, Slack, Unavailable
from reports import DEFAULT, Reports, intent

A, C1, C2, S, ITEM, OTHER = [f"00000000-0000-4000-8000-{i:012d}" for i in range(1, 7)]
OWNER = "U00000001"
TEAM = "T00000001"
CHANNEL = "C00000001"
TS = "1790000000.123456"
B = Binding(TEAM, CHANNEL, OWNER, "U00000002", A, "a" * 64, True)
ARGS = (TEAM, CHANNEL, OWNER, TS, TS)
PROMPT = (
    "Could you run the NetClaw Network Ops agent ? Please share the link to Work Center when a review is ready."
)
SETTINGS = {
    "ITENTIAL_MCP_PLATFORM_HOST": "ops.example.org",
    "ITENTIAL_MCP_PLATFORM_CLIENT_ID": "fixture",
    "ITENTIAL_MCP_PLATFORM_CLIENT_SECRET": "fixture",
}
START = "run NetClaw Network Ops for a summary of lab inventory"


def initialize(tmp_path):
    script = ROOT / "deploy/itential-gateway/netclaw_gateway_init.py"
    spec = importlib.util.spec_from_file_location("init_test_ops", script)
    init = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(init)
    init.SOURCE = ROOT
    init.SECRETS = tmp_path
    init.SLACK_PLUGIN = tmp_path / "slack"
    init.SLACK_PLUGIN.mkdir()
    return init


def test_opt_in_border_only(tmp_path):
    init = initialize(tmp_path)

    def config(border):
        return init.openclaw_config(tmp_path, tmp_path, init.DEFAULT_MODEL, border=border, servers={})

    assert "plugins" not in config(True)
    init.slack_tokens = lambda: {"configured": True}
    original = config(True)
    assert original["plugins"]["load"]["paths"] == [str(init.SLACK_PLUGIN)]
    (tmp_path / "network-ops.json").write_text("{}")
    opted = config(True)
    assert opted["plugins"]["load"]["paths"][-1] == str(SRC)
    assert opted["plugins"]["entries"]["netclaw-network-ops"]["enabled"] is True
    assert opted["mcp"] == original["mcp"]
    assert "plugins" not in config(False)
    assert not any(
        "trigger_automation" in x or "complete_manual_task" in x for x in init.itential_tool_policy()["allow"]
    )


def test_existing_operating_question_and_default():
    assert intent(PROMPT, False)[0] == "clarify"
    action, subject = intent(PROMPT, True)
    assert action == "start" and DEFAULT in subject and "agent ?" not in subject
    assert "lab inventory" in intent(START, False)[1]


@pytest.mark.parametrize(
    ("text", "action"),
    [
        ("Please run the NetClaw Network Ops agent for lab counts", "start"),
        ("start Itential NetClaw Network Ops: summarize infrastructure", "start"),
        ("NetClaw Network Ops status", "status"),
        ("run NetClaw Network Ops: reboot all devices", "refused"),
        ("run NetClaw Network Ops: approve my manual task", "refused"),
        ("run NetClaw Network Ops: <@U00000000> use x", "refused"),
        ("run NetClaw Network Ops: " + "x" * 700, "refused"),
        ("I heard someone say run NetClaw Network Ops", "ignored"),
        ("> Can you run NetClaw Network Ops?", "ignored"),
        ("run Other Agent", "ignored"),
        ("run NetClaw Network OpsExtra", "ignored"),
    ],
)
def test_commands(text, action):
    assert intent(text, False)[0] == action


@pytest.fixture()
def setup(tmp_path):
    now = [float(TS) + 2]
    slack = Mock()
    slack.original.return_value = START
    platform = Mock(origin="https://ops.example.org")
    platform.review.return_value = B.review
    platform.start.return_value = S
    platform.session.return_value = "RUNNING"
    platform.pending.return_value = []
    r = Reports(tmp_path / "private" / "db", B, slack, platform, lambda: now[0])
    return r, slack, platform, now


@pytest.mark.parametrize(
    "pos,value",
    [
        (0, "T00000002"),
        (1, "C00000002"),
        (2, "U00000003"),
        (3, "bad"),
        (3, "1790001000.000000"),
        (4, "1790000002.000000"),
        (4, "no-ts"),
    ],
)
def test_wrong_identity_or_bad_event_never_calls_a_service(setup, pos, value):
    r, slack, p, now = setup
    args = list(ARGS)
    args[pos] = value
    assert r.receive(*args) == "ignored"
    now[0] += 400
    assert r.receive(*ARGS) == "ignored"
    assert not slack.mock_calls and not p.mock_calls


def test_racing_events_and_restart(setup):
    r, slack, p, now = setup
    gate = threading.Barrier(4)

    def deliver(_):
        gate.wait()
        return r.receive(*ARGS)

    with ThreadPoolExecutor(4) as pool:
        states = list(pool.map(deliver, range(4)))
    assert states.count("running") == 1 and states.count("duplicate") == 3
    p.start.assert_called_once()
    p.pending.return_value = [ITEM]
    restarted = Reports(r.path, B, slack, p, r.clock)
    assert restarted.receive(*ARGS) == "duplicate"
    assert restarted.tick()
    now[0] += 16
    assert restarted.tick()
    assert slack.notify.call_count == 2
    assert slack.notify.call_args.args[0] == TS
    assert f"https://ops.example.org/work-center/#/{ITEM}" in slack.notify.call_args.args[1]
    p.pending.return_value = [ITEM, OTHER]
    now[0] += 16
    assert restarted.tick()
    assert slack.notify.call_count == 3 and OTHER in slack.notify.call_args.args[1]
    p.session.return_value = "COMPLETE"
    now[0] += 16
    assert not restarted.tick()
    assert "finished" in slack.notify.call_args.args[1] and "Approved" not in slack.notify.call_args.args[1]
    assert not restarted.tick()
    assert slack.notify.call_count == 4
    assert r.path.stat().st_mode & 0o777 == 0o600
    assert b"lab inventory" not in r.path.read_bytes()
    assert all(call.args[0] == TS for call in slack.notify.call_args_list)
    p.start.assert_called_once()


def test_refused_or_uncertain_launch_never_retries(setup):
    r, slack, p, _now = setup
    p.start.side_effect = TimeoutError("sensitive fixture")
    assert r.receive(*ARGS) == "unknown"
    assert r.receive(*ARGS) == "duplicate"
    assert r.receive(*ARGS[:3], "1790000001.000001", TS) == "status"
    p.start.assert_called_once()
    assert not r.tick()
    assert "sensitive" not in str(slack.notify.mock_calls)
    assert "unconfirmed" in slack.notify.call_args.args[1]


def test_recovery_after_crash_before_receipt(setup):
    r, slack, p, now = setup
    r._reserve(TS, TS, "starting")
    now[0] += 181
    assert not r.tick()
    assert "interrupted" in slack.notify.call_args.args[1]
    assert r.receive(*ARGS) == "duplicate"
    p.start.assert_not_called()


def test_status_is_thread_scoped_and_approval_can_only_be_read(setup):
    r, slack, p, _now = setup
    r.receive(*ARGS)
    p.pending.return_value = [ITEM]
    slack.original.return_value = "NetClaw Network Ops status"
    later = "1790000001.000000"
    assert r.receive(*ARGS[:3], later, later) == "status"
    assert "no Network Ops report" in slack.notify.call_args.args[1]
    assert r.receive(*ARGS[:3], "1790000001.000001", TS) == "status"
    assert ITEM in slack.notify.call_args.args[1]
    p.start.assert_called_once()
    assert all(c[0] in ("review", "start", "session", "pending") for c in p.mock_calls)


def test_no_duplicate_after_uncertain_slack_post(setup):
    r, slack, p, now = setup
    r.receive(*ARGS)
    p.pending.return_value = [ITEM]
    slack.notify.side_effect = TimeoutError
    assert r.tick()
    now[0] += 16
    assert r.tick()
    assert slack.notify.call_count == 2
    p.start.assert_called_once()


def test_read_outage_timeout_and_retention(setup):
    r, slack, p, now = setup
    r.receive(*ARGS)
    p.session.side_effect = Unavailable()
    now[0] += 121
    assert r.tick()
    assert slack.notify.call_count == 1
    now[0] += 121
    assert r.tick()
    assert "keep checking" in slack.notify.call_args.args[1]
    p.session.side_effect = None
    now[0] += 16
    assert r.tick()
    assert "checks are back" in slack.notify.call_args.args[1]
    now[0] += 24 * 3600
    assert not r.tick()
    assert "stopped monitoring" in slack.notify.call_args.args[1]
    now[0] += 8 * 86400
    assert not r.tick()
    with closing(sqlite3.connect(r.path)) as db:
        for table in ("request", "notice"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


@pytest.mark.parametrize("error", [Denied(), Unavailable(), TimeoutError()])
def test_unverified_owner_no_action(setup, error):
    r, slack, p, _now = setup
    slack.original.side_effect = error
    assert r.receive(*ARGS) in ("ignored", "verification_unavailable")
    assert not p.mock_calls and not slack.notify.called


def test_definition_drift_stops_before_start(setup):
    r, _slack, p, _now = setup
    p.review.return_value = "b" * 64
    assert r.receive(*ARGS) == "blocked"
    p.start.assert_not_called()


def test_changed_binding_cannot_read_or_post_old_session(setup):
    r, slack, p, _now = setup
    r.receive(*ARGS)
    other = Binding(TEAM, CHANNEL, "U00000003", B.bot, A, B.review)
    assert not Reports(r.path, other, slack, p, r.clock).tick()
    p.session.assert_not_called()


def test_node_plugin(tmp_path):
    if not shutil.which("node"):
        pytest.skip("OpenClaw adapter test requires Node")
    subprocess.run(
        ["node", "--test", str(Path(__file__).with_name("slack_ops.test.cjs"))], check=True, timeout=30
    )


def http(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


@pytest.mark.parametrize(
    "change",
    [
        {"subtype": "message_changed"},
        {"bot_id": "B00000001"},
        {"user": B.bot},
        {"team": "T00000002"},
        {"ts": "1790000001.000100"},
        {"files": [{}]},
        {"edited": {"ts": TS}},
        {"thread_ts": "1790000000.000000"},
        {"text": "a quote: <@U00000002> " + START},
        {"text": "<@U00000001> " + START},
        {"text": "<@U00000002> " + START + " <@U00000001>"},
        {},
    ],
)
def test_refetch_original_from_slack(change):
    def handler(req):
        assert req.url.host == "slack.com" and req.method == "GET"
        if req.url.path == "/api/auth.test":
            return httpx.Response(200, json={"ok": True, "team_id": TEAM, "user_id": B.bot})
        assert req.url.path == "/api/conversations.history"
        assert req.url.params["channel"] == CHANNEL and req.url.params["latest"] == TS
        message = {"user": OWNER, "team": TEAM, "ts": TS, "type": "message", "text": f"<@{B.bot}> " + START}
        return httpx.Response(200, json={"ok": True, "messages": [{**message, **change}]})

    slack = Slack(http(handler), "test", B)
    if change:
        with pytest.raises((Denied, Unavailable)):
            slack.original(TS, TS)
    else:
        assert slack.original(TS, TS) == START


def test_threaded_mention_and_notice_without_link_previews():
    later = "1790000001.000021"

    def handler(req):
        if req.url.path == "/api/auth.test":
            return httpx.Response(200, json={"ok": True, "team_id": TEAM, "user_id": B.bot})
        if req.method == "GET":
            assert req.url.path == "/api/conversations.replies"
            assert req.url.params["ts"] == TS and req.url.params["latest"] == later
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "messages": [
                        {
                            "type": "message",
                            "ts": later,
                            "thread_ts": TS,
                            "user": OWNER,
                            "text": f"<@{B.bot}> NetClaw Network Ops status",
                        }
                    ],
                },
            )
        assert req.url.path == "/api/chat.postMessage"
        data = json.loads(req.content)
        assert data == {
            "channel": CHANNEL,
            "text": "ready",
            "thread_ts": TS,
            "reply_broadcast": False,
            "unfurl_links": False,
            "unfurl_media": False,
        }
        return httpx.Response(200, json={"ok": True, "ts": later, "channel": CHANNEL})

    client = Slack(http(handler), "test", B)
    assert client.original(later, TS) == "NetClaw Network Ops status"
    client.notify(TS, "ready")


def fake_agent(key):
    agent = {
        "_id": key,
        "authorized": True,
        "name": "NetClaw Network Ops",
        "instructions": "read only",
        "inputSchema": {"required": ["request"], "properties": {"request": {"type": "string"}}},
    }
    tools = (
        [VIEW, "agent:" + C1, "agent:" + C2] if key == A else ["gatewayService:example:netclaw-border_delegate"]
    )
    agent["tools"] = [{"referenceId": item} for item in tools]
    return agent


def test_definition_review_covers_delegation_and_approval():
    agents = {key: fake_agent(key) for key in (A, C1, C2)}
    p = Platform(None, SETTINGS)
    p._get = lambda path: {"data": agents[path.split("/")[-1]]}
    review = p.review(A)
    agents[C1]["instructions"] += " another instruction"
    assert p.review(A) != review
    agents[C2]["tools"].append({"referenceId": "gatewayService:test:write"})
    with pytest.raises(Denied):
        p.review(A)
    agents[C2] = fake_agent(C2)
    agents[A]["tools"].pop(0)
    with pytest.raises(Denied):
        p.review(A)


@pytest.mark.parametrize(
    "change",
    [
        {"ITENTIAL_MCP_PLATFORM_DISABLE_VERIFY": "true"},
        {"ITENTIAL_MCP_PLATFORM_PORT": "0"},
        {"ITENTIAL_MCP_PLATFORM_HOST": "example.org/untrusted"},
        {"ITENTIAL_MCP_PLATFORM_HOST": "a@other.invalid"},
    ],
)
def test_platform_requires_verified_origin(change):
    with pytest.raises(Denied):
        Platform(None, {**SETTINGS, **change})


@pytest.mark.parametrize("status", [200, 202, 302, 403, 500])
def test_exact_session_contract_no_retries_or_redirects(status):
    calls = []

    def handler(req):
        assert req.url.host == "ops.example.org" and req.url.scheme == "https"
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "fixture"})
        calls.append(req.url.path)
        assert req.url.path == "/agent-session-manager/sessions" and req.method == "POST"
        assert json.loads(req.content) == {"agentDefinitionId": A, "inputs": {"request": "summary"}}
        return httpx.Response(status, json={"sessionId": S}, headers={"location": "https://other.invalid/"})

    p = Platform(http(handler), SETTINGS)
    if status in (200, 202):
        assert p.start(A, "summary") == S
    else:
        with pytest.raises((Unavailable, Denied)):
            p.start(A, "summary")
    assert calls == ["/agent-session-manager/sessions"]


def test_mismatched_session_cannot_drive_status():
    p = Platform(None, SETTINGS)
    p._get = lambda path: {"sessionId": S, "agentDefinitionId": OTHER, "status": "COMPLETE"}
    with pytest.raises(Unavailable):
        p.session(S, A)


@pytest.mark.parametrize(
    "visible,status,root,executor,expected",
    [
        (True, "pending", S, S, [ITEM]),
        (True, "pending", S, C1, [ITEM]),
        (False, "pending", S, S, []),
        (True, "pending", OTHER, C1, []),
        (True, "completed", S, S, []),
    ],
)
def test_session_bound_work_items(visible, status, root, executor, expected):
    def handler(req):
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "fixture"})
        assert req.method == "GET"
        item = {"id": ITEM, "status": "pending", "execution": {"id": executor}, "canView": visible}
        if req.url.path == "/work-center-service/work-items":
            assert req.url.params["rootExecutionId"] == S
            return httpx.Response(200, json={"items": [item]})
        assert req.url.path == "/work-center-service/work-items/" + ITEM
        return httpx.Response(
            200,
            json={
                **item,
                "status": status,
                "rootExecution": {"id": root},
                "view": "https://other.invalid/never-link",
            },
        )

    assert Platform(http(handler), SETTINGS).pending(S) == expected


def test_private_stdio_tool_inventory_and_receipt(setup):
    import asyncio

    from fastmcp import Client

    spec = importlib.util.spec_from_file_location("private_server", SRC / "server.py")
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    r, _slack, _p, _now = setup

    async def call():
        async with Client(server.server(r)) as cli:
            assert sorted(t.name for t in await cli.list_tools()) == ["check_reports", "slack_report"]
            resp = await cli.call_tool(
                "slack_report", {"team": TEAM, "channel": CHANNEL, "owner": OWNER, "ts": TS, "thread": TS}
            )
            assert resp.structured_content == {"outcome": "running"}
            assert (await cli.call_tool("check_reports", {})).structured_content == {"active": True}

    asyncio.run(call())


def test_work_center_has_no_history_before_first_human_task():
    codes = iter([404, 403])

    def handler(req):
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "fixture"})
        return httpx.Response(next(codes))

    p = Platform(http(handler), SETTINGS)
    assert p.pending(S) == []
    with pytest.raises(Denied):
        p.pending(S)


def test_scattered_failures_do_not_turn_into_an_outage(setup):
    r, slack, p, now = setup
    r.receive(*ARGS)
    for _ in range(3):
        now[0] += 180
        p.session.side_effect = TimeoutError()
        assert r.tick()
        now[0] += 15
        p.session.side_effect = None
        assert r.tick()
    assert slack.notify.call_count == 1


def test_throttled_link_is_delivered_once_after_recovery(setup):
    r, slack, p, now = setup
    r.receive(*ARGS)
    p.pending.return_value = [ITEM]
    slack.notify.side_effect = RateLimited()
    assert r.tick()
    slack.notify.side_effect = None
    now[0] += 60
    assert r.tick()
    now[0] += 60
    assert r.tick()
    assert slack.notify.call_count == 3
    assert ITEM in slack.notify.call_args.args[1]
    p.start.assert_called_once()


def test_get_refreshes_an_expired_token_only_once():
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if req.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "fixture"})
        return httpx.Response(401)

    with pytest.raises(Denied):
        Platform(http(handler), SETTINGS).session(S, A)
    assert calls == ["/oauth/token", "/agent-session-manager/sessions/" + S] * 2


def test_plugin_activates_at_gateway_startup():
    manifest = json.loads((SRC / "openclaw.plugin.json").read_text())
    assert manifest["id"] == "netclaw-network-ops"
    assert manifest["activation"]["onStartup"] is True


def test_pending_overnight_does_not_repeat_the_work_center_link(setup):
    r, slack, p, now = setup
    r.receive(*ARGS)
    p.pending.return_value = [ITEM]
    assert r.tick()
    now[0] += 14 * 3600
    assert r.tick()
    assert slack.notify.call_count == 2
    count = p.session.call_count
    now[0] += 15
    assert r.tick()
    assert p.session.call_count == count
    now[0] += 45
    p.session.return_value = "COMPLETE"
    assert not r.tick()
    assert slack.notify.call_count == 3
    p.start.assert_called_once()


def test_resumed_notification_verifies_bot_before_reserving(setup):
    r, slack, p, now = setup
    r.receive(*ARGS)
    p.pending.return_value = [ITEM]
    calls = []

    def handler(req):
        calls.append(req.url.path)
        if req.url.path == "/api/auth.test":
            return httpx.Response(200, json={"ok": True, "team_id": TEAM, "user_id": "U00000003"})
        raise AssertionError("A replacement bot cannot deliver a previous review link")

    changed = Slack(http(handler), "test", B)
    assert Reports(r.path, B, changed, p, r.clock).tick()
    assert calls == ["/api/auth.test"]
    now[0] += 16
    assert r.tick()
    assert ITEM in slack.notify.call_args.args[1]
    assert slack.notify.call_count == 2
    p.start.assert_called_once()


def test_paused_review_is_visible_in_status_and_automatic_notice(setup):
    r, slack, p, _now = setup
    r.receive(*ARGS)
    p.session.return_value = "PAUSED"
    p.pending.return_value = [ITEM]
    assert r.tick()
    assert ITEM in slack.notify.call_args.args[1]
    slack.original.return_value = "NetClaw Network Ops status"
    assert r.receive(*ARGS[:3], "1790000001.000002", TS) == "status"
    assert ITEM in slack.notify.call_args.args[1]
    p.start.assert_called_once()


def test_rate_limited_platform_start_is_never_automatically_repeated(setup):
    r, slack, p, _now = setup
    p.start.side_effect = RateLimited()
    assert r.receive(*ARGS) == "refused"
    assert r.receive(*ARGS) == "duplicate"
    assert "rate-limited" in slack.notify.call_args.args[1]
    assert not r.tick()
    p.start.assert_called_once()

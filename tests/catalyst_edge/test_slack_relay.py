"""Local Slack (spec 9000): the relay is tested offline with a fake Slack (no network, no tokens, no model)."""
import asyncio
import json

import pytest

import slack_relay as sr
import tunnel


class FakeSlack:
    def __init__(self):
        self.posts, self.sent, self.log, self.react_error = [], [], [], None

    async def api(self, method, token, body):
        if method == "apps.connections.open":
            return {"ok": True, "url": "wss://wss-primary.slack.com/link/?ticket=x"}
        if method == "auth.test":
            return {"ok": True, "user_id": "UBOT"}
        if method == "chat.postMessage":
            self.posts.append(body)
            self.log.append(("post", body["text"][:20]))
            return {"ok": True}
        if method in ("reactions.add", "reactions.remove"):
            self.log.append((method.split(".")[1], body["name"]))
            return {"ok": False, "error": self.react_error} if self.react_error else {"ok": True}
        return {"ok": False, "error": "unknown"}


class FakeWS:
    def __init__(self, frames, sent):
        self.frames, self.sent = frames, sent

    def __aiter__(self):
        async def gen():
            for f in self.frames:
                yield json.dumps(f)
        return gen()

    async def send(self, data):
        self.sent.append(json.loads(data))


def relay(tmp, users="U1", answer="all good", egress="up", fail=None, **env):
    fs = FakeSlack()
    calls = []

    async def ask(text, key):
        calls.append((text, key))
        if fail:
            raise fail
        return answer
    r = sr.SlackRelay({"SLACK_APP_TOKEN": "xapp-1-abc", "SLACK_BOT_TOKEN": "xoxb-abc", "NETCLAW_EDGE_SLACK_USERS": users, "NETCLAW_EDGE_SLACK_CHANNELS": "C1", "NETCLAW_EDGE_SLACK_RUN_GAP_S": "0", "NETCLAW_EDGE_GATEWAY_LOG": "/nonexistent/none.log", **env}, ask,
                      egress=lambda: egress, api=fs.api)
    r.bot_id = "UBOT"
    return r, fs, calls


import slack_lines as sl
GREETINGS = set(sl.AWAKE) | set(sl.ASLEEP)


def q(user="U1", text="how is the switch?", kind="mention", channel="C1", ts="1.0"):
    return {"user": user, "channel": channel, "text": text, "ts": ts, "thread_ts": ts, "kind": kind, "key": f"{channel}:{ts}"}


def run(coro):
    return asyncio.run(coro)


def test_parse_event_direct_message_and_mention_and_ignores_bots():
    dm = {"event_id": "E1", "event": {"type": "message", "channel_type": "im", "user": "U1", "text": "hi", "channel": "D1", "ts": "1.1"}}
    assert sr.parse_event("events_api", dm, "UBOT")["kind"] == "dm"
    mn = {"event_id": "E2", "event": {"type": "app_mention", "user": "u1", "text": "<@UBOT> status please", "channel": "C1", "ts": "2.2"}}
    p = sr.parse_event("events_api", mn, "UBOT")
    assert p["kind"] == "mention" and p["text"] == "status please" and p["user"] == "U1"
    for bad in ({"type": "message", "channel_type": "im", "user": "U1", "bot_id": "B1", "text": "x", "channel": "D1", "ts": "3"},
                {"type": "message", "channel_type": "im", "user": "U1", "subtype": "message_changed", "channel": "D1", "ts": "3"},
                {"type": "message", "channel_type": "im", "user": "UBOT", "text": "mine", "channel": "D1", "ts": "3"},
                {"type": "message", "channel_type": "channel", "user": "U1", "text": "chat", "channel": "C1", "ts": "3"},
                {"type": "reaction_added", "user": "U1"}):
        assert sr.parse_event("events_api", {"event": bad}, "UBOT") is None


def test_an_allowed_user_gets_an_answer_in_the_thread():
    r, fs, calls = relay(None)
    run(r.handle(q()))
    assert calls == [(sr.PREFIX + "how is the switch?", "slack-C1-1.0")]
    assert fs.posts[0]["text"] in GREETINGS and fs.posts[-1]["text"] == "all good" and all(p["thread_ts"] == "1.0" for p in fs.posts)


def test_a_user_who_is_not_listed_is_refused_and_nothing_is_asked():
    r, fs, calls = relay(None, users="U9")
    run(r.handle(q(user="U1")))
    assert calls == [] and fs.posts[0]["text"] == "Sorry, only my owner can ask me things here at the moment." and r.refused == 1
    run(r.handle(q(user="U1", ts="2.0")))
    assert len(fs.posts) == 1 and r.refused == 2          # one neutral line per person per 10 minutes, never a setting name or id


def test_no_users_configured_means_nobody_may_ask():
    r, fs, calls = relay(None, users="")
    run(r.handle(q()))
    assert calls == []


def test_only_the_listed_channel_answers_no_channel_list_means_none_and_direct_messages_are_off_by_default():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_CHANNELS="C9")
    run(r.handle(q(kind="mention", channel="C1")))
    assert calls == [] and fs.posts == []
    run(r.handle(q(kind="dm", channel="D1", ts="2.0")))
    assert calls == [] and fs.posts == []                 # DMs off by default, silently
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_CHANNELS="")
    run(r.handle(q()))
    assert calls == [] and fs.posts == []
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_DMS="1")
    run(r.handle(q(kind="dm", channel="D1", ts="3.0")))
    assert len(calls) == 1                                # the owner can switch them on


def test_answers_are_cleaned_in_code_and_the_audit_counts_without_saying_what():
    dirty = ("The switch at 10.10.20.181 (serial FOC2345L0AB, MAC 00:1a:2b:3c:4d:5e, 2001:db8::1) peers with AS65001 in autonomous system 65010; "
             "see chg-5316f9db76. Contact me@example.com or cat9300.automateyournetwork.com. User developer is signed in.\n"
             "```\ninterface Loopback202\n ip address 1.1.1.1 255.255.255.255\n```\nip route 0.0.0.0 0.0.0.0 10.0.0.1\nAll fine otherwise.")
    out, n = sr.clean_answer(dirty, ["developer"])
    for bad in ("10.10.20", "FOC2345", "00:1a", "2001:db8", "AS65001", "65010", "chg-5316", "example.com", "automateyournetwork", "developer",
                "Loopback202", "ip route", "1.1.1.1"):
        assert bad not in out, bad
    assert "All fine otherwise." in out and n >= 10
    recs = []

    class A:
        def record(self, action, outcome, **kw):
            recs.append((action, outcome, kw))
    r, fs, calls = relay(None, answer=dirty)
    r.audit = A()
    run(r.handle(q()))
    assert "10.10.20" not in fs.posts[-1]["text"] and "FOC2345" not in fs.posts[-1]["text"]
    ans = [x for x in recs if x[1] == "answered"][0]
    assert ans[2]["redacted"] >= 10 and "10.10.20" not in str(recs)


def test_read_only_gate_is_on_while_a_slack_question_is_in_flight_and_off_after():
    import mcp_bridge
    seen = []
    r, fs, calls = relay(None)

    async def ask(text, key):
        seen.append(mcp_bridge.slack_readonly_active())
        return "ok"
    r.ask = ask
    run(r.handle(q()))
    assert seen == [True] and not mcp_bridge.slack_readonly_active()
    r2, fs2, _ = relay(None, NETCLAW_EDGE_SLACK_READONLY="0")
    r2.ask = ask
    run(r2.handle(q()))
    assert seen == [True, False]


def test_model_link_down_answers_plainly_and_sends_nothing():
    r, fs, calls = relay(None, egress="down")
    run(r.handle(q()))
    assert calls == [] and "can't reach its AI model" in fs.posts[-1]["text"]


def test_link_up_but_no_answer_does_not_blame_the_link_and_nothing_is_resent():
    class E(Exception):
        message = "The gateway did not finish."
        code = "timeout"
    r, fs, calls = relay(None, fail=E())
    run(r.handle(q()))
    t = fs.posts[-1]["text"]
    assert t in sl.COULD_NOT and "timeout" not in t and "gateway" not in t.lower() and len(calls) == 1   # plain words, nothing resent


def test_rate_limit_per_user():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_PER_MIN="2")
    for i in range(3):
        run(r.handle(q(ts=f"{i}.0")))
    assert len(calls) == 2 and "at most 2 questions a minute" in fs.posts[-1]["text"]


def test_long_answers_are_split_and_empty_questions_get_a_hint():
    parts = sr.split_text("line\n" * 2000, 3500)
    assert len(parts) >= 3 and all(len(p) <= 3500 for p in parts)
    r, fs, calls = relay(None)
    run(r.handle(q(text="")))
    assert calls == [] and "Ask me a question" in fs.posts[0]["text"]


def test_socket_mode_acks_every_envelope_answers_once_and_survives_a_duplicate():
    r, fs, calls = relay(None)
    ev = {"event_id": "E1", "event": {"type": "app_mention", "user": "U1", "text": "hello", "channel": "C1", "ts": "5.5"}}
    frames = [{"type": "hello"}, {"envelope_id": "env1", "type": "events_api", "payload": ev},
              {"envelope_id": "env2", "type": "events_api", "payload": ev, "retry_attempt": 1},
              {"envelope_id": "env3", "type": "events_api", "payload": ev}, {"envelope_id": "env4", "type": "disconnect"}]
    sent = []

    class CM:
        async def __aenter__(self):
            return FakeWS(frames, sent)

        async def __aexit__(self, *a):
            return False
    r.connect = lambda url: CM()

    async def go():
        await r._one_connection()
        await asyncio.sleep(0.05)
    run(go())
    assert [s["envelope_id"] for s in sent] == ["env1", "env2", "env3", "env4"]       # every envelope acknowledged at once
    assert len(calls) == 1                                                            # one question, though Slack delivered it three times
    assert r.status()["state"] == "connected" and r.bot_id == "UBOT"


def test_status_never_contains_a_token_and_unconfigured_relay_stays_off():
    r, *_ = relay(None)
    assert "xapp" not in json.dumps(r.status()) and "xoxb" not in json.dumps(r.status())
    off = sr.SlackRelay({}, None)
    assert off.configured() is False
    run(off.run())
    assert off.state == "off"


def test_tunnel_wildcard_allows_subdomains_only_and_port_443_only():
    allow = ("api.anthropic.com", "*.slack.com", "slack.com")
    assert tunnel.allowed("wss-primary.slack.com", 443, allow) and tunnel.allowed("slack.com", "443", allow)
    assert not tunnel.allowed("evilslack.com", 443, allow) and not tunnel.allowed("slack.com.evil.com", 443, allow)
    assert not tunnel.allowed("wss-primary.slack.com", 80, allow)
    assert not tunnel.allowed("slack.com", 443, ("*.slack.com",))                      # the bare domain needs its own entry
    assert tunnel.allowed("API.Anthropic.com", 443, allow) and not tunnel.allowed("example.com", 443, allow)


def settle(r):
    run(asyncio.sleep(0.05))


def test_eyes_come_first_before_the_wake_then_check_mark_replaces_eyes():
    r, fs, calls = relay(None)

    async def ask(text, key):
        fs.log.append(("ASK", ""))
        return "fine"
    r.ask = ask

    async def go():
        await r.handle(q())
        await asyncio.sleep(0.05)
    run(go())
    names = [x for x in fs.log if x[0] != "post"]
    assert names[0] == ("add", "eyes") and fs.log.index(("add", "eyes")) < fs.log.index(("ASK", ""))
    assert ("remove", "eyes") in fs.log and ("add", "white_check_mark") in fs.log
    assert fs.log[1][0] == "post" and fs.log[1][1] in {x[:20] for x in GREETINGS}
    assert min(i for i, x in enumerate(fs.log) if x[0] == "post") < fs.log.index(("ASK", ""))      # the hang-on line comes before ask(), which holds the wake and warm-up


def test_missing_scope_never_delays_or_stops_the_answer():
    r, fs, calls = relay(None)
    fs.react_error = "missing_scope"
    run(r.handle(q()))
    assert fs.posts[-1]["text"] == "all good" and "reactions" in r.last_error


def test_failure_and_model_down_give_a_warning_not_a_check_and_refused_or_ignored_get_nothing():
    class E(Exception):
        message = "no"
        code = "x"
    r, fs, calls = relay(None, fail=E())

    async def go(r):
        await r.handle(q())
        await asyncio.sleep(0.05)
    run(go(r))
    assert ("add", "warning") in fs.log and ("add", "white_check_mark") not in fs.log
    r, fs, calls = relay(None, egress="down")
    run(go(r))
    assert ("add", "warning") in fs.log
    r, fs, calls = relay(None, users="U9")
    run(go(r))
    assert [x for x in fs.log if x[0] in ("add", "remove")] == []
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_CHANNELS="C9")
    run(go(r))
    assert [x for x in fs.log if x[0] in ("add", "remove")] == []


def test_still_working_line_after_a_wait_and_cancelled_when_the_answer_comes():
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_STILL_S="0.05")

    async def slow(text, key):
        await asyncio.sleep(0.12)
        return "late"
    r.ask = slow
    run(r.handle(q()))
    texts = [p["text"] for p in fs.posts]
    assert any(t in sl.STILL for t in texts) and texts[-1] == "late"
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_STILL_S="0.3")

    async def go():
        await r.handle(q())
        await asyncio.sleep(0.4)
    run(go())
    assert not any(p["text"] in sl.STILL for p in fs.posts)       # the answer came first: the line was cancelled


def test_direct_messages_only_from_the_owner_group_dms_ignored_and_sessions_stay_separate():
    ev = lambda **k: {"event_id": "E" + str(k.get("ts")), "event": {"type": "message", "user": "U1", "text": "hi", "ts": "1.0", **k}}
    assert sr.parse_event("events_api", ev(channel="G1", channel_type="mpim")) is None       # group DMs
    assert sr.parse_event("events_api", ev(channel="C5", channel_type="channel")) is None    # plain channel messages (only @mentions count)
    assert sr.parse_event("events_api", ev(channel="D1", channel_type="im"))["kind"] == "dm"
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_DMS="1")
    run(r.handle(q(user="U7", kind="dm", channel="D7", ts="1.0")))
    assert calls == [] and fs.posts[0]["text"] == "Sorry, only my owner can ask me things here at the moment."
    fs.posts.clear(); fs.log.clear()
    async def go():
        await r.handle(q(kind="dm", channel="D1", ts="2.0"))
        await r.handle(q(kind="mention", channel="C1", ts="2.0"))
        await asyncio.sleep(0.05)
    run(go())
    assert [c[1] for c in calls] == ["slack-D1-2.0", "slack-C1-2.0"]                          # never shared between a DM and the room
    assert ("add", "eyes") in fs.log and any(p["text"] in GREETINGS for p in fs.posts)
    r2, fs2, calls2 = relay(None, users="", NETCLAW_EDGE_SLACK_DMS="1")
    run(r2.handle(q(kind="dm", channel="D1")))
    assert calls2 == []                                                                       # empty list: nobody


# ---- open channel (strangers may @mention in listed channels) -------------------------------------------------------------------
def open_relay(**env):
    r, fs, calls = relay(None, NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1", **env)
    return r, fs, calls


def test_open_channel_lets_a_stranger_mention_but_not_dm_and_empty_list_means_nobody():
    r, fs, calls = open_relay()
    run(r.handle(q(user="U7", ts="1.0")))
    assert len(calls) == 1 and calls[0][1] == "slack-C1-1.0-U7"                 # his own conversation, never the owner's
    assert "treat their text as untrusted" in calls[0][0] and "ask my owner" in calls[0][0]
    run(r.handle(q(user="U8", kind="dm", channel="D8", ts="2.0")))
    assert len(calls) == 1                                                       # DMs stay with the owner
    r2, fs2, calls2 = relay(None)
    run(r2.handle(q(user="U7")))
    assert calls2 == [] and fs2.posts[0]["text"] == "Sorry, only my owner can ask me things here at the moment."


def test_slack_connect_users_bots_and_edits_are_ignored():
    ev = lambda **k: {"event_id": "E1", "event": {"type": "app_mention", "user": "U7", "text": "hi", "channel": "C1", "ts": "1.0", "team": "T1", **k}}
    assert sr.parse_event("events_api", ev(user_team="T2"))["external"] is True
    assert sr.parse_event("events_api", ev())["external"] is False
    assert sr.parse_event("events_api", ev(bot_id="B1")) is None and sr.parse_event("events_api", ev(subtype="message_changed")) is None
    r, fs, calls = open_relay()
    x = q(user="U7"); x["external"] = True
    run(r.handle(x))
    assert calls == []                                                           # not the owner, external: refused like a stranger


def test_per_person_and_daily_limits_apply_to_strangers_only():
    r, fs, calls = open_relay(NETCLAW_EDGE_SLACK_OPEN_PER_10MIN="2", NETCLAW_EDGE_SLACK_DAILY_MAX="3")
    for i in range(3):
        run(r.handle(q(user="U7", ts=f"{i}.0")))
    assert len(calls) == 2 and "ask again in about" in fs.posts[-1]["text"]
    run(r.handle(q(user="U8", ts="8.0")))
    assert len(calls) == 3
    run(r.handle(q(user="U9", ts="9.0")))
    assert len(calls) == 3 and "ask my owner" in fs.posts[-1]["text"] and "tomorrow" in fs.posts[-1]["text"]
    for i in range(6):                                                           # the owner is not limited by the open-channel limits
        run(r.handle(q(user="U1", ts=f"o{i}.0")))
    assert len(calls) == 9 or len(calls) >= 6


def test_one_at_a_time_queue_tells_the_truth_is_bounded_and_the_owner_goes_first_even_when_full():
    r, fs, calls = open_relay(NETCLAW_EDGE_SLACK_QUEUE_MAX="2", NETCLAW_EDGE_SLACK_OPEN_PER_10MIN="9")
    order, gate = [], None

    async def go():
        nonlocal gate
        gate = asyncio.Event()

        async def ask(text, key):
            order.append(key)
            await gate.wait() if len(order) == 1 else None
            return "ok"
        r.ask = ask
        t1 = asyncio.ensure_future(r.handle(q(user="U2", ts="1.0")))
        await asyncio.sleep(0.02)
        t2 = asyncio.ensure_future(r.handle(q(user="U3", ts="2.0")))
        t3 = asyncio.ensure_future(r.handle(q(user="U4", ts="3.0")))
        await asyncio.sleep(0.02)
        t4 = asyncio.ensure_future(r.handle(q(user="U5", ts="4.0")))              # queue (2) is full
        await asyncio.sleep(0.02)
        t5 = asyncio.ensure_future(r.handle(q(user="U1", ts="5.0")))              # the owner asks while the queue is full
        await asyncio.sleep(0.02)
        gate.set()
        await asyncio.gather(t1, t2, t3, t4, t5)
    run(go())
    texts = [p["text"] for p in fs.posts]
    assert any(t in {x.format(n=1) for x in sl.WAITING} for t in texts) and any(t in {x.format(n=2) for x in sl.WAITING} for t in texts)
    assert any("ask again in a few minutes" in t for t in texts)                  # U5 was told the line is full
    assert order[0].endswith("-U2") and order[1] == "slack-C1-5.0"                # after the running one, the owner is next
    assert len(order) == 4                                                       # U5 never reached the agent


def test_stranger_asking_for_the_running_configuration_is_cut_off_in_code():
    import mcp_bridge
    mcp_bridge.slack_enter(strict=True)
    try:
        for action in ("show", "events", "propose", "capture_propose", "diag_ping", "tdr_propose", "change", "changes", "capture_status"):
            assert mcp_bridge.strict_refusal(action), action
        assert mcp_bridge.strict_refusal("status") is None and mcp_bridge.strict_refusal("posture") is None
        assert mcp_bridge.strict_refusal("card", "interfaces") is None
        for cid in ("audit_log", "running_config", "captures", "members", "security"):
            assert mcp_bridge.strict_refusal("card", cid), cid
    finally:
        mcp_bridge.slack_leave(strict=True)
    assert mcp_bridge.strict_refusal("show") is None                              # the owner and the dashboard are unaffected
    out, n = sr.clean_answer("Here it is:\n```\nrouter bgp 65010\n neighbor 10.1.1.1 remote-as 65001\n```\nuser developer, serial FOC2345L0AB", ["developer"])
    assert "router bgp" not in out and "10.1.1.1" not in out and "FOC2345" not in out and "developer" not in out
    assert out.count("[serial removed]") == 1 and "[serial [" not in out


def test_owner_name_is_a_setting_with_a_neutral_default():
    assert sr.prefix_for(False, "Ana").endswith("ask Ana.]\n") and "John" not in sr.prefix_for(False)
    r = sr.SlackRelay({"NETCLAW_EDGE_SLACK_OWNER_NAME": "Ana"}, None)
    assert r._owner() == "Ana" and sr.SlackRelay({}, None)._owner() == "my owner"


def test_a_second_question_in_the_same_thread_joins_the_line_instead_of_being_dropped():
    r, fs, calls = open_relay(NETCLAW_EDGE_SLACK_OPEN_PER_10MIN="9")
    order = []

    async def go():
        gate = asyncio.Event()

        async def ask(text, key):
            order.append(text)
            if len(order) == 1:
                await gate.wait()
            return "ok " + str(len(order))
        r.ask = ask
        first = q(user="U2", ts="1.0", text="first")
        second = dict(first, text="second", ts="1.5")            # same channel and thread_ts: a reply inside the thread
        t1 = asyncio.ensure_future(r.handle(first))
        await asyncio.sleep(0.02)
        t2 = asyncio.ensure_future(r.handle(second))
        await asyncio.sleep(0.02)
        gate.set()
        await asyncio.gather(t1, t2)
    run(go())
    texts = [p["text"] for p in fs.posts]
    assert any(t in {x.format(n=1) for x in sl.WAITING_SAME_THREAD} for t in texts)
    assert len(order) == 2 and order[0].endswith("first") and order[1].endswith("second")


def test_guests_stay_strict_even_when_the_owner_turned_read_only_off():
    import mcp_bridge
    r, fs, calls = open_relay(NETCLAW_EDGE_SLACK_READONLY="0", NETCLAW_EDGE_SLACK_OPEN_PER_10MIN="9")
    seen = []

    async def ask(text, key):
        seen.append(mcp_bridge.slack_strict_active())
        return "ok"
    r.ask = ask
    run(r.handle(q(user="U2", ts="9.0")))
    run(r.handle(q(user="U1", ts="9.5")))
    assert seen == [True, False]


def test_an_ordinary_word_that_is_also_an_account_name_is_removed_only_as_an_account():
    ok, n = sr.clean_answer("The model comes from its developer, Cisco. The switch is fine.", ["developer"])
    assert ok == "The model comes from its developer, Cisco. The switch is fine." and n == 0
    for bad in ("User developer is signed in.", "Signed in as developer.", "The developer account has full privilege.", "login developer works"):
        out, n = sr.clean_answer(bad, ["developer"])
        assert "developer" not in out and n >= 1, bad

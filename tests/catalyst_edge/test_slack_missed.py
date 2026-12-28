"""Remembering failed questions and catching up after a reconnect. Neutral texts; no real Slack."""
import asyncio
import time

import slack_missed
import slack_relay as sr
from test_slack_relay import q, relay, run


def setup(tmp_path, history=None, fail=None, **env):
    r, fs, calls = relay(None, fail=fail, **env)
    r.dms = True
    r.pending_file = tmp_path / "run" / "slack-pending.json"
    m = slack_missed.Missed(r, tmp_path / "missed.json")
    r.missed = m
    orig = r.api

    async def api(method, token, body):
        if method == "conversations.history":
            assert sr.request_format(method) == "form"
            return history(body) if history else {"ok": True, "messages": []}
        return await orig(method, token, body)
    r.api = api
    return r, fs, m


def test_a_failed_question_is_kept_and_an_answered_one_is_not(tmp_path):
    r, fs, m = setup(tmp_path, fail=RuntimeError("boom"))
    run(r.handle(q(ts="5.0", text="status?")))
    es = m.load()["entries"]
    assert len(es) == 1 and es[0]["text"] == "status?" and es[0]["state"] == "queued" and es[0]["reason"]
    r2, fs2, m2 = setup(tmp_path / "ok")
    run(r2.handle(q(ts="6.0")))
    assert m2.load()["entries"] == []
    m.answered(q(ts="5.0"))
    assert m.load()["entries"] == []


def test_entries_expire_after_seven_days_and_the_file_is_private(tmp_path):
    r, fs, m = setup(tmp_path)
    m.add(q(ts="1.0"), "x")
    d = m.load()
    d["entries"][0]["at"] -= 8 * 86400
    m.save(d)
    assert m.load()["entries"] == [] and oct(m.path.stat().st_mode)[-3:] == "600"


def test_owner_previews_then_sends_each_in_its_own_thread_once_with_the_late_line(tmp_path):
    r, fs, m = setup(tmp_path, NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1")
    m.add(q(user="U9", ts="5.0", text="status?"), "model_unreachable")
    m.add(q(user="U8", ts="6.0", text="vlans?"), "model_unreachable")
    run(r.handle(q(kind="dm", channel="D1", text="send unanswered")))
    assert any("answer unanswered" in p["text"] for p in fs.posts)           # no preview yet: nothing is asked again
    assert not [p for p in fs.posts if p["channel"] == "C1"]
    run(r.handle(q(kind="dm", channel="D1", text="answer unanswered")))
    assert not [p for p in fs.posts if p["channel"] == "C1"] and any("2 unanswered" in p["text"] for p in fs.posts)

    async def go():
        await r.handle(q(kind="dm", channel="D1", text="send unanswered"))
        for _ in range(60):
            if len([p for p in fs.posts if "sorry this is late" in p["text"]]) >= 2:
                break
            await asyncio.sleep(0.1)
    run(go())
    out = [p for p in fs.posts if p["channel"] == "C1" and "sorry this is late" in p["text"]]
    assert sorted(p["thread_ts"] for p in out) == ["5.0", "6.0"] and all(p["text"].startswith("<@U") for p in out)
    assert m.load()["entries"] == []                                       # answered, forgotten
    run(r.handle(q(kind="dm", channel="D1", text="send unanswered")))
    assert len([p for p in fs.posts if p["channel"] == "C1" and "sorry this is late" in p["text"]]) == 2         # never twice


def test_a_guest_cannot_use_the_commands(tmp_path):
    r, fs, m = setup(tmp_path, NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1")
    m.add(q(ts="5.0"), "x")
    run(r.handle(q(user="U9", text="send unanswered")))
    assert all(e["state"] == "queued" for e in m.load()["entries"])


def test_after_a_restart_the_missed_recent_question_is_answered_once_and_old_ones_are_kept(tmp_path):
    now = time.time()
    msgs = [{"user": "U1", "text": "<@UBOT> are you there?", "ts": f"{now - 600:.6f}", "client_msg_id": "m1"},
            {"user": "U1", "text": "<@UBOT> what about earlier?", "ts": f"{now - 7200:.6f}", "client_msg_id": "m2"},
            {"user": "U1", "text": "just chatting, no mention", "ts": f"{now - 300:.6f}"},
            {"user": "UBOT", "bot_id": "B1", "text": "mine", "ts": f"{now - 200:.6f}"}]
    r, fs, m = setup(tmp_path, history=lambda b: {"ok": True, "messages": msgs} if float(b["oldest"]) < now - 7300 else {"ok": True, "messages": [x for x in msgs if float(x["ts"]) > float(b["oldest"])]})
    m.seen("C1", f"{now - 9000:.6f}")

    async def go():
        done, kept = await m.catch_up()
        await asyncio.sleep(0.3)
        return done, kept
    done, kept = run(go())
    assert (done, kept) == (1, 1)
    assert [e["text"] for e in m.load()["entries"]] == ["what about earlier?"]
    assert len([p for p in fs.posts if p["channel"] == "C1" and "sorry this is late" in p["text"]]) == 1
    done2, kept2 = run(m.catch_up())
    assert (done2, kept2) == (0, 0)                                          # read again: nothing is answered twice


def test_a_missing_history_right_is_told_to_the_owner_once_with_the_exact_scope(tmp_path):
    r, fs, m = setup(tmp_path, history=lambda b: {"ok": False, "error": "missing_scope"})
    m.seen("C1", "1.0")
    run(m.catch_up())
    run(m.catch_up())
    notes = [p for p in fs.posts if "channels:history" in p["text"]]
    assert len(notes) == 1 and "missing_scope" in notes[0]["text"] and notes[0]["channel"] == "U1"


def test_seen_only_moves_forward(tmp_path):
    r, fs, m = setup(tmp_path)
    m.seen("C1", "10.5")
    m.seen("C1", "9.0")
    assert m.load()["seen"]["C1"] == "10.5"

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


def _hist(msgs):
    def fn(b):
        lat = float(b.get("latest") or 1e18)
        sel = sorted([x for x in msgs if float(b["oldest"]) < float(x["ts"]) <= lat], key=lambda x: -float(x["ts"]))     # Slack: newest first
        cur = int(b.get("cursor") or 0)
        page = sel[cur:cur + 100]
        more = cur + 100 < len(sel)
        return {"ok": True, "messages": page, "has_more": more, "response_metadata": {"next_cursor": str(cur + 100) if more else ""}}
    return fn


def test_a_live_message_during_the_wait_does_not_hide_the_missed_ones(tmp_path):
    now = time.time()
    msgs = [{"user": "U1", "text": "<@UBOT> missed one", "ts": f"{now - 500:.6f}", "client_msg_id": "a"}]
    r, fs, m = setup(tmp_path, history=_hist(msgs))
    m.seen("C1", f"{now - 9000:.6f}")
    snap = m.snapshot(now)                                    # taken when the connection came up
    m.seen("C1", f"{now + 2:.6f}")                            # a live message arrives during the 3 second wait and moves `seen`

    async def go():
        out = await m.catch_up(snap)
        await asyncio.sleep(0.3)
        return out
    assert run(go()) == (1, 0)


def test_more_than_one_page_is_followed_and_nothing_older_is_lost(tmp_path):
    now = time.time()
    msgs = [{"user": "U1", "text": f"<@UBOT> q{i}", "ts": f"{now - 3000 + i:.6f}", "client_msg_id": f"m{i}"} for i in range(130)]
    r, fs, m = setup(tmp_path, history=_hist(msgs))
    m.AUTO_MAX = 1000
    m.seen("C1", f"{now - 9000:.6f}")
    seen_texts = []
    orig = r.handle

    async def h(qq):
        seen_texts.append(qq["text"])
    r.handle = h

    async def go():
        out = await m.catch_up()
        await asyncio.sleep(0.2)
        return out
    assert run(go()) == (130, 0) and "q0" in seen_texts and "q129" in seen_texts


def test_a_long_outage_answers_at_most_eight_and_lists_the_rest_and_commands_are_not_replayed(tmp_path):
    now = time.time()
    msgs = [{"user": "U2", "text": f"<@UBOT> q{i}", "ts": f"{now - 1000 + i:.6f}", "client_msg_id": f"m{i}"} for i in range(12)]
    msgs += [{"user": "U1", "text": "<@UBOT> pause updates", "ts": f"{now - 400:.6f}", "client_msg_id": "c1"},
             {"user": "U1", "text": "<@UBOT> normal here fans: x", "ts": f"{now - 399:.6f}", "client_msg_id": "c2"}]
    r, fs, m = setup(tmp_path, history=_hist(msgs))
    m.seen("C1", f"{now - 9000:.6f}")
    handled = []

    async def h(qq):
        handled.append(qq["text"])
    r.handle = h

    async def go():
        out = await m.catch_up()
        await asyncio.sleep(0.2)
        return out
    assert run(go()) == (8, 4)
    assert handled == [f"q{i}" for i in range(8)] and not any("pause" in t or "normal here" in t for t in handled)
    assert [e["reason"] for e in m.load()["entries"]] == ["catch_up_limit"] * 4


def test_a_late_question_that_fails_again_goes_back_to_the_list_three_tries_then_a_note(tmp_path):
    r, fs, m = setup(tmp_path, fail=RuntimeError("boom"), NETCLAW_EDGE_SLACK_OPEN_CHANNELS="C1")
    m.add(q(user="U9", ts="5.0", text="status?"), "model_unreachable")
    for n in range(4):
        d = m.load()
        d["preview"] = slack_missed._digest([e for e in d["entries"] if e["state"] == "queued"])
        m.save(d)

        async def go():
            await r.handle(q(kind="dm", channel="D1", text="send unanswered"))
            await asyncio.sleep(0.5)
        run(go())
    e = m.load()["entries"][0]
    assert e["state"] == "queued" and e["attempts"] == 3                       # asked 3 times, then no more
    run(r.handle(q(kind="dm", channel="D1", text="unanswered list")))
    assert any("gave up after 3 tries" in p["text"] for p in fs.posts)


def test_a_restart_during_a_requeued_question_puts_it_back_with_a_try_counted(tmp_path):
    r, fs, m = setup(tmp_path)
    m.add(q(ts="5.0", text="status?"), "x")
    d = m.load()
    d["entries"][0]["state"] = "requeued"
    m.save(d)
    m2 = slack_missed.Missed(r, tmp_path / "missed.json")
    e = m2.load()["entries"][0]
    assert e["state"] == "queued" and e["attempts"] == 1


def test_a_question_cut_off_by_a_restart_lands_in_the_list_with_its_text(tmp_path):
    r, fs, m = setup(tmp_path)
    r._pending = {1: {"user": "U9", "channel": "C1", "thread_ts": "7.0", "text": "what is the uptime?", "ts": "7.0", "kind": "mention"}}
    r._pending_save()
    assert oct(r.pending_file.stat().st_mode)[-3:] == "600"
    r2, fs2, m2 = setup(tmp_path)
    run(r2.recover_interrupted())
    e = m2.load()["entries"]
    assert len(e) == 1 and e[0]["text"] == "what is the uptime?" and e[0]["reason"] == "interrupted_by_restart"


def test_a_channel_never_seen_before_gets_a_starting_point_at_connect(tmp_path):
    r, fs, m = setup(tmp_path)
    snap = m.snapshot(100.0)
    assert snap["seen"] == {} and m.load()["seen"]["C1"] == "100.000000"


def test_the_same_message_from_the_live_event_and_the_history_read_is_one_question(tmp_path):
    now = time.time()
    ts = f"{now - 5:.6f}"
    r, fs, m = setup(tmp_path, history=_hist([{"user": "U1", "text": "<@UBOT> hello", "ts": ts, "client_msg_id": "CMID"}]))
    live = sr.parse_event("events_api", {"event_id": "EV1", "event": {"type": "app_mention", "user": "U1", "text": "<@UBOT> hello", "channel": "C1", "ts": ts}}, "UBOT")
    assert r._fresh_q(live)                                   # the live event is first
    m.seen("C1", f"{now - 9000:.6f}")
    handled = []

    async def h(qq):
        handled.append(qq)
    r.handle = h
    skewed = slack_missed.Missed(r, tmp_path / "missed.json", clock=lambda: now + 30)       # the box clock is ahead of Slack's
    assert run(skewed.catch_up(skewed.snapshot(now + 30))) == (0, 0) and handled == []

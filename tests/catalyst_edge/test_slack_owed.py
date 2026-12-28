"""Owed answers: preview in the owner's DM, `send` only after a preview and only from the owner's DM; never in a channel before that."""
import json
import os

import slack_owed
from test_slack_relay import q, relay, run


def entries():
    return {"entries": [
        {"id": 1, "user": "U111", "name": "Ann", "channel": "C9", "thread_ts": "10.1", "question": "which commands?", "draft": "show a\nshow b", "state": "queued"},
        {"id": 2, "user": None, "name": "Bob", "channel": "C9", "thread_ts": "11.1", "question": "transceivers?", "draft": "none installed", "state": "queued"},
    ]}


def setup(tmp_path, replies=None, post_ok=True):
    r, fs, calls = relay(None)
    r.dms = True
    r.pending_file = tmp_path / "run" / "slack-pending.json"
    ow = slack_owed.OwedAnswers(r, tmp_path / "owed.json")
    ow.save(entries())
    r.bot_id = "UBOT"
    orig = r.api

    async def api(method, token, body):
        if method == "conversations.replies":
            return replies(body) if replies else {"ok": True, "messages": [{"user": "U111", "ts": body["ts"]}]}
        if method == "chat.postMessage" and not post_ok and body["channel"] == "C9":
            fs.posts.append(body)
            return {"ok": False, "error": "boom"}
        return await orig(method, token, body)
    r.api = api
    real = slack_owed.OwedAnswers
    slack_owed.OwedAnswers = lambda relay_, path=None: real(relay_, tmp_path / "owed.json")
    return r, fs, ow, real


def dm(text):
    return q(kind="dm", channel="D1", text=text)


def test_preview_goes_to_the_dm_only_without_pings_and_send_is_refused_before_it(tmp_path):
    r, fs, ow, real = setup(tmp_path)
    try:
        run(r.handle(dm("send")))                                     # no preview yet: this is an ordinary question, nothing is sent to a channel
        assert not [p for p in fs.posts if p["channel"] == "C9"]
        fs.posts.clear()
        run(r.handle(dm("owed preview")))
        text = " ".join(p["text"] for p in fs.posts)
        assert {p["channel"] for p in fs.posts} == {"D1"} and "<@U111>" not in text and "Ann" in text and "Bob" in text and "without an @mention" in text
        assert oct(os.stat(tmp_path / "owed.json").st_mode)[-3:] == "600"
    finally:
        slack_owed.OwedAnswers = real


def test_send_posts_each_answer_in_its_own_thread_once_with_the_mention(tmp_path):
    r, fs, ow, real = setup(tmp_path)
    try:
        run(r.handle(dm("owed preview")))
        fs.posts.clear()
        run(r.handle(dm("send")))
        ch = [p for p in fs.posts if p["channel"] == "C9"]
        assert [p["thread_ts"] for p in ch] == ["10.1", "11.1"] and ch[0]["text"].startswith("<@U111> sorry this answer came late") and "<@" not in ch[1]["text"]
        assert [e["state"] for e in ow.load()["entries"]] == ["sent", "sent"]
        fs.posts.clear()
        run(r.handle(dm("send")))                                     # nothing queued any more: ordinary message, nothing goes out again
        assert not [p for p in fs.posts if p["channel"] == "C9"]
    finally:
        slack_owed.OwedAnswers = real


def test_a_failed_post_stays_queued_and_a_thread_already_answered_is_skipped(tmp_path):
    r, fs, ow, real = setup(tmp_path, post_ok=False)
    try:
        run(r.handle(dm("owed preview")))
        run(r.handle(dm("send")))
        assert [e["state"] for e in ow.load()["entries"]] == ["queued", "queued"]
    finally:
        slack_owed.OwedAnswers = real
    r, fs, ow, real = setup(tmp_path, replies=lambda b: {"ok": True, "messages": [{"user": "U111"}, {"user": "UBOT"}]} if b["ts"] == "10.1" else {"ok": True, "messages": [{"user": "U2"}]})
    try:
        run(r.handle(dm("owed preview")))
        fs.posts.clear()
        run(r.handle(dm("send")))
        assert [e["state"] for e in ow.load()["entries"]] == ["already_answered", "sent"]
        assert len([p for p in fs.posts if p["channel"] == "C9"]) == 1
    finally:
        slack_owed.OwedAnswers = real


def test_a_slack_read_that_fails_sends_nothing(tmp_path):
    r, fs, ow, real = setup(tmp_path, replies=lambda b: {"ok": False, "error": "ratelimited"})
    try:
        run(r.handle(dm("owed preview")))
        run(r.handle(dm("send")))
        assert not [p for p in fs.posts if p["channel"] == "C9"] and [e["state"] for e in ow.load()["entries"]] == ["queued", "queued"]
    finally:
        slack_owed.OwedAnswers = real


def test_a_guest_or_a_channel_message_cannot_trigger_it(tmp_path):
    r, fs, ow, real = setup(tmp_path)
    try:
        run(r.handle(q(user="U9", kind="mention", text="owed preview")))
        run(r.handle(q(kind="mention", text="owed preview")))          # the owner in a channel: only direct messages count
        assert not any("Late answers" in p["text"] for p in fs.posts)
    finally:
        slack_owed.OwedAnswers = real

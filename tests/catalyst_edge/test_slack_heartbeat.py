"""CatClaw speaks up: slots, urgent alerts, all-clear, limits, "normal here". Neutral data only; nothing here touches Slack or the switch."""
import asyncio
import json
from datetime import datetime, timezone

import slack_heartbeat as hb

OWNER, CHAN = "UOWNER", "CCHAN"


def run(c):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(c)


def facts(up=10, nbr=(3, 3), psu=(2, 2), fans=(4, 4), temp="GREEN", cpu=20):
    return {"platform": {"model": "C9300-48T", "software_version": "26.02.01"}, "interfaces": {"total": 57, "up": up},
            "routing_neighbors": {"bgp": {"up": nbr[0], "total": nbr[1]}}, "power_supplies": {"ok": psu[0], "present": psu[1]},
            "fans": {"ok": fans[0], "total": fans[1]}, "temperature_state": temp, "temperature_celsius": 28.0,
            "load": {"cpu_percent": cpu, "memory_percent": 50}, "vlans": {"count": 10}, "transceivers": {"count": 0, "with_warning": 0}}


class Relay:
    open_channels, channels, users = {CHAN}, {CHAN}, {OWNER}

    def __init__(self):
        self.posts, self.busy, self.last_error = [], 0, None

    async def post(self, channel, ts, text):
        self.posts.append({"channel": channel, "ts": ts, "text": text})
        return {"ok": True, "ts": f"{len(self.posts)}.0", "channel": channel}

    def _outstanding(self):
        return self.busy


class Audit:
    def __init__(self):
        self.rows = []

    def record(self, action, outcome, **kw):
        self.rows.append((outcome, kw.get("reason")))


def make(tmp_path, mode="dm", state=None, t0=None, **env):
    now = [t0 or datetime(2026, 7, 4, 15, 0, tzinfo=timezone.utc).timestamp()]   # 11:00 Toronto (EDT)
    cur = {"facts": facts(), "feeds": {}}
    r, a = Relay(), Audit()
    e = {"NETCLAW_EDGE_SLACK_HEARTBEAT": mode, "NETCLAW_EDGE_DATA": str(tmp_path), **env}
    h = hb.Heartbeat(r, e, lambda: (_ for _ in ()).throw(RuntimeError("x")) if cur["facts"] is None else cur["facts"], lambda: cur["feeds"], clock=lambda: now[0], audit=a)
    if state:
        h.s.update(state)
    return h, r, a, now, cur


def step(h, now, n=1, s=60):
    for _ in range(n):
        now[0] += s
        run(h.tick())


def test_off_by_default_and_the_first_read_posts_nothing_outside_a_slot(tmp_path):
    h, r, a, now, cur = make(tmp_path, mode="off")
    run(h.tick())
    assert r.posts == []
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 15, 30, tzinfo=timezone.utc).timestamp())   # 11:30: not inside a slot (10:00 or 12:00)
    run(h.tick())
    assert r.posts == []


def test_one_heartbeat_per_slot_also_after_a_restart_and_a_missed_slot_is_not_posted_late(tmp_path):
    t = datetime(2026, 7, 4, 16, 5, tzinfo=timezone.utc).timestamp()       # 12:05 Toronto, slot 12
    h, r, a, now, cur = make(tmp_path, t0=t)
    run(h.tick())
    run(h.tick())
    assert len(r.posts) == 1 and r.posts[0]["channel"] == OWNER and "CatClaw here, 12:05" in r.posts[0]["text"]
    h2 = hb.Heartbeat(r, {"NETCLAW_EDGE_SLACK_HEARTBEAT": "dm", "NETCLAW_EDGE_DATA": str(tmp_path)}, lambda: facts(), lambda: {}, clock=lambda: t + 120)   # restart
    run(h2.tick())
    assert len(r.posts) == 1
    h3, r3, *_ = make(tmp_path / "x", t0=datetime(2026, 7, 4, 16, 45, tzinfo=timezone.utc).timestamp())      # 12:45: slot 12 passed unposted
    run(h3.tick())
    assert r3.posts == []


def test_no_status_from_unreadable_data_and_waiting_questions_hold_it(tmp_path):
    t = datetime(2026, 7, 4, 16, 5, tzinfo=timezone.utc).timestamp()
    h, r, a, now, cur = make(tmp_path, t0=t)
    cur["facts"] = None
    run(h.tick())
    assert r.posts == []                                  # not "all quiet" from nothing
    h, r, a, now, cur = make(tmp_path / "q", t0=t)
    r.busy = 1
    run(h.tick())
    assert r.posts == []
    r.busy = 0
    step(h, now, 1)
    assert len(r.posts) == 1


def test_a_flap_is_not_an_alert_two_readings_in_a_row_are(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())      # 23:00 Toronto: no heartbeat
    run(h.tick())
    cur["facts"] = facts(nbr=(2, 3))
    step(h, now, 1, 301)                                 # one bad reading ...
    cur["facts"] = facts()
    step(h, now, 1, 61)                                  # ... gone at the re-check after a minute: a flap
    step(h, now, 6, 301)
    assert [p for p in r.posts if "This can't wait" in p["text"]] == []
    cur["facts"] = facts(nbr=(2, 3))
    step(h, now, 1, 301)
    step(h, now, 1, 61)                                  # the second reading follows after one minute, not five
    urgent = [p for p in r.posts if "This can't wait" in p["text"]]
    assert len(urgent) == 1 and "2 of 3 up" in urgent[0]["text"] and urgent[0]["channel"] == OWNER
    step(h, now, 5, 301)
    assert len([p for p in r.posts if "This can't wait" in p["text"]]) == 1          # one alert per problem


def test_all_clear_comes_in_the_alert_thread_after_two_good_readings(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    cur["facts"] = facts(psu=(1, 2))
    step(h, now, 2, 301)
    assert any("This can't wait" in p["text"] for p in r.posts)
    cur["facts"] = facts()
    step(h, now, 3, 301)
    clear = [p for p in r.posts if "All clear" in p["text"]]
    assert len(clear) == 1 and clear[0]["ts"] == "1.0" and "power supplies are back" in clear[0]["text"]


def test_unknown_is_not_healthy_no_false_all_clear(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    cur["facts"] = facts(nbr=(1, 3))
    step(h, now, 2, 301)
    assert any("This can't wait" in p["text"] for p in r.posts)
    f = facts()
    f.pop("routing_neighbors")                              # that part is not readable now
    cur["facts"] = f
    step(h, now, 4, 301)
    assert not any("All clear" in p["text"] for p in r.posts)
    cur["facts"] = None                                     # nothing readable at all
    step(h, now, 4, 301)
    assert not any("All clear: the routing neighbors" in p["text"] for p in r.posts)
    cur["facts"] = facts()                                  # really read and OK again
    step(h, now, 3, 301)
    assert any("All clear: the routing neighbors" in p["text"] for p in r.posts)


def test_marking_an_active_alert_normal_closes_it_silently(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    cur["facts"] = facts(psu=(1, 2))
    step(h, now, 2, 301)
    run(h.command({"channel": "D1"}, "normal here power supply: sandbox, second supply has no power feed"))
    assert h.is_normal("psu", "1/2")
    n = len(r.posts)
    step(h, now, 4, 301)
    assert not any("All clear" in p["text"] for p in r.posts[n:]) and not h.s["alerted"]
    cur["facts"] = facts()
    step(h, now, 4, 301)
    assert not any("All clear" in p["text"] for p in r.posts)


def test_a_worse_state_than_the_marked_one_is_reported_again(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    cur["facts"] = facts(psu=(1, 2))
    step(h, now, 2, 301)
    run(h.command({"channel": "D1"}, "normal here power supply: sandbox"))
    n = len(r.posts)
    cur["facts"] = facts(psu=(0, 2))
    step(h, now, 3, 301)
    assert any("This can't wait" in p["text"] and "no power supply reports OK" in p["text"] for p in r.posts[n:])


def test_the_heartbeat_shows_known_normal_here_and_never_counts_it_as_ok(tmp_path):
    t = datetime(2026, 7, 4, 16, 5, tzinfo=timezone.utc).timestamp()
    h, r, a, now, cur = make(tmp_path, t0=t, state={"normal": [{"key": "psu", "state": "1/2", "reason": "sandbox, second supply has no power feed"}]})
    cur["facts"] = facts(psu=(1, 2))
    run(h.tick())
    text = r.posts[0]["text"]
    assert "Known, normal here" in text and "sandbox, second supply has no power feed" in text and "Purring" not in text and "This can't wait" not in text


def test_baseline_rises_when_more_ports_stay_up_then_a_drop_is_noticed(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    cur["facts"] = facts(up=11)
    step(h, now, 4, 301)
    assert h.s["baseline_up"] == 11
    cur["facts"] = facts(up=10)
    step(h, now, 2, 301)
    assert any("This can't wait" in p["text"] and "a port that was up went down" in p["text"] for p in r.posts)
    assert h.s["baseline_up"] == 11                          # the old baseline stays and the alert stays open
    cur["facts"] = facts(up=9)                               # a second port drops: a new, worse state, reported on its own
    step(h, now, 2, 301)
    assert len([p for p in r.posts if "a port that was up went down" in p["text"]]) == 2
    cur["facts"] = facts(up=11)                              # everything is back
    step(h, now, 3, 301)
    assert any("All clear: the ports are back" in p["text"] for p in r.posts)


def test_a_changed_port_count_is_accepted_as_known_after_a_day_without_a_change(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    cur["facts"] = facts(up=9)
    step(h, now, 2, 301)
    assert any("a port that was up went down" in p["text"] for p in r.posts)
    step(h, now, 300, 301)                                   # about a day
    assert h.s["baseline_up"] == 9 and not h.s["alerted"]
    assert not any("All clear" in p["text"] for p in r.posts)


def test_the_limit_says_so_once_to_the_owner_and_audits_once(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp(), NETCLAW_EDGE_SLACK_ALERTS_PER_HOUR="1")
    run(h.tick())
    cur["facts"] = facts(psu=(1, 2), fans=(3, 4))
    step(h, now, 8, 301)
    assert len([p for p in r.posts if "This can't wait" in p["text"]]) == 1
    assert len([p for p in r.posts if "alert limit" in p["text"]]) == 1 and p_owner(r, "alert limit")
    assert [x for x in a.rows if x[0] == "alert_suppressed"] == [("alert_suppressed", "fans")] or len([x for x in a.rows if x[0] == "alert_suppressed"]) == 1


def p_owner(r, word):
    return all(p["channel"] == OWNER for p in r.posts if word in p["text"])


def test_the_switch_is_read_every_five_minutes_not_every_minute(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    calls = []
    h.facts_fn = lambda: (calls.append(1), facts())[1]
    run(h.tick())
    step(h, now, 4, 60)
    assert len(calls) == 1
    step(h, now, 1, 60)
    assert len(calls) == 2


def test_state_is_written_only_when_it_changes(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 3, 0, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    m1 = h.path.stat().st_mtime_ns
    import os
    os.utime(h.path, ns=(m1 - 10**9, m1 - 10**9))
    m = h.path.stat().st_mtime_ns
    step(h, now, 3, 60)
    assert h.path.stat().st_mtime_ns == m
    assert oct(h.path.stat().st_mode)[-3:] == "600"


def test_channel_mode_posts_to_the_channel_but_security_findings_only_to_the_dm(tmp_path):
    h, r, a, now, cur = make(tmp_path, mode="channel", t0=datetime(2026, 7, 4, 16, 5, tzinfo=timezone.utc).timestamp())
    assert h.target() == CHAN and h.target(security=True) == OWNER
    h2, *_ = make(tmp_path / "d", mode="dm")
    assert h2.target() == OWNER


def test_only_the_owner_dm_commands_exist_a_guest_question_cannot_set_normal_here(tmp_path):
    import slack_relay
    r, fs, calls = None, None, None
    h, rel, a, now, cur = make(tmp_path)
    cur["facts"] = facts(psu=(1, 2))
    run(h.command({"channel": "D1"}, "heartbeat now"))
    assert "Needs a look" in rel.posts[-1]["text"]
    assert h.normals() == []
    assert run(h.command({"channel": "D1"}, "how is the switch")) is False
    assert not hasattr(slack_relay, "NORMAL_HERE_TOOL")


def test_eastern_fallback_follows_daylight_saving_without_a_tz_database():
    f = hb._EasternFallback()
    summer = datetime(2026, 7, 4, 16, 0, tzinfo=timezone.utc).astimezone(f)
    winter = datetime(2026, 12, 4, 16, 0, tzinfo=timezone.utc).astimezone(f)
    assert summer.hour == 12 and winter.hour == 11


def test_pause_and_resume_and_the_tz_warning_is_told_once(tmp_path):
    t = datetime(2026, 7, 4, 16, 5, tzinfo=timezone.utc).timestamp()
    h, r, a, now, cur = make(tmp_path, t0=t)
    run(h.command({"channel": "D1"}, "pause updates"))
    run(h.tick())
    assert not any("CatClaw here" in p["text"] for p in r.posts)
    run(h.command({"channel": "D1"}, "resume updates"))
    step(h, now, 1)
    assert any("CatClaw here" in p["text"] for p in r.posts)
    h.tz_warning = "x"
    run(h.tick())
    run(h.tick())
    assert len([p for p in r.posts if p["text"] == "x"]) == 1


def test_first_post_introduces_itself_later_posts_rotate_the_quiet_line_and_model_only_on_change(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 14, 5, tzinfo=timezone.utc).timestamp())      # 10:05
    run(h.tick())
    first = r.posts[0]["text"]
    assert "This is my first regular update" in first and "C9300-48T on IOS XE 26.02.01" in first and "Nothing has changed" not in first
    assert first.startswith(":feet: *CatClaw here, 10:05.* 10 of 57 ports up, all routing neighbors up (BGP 3)")
    quiet = []
    for _ in range(5):
        now[0] += 2 * 3600
        step(h, now, 1)
        quiet.append(r.posts[-1]["text"].splitlines()[-1])
        assert "C9300-48T" not in r.posts[-1]["text"]
    assert all(quiet[i] != quiet[i + 1] for i in range(4)) and set(quiet) <= set(hb.QUIET)
    cur["facts"] = facts()
    cur["facts"]["platform"]["software_version"] = "26.03.01"
    now[0] += 2 * 3600
    step(h, now, 1)
    assert "I'm now on IOS XE 26.03.01 (it was 26.02.01)" in r.posts[-1]["text"]


def test_a_missing_neighbor_replaces_the_all_up_line_and_a_change_is_worded_plainly(tmp_path):
    h, r, a, now, cur = make(tmp_path, t0=datetime(2026, 7, 4, 14, 5, tzinfo=timezone.utc).timestamp())
    run(h.tick())
    now[0] += 2 * 3600
    cur["facts"] = facts(up=12, nbr=(2, 3))
    step(h, now, 1)
    text = r.posts[-1]["text"]
    assert "BGP 2 of 3" in text and "all routing neighbors up" not in text and "Since my last update: ports up went from 10 to 12; BGP neighbors up went from 3 to 2." in text
    assert "Needs a look: a BGP neighbor is down (2 of 3 up)." in text and "Purring" not in text


def test_the_switch_can_come_from_the_state_file_when_the_environment_has_none(tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "slack-heartbeat.json").write_text(json.dumps({"mode": "dm"}))
    h = hb.Heartbeat(Relay(), {"NETCLAW_EDGE_DATA": str(tmp_path)}, lambda: facts(), lambda: {})
    assert h.mode == "dm"
    h = hb.Heartbeat(Relay(), {"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_SLACK_HEARTBEAT": "off"}, lambda: facts(), lambda: {})
    assert h.mode == "off"           # an explicit setting in the environment wins (it is the kill switch)
    h = hb.Heartbeat(Relay(), {"NETCLAW_EDGE_DATA": str(tmp_path / "none")}, lambda: facts(), lambda: {})
    assert h.mode == "off"


def test_a_quiet_trap_listener_is_not_a_stalled_feed_but_a_quiet_syslog_feed_is():
    quiet = {"snmp-trap": {"kind": "snmp-trap", "status": "stalled"}, "syslog": {"kind": "syslog", "status": "ok"}}
    probs, _num, read = hb.conditions({"model": ["C9300-48T", "26.02.01"]}, quiet, None)
    assert "feeds" not in probs and "feeds" in read
    quiet["syslog"]["status"] = "stalled"
    probs, _num, _read = hb.conditions({"model": ["C9300-48T", "26.02.01"]}, quiet, None)
    assert probs["feeds"]["state"] == "syslog"

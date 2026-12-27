import os
import stat
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "mcp-servers/catalyst-edge-mcp"))
import events as ev  # noqa: E402


def _e(msg, sev=4, at=None, clock=None):
    e = ev.normalize_syslog(f"<{sev}>%LINK-{sev}-UPDOWN: {msg}", received_at=at or (clock() if clock else None))
    return e


def test_events_survive_a_restart_with_the_same_window_and_a_private_file(tmp_path):
    p = tmp_path / "events" / "events.jsonl"
    now = [1_000_000.0]
    clock = lambda: now[0]  # noqa: E731
    a = ev.EventStore(clock=clock, persist_path=p, start_flusher=False)
    for i in range(50):
        assert a.add(_e(f"Interface Gi1/0/{i}, changed state", at=now[0]))
    a.flush()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600 and stat.S_IMODE(p.parent.stat().st_mode) == 0o700
    before = len(a.search(limit=100))
    b = ev.EventStore(clock=clock, persist_path=p, start_flusher=False)       # "the dashboard process restarted"
    assert before == 50 and len(b.search(limit=100)) == 50


def test_expired_events_a_torn_last_line_and_junk_are_skipped(tmp_path):
    p = tmp_path / "e.jsonl"
    now = 2_000_000.0
    a = ev.EventStore(clock=lambda: now, persist_path=p, start_flusher=False)
    a.add(_e("fresh one", at=now - 60))
    a.flush()
    old = _e("older than 24 h", at=now - 90000)
    import json
    with open(p, "a") as fh:
        fh.write(json.dumps(old) + "\n" + "not json at all\n" + '{"received_at": 1, "severity"')   # torn, no newline
    b = ev.EventStore(clock=lambda: now, persist_path=p, start_flusher=False)
    msgs = [e["message"] for e in b.search(limit=10)]
    assert len(msgs) == 1 and "fresh one" in msgs[0]


def test_a_missing_or_full_disk_never_stops_collection(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    s = ev.EventStore(persist_path=blocker / "sub" / "events.jsonl", start_flusher=False)    # parent is a file: cannot be created
    assert s.add(_e("still collected", at=None)) is True
    assert s.flush() == 0 and s.persist_error and len(s.search(limit=10)) == 1


def test_the_file_is_compacted_at_its_size_cap(tmp_path):
    p = tmp_path / "e.jsonl"
    s = ev.EventStore(persist_path=p, start_flusher=False, max_file_bytes=4000)
    for i in range(200):
        s.add(_e(f"event {i} " + "x" * 40, sev=2))
        if i % 20 == 19:
            s.flush()
    assert p.stat().st_size <= 4000 + 20 * 400            # compacted back near the cap, not grown without bound
    assert os.path.exists(p) and not os.path.exists(str(p) + ".tmp")

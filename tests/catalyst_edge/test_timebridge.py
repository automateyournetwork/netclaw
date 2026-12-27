import struct, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "mcp-servers/catalyst-edge-mcp"))
import timebridge as tb

ENV = {"NETCLAW_EDGE_DATA": "/nonexistent-x"}


def client_packet(vn=4, mode=3, xmit=(3_000_000_000, 123)):
    p = bytearray(48)
    p[0] = (0 << 6) | (vn << 3) | mode
    p[40:48] = struct.pack("!II", *xmit)
    return bytes(p)


class Clocks:
    def __init__(self, mono=1000.0, wall=1_798_228_000.0):
        self.m, self.w = mono, wall

    def mono(self):
        return self.m

    def wall(self):
        return self.w

    def tick(self, s):                 # real time passes: both clocks advance
        self.m += s
        self.w += s


def bridge(c, true_at_sample, **kw):
    return tb.TimeBridge(env={**ENV, **kw.pop("env", {})}, mono=c.mono, wall=c.wall,
                         sampler=kw.pop("sampler", lambda *a, **k: (true_at_sample, c.mono())))


def served_time(b):
    r = b.reply(client_packet())
    return tb.from_ntp(*struct.unpack("!II", r[40:48]))


def test_reply_is_a_valid_sntp_server_packet_with_the_true_time_and_echoed_origin():
    r = tb.build_reply(client_packet(xmit=(111, 222)), 1_798_228_002.25, 1_798_227_940.0)
    assert len(r) == 48
    assert r[0] & 7 == 4 and (r[0] >> 3) & 7 == 4 and r[0] >> 6 == 0
    assert r[1] == tb.STRATUM and r[12:16] == b"HTTP"
    assert struct.unpack("!II", r[24:32]) == (111, 222)
    assert abs(tb.from_ntp(*struct.unpack("!II", r[40:48])) - 1_798_228_002.25) < 1e-3
    assert struct.unpack("!I", r[8:12])[0] > 0


def test_only_client_requests_get_an_answer():
    for bad in (client_packet(mode=4), client_packet(mode=1), b"short", client_packet(vn=0)):
        assert tb.build_reply(bad, 1.0, 1.0) is None


def test_never_invents_time_before_a_sample_and_goes_quiet_when_stale():
    c = Clocks()
    b = bridge(c, 1_798_228_500.0)
    assert b.reply(client_packet()) is None
    assert b.refresh() is True and b.reply(client_packet()) is not None
    c.tick(b.max_age_s + 1)
    assert b.reply(client_packet()) is None


def test_served_time_advances_with_real_time():
    c = Clocks(); b = bridge(c, 1_798_228_500.0); b.refresh()
    t0 = served_time(b); c.tick(30); t1 = served_time(b)
    assert abs((t1 - t0) - 30) < 0.01


def test_wall_clock_steps_do_not_move_the_served_time():
    """The live bug: the switch steps the very clock the bridge runs on. Serving 'wall + fixed offset' made it step back 178 s per poll,
    eight times. Served time must come from the monotonic clock and ignore wall steps."""
    c = Clocks(); b = bridge(c, 1_798_228_500.0); b.refresh()
    before = served_time(b)
    c.w -= 178.0                         # the client disciplines the clock backwards
    c.w -= 178.0
    assert abs(served_time(b) - before) < 0.01
    c.tick(10)
    assert abs(served_time(b) - (before + 10)) < 0.01


def test_failed_samples_keep_the_anchor_and_count_errors():
    c = Clocks(); calls = {"n": 0}

    def sampler(*a, **k):
        calls["n"] += 1
        if calls["n"] > 1:
            raise OSError("down")
        return 1_798_228_500.0, c.mono()
    b = bridge(c, 0, sampler=sampler)
    assert b.refresh()
    first = served_time(b)
    assert b.refresh() is False and b.errors == 1
    assert abs(served_time(b) - first) < 0.01


def test_median_of_several_sources_projected_to_one_instant():
    c = Clocks(); vals = iter([(100.0, c.mono()), (900.0, c.mono()), (200.0, c.mono())])
    b = bridge(c, 0, env={"NETCLAW_TIMEBRIDGE_SOURCES": "https://a/,https://b/,https://c/"}, sampler=lambda *a, **k: next(vals))
    b.refresh()
    assert b.anchor_true == 200.0


def test_binds_only_the_private_link_by_default():
    assert tb.TimeBridge(env={}).bind == "172.31.254.2"

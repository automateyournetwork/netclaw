"""SNMPv3 (USM authPriv) trap/inform receiver, tested with synthetic notifications built independently of the receiver."""
import hashlib, hmac, json, os, struct
import pytest
import snmpv3
from snmpv3 import (V3Receiver, load_users, SettingsError, password_to_key, localize, tlv, enc_int, enc_oid, enc_str,
                    make_engine_id, boots_counter, trap_to_event, _aes)

SENDER = bytes.fromhex("80001f8880aabbccdd0102")
OURS = make_engine_id("edge-test")
LINKDOWN = [("1.3.6.1.2.1.1.3.0", 5000, 0x43), ("1.3.6.1.6.3.1.1.4.1.0", "1.3.6.1.6.3.1.1.5.3", 0x06), ("1.3.6.1.2.1.2.2.1.1.5", 5, 0x02)]
AUTHPW, PRIVPW = "auth-secret-1", "priv-secret-1"


class Clock:
    t = 1_000_000.0
    def __call__(self): return self.t


def write_users(tmp_path, mode=0o600, **over):
    u = {"name": "netclaw", "auth_protocol": "sha256", "auth_password": AUTHPW, "priv_protocol": "aes128", "priv_password": PRIVPW}
    u.update(over)
    p = tmp_path / "snmpv3-users.json"
    p.write_text(json.dumps({"users": [u]}))
    os.chmod(p, mode)
    return p


def varbinds(vbs):
    out = b""
    for oid, val, tag in vbs:
        v = enc_oid(val) if tag == 0x06 else enc_int(val, tag)
        out += tlv(0x30, enc_oid(oid) + v)
    return out


def build(engine, user="netclaw", pdu_tag=0xA7, vbs=LINKDOWN, boots=3, etime=100, auth="sha256", authpw=AUTHPW, privpw=PRIVPW,
          flags=3, msg_id=77, rid=9, mac_len=24, salt=b"\x01" * 8, tamper_cipher=False):
    ku_a, ku_p = password_to_key(auth, authpw.encode()), password_to_key(auth, privpw.encode())
    ka, kp = localize(auth, ku_a, engine), localize(auth, ku_p, engine)[:16]
    scoped = tlv(0x30, enc_str(engine) + enc_str(b"") + tlv(pdu_tag, enc_int(rid) + enc_int(0) + enc_int(0) + tlv(0x30, varbinds(vbs))))
    cipher = _aes(kp, struct.pack(">II", boots, etime) + salt, scoped, True)
    if tamper_cipher:
        cipher = bytes([cipher[0] ^ 1]) + cipher[1:]
    ph = b"\xAA" * mac_len
    usm = tlv(0x30, enc_str(engine) + enc_int(boots) + enc_int(etime) + enc_str(user.encode()) + enc_str(ph) + enc_str(salt))
    glob = tlv(0x30, enc_int(msg_id) + enc_int(65507) + enc_str(bytes([flags])) + enc_int(3))
    msg = tlv(0x30, enc_int(3) + glob + enc_str(usm) + enc_str(cipher))
    i = msg.index(ph)
    mac = hmac.new(ka, msg[:i] + bytes(mac_len) + msg[i + mac_len:], auth).digest()[:mac_len]
    return msg[:i] + mac + msg[i + mac_len:]


@pytest.fixture
def rx(tmp_path):
    clk = Clock()
    return V3Receiver(load_users(write_users(tmp_path)), OURS, boots=1, clock=clk), clk


def test_rfc3414_key_derivation_vectors():
    eid = bytes.fromhex("000000000000000000000002")
    ku = password_to_key("sha1", b"maplesyrup")
    assert ku.hex() == "9fb5cc0381497b3793528939ff788d5d79145211"
    assert localize("sha1", ku, eid).hex() == "6695febc9288e36282235fc7151f128497b38f3f"
    ku5 = password_to_key("md5", b"maplesyrup")
    assert ku5.hex() == "9faf3283884e92834ebc9847d8edd963"
    assert localize("md5", ku5, eid).hex() == "526f5eed9fcce26f8964c2930787d82b"


def test_trap_authpriv_sha256_aes128_accepted_and_engine_id_learned(rx):
    r, _ = rx
    parsed, reply = r.handle(build(SENDER), ("10.0.0.1", 1000))
    assert reply is None and parsed["user"] == "netclaw" and parsed["engine_id"] == SENDER.hex()
    ev = trap_to_event(parsed, "10.0.0.1")
    assert ev["source_feed"] == "snmp-trap" and ev["severity"] == 3 and "linkDown" in ev["message"]
    assert ev["component"] == "ifIndex 5" and "SNMPv3 user netclaw" in ev["message"]
    assert "secret" not in json.dumps(ev)
    assert r.stats["accepted"] == 1


@pytest.mark.parametrize("auth", ["sha384", "sha512"])
def test_other_sha2_variants(tmp_path, auth):
    clk = Clock()
    r = V3Receiver(load_users(write_users(tmp_path, auth_protocol=auth)), OURS, clock=clk)
    parsed, _ = r.handle(build(SENDER, auth=auth, mac_len=snmpv3.AUTH[auth][1]), ("1.1.1.1", 1))
    assert parsed and parsed["varbinds"][1][1] == "1.3.6.1.6.3.1.1.5.3"


def test_bad_digest_wrong_password_and_tamper_rejected(rx):
    r, _ = rx
    assert r.handle(build(SENDER, authpw="wrong-password-x"), ("1.1.1.1", 1)) == (None, None)
    pkt = bytearray(build(SENDER)); pkt[-1] ^= 1
    assert r.handle(bytes(pkt), ("1.1.1.1", 1)) == (None, None)
    assert r.stats["bad_digest"] == 2 and r.stats["accepted"] == 0


def test_wrong_privacy_password_is_not_accepted(rx):
    r, _ = rx
    assert r.handle(build(SENDER, privpw="wrong-priv-pass"), ("1.1.1.1", 1)) == (None, None)
    assert r.stats["bad_payload"] == 1


def test_unknown_user_and_weak_levels_and_old_versions_dropped(rx):
    r, _ = rx
    assert r.handle(build(SENDER, user="mallory"), ("1.1.1.1", 1)) == (None, None)
    assert r.handle(build(SENDER, flags=1), ("1.1.1.1", 1)) == (None, None)      # authNoPriv
    assert r.handle(build(SENDER, flags=0), ("1.1.1.1", 1)) == (None, None)      # noAuthNoPriv
    v2c = tlv(0x30, enc_int(1) + enc_str(b"public") + tlv(0xA7, enc_int(1) + enc_int(0) + enc_int(0) + tlv(0x30, b"")))
    assert r.handle(v2c, ("1.1.1.1", 1)) == (None, None)
    assert r.stats["unknown_user"] == 1 and r.stats["dropped_level"] == 2 and r.stats["dropped_version"] == 1


def test_replay_and_stale_and_boots_regression(rx):
    r, clk = rx
    pkt = build(SENDER, boots=3, etime=1000)
    assert r.handle(pkt, ("1.1.1.1", 1))[0]
    assert r.handle(pkt, ("1.1.1.1", 1)) == (None, None) and r.stats["replayed"] == 1
    assert r.handle(build(SENDER, boots=2, etime=5000, msg_id=78), ("1.1.1.1", 1)) == (None, None)    # boots went backwards
    assert r.handle(build(SENDER, boots=3, etime=700, msg_id=79), ("1.1.1.1", 1)) == (None, None)     # >150 s behind estimate
    assert r.handle(build(SENDER, boots=3, etime=1010, msg_id=80), ("1.1.1.1", 1))[0]
    assert r.stats["stale"] == 2


def test_default_engine_clock_uses_elapsed_time_across_wall_corrections(tmp_path, monkeypatch):
    # Advancing UTC on a virtual switch must not age out the sender's engine.
    from types import SimpleNamespace

    wall, elapsed = Clock(), Clock()
    monkeypatch.setattr(snmpv3, "time", SimpleNamespace(time=wall, monotonic=elapsed))
    receiver = V3Receiver(load_users(write_users(tmp_path)), OURS)
    source = ("192.0.2.5", 162)
    assert receiver.handle(build(SENDER, etime=1000), source)[0]
    wall.t += 188
    elapsed.t += 2
    assert receiver.engine_time() == 2
    trap = build(SENDER, etime=1002, msg_id=78)
    assert receiver.handle(trap, source)[0]
    wall.t -= 3600
    assert receiver.handle(trap, source) == (None, None)
    assert receiver.stats["replayed"] == 1
    elapsed.t += snmpv3.WINDOW_S + 1
    assert receiver.handle(build(SENDER, etime=1002, msg_id=79), source) == (None, None)
    assert receiver.stats["stale"] == 1


def test_engine_id_pin(tmp_path):
    r = V3Receiver(load_users(write_users(tmp_path, engine_id=SENDER.hex())), OURS, clock=Clock())
    assert r.handle(build(SENDER), ("1.1.1.1", 1))[0]
    other = bytes.fromhex("80001f8880ffffffff01")
    assert r.handle(build(other), ("1.1.1.1", 1)) == (None, None) and r.stats["engine_mismatch"] == 1


def test_malformed_input_never_raises(rx):
    r, _ = rx
    for junk in (b"", b"\x30", b"\x30\x84\xff\xff\xff\xff", os.urandom(64), build(SENDER)[:40]):
        assert r.handle(junk, ("1.1.1.1", 1)) == (None, None)
    assert r.stats["malformed"] >= 3


def test_discovery_report_then_authenticated_inform_gets_signed_response(rx):
    r, clk = rx
    glob = tlv(0x30, enc_int(5) + enc_int(65507) + enc_str(bytes([4])) + enc_int(3))
    usm = tlv(0x30, enc_str(b"") + enc_int(0) + enc_int(0) + enc_str(b"") + enc_str(b"") + enc_str(b""))
    disc = tlv(0x30, enc_int(3) + glob + enc_str(usm) + tlv(0x30, enc_str(b"") + enc_str(b"") + tlv(0xA0, enc_int(1) + enc_int(0) + enc_int(0) + tlv(0x30, b""))))
    parsed, rep = r.handle(disc, ("10.0.0.1", 1))
    assert parsed is None and rep and OURS in rep and enc_oid(snmpv3.OID_UNKNOWN_ENGINE) in rep and r.stats["discovery"] == 1
    clk.t += 20
    inform = build(OURS, pdu_tag=0xA6, boots=1, etime=r.engine_time(), msg_id=500, rid=1234)
    parsed, resp = r.handle(inform, ("10.0.0.1", 1))
    assert parsed and resp and r.stats["informs_acked"] == 1
    # verify the response: authentic, ours, decryptable, Response-PDU with the same request id and varbinds
    ku_a = password_to_key("sha256", AUTHPW.encode()); ka = localize("sha256", ku_a, OURS)
    kp = localize("sha256", password_to_key("sha256", PRIVPW.encode()), OURS)[:16]
    i = resp.index(resp[resp.index(b"\x04\x18") + 2: resp.index(b"\x04\x18") + 26])   # the 24-byte digest
    mac = resp[i:i + 24]
    assert hmac.new(ka, resp[:i] + bytes(24) + resp[i + 24:], "sha256").digest()[:24] == mac
    salt_at = resp.index(b"\x04\x08", i + 24) + 2
    salt = resp[salt_at:salt_at + 8]
    cipher_at = resp.index(b"\x04", salt_at + 8)
    ln = resp[cipher_at + 1]
    cipher = resp[cipher_at + 2: cipher_at + 2 + ln] if ln < 0x80 else resp[cipher_at + 3 + (ln & 0x7F) - 1:]
    plain = _aes(kp, struct.pack(">II", 1, r.engine_time()) + salt, cipher, False)
    assert b"\xa2" in plain and enc_int(1234) in plain and enc_oid("1.3.6.1.6.3.1.1.4.1.0") in plain


def test_inform_with_someone_elses_engine_is_not_acked(rx):
    r, _ = rx
    assert r.handle(build(SENDER, pdu_tag=0xA6), ("1.1.1.1", 1)) == (None, None)   # informs belong to the receiver's engine
    assert r.handle(build(OURS, pdu_tag=0xA7, boots=1, etime=0), ("1.1.1.1", 1)) == (None, None)   # a trap claiming our engine


def test_users_file_must_be_private_and_strong(tmp_path):
    with pytest.raises(SettingsError):
        load_users(tmp_path / "missing.json")
    with pytest.raises(SettingsError, match="chmod 600"):
        load_users(write_users(tmp_path, mode=0o644))
    with pytest.raises(SettingsError, match="at least 8"):
        load_users(write_users(tmp_path, auth_password="short"))
    for bad in ({"auth_protocol": "md5"}, {"auth_protocol": "sha1"}, {"priv_protocol": "des"}):
        with pytest.raises(SettingsError):
            load_users(write_users(tmp_path, **bad))
    err = None
    try:
        load_users(write_users(tmp_path, auth_password="short"))
    except SettingsError as e:
        err = str(e)
    assert AUTHPW not in err and "short" not in err


def test_boots_counter_persists_and_increments(tmp_path):
    p = tmp_path / "snmpv3-engine.json"
    assert [boots_counter(p), boots_counter(p), boots_counter(p)] == [1, 2, 3]
    assert oct(p.stat().st_mode & 0o777) == "0o600"


def test_udp_listener_round_trip(tmp_path):
    import asyncio, socket
    got = []

    async def go():
        r = V3Receiver(load_users(write_users(tmp_path)), OURS, clock=Clock())
        tr = await snmpv3.start_v3(r, lambda p, a: got.append(p), "127.0.0.1", 0)
        port = tr.get_extra_info("sockname")[1]
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.sendto(b"garbage", ("127.0.0.1", port)); s.sendto(build(SENDER), ("127.0.0.1", port))
        for _ in range(50):
            if got: break
            await asyncio.sleep(0.02)
        tr.close(); s.close()
    asyncio.run(go())
    assert len(got) == 1 and got[0]["user"] == "netclaw"

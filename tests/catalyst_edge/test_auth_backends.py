"""TACACS+ (RFC 8907) and RADIUS (RFC 2865/3579) sign-in backends against in-process fake servers."""
import hashlib, hmac, json, socket, struct, threading
import pytest
from auth import AuthError, DeviceAuthenticator, RateLimiter, SessionStore
import auth_backends as ab
from auth_backends import TacacsChecker, RadiusChecker, make_checker

KEY = b"tac-shared-secret"
USERS = {"alice": ("pw-alice", 15), "bob": ("pw-bob", 7), "carol": ("pw-carol", None)}   # carol: authorized, no priv-lvl attr


# ------------------------------------------------------------------ fake TACACS+ server (pad written independently)
def pad_xor(body, sid, key, ver, seq):
    out, prev = b"", b""
    while len(out) < len(body):
        prev = hashlib.md5(struct.pack(">I", sid) + key + bytes([ver, seq]) + prev).digest()
        out += prev
    return bytes(x ^ y for x, y in zip(body, out))


class FakeTacacs(threading.Thread):
    def __init__(self, key=KEY, mode="ascii", deny_author=False, unencrypted_reply=False, silent=False, bad_seq=False):
        super().__init__(daemon=True)
        self.key, self.mode, self.deny_author, self.unenc, self.silent, self.bad_seq = key, mode, deny_author, unencrypted_reply, silent, bad_seq
        self.sock = socket.socket(); self.sock.bind(("127.0.0.1", 0)); self.sock.listen(8)
        self.port = self.sock.getsockname()[1]
        self.seen_plain = []            # decrypted request bodies, to prove the password never travels in clear
        self.wire = []
        self.authed = set()
        self.start()

    def run(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def rd(self, c):
        h = b""
        while len(h) < 12:
            d = c.recv(12 - len(h))
            if not d: raise ConnectionError
            h += d
        ver, typ, seq, flags, sid, ln = struct.unpack(">BBBBII", h)
        b = b""
        while len(b) < ln:
            b += c.recv(ln - len(b))
        self.wire.append(h + b)
        return ver, typ, seq, sid, pad_xor(b, sid, self.key, ver, seq)

    def send(self, c, ver, typ, seq, sid, body):
        if self.bad_seq: seq += 2
        enc = body if self.unenc else pad_xor(body, sid, self.key, ver, seq)
        c.sendall(struct.pack(">BBBBII", ver, typ, seq, 1 if self.unenc else 0, sid, len(body)) + enc)

    def serve(self, c):
        try:
            if self.silent:
                c.recv(1); return
            ver, typ, seq, sid, body = self.rd(c)
            self.seen_plain.append(body)
            if typ == 1:
                action, priv, atype, svc, ul, pl, rl, dl = body[:8]
                user = body[8:8 + ul].decode(); data = body[8 + ul + pl + rl:8 + ul + pl + rl + dl]
                if atype == 2:                                     # PAP
                    ok = USERS.get(user, ("", 0))[0].encode() == data and user in USERS
                else:                                              # ASCII: ask for the password
                    self.send(c, ver, 1, seq + 1, sid, struct.pack(">BBHH", 5, 1, 0, 0))
                    v2, t2, s2, sid2, b2 = self.rd(c)
                    self.seen_plain.append(b2)
                    ml, dl2, _f = struct.unpack(">HHB", b2[:5])
                    ok = user in USERS and USERS[user][0].encode() == b2[5:5 + ml]
                    seq = s2
                if ok: self.authed.add(user)
                self.send(c, ver, 1, seq + 1, sid, struct.pack(">BBHH", 1 if ok else 2, 0, 0, 0))
            elif typ == 2:
                method, priv, atype, svc, ul, pl, rl, argc = body[:8]
                lens = list(body[8:8 + argc]); off = 8 + argc
                user = body[off:off + ul].decode(); off += ul + pl + rl
                args = []
                for n in lens:
                    args.append(body[off:off + n].decode()); off += n
                assert "service=shell" in args
                if self.deny_author or user not in self.authed or user not in USERS:
                    self.send(c, ver, 2, seq + 1, sid, struct.pack(">BBHH", 0x10, 0, 0, 0))
                else:
                    lvl = USERS[user][1]
                    av = [f"priv-lvl={lvl}".encode()] if lvl is not None else []
                    self.send(c, ver, 2, seq + 1, sid, struct.pack(">BBHH", 1, len(av), 0, 0) + bytes(len(a) for a in av) + b"".join(av))
        except (ConnectionError, OSError, UnicodeDecodeError, struct.error):   # a wrong key yields garbage; a real server just drops it
            pass
        finally:
            c.close()


@pytest.fixture
def tac():
    s = FakeTacacs()
    yield s
    s.sock.close()


def tchecker(srv, **kw):
    return TacacsChecker([("127.0.0.1", srv.port)], KEY, timeout=1.0, retries=0, **kw)


def test_tacacs_pad_matches_independent_implementation():
    body = bytes(range(70))
    assert ab.tacacs_crypt(body, 0xDEADBEEF, KEY, 0xC0, 3) == pad_xor(body, 0xDEADBEEF, KEY, 0xC0, 3)
    assert ab.tacacs_crypt(ab.tacacs_crypt(body, 1, KEY, 0xC0, 1), 1, KEY, 0xC0, 1) == body


@pytest.mark.parametrize("pap", [False, True])
def test_tacacs_login_and_privilege_mapping(tac, pap):
    tac.mode = "pap" if pap else "ascii"
    chk = tchecker(tac, use_pap=pap)
    assert chk("alice", "pw-alice") == 15
    assert chk("bob", "pw-bob") == 7
    assert chk("carol", "pw-carol") == 1                    # authorized without priv-lvl: read-only, never approver
    assert chk("alice", "wrong") is None
    assert chk("mallory", "x") is None


def test_tacacs_password_is_not_on_the_wire_in_clear(tac):
    tchecker(tac)("alice", "pw-alice")
    assert tac.wire and not any(b"pw-alice" in w for w in tac.wire)
    assert any(b"pw-alice" in b for b in tac.seen_plain)    # but the server can recover it with the shared key


def test_tacacs_role_mapping_through_authenticator(tac, tmp_path):
    from audit import Audit
    a = DeviceAuthenticator(tchecker(tac), SessionStore(), RateLimiter(), Audit(tmp_path))
    _, who = a.login("alice", "pw-alice", "1.1.1.1")
    assert who["role"] == "approver"
    _, who = a.login("bob", "pw-bob", "1.1.1.1")
    assert who["role"] == "read-only"
    with pytest.raises(AuthError) as e:
        a.login("alice", "nope", "1.1.1.1")
    assert e.value.code == "denied"
    log = open(tmp_path / "audit.jsonl").read()
    assert "pw-alice" not in log and "pw-bob" not in log and "tac-shared-secret" not in log


def test_tacacs_authorization_denied_means_no_login(tac):
    tac.deny_author = True
    assert tchecker(tac)("alice", "pw-alice") is None


def test_tacacs_fail_closed_cases(tac):
    # wrong shared key: garbage header/body -> treated as unreachable, never a login
    bad = TacacsChecker([("127.0.0.1", tac.port)], b"other-key", timeout=1.0, retries=0)
    with pytest.raises(AuthError) as e:
        bad("alice", "pw-alice")
    assert e.value.code == "device_unreachable"
    for kw in ({"unencrypted_reply": True}, {"bad_seq": True}, {"silent": True}):
        s = FakeTacacs(**kw)
        try:
            with pytest.raises(AuthError) as e:
                tchecker(s)("alice", "pw-alice")
            assert e.value.code == "device_unreachable"
        finally:
            s.sock.close()
    dead = socket.socket(); dead.bind(("127.0.0.1", 0)); port = dead.getsockname()[1]; dead.close()
    with pytest.raises(AuthError):
        TacacsChecker([("127.0.0.1", port)], KEY, timeout=0.3, retries=0)("alice", "pw-alice")


def test_tacacs_fails_over_to_second_server(tac):
    dead = socket.socket(); dead.bind(("127.0.0.1", 0)); port = dead.getsockname()[1]; dead.close()
    chk = TacacsChecker([("127.0.0.1", port), ("127.0.0.1", tac.port)], KEY, timeout=0.5, retries=0)
    assert chk("alice", "pw-alice") == 15


def test_tacacs_requires_a_secret_and_clean_credentials(tac):
    with pytest.raises(AuthError):
        TacacsChecker([("h", 49)], b"")
    chk = tchecker(tac)
    assert chk("", "x") is None and chk("alice", "") is None and chk("al\nice", "pw") is None and chk("a" * 200, "pw") is None


# ------------------------------------------------------------------ fake RADIUS server
RSECRET = b"radius-shared-secret"


class FakeRadius(threading.Thread):
    def __init__(self, secret=RSECRET, vsa=True, reply_secret=None, silent=False, challenge=False, bad_ma=False, no_ma=False):
        super().__init__(daemon=True)
        self.secret, self.vsa, self.rsecret = secret, vsa, reply_secret or secret
        self.silent, self.challenge, self.bad_ma, self.no_ma = silent, challenge, bad_ma, no_ma
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]; self.requests = []
        self.start()

    def run(self):
        while True:
            try:
                data, addr = self.sock.recvfrom(4096)
            except OSError:
                return
            self.requests.append(data)
            if self.silent:
                continue
            code, rid, ln = struct.unpack(">BBH", data[:4]); ra = data[4:20]
            attrs, i = {}, 20
            while i < ln:
                attrs[data[i]] = data[i + 2:i + data[i + 1]]; i += data[i + 1]
            # independent RFC 2865 5.2 decode
            hid, prev, pw = attrs[2], ra, b""
            for k in range(0, len(hid), 16):
                pad = hashlib.md5(self.secret + prev).digest()
                pw += bytes(x ^ y for x, y in zip(hid[k:k + 16], pad)); prev = hid[k:k + 16]
            pw = pw.rstrip(b"\x00"); user = attrs[1].decode()
            # request Message-Authenticator must verify
            ma_at = data.index(bytes([80, 18]) + attrs[80], 20) + 2
            assert hmac.compare_digest(hmac.new(self.secret, data[:ma_at] + bytes(16) + data[ma_at + 16:], hashlib.md5).digest(), attrs[80])
            u = USERS.get(user)
            ok = bool(u) and u[0].encode() == pw
            rattrs = b""
            if ok and u[1] is not None:
                if self.vsa:
                    s = f"shell:priv-lvl={u[1]}".encode()
                    rattrs += bytes([26, 2 + 6 + len(s)]) + struct.pack(">I", 9) + bytes([1, 2 + len(s)]) + s
                elif u[1] == 15:
                    rattrs += bytes([6, 6]) + struct.pack(">I", 6)
            rcode = 11 if self.challenge else (2 if ok else 3)
            ma = b""
            if not self.no_ma:
                ma = bytes([80, 18]) + bytes(16)
            body = rattrs + ma
            pkt = struct.pack(">BBH", rcode, rid, 20 + len(body)) + ra + body
            if ma:
                mac = hmac.new(self.rsecret, pkt, hashlib.md5).digest()
                if self.bad_ma: mac = bytes(16)
                j = pkt.index(bytes([80, 18]) + bytes(16)) + 2
                pkt = pkt[:j] + mac + pkt[j + 16:]
            resp = hashlib.md5(pkt[:4] + ra + pkt[20:] + self.rsecret).digest()
            self.sock.sendto(pkt[:4] + resp + pkt[20:], addr)


@pytest.fixture
def rad():
    s = FakeRadius(); yield s; s.sock.close()


def rchecker(srv, **kw):
    return RadiusChecker([("127.0.0.1", srv.port)], RSECRET, timeout=0.6, retries=0, **kw)


def test_radius_login_privilege_from_cisco_avpair(rad):
    chk = rchecker(rad)
    assert chk("alice", "pw-alice") == 15 and chk("bob", "pw-bob") == 7 and chk("carol", "pw-carol") == 1
    assert chk("alice", "wrong") is None and chk("mallory", "pw") is None
    assert not any(b"pw-alice" in r for r in rad.requests)


def test_radius_privilege_from_service_type_administrative():
    s = FakeRadius(vsa=False)
    try:
        chk = rchecker(s)
        assert chk("alice", "pw-alice") == 15 and chk("bob", "pw-bob") == 1
    finally:
        s.sock.close()


def test_radius_long_password_hiding_roundtrip():
    ra = bytes(range(16)); pw = b"x" * 40
    hidden = ab.radius_hide(pw, RSECRET, ra)
    assert len(hidden) == 48
    prev, out = ra, b""
    for k in range(0, 48, 16):
        out += bytes(a ^ b for a, b in zip(hidden[k:k + 16], hashlib.md5(RSECRET + prev).digest())); prev = hidden[k:k + 16]
    assert out.rstrip(b"\0") == pw


@pytest.mark.parametrize("kw", [{"reply_secret": b"another-secret"}, {"bad_ma": True}, {"silent": True}, {"challenge": True}])
def test_radius_fail_closed(kw):
    s = FakeRadius(**kw)
    try:
        chk = rchecker(s)
        if "challenge" in kw:
            assert chk("alice", "pw-alice") is None                    # unsupported => deny, never grant
        else:
            with pytest.raises(AuthError) as e:                          # forged/unauthentic or no reply => unreachable, never grant
                chk("alice", "pw-alice")
            assert e.value.code == "device_unreachable"
    finally:
        s.sock.close()


def test_radius_failover_and_empty_inputs(rad):
    dead = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); dead.bind(("127.0.0.1", 0)); p = dead.getsockname()[1]
    try:
        chk = RadiusChecker([("127.0.0.1", p), ("127.0.0.1", rad.port)], RSECRET, timeout=0.3, retries=0)
        assert chk("alice", "pw-alice") == 15
    finally:
        dead.close()
    assert chk("", "x") is None and chk("alice", "") is None
    with pytest.raises(AuthError):
        RadiusChecker([("h", 1812)], b"")


# ------------------------------------------------------------------ selection / configuration
def test_make_checker_selection_and_fail_closed_config(tmp_path):
    sentinel = object()
    assert make_checker({}, "h", lambda: sentinel) is sentinel
    assert make_checker({"NETCLAW_EDGE_AUTH": "local"}, "h", lambda: sentinel) is sentinel
    t = make_checker({"NETCLAW_EDGE_AUTH": "tacacs", "NETCLAW_EDGE_TACACS_SERVERS": "10.1.1.1:4949 10.1.1.2", "NETCLAW_EDGE_TACACS_SECRET": "s3cret"}, "h", None)
    assert isinstance(t, TacacsChecker) and t.servers == [("10.1.1.1", 4949), ("10.1.1.2", 49)]
    r = make_checker({"NETCLAW_EDGE_AUTH": "RADIUS", "NETCLAW_EDGE_RADIUS_SERVERS": "10.1.1.3", "NETCLAW_EDGE_RADIUS_SECRET": "s3cret"}, "h", None)
    assert isinstance(r, RadiusChecker) and r.servers == [("10.1.1.3", 1812)]
    for env in ({"NETCLAW_EDGE_AUTH": "ldap"}, {"NETCLAW_EDGE_AUTH": "tacacs"}, {"NETCLAW_EDGE_AUTH": "radius"},
                {"NETCLAW_EDGE_AUTH": "tacacs", "NETCLAW_EDGE_TACACS_SERVERS": "x"},
                {"NETCLAW_EDGE_AUTH": "radius", "NETCLAW_EDGE_RADIUS_SERVERS": "x"}):
        with pytest.raises(AuthError) as e:
            make_checker(env, "h", None)
        assert e.value.code == "misconfigured"


def test_secret_file_must_be_private(tmp_path):
    f = tmp_path / "tac.key"; f.write_text("filesecret\n")
    import os
    os.chmod(f, 0o644)
    env = {"NETCLAW_EDGE_AUTH": "tacacs", "NETCLAW_EDGE_TACACS_SERVERS": "h", "NETCLAW_EDGE_TACACS_SECRET_FILE": str(f)}
    with pytest.raises(AuthError):
        make_checker(env, "h", None)
    os.chmod(f, 0o600)
    assert make_checker(env, "h", None).key == b"filesecret"


def test_runtime_wires_the_selected_backend(tmp_path):
    from runtime import Runtime
    rt = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_AUTH": "tacacs", "NETCLAW_EDGE_TACACS_SERVERS": "127.0.0.1:1",
                  "NETCLAW_EDGE_TACACS_SECRET": "k"})
    assert isinstance(rt.auth.check, TacacsChecker)
    with pytest.raises(AuthError):
        Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_AUTH": "bogus"})

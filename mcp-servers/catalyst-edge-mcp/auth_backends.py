"""Pluggable dashboard sign-in backends: NETCLAW_EDGE_AUTH = local | tacacs | radius.

A backend is a *checker*: ``checker(username, password) -> privilege level (int) | None`` (None = bad credentials). It is
what ``DeviceAuthenticator`` already takes, so rate limiting, role mapping (privilege 15 = approver, 1-14 = read-only,
0 = refused), sessions and audit are unchanged.

* ``local``  - log in to the switch itself over SSH (the switch's own AAA decides; works with local, TACACS+ or RADIUS on the box).
* ``tacacs`` - TACACS+ per RFC 8907 straight from the app: authentication, then authorization for ``priv-lvl``.
* ``radius`` - RADIUS per RFC 2865 (Message-Authenticator per RFC 3579): Access-Request, privilege from Cisco-AVPair
  ``shell:priv-lvl=N`` or Service-Type.

Fail closed: any timeout, unreachable server, malformed/unauthenticated reply, bad response authenticator, missing secret or
unexpected status denies the login (an unreachable server raises ``AuthError('device_unreachable')``; nothing is ever
granted by default). Passwords and shared secrets are never logged and never placed in exception text.

Weakness worth knowing: TACACS+ body obfuscation is an MD5 pad, and the RADIUS User-Password hiding is MD5 too. Neither is
strong encryption. Keep both on a private management network (or tunnel them); see docs/EDGE-HARDENING.md.
"""
from __future__ import annotations
import hashlib, hmac, os, secrets, socket, struct, time
from pathlib import Path

from auth import AuthError

_UNREACHABLE = ("device_unreachable", "The authentication server is unreachable; sign-in is unavailable.")


def _clean_credentials(username, password):
    """Reject what cannot be a real login before it reaches a protocol encoder (also avoids empty-password binds)."""
    if not isinstance(username, str) or not isinstance(password, str):
        return False
    if not username or not password or len(username) > 128 or len(password) > 128:
        return False
    return not any(ord(c) < 32 or ord(c) == 127 for c in username + password)


def _read_secret(env, name):
    """Shared secret from NAME (env) or NAME_FILE (a path; must not be group/world readable). Never logged."""
    v = env.get(name)
    if v:
        return v.encode()
    f = env.get(name + "_FILE")
    if f:
        p = Path(f)
        if os.name == "posix" and p.stat().st_mode & 0o077:
            raise AuthError("misconfigured", "Authentication secret file must be private (chmod 600).")
        return p.read_text().strip().encode()
    return b""


def _servers(spec, default_port):
    out = []
    for item in spec.replace(",", " ").split():
        host, _, port = item.partition(":")
        out.append((host, int(port) if port.isdigit() else default_port))
    return out


# =============================================================== TACACS+ (RFC 8907)
TAC_AUTHEN, TAC_AUTHOR = 1, 2
VER_DEFAULT, VER_ONE = 0xC0, 0xC1
FLAG_UNENCRYPTED = 0x01
AUTHEN_LOGIN, AUTHEN_TYPE_ASCII, AUTHEN_TYPE_PAP, SVC_LOGIN = 1, 1, 2, 1
ST_PASS, ST_FAIL, ST_GETDATA, ST_GETUSER, ST_GETPASS, ST_RESTART, ST_ERROR = 1, 2, 3, 4, 5, 6, 7
AUTHOR_PASS_ADD, AUTHOR_PASS_REPL = 1, 2
_HDR = struct.Struct(">BBBBII")


def tacacs_crypt(body: bytes, session_id: int, key: bytes, version: int, seq: int) -> bytes:
    """RFC 8907 4.6: XOR with a pseudo-random pad MD5(session_id || key || version || seq_no [|| previous pad])."""
    out, prev = bytearray(), b""
    prefix = struct.pack(">I", session_id) + key + bytes([version, seq])
    while len(out) < len(body):
        prev = hashlib.md5(prefix + prev).digest()
        out += prev
    return bytes(a ^ b for a, b in zip(body, out))


def tacacs_packet(ptype, seq, session_id, key, body, version=VER_DEFAULT) -> bytes:
    return _HDR.pack(version, ptype, seq, 0, session_id, len(body)) + tacacs_crypt(body, session_id, key, version, seq)


def _tac_authen_start(user, rem_addr, port, authen_type, data):
    u, p, r = user.encode(), port.encode(), rem_addr.encode()
    return struct.pack(">BBBBBBBB", AUTHEN_LOGIN, 1, authen_type, SVC_LOGIN, len(u), len(p), len(r), len(data)) + u + p + r + data


def _tac_authen_continue(msg: bytes):
    return struct.pack(">HHB", len(msg), 0, 0) + msg


def _tac_author_request(user, rem_addr, port, authen_type, args):
    u, p, r = user.encode(), port.encode(), rem_addr.encode()
    a = [x.encode() for x in args]
    return (struct.pack(">BBBBBBBB", 6, 1, authen_type, SVC_LOGIN, len(u), len(p), len(r), len(a))
            + bytes(len(x) for x in a) + u + p + r + b"".join(a))


class TacacsChecker:
    def __init__(self, servers, secret: bytes, timeout=3.0, retries=1, port_name="netclaw-edge", rem_addr="127.0.0.1",
                 use_pap=False, connect=None, rand=secrets.randbits):
        if not secret:
            raise AuthError("misconfigured", "TACACS+ shared secret is not configured; refusing to run unencrypted.")
        self.servers, self.key, self.timeout, self.retries = servers, secret, timeout, retries
        self.port_name, self.rem_addr, self.pap = port_name, rem_addr, use_pap
        self._connect = connect or (lambda host, port, t: socket.create_connection((host, port), timeout=t))
        self._rand = rand

    # -- transport
    def _read_pkt(self, sock, session_id, expect_type, expect_seq):
        hdr = self._recv(sock, _HDR.size)
        ver, ptype, seq, flags, sid, ln = _HDR.unpack(hdr)
        if (ver >> 4) != 0xC or ptype != expect_type or seq != expect_seq or sid != session_id or flags & FLAG_UNENCRYPTED:
            raise ValueError("bad header")                        # an unencrypted or mismatched reply is never trusted
        if ln > 4096:
            raise ValueError("too long")
        return tacacs_crypt(self._recv(sock, ln), session_id, self.key, ver, seq)

    @staticmethod
    def _recv(sock, n):
        buf = b""
        while len(buf) < n:
            chunk = sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("closed")
            buf += chunk
        return buf

    def _session(self, host, port, user, password):
        """One connection (no single-connect): authenticate, then authorize. -> privilege | None."""
        sock = self._connect(host, port, self.timeout)
        try:
            sock.settimeout(self.timeout)
            sid = self._rand(32) or 1
            atype = AUTHEN_TYPE_PAP if self.pap else AUTHEN_TYPE_ASCII
            if self.pap:
                body = _tac_authen_start(user, self.rem_addr, self.port_name, atype, password.encode())
            else:
                body = _tac_authen_start(user, self.rem_addr, self.port_name, atype, b"")
            sock.sendall(tacacs_packet(TAC_AUTHEN, 1, sid, self.key, body, VER_ONE if self.pap else VER_DEFAULT))
            seq = 1
            for _ in range(4):                                   # a few GETUSER/GETPASS rounds at most
                reply = self._read_pkt(sock, sid, TAC_AUTHEN, seq + 1)
                seq += 1
                status = reply[0]
                if status == ST_PASS:
                    break
                if status in (ST_GETPASS, ST_GETUSER) and not self.pap:
                    msg = password.encode() if status == ST_GETPASS else user.encode()
                    seq += 1
                    sock.sendall(tacacs_packet(TAC_AUTHEN, seq, sid, self.key, _tac_authen_continue(msg)))
                    continue
                return None                                       # FAIL, RESTART, ERROR, FOLLOW, GETDATA ... all deny
            else:
                return None
        finally:
            try:
                sock.close()
            except OSError:
                pass
        # authorization on a fresh connection (RFC 8907 allows it; avoids relying on single-connect support)
        return self._authorize(host, port, user, atype)

    def _authorize(self, host, port, user, atype):
        sock = self._connect(host, port, self.timeout)
        try:
            sock.settimeout(self.timeout)
            sid = self._rand(32) or 1
            body = _tac_author_request(user, self.rem_addr, self.port_name, atype, ["service=shell", "cmd*"])
            sock.sendall(tacacs_packet(TAC_AUTHOR, 1, sid, self.key, body))
            r = self._read_pkt(sock, sid, TAC_AUTHOR, 2)
            status, argc, mlen, dlen = struct.unpack(">BBHH", r[:6])
            if status not in (AUTHOR_PASS_ADD, AUTHOR_PASS_REPL):
                return None                                       # authenticated but not authorized: deny
            lens = list(r[6:6 + argc])
            off = 6 + argc + mlen + dlen
            for ln in lens:
                arg = r[off:off + ln].decode(errors="replace"); off += ln
                k, _, v = arg.replace("*", "=", 1).partition("=")
                if k.strip().lower() == "priv-lvl" and v.strip().isdigit():
                    return max(0, min(15, int(v)))
            return 1                                              # authorized with no privilege attribute: read-only
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def __call__(self, username, password):
        if not _clean_credentials(username, password):
            return None
        for _ in range(1 + self.retries):
            for host, port in self.servers:
                try:
                    return self._session(host, port, username, password)
                except (OSError, ValueError, ConnectionError, struct.error, IndexError):
                    continue                                       # try the next server; never a default grant
        raise AuthError(*_UNREACHABLE)


# =============================================================== RADIUS (RFC 2865 / 3579)
ACCESS_REQUEST, ACCESS_ACCEPT, ACCESS_REJECT = 1, 2, 3
A_USER, A_PASS, A_NAS_IP, A_SERVICE, A_VSA, A_NAS_ID, A_NAS_PORT_TYPE, A_MSGAUTH = 1, 2, 4, 6, 26, 32, 61, 80
SERVICE_ADMIN = 6


def radius_hide(password: bytes, secret: bytes, authenticator: bytes) -> bytes:
    """RFC 2865 5.2: pad to 16, then b_i = p_i XOR MD5(secret + c_{i-1}); c_0 is the Request Authenticator."""
    pw = password + bytes(-len(password) % 16)
    out, prev = b"", authenticator
    for i in range(0, len(pw), 16):
        pad = hashlib.md5(secret + prev).digest()
        prev = bytes(a ^ b for a, b in zip(pw[i:i + 16], pad))
        out += prev
    return out


def _attr(t, v):
    return bytes([t, len(v) + 2]) + v


def radius_request(user, password, secret, rid, ra, nas_id="netclaw-edge", nas_ip=None):
    attrs = _attr(A_USER, user.encode()) + _attr(A_PASS, radius_hide(password.encode(), secret, ra)) + _attr(A_NAS_ID, nas_id.encode())
    if nas_ip:
        attrs += _attr(A_NAS_IP, socket.inet_aton(nas_ip))
    attrs += _attr(A_NAS_PORT_TYPE, struct.pack(">I", 5))      # Virtual
    # Message-Authenticator (RFC 3579): HMAC-MD5 over the packet with the field zeroed; defends against forged/blast-RADIUS replies
    ma_at = len(attrs)
    attrs += _attr(A_MSGAUTH, bytes(16))
    pkt = struct.pack(">BBH", ACCESS_REQUEST, rid, 20 + len(attrs)) + ra + attrs
    mac = hmac.new(secret, pkt, hashlib.md5).digest()
    return pkt[:20 + ma_at + 2] + mac + pkt[20 + ma_at + 18:]


def radius_parse_attrs(b):
    out, i = [], 0
    while i < len(b):
        if i + 2 > len(b) or b[i + 1] < 2 or i + b[i + 1] > len(b):
            raise ValueError("bad attribute")
        out.append((b[i], b[i + 2:i + b[i + 1]])); i += b[i + 1]
    return out


class RadiusChecker:
    def __init__(self, servers, secret: bytes, timeout=3.0, retries=2, nas_id="netclaw-edge", nas_ip=None, sock_factory=None,
                 rand=os.urandom):
        if not secret:
            raise AuthError("misconfigured", "RADIUS shared secret is not configured.")
        self.servers, self.secret, self.timeout, self.retries = servers, secret, timeout, retries
        self.nas_id, self.nas_ip, self._rand = nas_id, nas_ip, rand
        self._sock = sock_factory or (lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM))

    def _exchange(self, host, port, user, password):
        rid, ra = self._rand(1)[0], self._rand(16)
        req = radius_request(user, password, self.secret, rid, ra, self.nas_id, self.nas_ip)
        s = self._sock()
        try:
            s.settimeout(self.timeout)
            s.sendto(req, (host, port))
            end = time.monotonic() + self.timeout
            while True:
                s.settimeout(max(0.01, end - time.monotonic()))
                data, addr = s.recvfrom(4096)
                v = self._verify(data, rid, ra)
                if v is not None:
                    return v
                if time.monotonic() > end:
                    raise socket.timeout()
        finally:
            s.close()

    def _verify(self, data, rid, ra):
        """-> reply attributes list + code, or None to ignore a packet that is not a valid answer to our request."""
        if len(data) < 20:
            return None
        code, pid, ln = struct.unpack(">BBH", data[:4])
        if pid != rid or ln > len(data) or ln < 20:
            return None
        data = data[:ln]
        want = hashlib.md5(data[:4] + ra + data[20:] + self.secret).digest()      # Response Authenticator (RFC 2865 3)
        if not hmac.compare_digest(want, data[4:20]):
            return None
        try:
            attrs = radius_parse_attrs(data[20:])
        except ValueError:
            return None
        for t, v in attrs:
            if t == A_MSGAUTH:                                                      # present in a reply: it must verify
                at = data.index(bytes([A_MSGAUTH, 18]) + v, 20) + 2
                zero = data[:4] + ra + data[20:at] + bytes(16) + data[at + 16:]
                if not hmac.compare_digest(hmac.new(self.secret, zero, hashlib.md5).digest(), v):
                    return None
        return code, attrs

    @staticmethod
    def privilege(attrs) -> int:
        for t, v in attrs:
            if t == A_VSA and len(v) > 6 and struct.unpack(">I", v[:4])[0] == 9 and v[4] == 1:
                text = v[6:4 + v[5]].decode(errors="replace")
                if text.lower().startswith("shell:priv-lvl="):
                    n = text.split("=", 1)[1].strip()
                    if n.isdigit():
                        return max(0, min(15, int(n)))
        for t, v in attrs:
            if t == A_SERVICE and len(v) == 4 and struct.unpack(">I", v)[0] == SERVICE_ADMIN:
                return 15
        return 1                                                      # accepted, no privilege hint: read-only

    def __call__(self, username, password):
        if not _clean_credentials(username, password):
            return None
        for _ in range(1 + self.retries):
            for host, port in self.servers:
                try:
                    code, attrs = self._exchange(host, port, username, password)
                except (OSError, ValueError, struct.error):
                    continue
                if code == ACCESS_ACCEPT:
                    return self.privilege(attrs)
                return None                                          # Reject, Challenge (unsupported) or anything else
        raise AuthError(*_UNREACHABLE)


# =============================================================== selection
def make_checker(env, host, local_factory):
    """Build the checker for NETCLAW_EDGE_AUTH. Unknown value or bad config raises: the app must not start with weaker auth."""
    mode = (env.get("NETCLAW_EDGE_AUTH") or "local").strip().lower()
    if mode == "local":
        return local_factory()
    t = float(env.get("NETCLAW_EDGE_AAA_TIMEOUT_S", "3"))
    if mode == "tacacs":
        servers = _servers(env.get("NETCLAW_EDGE_TACACS_SERVERS", ""), 49)
        if not servers:
            raise AuthError("misconfigured", "NETCLAW_EDGE_AUTH=tacacs needs NETCLAW_EDGE_TACACS_SERVERS.")
        return TacacsChecker(servers, _read_secret(env, "NETCLAW_EDGE_TACACS_SECRET"), timeout=t,
                             use_pap=env.get("NETCLAW_EDGE_TACACS_PAP") == "1", rem_addr=env.get("NETCLAW_EDGE_AAA_SOURCE", "127.0.0.1"))
    if mode == "radius":
        servers = _servers(env.get("NETCLAW_EDGE_RADIUS_SERVERS", ""), 1812)
        if not servers:
            raise AuthError("misconfigured", "NETCLAW_EDGE_AUTH=radius needs NETCLAW_EDGE_RADIUS_SERVERS.")
        return RadiusChecker(servers, _read_secret(env, "NETCLAW_EDGE_RADIUS_SECRET"), timeout=t, nas_ip=env.get("NETCLAW_EDGE_AAA_SOURCE"))
    raise AuthError("misconfigured", "NETCLAW_EDGE_AUTH must be local, tacacs or radius.")

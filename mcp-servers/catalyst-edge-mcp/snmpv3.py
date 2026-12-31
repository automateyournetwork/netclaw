"""SNMPv3 notification receiver: USM (RFC 3414), authPriv only, with HMAC-SHA-2 (RFC 7860) and AES-128-CFB (RFC 3826).

Replaces the SNMPv2c trap path (a community string is a shared plaintext password, and managed policies reject it).

What it accepts
    * traps (SNMPv2-Trap-PDU) from any engine whose message authenticates with a configured user. The sender is the
      authoritative engine, so its engine ID is *learned* from the first authenticated message (and may be pinned per user).
    * informs (InformRequest-PDU) with engine-ID discovery: an unauthenticated discovery request gets a Report carrying
      this receiver's engine ID, boots and time; the following authenticated inform gets a Response.
What it refuses (counted, never answered, so there is no oracle): v1/v2c, noAuth, authNoPriv, unknown users, bad digests,
undecryptable payloads, replays and stale messages, MD5/SHA-1/DES.

Users live in a private settings file in the app's data directory (never in the repo): see ``load_users``. Key material is
derived once per user (RFC 3414 A.2, 1 MiB expansion) and localized per engine ID; passwords are never logged.
"""
from __future__ import annotations
import asyncio, hashlib, hmac, json, os, secrets, stat, struct, time
from dataclasses import dataclass
from pathlib import Path

from listeners import _tlv, _oid, _val, trap_event

AUTH = {  # name -> (hashlib name, truncated HMAC length per RFC 7860)
    "sha224": ("sha224", 16), "sha256": ("sha256", 24), "sha384": ("sha384", 32), "sha512": ("sha512", 48)}
PRIV = {"aes128", "aes"}
WINDOW_S = 150
ENTERPRISE = 32473           # RFC 5612 example enterprise number; the engine ID is format 4 (text) after it
OID_UNKNOWN_ENGINE = "1.3.6.1.6.3.15.1.1.4.0"   # usmStatsUnknownEngineIDs


class SettingsError(Exception):
    pass


# ---- BER encoding (just what a Report/Response and the tests need) ------------------------------------------------
def _len(n: int) -> bytes:
    if n < 0x80:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def tlv(tag: int, v: bytes) -> bytes:
    return bytes([tag]) + _len(len(v)) + v


def enc_int(n: int, tag: int = 0x02) -> bytes:
    size = max(1, (n.bit_length() + 8) // 8) if n >= 0 else (n + 1).bit_length() // 8 + 1
    return tlv(tag, n.to_bytes(size, "big", signed=True))


def enc_oid(s: str) -> bytes:
    p = [int(x) for x in s.split(".")]
    b = bytes([p[0] * 40 + p[1]])
    for n in p[2:]:
        seg = [n & 0x7F]; n >>= 7
        while n:
            seg.insert(0, (n & 0x7F) | 0x80); n >>= 7
        b += bytes(seg)
    return tlv(0x06, b)


def enc_str(b: bytes) -> bytes:
    return tlv(0x04, b)


# ---- USM key handling ------------------------------------------------------------------------------------------
def password_to_key(hash_name: str, password: bytes) -> bytes:
    """RFC 3414 A.2.1/A.2.2: hash 1 MiB of the repeated password."""
    return hashlib.new(hash_name, (password * (1048576 // len(password) + 1))[:1048576]).digest()


def localize(hash_name: str, ku: bytes, engine_id: bytes) -> bytes:
    return hashlib.new(hash_name, ku + engine_id + ku).digest()


@dataclass
class User:
    name: str
    auth_protocol: str
    priv_protocol: str
    ku_auth: bytes
    ku_priv: bytes
    engine_id: bytes | None = None      # optional pin

    def keys(self, engine_id: bytes):
        h = AUTH[self.auth_protocol][0]
        return localize(h, self.ku_auth, engine_id), localize(h, self.ku_priv, engine_id)[:16]


def load_users(path) -> dict[str, User]:
    """Read users from the private settings file. Fails closed: a missing/looser-than-0600 file or weak entry raises.

    {"users": [{"name": "netclaw", "auth_protocol": "sha256", "auth_password": "...", "priv_protocol": "aes128",
                "priv_password": "...", "engine_id": "80007ed9..."(optional)}]}
    """
    p = Path(path)
    if not p.is_file():
        raise SettingsError("no SNMPv3 users file")
    if os.name == "posix" and p.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        raise SettingsError("SNMPv3 users file must not be readable by group or others (chmod 600)")
    try:
        doc = json.loads(p.read_text())
    except ValueError as exc:
        raise SettingsError("SNMPv3 users file is not valid JSON") from exc
    out: dict[str, User] = {}
    for u in doc.get("users", []):
        name = str(u.get("name", ""))
        ap, pp = str(u.get("auth_protocol", "sha256")).lower().replace("-", ""), str(u.get("priv_protocol", "aes128")).lower().replace("-", "")
        if not name:
            raise SettingsError("SNMPv3 user without a name")
        if ap not in AUTH:
            raise SettingsError(f"user {name}: auth protocol must be one of {', '.join(sorted(AUTH))}")
        if pp not in PRIV:
            raise SettingsError(f"user {name}: privacy protocol must be aes128")
        apw, ppw = str(u.get("auth_password", "")), str(u.get("priv_password", ""))
        if len(apw) < 8 or len(ppw) < 8:
            raise SettingsError(f"user {name}: passwords must be at least 8 characters")
        h = AUTH[ap][0]
        eid = bytes.fromhex(u["engine_id"]) if u.get("engine_id") else None
        out[name] = User(name, ap, "aes128", password_to_key(h, apw.encode()), password_to_key(h, ppw.encode()), eid)
    if not out:
        raise SettingsError("SNMPv3 users file defines no users")
    return out


def boots_counter(path) -> int:
    """RFC 3414 snmpEngineBoots: incremented on every start, persisted in the data directory."""
    p = Path(path)
    try:
        n = int(json.loads(p.read_text()).get("boots", 0))
    except (OSError, ValueError):
        n = 0
    n += 1
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"boots": n}))
    os.chmod(tmp, 0o600)
    os.replace(tmp, p)
    return n


def make_engine_id(label: str) -> bytes:
    return struct.pack(">I", 0x80000000 | ENTERPRISE) + b"\x04" + label.encode()[:27]


# ---- AES-128-CFB (RFC 3826) -------------------------------------------------------------------------------------
def _aes(key, iv, data, encrypt):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
    try:                      # cryptography >= 49 moves CFB (RFC 3826 mandates it) to the decrepit namespace
        from cryptography.hazmat.decrepit.ciphers.modes import CFB
    except ImportError:
        from cryptography.hazmat.primitives.ciphers.modes import CFB
    c = Cipher(algorithms.AES(key), CFB(iv))
    x = c.encryptor() if encrypt else c.decryptor()
    return x.update(data) + x.finalize()


def _tlv_at(b, i):
    """Like listeners._tlv but returns (tag, content_start, content_end)."""
    tag = b[i]; j = i + 1
    ln = b[j]; j += 1
    if ln & 0x80:
        n = ln & 0x7F
        if n == 0 or n > 4:
            raise ValueError("bad length")
        ln = int.from_bytes(b[j:j + n], "big"); j += n
    if j + ln > len(b):
        raise ValueError("truncated")
    return tag, j, j + ln


def _kids(b, s, e):
    out, i = [], s
    while i < e:
        t, cs, ce = _tlv_at(b, i)
        out.append((t, cs, ce)); i = ce
    return out


def _pdu(body):
    """(request-id, [(oid, value)], raw varbind-list bytes) of a PDU body."""
    _, v, j = _tlv(body, 0)
    rid = int.from_bytes(v, "big", signed=True)
    for _ in range(2):
        _, _, j = _tlv(body, j)
    _, vbl, _ = _tlv(body, j)
    out, k = [], 0
    while k < len(vbl):
        _, vb, k = _tlv(vbl, k)
        _, o, p = _tlv(vb, 0)
        t, v, _ = _tlv(vb, p)
        out.append((_oid(o), _val(t, v)))
    return rid, out, vbl


class V3Receiver:
    def __init__(self, users: dict[str, User], engine_id: bytes, boots: int = 1, clock=None, log=None):
        # USM engine time and replay retention measure elapsed seconds across UTC corrections.
        if clock is None:
            clock = time.monotonic
        self.users, self.engine_id, self.boots, self.clock = users, engine_id, boots, clock
        self.log = log or (lambda m: None)
        self._t0 = clock()
        self._seen: dict[tuple, tuple] = {}      # (user, engine) -> (boots, time, local_ts)
        self._msgids: dict[tuple, float] = {}
        self._rid = 0
        self.stats = {k: 0 for k in ("received", "accepted", "informs_acked", "discovery", "dropped_version", "dropped_level",
                                     "unknown_user", "bad_digest", "bad_payload", "replayed", "stale", "engine_mismatch", "malformed")}

    def engine_time(self) -> int:
        return int(self.clock() - self._t0)

    # -- inbound -------------------------------------------------------------------------------------------------
    def handle(self, data: bytes, addr):
        """Return (parsed_trap | None, reply_bytes | None). Never raises on hostile input."""
        self.stats["received"] += 1
        try:
            return self._handle(data, addr)
        except (ValueError, IndexError, struct.error):
            self.stats["malformed"] += 1
            return None, None

    def _handle(self, data, addr):
        tag, s, e = _tlv_at(data, 0)
        if tag != 0x30:
            raise ValueError("not a sequence")
        top = _kids(data, s, e)
        if int.from_bytes(data[top[0][1]:top[0][2]], "big") != 3:
            self.stats["dropped_version"] += 1      # v1/v2c (and anything else) is refused outright
            return None, None
        g = _kids(data, top[1][1], top[1][2])
        msg_id = int.from_bytes(data[g[0][1]:g[0][2]], "big", signed=True)
        flags = data[g[2][1]]
        if int.from_bytes(data[g[3][1]:g[3][2]], "big") != 3 or top[2][0] != 0x04:
            self.stats["dropped_version"] += 1      # USM only
            return None, None
        sm_s, sm_e = top[2][1], top[2][2]
        u = _kids(data, _tlv_at(data, sm_s)[1], _tlv_at(data, sm_s)[2])
        engine_id = data[u[0][1]:u[0][2]]
        boots = int.from_bytes(data[u[1][1]:u[1][2]], "big")
        etime = int.from_bytes(data[u[2][1]:u[2][2]], "big")
        uname = data[u[3][1]:u[3][2]].decode(errors="replace")
        auth_s, auth_e = u[4][1], u[4][2]
        salt = data[u[5][1]:u[5][2]]
        data_tag, ds, de = top[3]
        data_tag, ds, de = top[3][0], top[3][1], top[3][2]

        # engine-ID discovery request: empty engine ID, no user, no auth
        if not engine_id and not uname and not flags & 3:
            self.stats["discovery"] += 1
            return None, self._report(msg_id)
        if flags & 3 != 3:
            self.stats["dropped_level"] += 1          # authPriv only
            return None, None
        user = self.users.get(uname)
        if user is None:
            self.stats["unknown_user"] += 1
            return None, None
        if user.engine_id is not None and user.engine_id != engine_id:
            self.stats["engine_mismatch"] += 1
            return None, None
        hname, mac_len = AUTH[user.auth_protocol]
        if auth_e - auth_s != mac_len or len(salt) != 8 or data_tag != 0x04:
            self.stats["bad_digest"] += 1
            return None, None
        kauth, kpriv = user.keys(engine_id)
        zeroed = data[:auth_s] + bytes(mac_len) + data[auth_e:]
        good = hmac.new(kauth, zeroed, hname).digest()[:mac_len]
        if not hmac.compare_digest(good, data[auth_s:auth_e]):
            self.stats["bad_digest"] += 1
            return None, None
        ours = engine_id == self.engine_id
        # timeliness (RFC 3414 3.2 step 7) and replay protection, only after the digest proves who sent it
        now = self.clock()
        if ours:
            if boots != self.boots or abs(etime - self.engine_time()) > WINDOW_S:
                self.stats["stale"] += 1
                return None, None
        else:
            key = (uname, engine_id)
            prev = self._seen.get(key)
            if prev:
                pb, pt, pl = prev
                est = pt + (now - pl)
                if boots < pb or (boots == pb and etime < est - WINDOW_S):
                    self.stats["stale"] += 1
                    return None, None
            mk = (uname, engine_id, msg_id, boots, etime)
            self._msgids = {k: x for k, x in self._msgids.items() if x > now}
            if mk in self._msgids:
                self.stats["replayed"] += 1
                return None, None
            if len(self._msgids) < 4096:
                self._msgids[mk] = now + WINDOW_S * 2
            if not prev or (boots, etime) > (prev[0], prev[1]):
                self._seen[key] = (boots, etime, now)
        # decrypt
        try:
            plain = _aes(kpriv, struct.pack(">II", boots, etime) + salt, data[ds:de], False)
            st, ss, se = _tlv_at(plain, 0)
            if st != 0x30:
                raise ValueError
            cur = ss
            _, a, cur = _tlv_at(plain, cur)          # contextEngineID
            _, a, cur = _tlv_at(plain, cur)          # contextName
            ptag, pps, ppe = _tlv_at(plain, cur)
            rid, vbs, raw = _pdu(plain[pps:ppe])
        except (ValueError, IndexError):
            self.stats["bad_payload"] += 1
            return None, None
        if ptag == 0xA7 and not ours:                # SNMPv2-Trap
            self.stats["accepted"] += 1
            return {"version": 3, "user": uname, "engine_id": engine_id.hex(), "community": "", "varbinds": vbs}, None
        if ptag == 0xA6 and ours:                    # InformRequest -> Response
            self.stats["accepted"] += 1; self.stats["informs_acked"] += 1
            return ({"version": 3, "user": uname, "engine_id": engine_id.hex(), "community": "", "varbinds": vbs},
                    self._response(user, msg_id, rid, raw))
        self.stats["dropped_level"] += 1             # wrong PDU for this engine role
        return None, None

    # -- outbound ------------------------------------------------------------------------------------------------
    def _scoped(self, pdu_tag, rid, vbs_enc):
        pdu = tlv(pdu_tag, enc_int(rid) + enc_int(0) + enc_int(0) + tlv(0x30, vbs_enc))
        return tlv(0x30, enc_str(self.engine_id) + enc_str(b"") + pdu)

    def _msg(self, msg_id, flags, uparams, body):
        glob = tlv(0x30, enc_int(msg_id) + enc_int(65507) + enc_str(bytes([flags])) + enc_int(3))
        return tlv(0x30, enc_int(3) + glob + enc_str(uparams) + body)

    def _usm(self, user_name, auth, priv):
        return tlv(0x30, enc_str(self.engine_id) + enc_int(self.boots) + enc_int(self.engine_time())
                   + enc_str(user_name.encode()) + enc_str(auth) + enc_str(priv))

    def _report(self, msg_id):
        self._rid += 1
        vb = tlv(0x30, enc_oid(OID_UNKNOWN_ENGINE) + enc_int(1, 0x41))
        return self._msg(msg_id, 0, self._usm("", b"", b""), self._scoped(0xA8, self._rid, vb))

    def _response(self, user: User, msg_id, rid, raw_varbinds):
        kauth, kpriv = user.keys(self.engine_id)
        hname, mac_len = AUTH[user.auth_protocol]
        salt, ph = secrets.token_bytes(8), secrets.token_bytes(mac_len)      # ph: unique placeholder for the digest
        boots, et = self.boots, self.engine_time()
        usm = tlv(0x30, enc_str(self.engine_id) + enc_int(boots) + enc_int(et) + enc_str(user.name.encode())
                  + enc_str(ph) + enc_str(salt))
        cipher = _aes(kpriv, struct.pack(">II", boots, et) + salt, self._scoped(0xA2, rid, raw_varbinds), True)
        glob = tlv(0x30, enc_int(msg_id) + enc_int(65507) + enc_str(bytes([3])) + enc_int(3))
        msg = tlv(0x30, enc_int(3) + glob + enc_str(usm) + enc_str(cipher))
        i = msg.index(ph)
        mac = hmac.new(kauth, msg[:i] + bytes(mac_len) + msg[i + mac_len:], hname).digest()[:mac_len]
        return msg[:i] + mac + msg[i + mac_len:]


def trap_to_event(parsed, source_ip, received_at=None):
    ev = trap_event(parsed, source_ip, received_at)
    ev["message"] = ev["message"] + f" (SNMPv3 user {parsed.get('user')})"
    return ev


class _V3Udp(asyncio.DatagramProtocol):
    def __init__(self, receiver, on_trap):
        self.receiver, self.on_trap, self.transport = receiver, on_trap, None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data, addr):
        try:
            parsed, reply = self.receiver.handle(data, addr)
            if parsed:
                self.on_trap(parsed, addr)
            if reply and self.transport:
                self.transport.sendto(reply, addr)
        except Exception:          # a hostile packet must never stop the listener
            pass


async def start_v3(receiver: V3Receiver, on_trap, host, port):
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(lambda: _V3Udp(receiver, on_trap), local_addr=(host, port))
    return transport

"""Bounded, read-only NETCONF over pinned SSH, with RFC 6242 framing."""

import re
import time
import xml.etree.ElementTree as ET

BASE = "urn:ietf:params:xml:ns:netconf:base:1.0"
V10 = "urn:ietf:params:netconf:base:1.0"
V11 = "urn:ietf:params:netconf:base:1.1"
END = b"]]>]]>"
SYSTEM = "http://openconfig.net/yang/system"
DME = "http://cisco.com/ns/yang/cisco-nx-os-device"
LIMIT = 2 * 1024 * 1024


class FramingError(Exception):
    pass


class Refused(Exception):
    pass


class Channel:
    def __init__(self, transport):
        self.ch = transport
        self.pending = bytearray()
        self.chunked = False

    def _more(self, deadline):
        left = deadline - time.monotonic()
        if left <= 0:
            raise FramingError
        self.ch.settimeout(min(left, 8))
        block = self.ch.recv(16384)
        if not block:
            raise FramingError
        self.pending.extend(block)

    def read(self):
        deadline = time.monotonic() + 12
        data = self.pending
        if not self.chunked:
            while END not in data:
                if len(data) > LIMIT + len(END):
                    raise FramingError
                self._more(deadline)
            idx = data.index(END)
            if idx > LIMIT:
                raise FramingError
            body = bytes(data[:idx])
            del data[: idx + len(END)]
        else:
            parts = bytearray()
            for _ in range(4097):
                while b"\n" not in data[1:]:
                    if len(data) > 12:
                        raise FramingError
                    self._more(deadline)
                i = data.index(b"\n", 1)
                header = data[: i + 1]
                del data[: i + 1]
                if header == b"\n##\n" and parts:
                    break
                match = re.fullmatch(rb"\n#([1-9][0-9]{0,9})\n", header)
                if not match:
                    raise FramingError
                n = int(match[1])
                if len(parts) + n > LIMIT:
                    raise FramingError
                while len(data) < n:
                    self._more(deadline)
                parts.extend(data[:n])
                del data[:n]
            else:
                raise FramingError
            body = bytes(parts)
        if b"\x00" in body or b"<!DOCTYPE" in body or b"<!ENTITY" in body:
            raise FramingError
        return ET.fromstring(body.decode("utf-8"))

    def send(self, body):
        wire = ('<?xml version="1.0" encoding="UTF-8"?>' + body).encode()
        self.ch.settimeout(8)
        self.ch.sendall((b"\n#%d\n" % len(wire)) + wire + b"\n##\n" if self.chunked else wire + END)

    def hello(self):
        h = self.read()
        if h.tag != f"{{{BASE}}}hello":
            raise FramingError
        caps = [(c.text or "").strip() for c in h.findall(f"./{{{BASE}}}capabilities/{{{BASE}}}capability")]
        if not ({V11, V10} & set(caps)):
            raise FramingError
        self.send(
            f'<hello xmlns="{BASE}"><capabilities><capability>{V10}</capability><capability>{V11}</capability></capabilities></hello>'
        )
        self.chunked = V11 in caps
        return caps

    def rpc(self, i, body):
        self.send(f'<rpc xmlns="{BASE}" message-id="{i}">{body}</rpc>')
        reply = self.read()
        if reply.tag != f"{{{BASE}}}rpc-reply" or reply.get("message-id") != str(i):
            raise FramingError
        for err in reply.findall(f"./{{{BASE}}}rpc-error"):
            if err.findtext(f"{{{BASE}}}error-tag") == "access-denied":
                raise Refused
            return None
        return reply


def hostname(transport, expected=None):
    """Read only the server's hostname. No caller-supplied filter or RPC."""
    ch = Channel(transport)
    caps = ch.hello()
    try:
        for idx, (ns, subtree, field) in enumerate(
            (
                (SYSTEM, f'<system xmlns="{SYSTEM}"><state><hostname/></state></system>', "hostname"),
                (DME, f'<System xmlns="{DME}"><name/></System>', "name"),
            ),
            1,
        ):
            if not any(c.split("?", 1)[0] == ns for c in caps):
                continue
            reply = ch.rpc(idx, f'<get><filter type="subtree">{subtree}</filter></get>')
            if reply is None:
                continue
            names = [(e.text or "").strip() for e in reply.findall(f"./{{{BASE}}}data//{{{ns}}}{field}")]
            if len(names) == 1 and names[0]:
                if expected and names[0] != expected:
                    raise FramingError
                return f"NETCONF {'1.1' if ch.chunked else '1.0'} · hostname verified · {len(caps)} capabilities"
        raise FramingError
    finally:
        try:
            ch.rpc(3, "<close-session/>")
        except (OSError, FramingError, ET.ParseError, Refused):
            pass

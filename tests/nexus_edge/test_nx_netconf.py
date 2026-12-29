import pytest
from nxos.netconf import BASE, SYSTEM, V11, V10, END, Channel, FramingError, Refused, hostname


class Sock:
    def __init__(self, data, limit=1):
        self.data = data
        self.tx = []
        self.limit = limit

    def settimeout(self, n):
        assert 0 < n <= 8

    def sendall(self, b):
        self.tx.append(b)

    def recv(self, n):
        n = min(n, self.limit)
        b = self.data[:n]
        self.data = self.data[n:]
        return b


def chunk(b):
    return b"\n#%d\n" % len(b) + b + b"\n##\n"


def stream(answer, version=V11, msg_id="1"):
    hello = (
        f'<hello xmlns="{BASE}"><capabilities><capability>{version}</capability><capability>{SYSTEM}?revision=1</capability></capabilities></hello>'.encode()
        + END
    )

    def reply(i, body):
        b = f'<rpc-reply xmlns="{BASE}" message-id="{i}">{body}</rpc-reply>'.encode()
        return chunk(b) if version == V11 else b + END

    return hello + reply(msg_id, answer) + reply(3, "<ok/>")


OK = f'<data><system xmlns="{SYSTEM}"><state><hostname>LEAF-A</hostname></state></system></data>'


@pytest.mark.parametrize("version", [V10, V11])
@pytest.mark.parametrize("size", [1, 7, 16384])
def test_hello_reads_the_right_host_and_closes(version, size):
    s = Sock(stream(OK, version), size)
    assert "verified" in hostname(s, "LEAF-A")
    assert len(s.tx) == 3 and s.tx[0].endswith(END)
    assert b"<get>" in s.tx[1] and b"<close-session" in s.tx[2]
    assert s.tx[2].endswith(b"\n##\n" if version == V11 else END)


@pytest.mark.parametrize(
    "wire",
    [
        b"\n##\n",
        b"\n#0002\nok\n##\n",
        b"\n#99999999\nbad",
        b"!#3\nxyz\n##\n",
        b"\n#4\nabc",
        chunk(b"<!DOCTYPE foo><foo/>"),
        chunk(b"<q/>\x00"),
    ],
)
def test_invalid_or_oversized_never_confirms(wire):
    c = Channel(Sock(wire))
    c.chunked = True
    with pytest.raises(FramingError):
        c.read()


def test_multi_chunk_and_coalesced():
    c = Channel(Sock(b"\n#2\n<a\n#2\n/>\n##\n" + chunk(b"<b/>"), 4096))
    c.chunked = True
    assert (c.read().tag, c.read().tag) == ("a", "b")


def test_fail_closed():
    with pytest.raises(FramingError):
        hostname(Sock(stream(OK)), "LEAF-B")
    with pytest.raises(FramingError):
        hostname(Sock(stream(OK, msg_id="33")))
    with pytest.raises(Refused):
        hostname(Sock(stream("<rpc-error><error-tag>access-denied</error-tag></rpc-error>")))

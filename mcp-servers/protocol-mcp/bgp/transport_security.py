"""
Spec 211 (F-003 residual): opt-in BGP transport hardening for the mesh daemon.

Three per-peer controls, all off unless configured (no behaviour change when
unset):

* Import prefix filter -- an explicit allow-list of prefixes (with optional
  ge/le length bounds) accepted from a peer. Anything else is dropped before it
  reaches the Adj-RIB-In. Mirrors RFC 7454 section 6 guidance.
* Maximum-prefix limit -- when the number of prefixes held from a peer exceeds
  the limit, the session is torn down with NOTIFICATION Cease, subcode 1
  "Maximum Number of Prefixes Reached" (RFC 4486 section 4).
* TCP MD5 signature option (RFC 2385), Linux only, via the TCP_MD5SIG socket
  option on the shared listening socket (per configured peer address) and on
  outbound sockets to that peer's address and port. A platform without
  TCP_MD5SIG refuses the configuration loudly; it never falls back to an
  unauthenticated session.

TCP-AO (RFC 5925) supersedes TCP-MD5 and is RECOMMENDED by the NCFED draft
where the platform supports it; Python exposes no portable TCP-AO interface
and Linux TCP-AO (6.7+) uses a different, larger socket API, so it is not
implemented here.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import struct
import sys
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

# <linux/tcp.h>: #define TCP_MD5SIG 14; TCP_MD5SIG_MAXKEYLEN 80.
TCP_MD5SIG = getattr(socket, "TCP_MD5SIG", 14)
TCP_MD5SIG_MAXKEYLEN = 80
_SOCKADDR_STORAGE_LEN = 128


class TransportConfigError(ValueError):
    """A peer's transport-security configuration cannot be honoured."""


# ---------------------------------------------------------------- prefix filter

@dataclass(frozen=True)
class PrefixRule:
    network: ipaddress._BaseNetwork
    ge: int
    le: int

    def matches(self, prefix: str) -> bool:
        try:
            net = ipaddress.ip_network(prefix, strict=False)
        except ValueError:
            return False
        if net.version != self.network.version:
            return False
        return net.subnet_of(self.network) and self.ge <= net.prefixlen <= self.le

    def __str__(self) -> str:
        text = str(self.network)
        if self.ge != self.network.prefixlen:
            text += f" ge {self.ge}"
        if self.le != self.network.prefixlen:
            text += f" le {self.le}"
        return text


def _parse_rule(entry) -> PrefixRule:
    if isinstance(entry, dict):
        prefix, ge, le = entry.get("prefix"), entry.get("ge"), entry.get("le")
    elif isinstance(entry, str):
        parts = entry.split()
        prefix, ge, le = (parts[0] if parts else None), None, None
        rest = parts[1:]
        if len(rest) % 2:
            raise TransportConfigError(f"import prefix {entry!r}: expected 'PREFIX [ge N] [le M]'")
        for key, value in zip(rest[0::2], rest[1::2]):
            if key == "ge":
                ge = value
            elif key == "le":
                le = value
            else:
                raise TransportConfigError(f"import prefix {entry!r}: unknown keyword {key!r}")
    else:
        raise TransportConfigError(f"import prefix entry must be a string or object, got {type(entry).__name__}")
    if not prefix:
        raise TransportConfigError("import prefix entry has no prefix")
    try:
        network = ipaddress.ip_network(str(prefix), strict=True)
    except ValueError as error:
        raise TransportConfigError(f"import prefix {prefix!r}: {error}") from None
    maxlen = network.max_prefixlen
    try:
        ge_i = network.prefixlen if ge is None else int(ge)
        # 'ge' alone means "ge N le max" (IOS/FRR prefix-list semantics).
        le_i = (maxlen if ge is not None else network.prefixlen) if le is None else int(le)
    except (TypeError, ValueError):
        raise TransportConfigError(f"import prefix {prefix!r}: ge/le must be integers") from None
    if not network.prefixlen <= ge_i <= le_i <= maxlen:
        raise TransportConfigError(
            f"import prefix {prefix!r}: need {network.prefixlen} <= ge ({ge_i}) <= le ({le_i}) <= {maxlen}")
    return PrefixRule(network, ge_i, le_i)


def parse_import_prefixes(entries) -> Optional[Tuple[PrefixRule, ...]]:
    """None/absent -> None (accept everything, the historical behaviour).

    A list (even empty) is an allow-list: an empty list accepts nothing.
    """
    if entries is None:
        return None
    if isinstance(entries, str):
        entries = [e for e in (x.strip() for x in entries.split(",")) if e]
    if not isinstance(entries, (list, tuple)):
        raise TransportConfigError("import_prefixes must be a list")
    return tuple(_parse_rule(e) for e in entries)


def prefix_permitted(rules: Optional[Tuple[PrefixRule, ...]], prefix: str) -> bool:
    if rules is None:
        return True
    return any(rule.matches(prefix) for rule in rules)


def parse_max_prefix(value) -> int:
    if value in (None, "", 0, "0"):
        return 0
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise TransportConfigError(f"max_prefix must be a non-negative integer, got {value!r}") from None
    if limit < 0:
        raise TransportConfigError(f"max_prefix must be a non-negative integer, got {value!r}")
    return limit


def max_prefix_notification_data(afi: int, safi: int, limit: int) -> bytes:
    """RFC 4486 section 4: optional AFI (2) + SAFI (1) + upper bound (4)."""
    return struct.pack("!HBI", afi, safi, limit & 0xFFFFFFFF)


# ---------------------------------------------------------------- TCP-MD5

def md5_supported() -> bool:
    """TCP_MD5SIG is a Linux socket option; nothing else in the stdlib exposes RFC 2385."""
    return sys.platform.startswith("linux")


def require_md5_support(peer_desc: str) -> None:
    if not md5_supported():
        raise TransportConfigError(
            f"peer {peer_desc}: TCP-MD5 (RFC 2385) is configured but this platform ({sys.platform}) "
            "has no TCP_MD5SIG socket option. Refusing to start the peer rather than run it "
            "unauthenticated. Run the mesh daemon on Linux, or remove md5_password for this peer.")


def validate_md5_key(key: str, peer_desc: str) -> bytes:
    raw = key.encode("utf-8")
    if not raw:
        raise TransportConfigError(f"peer {peer_desc}: md5 password is empty")
    if len(raw) > TCP_MD5SIG_MAXKEYLEN:
        raise TransportConfigError(f"peer {peer_desc}: md5 password exceeds {TCP_MD5SIG_MAXKEYLEN} octets")
    return raw


def literal_ip(value: str) -> Optional[ipaddress._BaseAddress]:
    try:
        return ipaddress.ip_address(value)
    except ValueError:
        return None


def build_md5sig(address: str, key: bytes, family: Optional[int] = None) -> bytes:
    """Pack struct tcp_md5sig (linux/tcp.h) for `address`.

    `family` is the socket's family: an IPv4 peer on an AF_INET6 socket is
    expressed as an IPv4-mapped IPv6 address, as the kernel compares it so.
    An empty key deletes the entry.
    """
    ip = ipaddress.ip_address(address)
    if family is None:
        family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    if family == socket.AF_INET:
        if ip.version != 4:
            raise TransportConfigError(f"cannot set an IPv6 MD5 peer {address} on an IPv4 socket")
        sa = struct.pack("=H", socket.AF_INET) + struct.pack("!H", 0) + ip.packed
    else:
        if ip.version == 4:
            ip = ipaddress.IPv6Address("::ffff:" + str(ip))
        sa = struct.pack("=H", socket.AF_INET6) + struct.pack("!HI", 0, 0) + ip.packed + struct.pack("=I", 0)
    sa = sa.ljust(_SOCKADDR_STORAGE_LEN, b"\0")
    # tcpm_flags (u8), tcpm_prefixlen (u8), tcpm_keylen (u16), tcpm_ifindex (int), tcpm_key[80]
    return sa + struct.pack("=BBHi", 0, 0, len(key), 0) + key.ljust(TCP_MD5SIG_MAXKEYLEN, b"\0")


def set_md5(sock: socket.socket, address: str, key: bytes) -> None:
    sock.setsockopt(socket.IPPROTO_TCP, TCP_MD5SIG, build_md5sig(address, key, sock.family))


# Process-wide registry of (peer address, peer port) -> key, so every outbound
# connection to an MD5-protected peer's shared port (BGP, NCTUN, eN2N NCFED dial)
# is signed: the peer's kernel drops unsigned segments from our address on that
# port, whatever protocol they carry.
_MD5_PEERS: Dict[Tuple[str, int], bytes] = {}


def register_md5_peer(address: str, port: int, key: bytes) -> None:
    _MD5_PEERS[(str(ipaddress.ip_address(address)), int(port))] = key


def unregister_md5_peer(address: str, port: int) -> None:
    _MD5_PEERS.pop((str(ipaddress.ip_address(address)), int(port)), None)


def md5_key_for(address: str, port: int) -> Optional[bytes]:
    ip = literal_ip(address)
    if ip is None:
        return None
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return _MD5_PEERS.get((str(ip), int(port)))


def md5_peers() -> List[Tuple[str, int]]:
    return list(_MD5_PEERS)


async def open_connection(host: str, port: int, *, md5_key: Optional[bytes] = None, **kwargs):
    """asyncio.open_connection that signs the SYN with TCP-MD5 when required.

    With no key given and none registered for (host, port), this is exactly
    asyncio.open_connection(host, port, **kwargs) -- the unconfigured path is
    unchanged. A registered key is only matched against a literal or resolved
    address equal to the configured peer address.
    """
    from .federation import ziti_transport
    service = ziti_transport.service_name(host)
    if service:
        # Spec 291: a ziti://<service> peer is dialed over OpenZiti; TCP-MD5 cannot sign that.
        if md5_key is not None:
            raise TransportConfigError(f"TCP-MD5 cannot protect OpenZiti peer {host}")
        return await ziti_transport.open_connection(service, **kwargs)
    requested_host = host
    if md5_key is None and _MD5_PEERS:
        md5_key = md5_key_for(host, port)
        if md5_key is None and literal_ip(host) is None:
            loop = asyncio.get_running_loop()
            try:
                infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
            except OSError:
                infos = []
            for info in infos:
                key = md5_key_for(info[4][0], port)
                if key is not None:
                    host, md5_key = info[4][0], key
                    break
    if md5_key is None:
        return await asyncio.open_connection(host, port, **kwargs)
    require_md5_support(f"{host}:{port}")
    ip = ipaddress.ip_address(host)
    family = socket.AF_INET if ip.version == 4 else socket.AF_INET6
    sock = socket.socket(family, socket.SOCK_STREAM)
    try:
        set_md5(sock, str(ip), md5_key)
        sock.setblocking(False)
        await asyncio.get_running_loop().sock_connect(sock, (str(ip), port))
    except BaseException:
        sock.close()
        raise
    if not kwargs.get("ssl"):
        kwargs.pop("server_hostname", None)
    else:
        kwargs.setdefault("server_hostname", requested_host)
    return await asyncio.open_connection(sock=sock, **kwargs)


def apply_listener_md5(sockets: Iterable[socket.socket], address: str, key: bytes) -> int:
    """Install the key for `address` on each listening socket of a compatible family.

    Accepted connections inherit the listener's keys (Linux copies them at
    accept). Returns the number of sockets configured."""
    ip = ipaddress.ip_address(address)
    done = 0
    for sock in sockets:
        if sock.family == socket.AF_INET and ip.version != 4:
            continue
        if sock.family not in (socket.AF_INET, socket.AF_INET6):
            continue
        set_md5(sock, address, key)
        done += 1
    return done


def describe_rules(rules: Optional[Iterable[PrefixRule]]) -> str:
    if rules is None:
        return "any"
    rules = list(rules)
    return ", ".join(str(r) for r in rules) if rules else "none (deny all)"

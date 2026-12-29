"""Optional single-switch event relay for a split NX-OS management stack.

The HTTP ingress is off unless a dedicated, private key is installed. A relay
still has to deliver the original, authenticated SNMPv3 authPriv trap.
"""

import hmac
import time
from collections import OrderedDict
from starlette.responses import Response
from .access import private_file


class EventIngress:
    def __init__(self, rt, clock=time.time):
        self.rt = rt
        self.clock = clock
        path = rt.env.get("NETCLAW_NXOS_RELAY_KEY")
        self.key = private_file(path).strip() if path else None
        self.source = rt.env.get("NETCLAW_NXOS_RELAY_PEER", "")
        if path and (len(self.key) < 32 or not self.source):
            raise ValueError("Private relay key and source address required")
        self.seen = OrderedDict()
        self.last = {}

    async def receive(self, req):
        kind = req.path_params["kind"]
        if (
            not self.key
            or kind not in ("snmp", "syslog")
            or req.url.scheme != "https"
            or not req.client
            or req.client.host != self.source
            or "origin" in req.headers
        ):
            return Response(status_code=404)
        stamp = req.headers.get("x-nexus-date", "")
        nonce = req.headers.get("x-nexus-id", "")
        tag = req.headers.get("x-nexus-signature", "")
        now = self.clock()
        if (
            not stamp.isascii()
            or not stamp.isdigit()
            or len(stamp) > 12
            or abs(now - int(stamp)) > 45
            or not nonce.isascii()
            or not nonce.isalnum()
            or len(nonce) != 32
            or not tag.isascii()
            or len(tag) != 64
        ):
            return Response(status_code=403)
        payload = bytearray()
        async for part in req.stream():
            if len(payload) + len(part) > 65507:
                return Response(status_code=413)
            payload.extend(part)
        mac = hmac.digest(self.key, f"{kind}\n{stamp}\n{nonce}\n".encode() + payload, "sha256").hex()
        if not payload or not hmac.compare_digest(mac, tag):
            return Response(status_code=403)
        while self.seen and next(iter(self.seen.values())) < now - 91:
            self.seen.popitem(last=False)
        if nonce in self.seen:
            return Response(status_code=409)
        if len(self.seen) >= 8192:
            return Response(status_code=429)
        self.seen[nonce] = now
        addr = (self.source, 0)
        if kind == "syslog":
            self.rt.on_syslog(bytes(payload), addr)
        else:
            receiver = getattr(self.rt, "snmpv3", None)
            if not receiver:
                return Response(status_code=503)
            parsed, reply = receiver.handle(bytes(payload), addr)
            if not parsed or reply is not None:
                return Response(status_code=422)
            self.rt.on_trap_v3(parsed, addr)
        self.last[kind] = now
        return Response(status_code=204)

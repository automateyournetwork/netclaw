"""Always-on listeners: syslog (UDP), SNMPv2c traps (UDP) and gNMI telemetry (dial-in with reconnect) (FR-004..FR-006)."""
from __future__ import annotations
import asyncio, threading, time
from events import normalize_syslog

_LINK_TRAPS = {"1.3.6.1.6.3.1.1.5.3": ("linkDown", 3), "1.3.6.1.6.3.1.1.5.4": ("linkUp", 5),
               "1.3.6.1.6.3.1.1.5.1": ("coldStart", 4), "1.3.6.1.6.3.1.1.5.2": ("warmStart", 5),
               "1.3.6.1.6.3.1.1.5.5": ("authenticationFailure", 4)}
_TRAP_OID = "1.3.6.1.6.3.1.1.4.1.0"


# ---- minimal BER decoder for SNMPv2c traps -------------------------------------------------
def _tlv(b, i):
    tag = b[i]; i += 1
    ln = b[i]; i += 1
    if ln & 0x80:
        n = ln & 0x7F; ln = int.from_bytes(b[i:i + n], "big"); i += n
    return tag, b[i:i + ln], i + ln


def _oid(v):
    first = v[0]; parts = [first // 40, first % 40]; acc = 0
    for x in v[1:]:
        acc = (acc << 7) | (x & 0x7F)
        if not x & 0x80:
            parts.append(acc); acc = 0
    return ".".join(map(str, parts))


def _val(tag, v):
    if tag == 0x06: return _oid(v)
    if tag in (0x02, 0x41, 0x42, 0x43, 0x46): return int.from_bytes(v, "big", signed=(tag == 0x02))
    if tag == 0x04: return v.decode(errors="replace")
    return v.hex()


def parse_trap(data: bytes):
    """Return {'version', 'community', 'varbinds': [(oid, value)]} or None if not a v1/v2c trap PDU."""
    try:
        _, msg, _ = _tlv(data, 0)
        _, ver, i = _tlv(msg, 0)
        _, com, i = _tlv(msg, i)
        ptag, pdu, _ = _tlv(msg, i)
        if ptag != 0xA7:          # SNMPv2-Trap
            return None
        j = 0
        for _ in range(3):        # request-id, error-status, error-index
            _, _, j = _tlv(pdu, j)
        _, vbl, _ = _tlv(pdu, j)
        out, k = [], 0
        while k < len(vbl):
            _, vb, k = _tlv(vbl, k)
            _, o, p = _tlv(vb, 0)
            t, v, _ = _tlv(vb, p)
            out.append((_oid(o), _val(t, v)))
        return {"version": int.from_bytes(ver, "big"), "community": com.decode(errors="replace"), "varbinds": out}
    except (IndexError, ValueError):
        return None


def trap_event(parsed, source_ip, received_at=None):
    vbs = dict(parsed["varbinds"])
    oid = vbs.get(_TRAP_OID, "")
    name, sev = _LINK_TRAPS.get(oid, (oid or "trap", 5))
    dec = None
    try:
        import mibs   # friendly name + severity from the MIB catalog; an unknown OID stays raw
        dec = mibs.decode_trap(oid)
        mibs.remember(oid, dec, source_ip, received_at)
    except Exception:
        pass
    if dec:
        name, sev = dec["name"], dec["severity"]
    comp = next((f"ifIndex {v}" for o, v in parsed["varbinds"] if o.startswith("1.3.6.1.2.1.2.2.1.1.")), None)
    ev = {"received_at": received_at or time.time(), "source_feed": "snmp-trap", "severity": sev,
          "severity_name": ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"][sev],
          "category": "snmp-trap", "component": comp, "message": f"SNMP trap {name} from {source_ip}",
          "time_uncertain": True, "dedup_hash": f"trap-{oid}-{comp}"}
    if dec:
        ev.update(mib=dec["mib"], explanation=dec["meaning"], trap_oid=oid)
    return ev


class _Udp(asyncio.DatagramProtocol):
    def __init__(self, handler):
        self.handler = handler

    def datagram_received(self, data, addr):
        try:
            self.handler(data, addr)
        except Exception:        # a malformed packet must never stop the listener
            pass


async def start_udp(handler, host, port):
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(lambda: _Udp(handler), local_addr=(host, port))
    return transport


class TelemetryFeed(threading.Thread):
    """gNMI dial-in stream with reconnect and backoff; latest values kept for the HUD and health."""
    def __init__(self, host, username, password, paths, registry, interval_s=10, port=9339, client_factory=None):
        super().__init__(daemon=True)
        self.args = (host, port, username, password)
        self.paths, self.registry, self.interval, self.factory = paths, registry, interval_s, client_factory
        self.latest, self._stop_event = {}, threading.Event()
        self.last_error = None
        registry.register("telemetry", "telemetry", interval_s)

    def stop(self):
        self._stop_event.set()

    def _client(self):
        if self.factory:
            return self.factory()
        from pygnmi.client import gNMIclient
        host, port, user, pw = self.args
        # IOS XE refuses any QoS marking in a subscription, even 0 (see spec 302 / PR 553)
        return gNMIclient(target=(host, port), username=user, password=pw, skip_verify=True, no_qos_marking=True)

    def _sub(self, p):
        """A path is a plain string (sample at the feed interval) or a dict {path, mode: sample|on_change, interval_s} from subscriptions.py."""
        if isinstance(p, str):
            return {"path": p, "mode": "sample", "sample_interval": self.interval * 10**9}
        if p.get("mode") == "on_change":
            return {"path": p["path"], "mode": "on_change"}
        return {"path": p["path"], "mode": "sample", "sample_interval": int(p.get("interval_s") or self.interval) * 10**9}

    SILENCE_FACTOR, SILENCE_MIN_S = 6, 45          # a stream with no update for max(45 s, 6 x interval) is treated as dead

    def _close_stream(self, gc):
        """Break a blocked subscribe2() from another thread by closing its gRPC channel; the blocked read then raises and the loop reconnects."""
        for obj in (getattr(gc, "channel", None), getattr(gc, "_channel", None), gc):
            for name in ("close", "__exit__"):
                fn = getattr(obj, name, None)
                if callable(fn):
                    try:
                        fn() if name == "close" else fn(None, None, None)
                        return
                    except Exception:
                        continue

    def _watchdog(self, gc, started, done):
        """A management-service restart on the switch leaves the old gNMI stream open but silent: no error, no end, so the reconnect loop never
        ran. Close a stream that has delivered nothing for too long."""
        limit = max(self.SILENCE_MIN_S, self.SILENCE_FACTOR * float(self.interval or 10))
        while not done.wait(min(5.0, limit / 4)):
            last = max(self._last_sample or 0.0, started)
            if time.time() - last > limit:
                self.last_error = f"stream silent for {int(time.time() - last)} s: reconnecting"
                self._kicked = True
                self._close_stream(gc)
                return

    def run(self):
        backoff = 2
        self._last_sample, self._kicked = 0.0, False
        while not self._stop_event.is_set():
            done = threading.Event()
            try:
                with self._client() as gc:
                    threading.Thread(target=self._watchdog, args=(gc, time.time(), done), daemon=True).start()
                    sub = {"subscription": [self._sub(p) for p in self.paths], "mode": "stream", "encoding": "json_ietf"}
                    for resp in gc.subscribe2(subscribe=sub):
                        if self._stop_event.is_set():
                            return
                        for u in (resp.get("update", {}) or {}).get("update", []):
                            self.latest[u.get("path")] = {"value": u.get("val"), "at": time.time()}
                        self._last_sample = time.time()
                        self.registry.seen("telemetry")
                        self.last_error = None
                        self._kicked = False
                        backoff = 2
                    if not self._stop_event.is_set():
                        raise EOFError("telemetry stream ended")
            except Exception as exc:
                if not self._kicked:
                    self.last_error = f"{type(exc).__name__}: {str(exc).replace(chr(10), ' ')[-160:]}"
                self._stop_event.wait(backoff)
                backoff = min(backoff * 2, 60)
            finally:
                done.set()


_SEV = ["emerg", "alert", "crit", "err", "warning", "notice", "info", "debug"]
_RC = {"ifaces": "Cisco-IOS-XE-interfaces-oper:interfaces/interface",
       "cpu": "Cisco-IOS-XE-process-cpu-oper:cpu-usage/cpu-utilization",
       "mem": "Cisco-IOS-XE-memory-oper:memory-statistics/memory-statistic",
       "temp": "Cisco-IOS-XE-environment-oper:environment-sensors/environment-sensor"}


class RestconfPoller(threading.Thread):
    """Polls the switch's operational data over RESTCONF (the model-driven path that works on this image).

    Keeps the latest CPU, memory, temperature and interface state for the HUD/agent, and turns interface oper-state
    changes and out-of-range readings into events, so a down link is seen even if its syslog line was lost."""

    def __init__(self, base, username, password, registry, events, interval_s=30, client=None):
        super().__init__(daemon=True)
        self.base, self.auth, self.registry, self.events, self.interval = base.rstrip("/"), (username, password), registry, events, interval_s
        self._client, self._stop_event = client, threading.Event()
        self.latest, self._if_prev, self.last_error = {}, {}, None
        registry.register("restconf", "restconf", interval_s)

    def stop(self):
        self._stop_event.set()

    def _http(self):
        if self._client:
            return self._client
        import httpx   # lab switch presents the lab-CA certificate; the link is a private /30, so verification is skipped here
        return httpx.Client(verify=False, timeout=25, auth=self.auth, headers={"Accept": "application/yang-data+json"})

    def _event(self, sev, component, message, key):
        self.events.add({"received_at": time.time(), "source_feed": "restconf", "severity": sev, "severity_name": _SEV[sev],
                         "category": "restconf-poll", "component": component, "message": message,
                         "time_uncertain": False, "dedup_hash": key})

    def poll_once(self, http):
        def get(k):
            r = http.get(f"{self.base}/data/{_RC[k]}")
            r.raise_for_status()
            return r.json()
        cpu = get("cpu").get("Cisco-IOS-XE-process-cpu-oper:cpu-utilization", {})
        self.latest["cpu"] = {k: cpu.get(k) for k in ("five-seconds", "one-minute", "five-minutes")}
        mem = next((m for m in get("mem").get("Cisco-IOS-XE-memory-oper:memory-statistic", []) if m.get("name") == "Processor"), {})
        if mem:
            tot, used = int(mem["total-memory"]), int(mem["used-memory"])
            self.latest["memory"] = {"total": tot, "used": used, "used_pct": round(100 * used / tot, 1)}
        self.latest["temperature"] = [{"name": s.get("name"), "reading": s.get("current-reading"), "state": s.get("state")}
                                      for s in get("temp").get("Cisco-IOS-XE-environment-oper:environment-sensor", [])
                                      if s.get("sensor-units") == "celsius"]
        for s in self.latest["temperature"]:
            if s["state"] not in ("Norm", "Normal", None):
                self._event(3, s["name"], f"Temperature sensor {s['name']} reads {s['reading']}C ({s['state']})", f"temp-{s['name']}-{s['state']}")
        _rows = get("ifaces").get("Cisco-IOS-XE-interfaces-oper:interface", [])
        ifs = {i["name"]: (i.get("oper-status", ""), i.get("admin-status", "")) for i in _rows}
        extra = {i["name"]: {"description": str(i.get("description") or "")[:60], "in_octets": (i.get("statistics") or {}).get("in-octets"),
                             "out_octets": (i.get("statistics") or {}).get("out-octets"),
                             "if_index": i.get("if-index")}
                 for i in _rows if isinstance(i, dict) and i.get("name")}
        self.latest["interfaces"] = {n: {"oper": o, "admin": a, **{k: v for k, v in extra.get(n, {}).items() if v not in (None, "")}} for n, (o, a) in ifs.items()}
        for name, (oper, adm) in ifs.items():
            before = self._if_prev.get(name)
            if before is not None and before != oper:
                self._event(5 if "ready" in oper else 4, name, f"Interface {name} oper-status {before} -> {oper} (polled)", f"if-{name}-{oper}")
            self._if_prev[name] = oper
        self.latest["at"] = time.time()
        self.registry.seen("restconf")

    def run(self):
        http = self._http()
        try:
            while not self._stop_event.is_set():
                try:
                    self.poll_once(http)
                    self.last_error = None
                except Exception as exc:
                    self.last_error = f"{type(exc).__name__}: {str(exc)[:120]}"
                self._stop_event.wait(self.interval)
        finally:
            if self._client is None:
                http.close()

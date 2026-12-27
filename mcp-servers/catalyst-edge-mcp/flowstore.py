"""NetFlow v5 / v9 / IPFIX local collector + BOUNDED aggregate store for the Edge Border (spec 9000, T107).

Pure stdlib. (mcp-servers/ipfix-mcp was reviewed first: it needs the third-party `netflow` + pydantic packages and package-relative
imports, and keeps raw records; none of that fits a 1792 MB box, so this is a small purpose-built decoder with the same field IDs.)

Memory model (the numbers are enforced, see the constants):
  * raw records: ring of RAW_MAX=2000 tuples, and nothing older than RAW_SECONDS=300 (last five minutes only).
  * the OPEN minute: at most OPEN_TALKERS/OPEN_CONVS/OPEN_PORTS = 2000/2000/300 keys; extra keys fold into an "other" row and count as shed.
  * SEALED minutes (kept 24 h = 1440): each is pruned to the top KEEP_TALKERS/KEEP_CONVS/KEEP_PORTS = 15/15/12 by bytes (+ 8 in-ifaces,
    8 out-ifaces, DSCP values); the pruned remainder is summed into one "other" row so totals stay exact.
  * HARD CAP: MAX_SEALED_ENTRIES = 100_000 entries over all sealed minutes (about 25 MB at ~250 B each); beyond it the OLDEST minute is
    dropped and counted in `shed_minutes`. Measured worst case (1440 full minutes) is asserted < 60 MB in the tests.
  * templates: at most MAX_TEMPLATES=512 over MAX_EXPORTERS=32 exporters.
"""
from __future__ import annotations
import socket, struct, threading, time
from collections import deque

RAW_MAX, RAW_SECONDS = 2000, 300
OPEN_TALKERS, OPEN_CONVS, OPEN_PORTS = 2000, 2000, 300
KEEP_TALKERS, KEEP_CONVS, KEEP_PORTS, KEEP_IFS = 15, 15, 12, 8
RETENTION_MIN = 1440
MAX_SEALED_ENTRIES = 100_000
MAX_TEMPLATES, MAX_EXPORTERS = 512, 32
MAX_TEMPLATE_FIELDS = 128

PROTO = {1: "ICMP", 6: "TCP", 17: "UDP", 47: "GRE", 50: "ESP", 58: "ICMPv6", 89: "OSPF", 88: "EIGRP", 132: "SCTP"}
_F = {1: "bytes", 85: "bytes", 2: "pkts", 86: "pkts", 4: "proto", 5: "tos", 195: "dscp", 7: "sport", 11: "dport", 8: "src", 12: "dst",
      27: "src", 28: "dst", 10: "inif", 14: "outif"}
_INT = {"bytes", "pkts", "proto", "tos", "dscp", "sport", "dport", "inif", "outif"}


# ---- decoder -----------------------------------------------------------------------------------
class Decoder:
    """Template cache per (exporter, observation domain); decode() returns (records, stats). Never raises on bad input."""

    def __init__(self):
        self.templates = {}      # (ip, domain, tid) -> [(ftype, length, name|None)]
        self.options = set()     # (ip, domain, tid) options templates: tolerated, their data sets are skipped
        self.exporters = {}      # ip -> {"packets", "records", "last", "versions"}
        self.unknown_template = 0
        self.errors = 0
        self.shed_templates = 0

    def _exporter(self, ip, now):
        e = self.exporters.get(ip)
        if e is None:
            if len(self.exporters) >= MAX_EXPORTERS:
                return None
            e = self.exporters[ip] = {"packets": 0, "records": 0, "last": now, "versions": set()}
        return e

    def decode(self, data, ip, now=None):
        now = now or time.time()
        recs = []
        try:
            if len(data) < 16:
                raise ValueError("short")
            ver = struct.unpack_from("!H", data)[0]
            if ver not in (5, 9, 10):
                raise ValueError("version")
            ex = self._exporter(ip, now)
            if ex is None:
                self.errors += 1
                return recs
            ex["packets"] += 1
            ex["last"] = now
            ex["versions"].add(ver)
            if ver == 5:
                recs = self._v5(data)
            elif ver == 9:
                recs = self._sets(data, ip, 20, 9)
            elif ver == 10:
                recs = self._sets(data, ip, 16, 10)
            ex["records"] += len(recs)
        except Exception:   # noqa: BLE001  malformed datagrams are counted, never fatal
            self.errors += 1
        return recs

    @staticmethod
    def _v5(d):
        n = struct.unpack_from("!H", d, 2)[0]
        out = []
        for i in range(min(n, (len(d) - 24) // 48)):
            o = 24 + 48 * i
            src, dst = socket.inet_ntoa(d[o:o + 4]), socket.inet_ntoa(d[o + 4:o + 8])
            inif, outif, pk, by = struct.unpack_from("!HHII", d, o + 12)
            sp, dp = struct.unpack_from("!HH", d, o + 32)
            out.append({"src": src, "dst": dst, "inif": inif, "outif": outif, "pkts": pk, "bytes": by, "sport": sp, "dport": dp,
                        "proto": d[o + 38], "tos": d[o + 39]})
        return out

    def _sets(self, d, ip, hdr, ver):
        if ver == 9:
            domain, end = struct.unpack_from("!I", d, 16)[0], len(d)
        else:
            length, domain = struct.unpack_from("!H", d, 2)[0], struct.unpack_from("!I", d, 12)[0]
            end = min(length, len(d))
        off, out = hdr, []
        tpl_ids, opt_ids = ((0,), (1,)) if ver == 9 else ((2,), (3,))
        while off + 4 <= end:
            sid, ln = struct.unpack_from("!HH", d, off)
            if ln < 4 or off + ln > end:
                self.errors += 1
                break
            body = d[off + 4:off + ln]
            if sid in tpl_ids:
                self._templates(body, ip, domain, ver)
            elif sid in opt_ids:
                self._options(body, ip, domain, ver)
            elif sid >= 256:
                key = (ip, domain, sid)
                if key in self.options:
                    pass
                elif key in self.templates:
                    out.extend(self._data(body, self.templates[key]))
                else:
                    self.unknown_template += 1
            off += ln
        return out

    def _fields(self, body, o, n, ipfix):
        if n > MAX_TEMPLATE_FIELDS:
            raise ValueError("template field limit")
        fl = []
        for _ in range(n):
            ft, fln = struct.unpack_from("!HH", body, o)
            o += 4
            if ipfix and ft & 0x8000:      # enterprise field: skip the enterprise number, never map it
                o += 4
                if o > len(body):
                    raise ValueError("short enterprise field")
                fl.append((ft & 0x7FFF, fln, None))
            else:
                fl.append((ft, fln, _F.get(ft)))
        return fl, o

    def _templates(self, body, ip, domain, ver):
        o = 0
        while o + 4 <= len(body):
            tid, n = struct.unpack_from("!HH", body, o)
            o += 4
            if tid < 256:                    # padding
                break
            fl, o = self._fields(body, o, n, ver == 10)
            key = (ip, domain, tid)
            if key not in self.templates and len(self.templates) >= MAX_TEMPLATES:
                self.shed_templates += 1
                continue
            self.templates[key] = fl
            self.options.discard(key)

    def _options(self, body, ip, domain, ver):
        try:
            tid = struct.unpack_from("!H", body, 0)[0]
            if tid >= 256 and (ip, domain, tid) not in self.templates and len(self.options) < MAX_TEMPLATES:
                self.options.add((ip, domain, tid))   # we do not interpret options data (sampling rates etc.); we just do not mistake it for flows
        except struct.error:
            self.errors += 1

    @staticmethod
    def _data(body, tpl):
        fixed = all(ln != 65535 for _, ln, _ in tpl)
        size = sum(ln for _, ln, _ in tpl) if fixed else None
        out, o = [], 0
        while True:
            if fixed:
                if size == 0 or o + size > len(body):
                    break
            elif o >= len(body):
                break
            rec = {}
            try:
                for ft, ln, name in tpl:
                    if ln == 65535:              # IPFIX variable length
                        ln = body[o]
                        o += 1
                        if ln == 255:
                            ln = struct.unpack_from("!H", body, o)[0]
                            o += 2
                    raw = body[o:o + ln]
                    if len(raw) != ln:
                        raise ValueError("short")
                    o += ln
                    if name in _INT:
                        if ln > 8:
                            raise ValueError("oversized counter")
                        rec[name] = int.from_bytes(raw, "big")
                    elif name in ("src", "dst"):
                        rec[name] = socket.inet_ntoa(raw) if ln == 4 else (socket.inet_ntop(socket.AF_INET6, raw) if ln == 16 else None)
            except (ValueError, IndexError):
                break
            out.append(rec)
        return out


# ---- bounded aggregates ------------------------------------------------------------------------
def _add(d, key, by, pk, cap, shed):
    v = d.get(key)
    if v is None:
        if len(d) >= cap:
            v = d.get("~other")
            if v is None:
                v = d["~other"] = [0, 0, 0]
            shed[0] += 1
        else:
            v = d[key] = [0, 0, 0]
    v[0] += by
    v[1] += pk
    v[2] += 1


def _prune(d, keep):
    """Top `keep` by bytes as a tuple list; the rest (and any earlier '~other') summed into one ('~other', ...) row so totals stay exact."""
    rows = sorted(((k, v) for k, v in d.items() if k != "~other"), key=lambda kv: kv[1][0], reverse=True)
    top = [(k, v[0], v[1], v[2]) for k, v in rows[:keep]]
    rest = [v for _, v in rows[keep:]] + ([d["~other"]] if "~other" in d else [])
    if rest:
        top.append(("~other", sum(v[0] for v in rest), sum(v[1] for v in rest), sum(v[2] for v in rest)))
    return top


class _Bucket:
    __slots__ = ("minute", "talkers", "convs", "ports", "dscp", "inif", "outif", "bytes", "pkts", "flows")

    def __init__(self, minute):
        self.minute = minute
        self.talkers, self.convs, self.ports, self.dscp, self.inif, self.outif = {}, {}, {}, {}, {}, {}
        self.bytes = self.pkts = self.flows = 0


class FlowStore:
    def __init__(self, clock=time.time):
        self.clock = clock
        self.decoder = Decoder()
        self._lock = threading.Lock()
        self.open = None
        self.sealed = deque()          # of dict(minute, bytes, pkts, flows, talkers, convs, ports, dscp, inif, outif)
        self.sealed_entries = 0
        self.raw = deque(maxlen=RAW_MAX)
        self.shed = [0]                # keys folded into "other" in the open minute
        self.shed_minutes = 0          # whole sealed minutes dropped by the hard entry cap
        self.first_record = None
        self.last_record = None
        self.records_total = 0
        self.disabled = False

    # -- ingest
    def ingest(self, data, ip):
        now = self.clock()
        recs = self.decoder.decode(data, ip, now)
        if recs:
            with self._lock:
                for r in recs:
                    self._add(r, ip, now)
        return len(recs)

    def _add(self, r, ip, now):
        minute = int(now // 60)
        if self.open is None or self.open.minute != minute:
            self._seal()
            self.open = _Bucket(minute)
        b = self.open
        by, pk = int(r.get("bytes") or 0), int(r.get("pkts") or 0)
        src, dst = r.get("src"), r.get("dst")
        proto, dport = r.get("proto"), r.get("dport")
        pname = PROTO.get(proto, str(proto) if proto is not None else "?")
        port = f"{pname}/{dport}" if proto in (6, 17) and dport is not None else pname
        dscp = r["dscp"] if r.get("dscp") is not None else ((r.get("tos") or 0) >> 2)
        sh = self.shed
        _add(b.talkers, src or "?", by, pk, OPEN_TALKERS, sh)
        _add(b.convs, f"{src or '?'}>{dst or '?'} {port}", by, pk, OPEN_CONVS, sh)
        _add(b.ports, port, by, pk, OPEN_PORTS, sh)
        _add(b.dscp, dscp, by, pk, 64, sh)
        _add(b.inif, r.get("inif") or 0, by, pk, 64, sh)
        _add(b.outif, r.get("outif") or 0, by, pk, 64, sh)
        b.bytes += by
        b.pkts += pk
        b.flows += 1
        self.records_total += 1
        self.first_record = self.first_record or now
        self.last_record = now
        self.raw.append((now, src, dst, proto, dport, by, ip))
        while self.raw and now - self.raw[0][0] > RAW_SECONDS:
            self.raw.popleft()

    def _seal(self):
        b = self.open
        if b is None:
            return
        s = {"minute": b.minute, "bytes": b.bytes, "pkts": b.pkts, "flows": b.flows,
             "talkers": _prune(b.talkers, KEEP_TALKERS), "convs": _prune(b.convs, KEEP_CONVS), "ports": _prune(b.ports, KEEP_PORTS),
             "dscp": _prune(b.dscp, 8), "inif": _prune(b.inif, KEEP_IFS), "outif": _prune(b.outif, KEEP_IFS)}
        s["n"] = sum(len(s[k]) for k in ("talkers", "convs", "ports", "dscp", "inif", "outif"))
        self.sealed.append(s)
        self.sealed_entries += s["n"]
        horizon = b.minute - RETENTION_MIN
        while self.sealed and (self.sealed[0]["minute"] <= horizon or self.sealed_entries > MAX_SEALED_ENTRIES):
            old = self.sealed.popleft()
            self.sealed_entries -= old["n"]
            if old["minute"] > horizon:
                self.shed_minutes += 1
        self.open = None

    def housekeeping(self):
        """Seal a finished minute and age out even when no packets arrive (called by the card's collector)."""
        with self._lock:
            now = self.clock()
            minute = int(now // 60)
            if self.open is not None and self.open.minute != minute:
                self._seal()
            while self.raw and now - self.raw[0][0] > RAW_SECONDS:
                self.raw.popleft()
            while self.sealed and self.sealed[0]["minute"] <= minute - RETENTION_MIN:
                self.sealed_entries -= self.sealed.popleft()["n"]

    # -- queries (read-only; merge sealed + open over a window)
    def _merged(self, minutes):
        now = self.clock()
        lo = int(now // 60) - minutes + 1
        agg = {k: {} for k in ("talkers", "convs", "ports", "dscp", "inif", "outif")}
        tot = [0, 0, 0]
        with self._lock:
            rows = [s for s in self.sealed if s["minute"] >= lo]
            for s in rows:
                tot[0] += s["bytes"]; tot[1] += s["pkts"]; tot[2] += s["flows"]
                for k in agg:
                    for key, by, pk, fl in s[k]:
                        v = agg[k].setdefault(key, [0, 0, 0])
                        v[0] += by; v[1] += pk; v[2] += fl
            b = self.open
            if b is not None and b.minute >= lo:
                tot[0] += b.bytes; tot[1] += b.pkts; tot[2] += b.flows
                for k in agg:
                    for key, v in getattr(b, k).items():
                        x = agg[k].setdefault(key, [0, 0, 0])
                        x[0] += v[0]; x[1] += v[1]; x[2] += v[2]
        return agg, tot

    def summary(self, minutes=15, top=10):
        self.housekeeping()
        agg, tot = self._merged(minutes)

        def top_of(k, n=top):
            rows = sorted(((key, v) for key, v in agg[k].items()), key=lambda kv: kv[1][0], reverse=True)
            return [{"key": key, "bytes": v[0], "packets": v[1], "flows": v[2]} for key, v in rows[:n]]
        now = self.clock()
        per_min = {}
        with self._lock:
            for s in list(self.sealed)[-5:]:
                per_min[s["minute"]] = s["flows"]
            if self.open is not None:
                per_min[self.open.minute] = self.open.flows
        recent = [per_min.get(int(now // 60) - i, 0) for i in range(1, 6)]
        return {"window_min": minutes, "bytes": tot[0], "packets": tot[1], "flows": tot[2],
                "talkers": top_of("talkers"), "conversations": top_of("convs"), "ports": top_of("ports"),
                "dscp": [{"dscp": k["key"], **{x: k[x] for x in ("bytes", "packets", "flows")}} for k in top_of("dscp", 16)],
                "in_if": top_of("inif", 8), "out_if": top_of("outif", 8),
                "flows_per_min": (sum(recent) / len(recent)) if recent else 0, "flows_last_min": recent[0] if recent else 0}

    def series(self, minutes=60):
        """Per-minute totals for the last `minutes` minutes (oldest first, at most 120 rows, so memory is bounded by construction).
        Minutes before the first record ever received are None (unknown: the collector had seen nothing yet), later empty minutes are real zeros."""
        minutes = max(1, min(int(minutes), 120))
        self.housekeeping()
        now_min = int(self.clock() // 60)
        have = {}
        with self._lock:
            for s in self.sealed:
                if s["minute"] > now_min - minutes:
                    have[s["minute"]] = (s["flows"], s["bytes"], s["pkts"])
            if self.open is not None and self.open.minute > now_min - minutes:
                have[self.open.minute] = (self.open.flows, self.open.bytes, self.open.pkts)
            first = None if self.first_record is None else int(self.first_record // 60)
        out = []
        for m in range(now_min - minutes + 1, now_min + 1):
            if first is None or m < first:
                out.append({"t": m * 60, "flows": None, "bytes": None, "packets": None})
            else:
                f, b, p = have.get(m, (0, 0, 0))
                out.append({"t": m * 60, "flows": f, "bytes": b, "packets": p})
        return out

    def health(self):
        self.housekeeping()
        now = self.clock()
        d = self.decoder
        with self._lock:
            sealed_n, raw_n, ent = len(self.sealed), len(self.raw), self.sealed_entries
        return {"templates": len(d.templates), "options_templates": len(d.options), "exporters": {ip: {"packets": e["packets"], "records": e["records"],
                "last_age_s": round(now - e["last"], 1), "versions": sorted(e["versions"])} for ip, e in d.exporters.items()},
                "unknown_template_drops": d.unknown_template, "decode_errors": d.errors, "shed_keys": self.shed[0], "shed_minutes": self.shed_minutes,
                "shed_templates": d.shed_templates, "records_total": self.records_total, "sealed_minutes": sealed_n, "sealed_entries": ent,
                "raw_buffered": raw_n, "first_record_age_s": None if self.first_record is None else round(now - self.first_record, 1),
                "last_record_age_s": None if self.last_record is None else round(now - self.last_record, 1)}

    def recent_raw(self, n=50):
        self.housekeeping()
        if n <= 0:
            return []
        with self._lock:
            return list(self.raw)[-n:]

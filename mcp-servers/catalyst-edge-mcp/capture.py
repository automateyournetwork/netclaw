"""Packet capture + Packet Buddy analysis as a BORDER FUNCTION (spec 9000, T100). Not a member: memory is tight.

Flow (all through the change engine, see ChangeEngine.propose_capture / _apply_capture):
    propose (validated, caps enforced) -> human approver approves -> apply:
    CPU preflight -> EPC on the switch (`monitor capture ...` with a MANDATORY filter) -> wait/stop -> export to flash: ->
    verify (capture ended, file exists) -> pull the file to <data>/pcap/ (SFTP via an injected transport) -> delete the
    capture point and the flash file on the switch.  Any failure rolls back: capture point + flash file + partial local file.

Privacy: pcaps live only in <data>/pcap/ (dir 0700, files 0600). Nothing here sends a pcap anywhere; analysis returns a
bounded text summary (counts, names, flags) and never raw payload bytes. Peers/MCP tools can only PROPOSE.

UNVERIFIED on the real switch (fixtures only): exact `match ipv4 ...` syntax per IOS-XE release, SFTP access to `flash:`
(IOS-XE normally serves SCP; if SFTP is refused, enable `ip scp server enable` and swap the fetcher). Documented alternative,
also unverified: have the capture exported into the IOx app-hosting data directory / Guest Shell flash mount and read it from
inside the Border app, so no credential-bearing transfer is needed.
"""
from __future__ import annotations
import ipaddress, os, re, secrets, shutil, subprocess, threading, time
from pathlib import Path
from policy import PolicyError

# ---- hard caps (constants; env overrides may only tighten or set within sane absolute ceilings) ----
DURATION_MAX, DURATION_DEFAULT = 60, 30
PACKETS_MAX = 10000
BUFFER_MAX_MB = 20
KEEP_MAX = 3
TOTAL_MAX_MB = 50
CPU_MAX = 70
MAX_FILE_BYTES = 25 * 1024 * 1024        # one pcap can never exceed this on the Border (buffer is <= 20 MB)
_OWN_IF = re.compile(r"^(appgigabitethernet|gi(gabitethernet)?0/0$|management|mgmt)", re.I)
_IF = re.compile(r"^[A-Za-z][A-Za-z\-]{1,30}\d+(/\d+){0,3}(\.\d+)?$")
_PROTO = {"tcp", "udp", "icmp", "ip", "any"}


def caps(env=None) -> dict:
    e = env if env is not None else os.environ

    def n(key, default, ceiling):
        try:
            v = int(e.get(key, default))
        except (TypeError, ValueError):
            v = default
        return max(1, min(v, ceiling))
    return {"duration_max": n("NETCLAW_PCAP_DURATION_MAX", DURATION_MAX, DURATION_MAX),
            "duration_default": min(n("NETCLAW_PCAP_DURATION", DURATION_DEFAULT, DURATION_MAX), n("NETCLAW_PCAP_DURATION_MAX", DURATION_MAX, DURATION_MAX)),
            "packets_max": n("NETCLAW_PCAP_PACKETS_MAX", PACKETS_MAX, PACKETS_MAX),
            "buffer_mb": n("NETCLAW_PCAP_BUFFER_MB", BUFFER_MAX_MB, BUFFER_MAX_MB),
            "keep_max": n("NETCLAW_PCAP_KEEP_MAX", KEEP_MAX, KEEP_MAX),
            "total_mb": n("NETCLAW_PCAP_TOTAL_MB", TOTAL_MAX_MB, TOTAL_MAX_MB),
            "cpu_max": n("NETCLAW_PCAP_CPU_MAX", CPU_MAX, CPU_MAX)}


def _addr(v, what):
    """'any' / '' -> 'any'; 'a.b.c.d' -> 'host a.b.c.d'; 'a.b.c.d/len' (len>=8) -> prefix.  Returns (token, is_specific)."""
    v = str(v or "").strip().lower()
    if v in ("", "any", "0.0.0.0/0", "0.0.0.0"):
        return "any", False
    try:
        net = ipaddress.ip_network(v, strict=False)
    except ValueError:
        raise PolicyError("bad_filter", f"{what} is not a valid IPv4 address or prefix.")
    if net.version != 4:
        raise PolicyError("bad_filter", f"{what} must be IPv4.")
    if net.prefixlen < 8:
        raise PolicyError("bad_filter", f"{what} is too broad (use a /8 or narrower prefix).")
    return (f"host {net.network_address}" if net.prefixlen == 32 else f"{net.network_address}/{net.prefixlen}"), True


def validate(params: dict, env=None) -> dict:
    """Normalise and enforce every cap. Raises PolicyError; never returns something that could capture unfiltered."""
    c = caps(env)
    e = env if env is not None else os.environ
    if not isinstance(params, dict):
        raise PolicyError("bad_request", "Capture parameters are required.")
    iface = str(params.get("interface", "")).strip()
    if not _IF.match(iface):
        raise PolicyError("bad_interface", "Give one switch interface such as GigabitEthernet1/0/5.")
    if _OWN_IF.match(iface) and not params.get("allow_own_interface"):
        raise PolicyError("own_interface", "Capturing on the Border's own AppGigabitEthernet/management interface is refused "
                                            "unless allow_own_interface is set explicitly.")
    src, s_spec = _addr(params.get("src"), "src")
    dst, d_spec = _addr(params.get("dst"), "dst")
    proto = str(params.get("protocol") or "any").strip().lower()
    if proto not in _PROTO and not (proto.isdigit() and 0 < int(proto) < 256):
        raise PolicyError("bad_filter", "protocol must be tcp, udp, icmp, ip, any or a protocol number.")
    if not (s_spec or d_spec):
        raise PolicyError("filter_required", "A capture filter is mandatory: give at least a specific source or destination "
                                              "address/prefix. any/any is refused.")

    def num(key, default, ceiling):
        try:
            v = int(params.get(key, default))
        except (TypeError, ValueError):
            raise PolicyError("bad_request", f"{key} must be a number.")
        if v < 1 or v > ceiling:
            raise PolicyError("cap_exceeded", f"{key} must be between 1 and {ceiling}.")
        return v
    duration = num("duration", c["duration_default"], c["duration_max"])
    packets = num("packets", c["packets_max"], c["packets_max"])
    buffer_mb = num("buffer_mb", min(10, c["buffer_mb"]), c["buffer_mb"])
    return {"interface": iface, "src": src, "dst": dst, "protocol": proto, "duration": duration, "packets": packets,
            "buffer_mb": buffer_mb, "allow_own_interface": bool(params.get("allow_own_interface")),
            "match": f"match ipv4 protocol {proto} {src} {dst}",
            "caps": c, "keep_max": c["keep_max"]}


def new_id() -> str:
    return secrets.token_hex(4)


def names(cid: str) -> tuple[str, str]:
    return f"nc{cid}", f"flash:nc-{cid}.pcap"


def build_cli(cid: str, v: dict) -> list:
    """The exact commands the approver sees (also what the change hash covers). Start/stop/export/cleanup happen at apply."""
    cp, f = names(cid)
    return [f"monitor capture {cp} buffer size {v['buffer_mb']} circular",
            f"monitor capture {cp} interface {v['interface']} both",
            f"monitor capture {cp} {v['match']}",
            f"monitor capture {cp} limit duration {v['duration']} packets {v['packets']}",
            f"monitor capture {cp} start",
            # IOS XE 26.02 (read from the switch's own help): "export location flash:<file>". Older releases take "export flash:<file>"
            # (set NETCLAW_EDGE_EPC_EXPORT_FORM=legacy there).
            f"monitor capture {cp} export " + ("" if os.environ.get("NETCLAW_EDGE_EPC_EXPORT_FORM") == "legacy" else "location ") + f]


def parse_cpu(text: str):
    m = re.search(r"five seconds:\s*(\d+)%.*?one minute:\s*(\d+)%", text or "", re.S | re.I)
    if m:
        return max(int(m.group(1)), int(m.group(2)))
    m = re.search(r"(\d+)\s*%", text or "")
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------- store
class PcapStore:
    """<data>/pcap: dir 0700, files 0600. Staged in .part files and renamed only when complete."""
    NAME = re.compile(r"^nc-[0-9a-f]{8}\.pcap$")

    def __init__(self, data_dir, env=None):
        self.dir = Path(data_dir) / "pcap"
        self.env = env
        self.dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.dir, 0o700)
        except OSError:
            pass

    def path(self, name) -> Path:
        if not self.NAME.match(str(name)):
            raise PolicyError("bad_name", "Unknown capture file.")
        return self.dir / name

    def list(self) -> list:
        out = []
        for f in sorted(self.dir.glob("nc-*.pcap")):
            if self.NAME.match(f.name):
                st = f.stat()
                out.append({"name": f.name, "size": st.st_size, "age_s": max(0, int(time.time() - st.st_mtime)), "mtime": int(st.st_mtime)})
        return out

    def usage(self) -> dict:
        c = caps(self.env)
        items = self.list()
        return {"count": len(items), "bytes": sum(i["size"] for i in items), "keep_max": c["keep_max"], "total_max_bytes": c["total_mb"] * 1048576}

    def check_room(self):
        u = self.usage()
        if u["count"] >= u["keep_max"]:
            raise PolicyError("store_full", f"{u['count']} captures are already stored (max {u['keep_max']}); delete one first.")
        if u["bytes"] >= u["total_max_bytes"]:
            raise PolicyError("store_full", "The capture store is at its size cap; delete one first.")

    def ingest(self, name, writer):
        """writer(fileobj, max_bytes) streams the bytes. All-or-nothing: a failure leaves no partial file."""
        final = self.path(name)
        tmp = self.dir / (name + ".part")
        u = self.usage()
        room = min(MAX_FILE_BYTES, u["total_max_bytes"] - u["bytes"])
        if room <= 0:
            raise PolicyError("store_full", "The capture store is at its size cap; delete one first.")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as f:
                n = writer(f, room)
            if not n:
                raise PolicyError("empty_capture", "The capture file was empty (no packets matched the filter).")
            os.chmod(tmp, 0o600)
            os.replace(tmp, final)
            return {"name": name, "size": final.stat().st_size}
        finally:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass

    def delete(self, name) -> bool:
        p = self.path(name)
        try:
            p.unlink()
            return True
        except FileNotFoundError:
            return False


# ---------------------------------------------------------------- fetch from the switch
class SftpFetcher:
    """Default fetcher: SFTP from the switch with the Border's own credentials. `connect()` returns a paramiko-like client
    (open_sftp()/close()); inject a fake in tests. Streams in chunks and aborts above max_bytes."""
    def __init__(self, connect):
        self.connect = connect

    @classmethod
    def from_env(cls, env=None):
        e = env if env is not None else os.environ

        def connect():
            import paramiko
            c = paramiko.SSHClient()
            c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            c.connect(e.get("C9K_HOST", ""), username=e.get("C9K_USERNAME", ""), password=e.get("C9K_PASSWORD", ""),
                      look_for_keys=False, allow_agent=False, timeout=30)
            return c
        return cls(connect)

    def fetch(self, remote: str, out, max_bytes: int) -> int:
        cli = self.connect()
        try:
            sftp = cli.open_sftp()
            total = 0
            with sftp.open(remote, "rb") as r:
                while True:
                    chunk = r.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_bytes:
                        raise PolicyError("too_large", "The capture exceeds the size cap; transfer aborted.")
                    out.write(chunk)
            return total
        finally:
            try:
                cli.close()
            except Exception:   # noqa: BLE001
                pass


# ---------------------------------------------------------------- analysis (Packet Buddy's tshark calls, bounded)
def run_tshark(path: str, args: list, timeout=60) -> str:
    """Same invocation as packet-buddy-mcp's _run_tshark (tshark -nlr <pcap> ...), without importing its MCP stack."""
    try:
        r = subprocess.run(["tshark", "-nlr", path] + args, capture_output=True, text=True, timeout=timeout)
        return r.stdout
    except FileNotFoundError:
        raise PolicyError("tshark_missing", "tshark is not installed on the Border; install it to analyse captures.")
    except subprocess.TimeoutExpired:
        raise PolicyError("analysis_timeout", "Analysis timed out.")


_SAFE = re.compile(r"[^\x20-\x7e]")


def _clean(s, n=80):
    return _SAFE.sub("?", str(s))[:n]


def _count(lines):
    d: dict = {}
    for l in lines:
        l = l.strip()
        if l:
            d[l] = d.get(l, 0) + 1
    return d


def analyze(path, run=run_tshark, top=8) -> dict:
    """Bounded summary: protocol hierarchy, top conversations, retransmissions/resets, DNS/TLS anomalies, DSCP.
    Only counts, addresses, ports, names and flags; never packet payload bytes."""
    path = str(path)
    out: dict = {"ok": True}
    phs = run(path, ["-qz", "io,phs"])
    hier = []
    for l in phs.splitlines():
        m = re.match(r"^(\s*)([\w\.\-:]+)\s+frames:(\d+)\s+bytes:(\d+)", l)
        if m:
            hier.append({"proto": m.group(2), "depth": len(m.group(1)) // 2, "frames": int(m.group(3)), "bytes": int(m.group(4))})
    out["protocol_hierarchy"] = hier[:25]
    conv = []
    for l in run(path, ["-qz", "conv,ip"]).splitlines():
        m = re.match(r"^(\S+)\s+<->\s+(\S+)\s+(\d+)\s+(\S+\s?\S*)\s+(\d+)\s+(\S+\s?\S*)\s+(\d+)\s+(\S+\s?\S*)", l)
        if m:
            conv.append({"a": _clean(m.group(1), 45), "b": _clean(m.group(2), 45), "frames": int(m.group(7))})
    out["top_conversations"] = sorted(conv, key=lambda c: -c["frames"])[:top]
    total = len([l for l in run(path, ["-T", "fields", "-e", "frame.number"]).splitlines() if l.strip()])
    out["packets"] = total

    def cnt(flt):
        return len([l for l in run(path, ["-Y", flt, "-T", "fields", "-e", "frame.number"]).splitlines() if l.strip()])
    out["tcp"] = {"retransmissions": cnt("tcp.analysis.retransmission"), "resets": cnt("tcp.flags.reset==1"),
                  "zero_window": cnt("tcp.analysis.zero_window")}
    dns = _count(run(path, ["-Y", "dns.flags.response==1 && dns.flags.rcode!=0", "-T", "fields", "-e", "dns.qry.name", "-e", "dns.flags.rcode"]).replace("\t", " rcode=").splitlines())
    out["dns_failures"] = [{"query": _clean(k.split(" rcode=")[0]), "rcode": _clean(k.split("rcode=")[-1], 6), "count": v}
                           for k, v in sorted(dns.items(), key=lambda kv: -kv[1])[:top]]
    tls = _count(run(path, ["-Y", "tls.alert_message", "-T", "fields", "-e", "tls.alert_message.desc"]).splitlines())
    out["tls_alerts"] = [{"alert": _clean(k, 6), "count": v} for k, v in sorted(tls.items(), key=lambda kv: -kv[1])[:top]]
    dscp = _count(run(path, ["-Y", "ip", "-T", "fields", "-e", "ip.dsfield.dscp"]).splitlines())
    out["dscp"] = [{"dscp": _clean(k, 4), "packets": v} for k, v in sorted(dscp.items(), key=lambda kv: -kv[1])[:top]]
    out["ospf"] = _ospf(path, run)
    out["summary"] = _plain_summary(out)
    return out


_ROW = re.compile(r"^\s*(\d+)\s+([\d.]+)\s+(\S+)\s+->\s+(\S+)\s+(\S+)\s+(\d+)\s*(.*)$")


def parse_decoded(text):
    """`show monitor capture file ... brief` -> [{n, t, src, dst, proto, length, info}] (the switch's own decode; tolerant of extra header lines)."""
    rows = []
    for l in str(text or "").splitlines():
        m = _ROW.match(l)
        if m:
            rows.append({"n": int(m[1]), "t": float(m[2]), "src": m[3], "dst": m[4], "proto": m[5], "length": int(m[6]), "info": m[7].strip()})
    return rows


def summarize_decoded(rows):
    """Plain words from the switch's decode: how many packets, who talks to whom, packet types, and the interval between hellos per sender."""
    if not rows:
        return "The switch decoded no packets from the capture, so there is nothing to summarise."
    n = len(rows)
    pairs: dict = {}
    for r in rows:
        pairs.setdefault((r["src"], r["dst"]), []).append(r)
    parts = []
    for (s_, d_), rs in sorted(pairs.items(), key=lambda kv: -len(kv[1]))[:4]:
        kinds: dict = {}
        for r in rs:
            k = (r["info"] or r["proto"]).split(",")[0].strip()
            k = re.sub(r"\s+", " ", k)[:30] or r["proto"]
            kinds[k] = kinds.get(k, 0) + 1
        def lab(k, v):
            base = re.sub(r"(?i)\s*packets?$", "", k).strip()
            return f"{v} {base} packet{'' if v == 1 else 's'}" if base != k or not base else f"{v} {k}"
        what = ", ".join(lab(k, v) for k, v in sorted(kinds.items(), key=lambda kv: -kv[1])[:3])
        hello = sorted(r["t"] for r in rs if "hello" in (r["info"] or "").lower())
        gaps = sorted(b - a for a, b in zip(hello, hello[1:]))
        every = f", about every {gaps[len(gaps) // 2]:.0f} s" if gaps else ""
        parts.append(f"{s_} sent {len(rs)} packet{'' if len(rs) == 1 else 's'} to {d_} ({what}{every})")
    proto = rows[0]["proto"] if len({r["proto"] for r in rows}) == 1 else "mixed"
    span = rows[-1]["t"] - rows[0]["t"]
    return f"{n} {proto if proto != 'mixed' else ''} packet{'' if n == 1 else 's'} in {span:.0f} s. ".replace("  ", " ") + "; ".join(parts) + "."


def _ospf(path, run):
    """OSPF packets by type, who talks to whom, and the interval between hellos per sender. {} when there is no OSPF in the file."""
    rows = []
    for l in run(path, ["-Y", "ospf", "-T", "fields", "-e", "frame.time_epoch", "-e", "ip.src", "-e", "ip.dst", "-e", "ospf.msg"]).splitlines():
        f = l.split("\t")
        if len(f) >= 4:
            try:
                rows.append((float(f[0]), f[1], f[2], int(str(f[3]).split(",")[0])))
            except ValueError:
                continue
    if not rows:
        return {}
    kinds = {1: "hello", 2: "database description", 3: "link-state request", 4: "link-state update", 5: "link-state ack"}
    by_type: dict = {}
    for _t, _s, _d, m in rows:
        by_type[kinds.get(m, f"type {m}")] = by_type.get(kinds.get(m, f"type {m}"), 0) + 1
    senders: dict = {}
    for t, s_, d_, m in rows:
        if m == 1:
            senders.setdefault((s_, d_), []).append(t)
    hello = []
    for (s_, d_), ts in senders.items():
        ts.sort()
        gaps = sorted(b - a for a, b in zip(ts, ts[1:]))
        hello.append({"from": _clean(s_, 45), "to": _clean(d_, 45), "hellos": len(ts), "interval_s": round(gaps[len(gaps) // 2], 1) if gaps else None})
    return {"packets": len(rows), "by_type": by_type, "hello_senders": sorted(hello, key=lambda h: -h["hellos"])[:8]}


def _plain_summary(a):
    """One or two sentences in plain words above the raw tables. Only facts present in the analysis."""
    n = a.get("packets") or 0
    if not n:
        return "No packets were captured, so there is nothing to analyse."
    o = a.get("ospf") or {}
    if o:
        parts = [f"{o['packets']} of the {n} packets are OSPF"]
        hs = o.get("hello_senders") or []
        if hs:
            parts.append("; ".join(f"{h['from']} sent {h['hellos']} hello{'' if h['hellos'] == 1 else 's'} to {h['to']}" + (f", about every {h['interval_s']:g} s" if h.get("interval_s") else "") for h in hs[:3]))
        other = {k: v for k, v in (o.get("by_type") or {}).items() if k != "hello"}
        if other:
            parts.append("also " + ", ".join(f"{v} {k}" for k, v in other.items()))
        return ". ".join(parts) + "."
    conv = a.get("top_conversations") or []
    s = f"{n} packets"
    if conv:
        s += f"; busiest pair {conv[0]['a']} and {conv[0]['b']} ({conv[0]['frames']} frames)"
    t = a.get("tcp") or {}
    if t.get("retransmissions") or t.get("resets"):
        s += f"; TCP shows {t.get('retransmissions', 0)} retransmission(s) and {t.get('resets', 0)} reset(s)"
    return s + "."


# ---------------------------------------------------------------- manager
class NothingMatched(Exception):
    """The capture ran and stopped cleanly but the buffer holds no packet: a result, not a failure."""
    def __init__(self, message, evidence):
        super().__init__(message)
        self.message, self.evidence = message, evidence


class CaptureManager:
    """Owns the store, the active-capture registry and the switch-side steps. The engine calls _apply for approved proposals."""
    def __init__(self, data_dir, env=None, fetcher=None, analyzer=None, sleep=time.sleep, clock=time.time):
        self.env = env if env is not None else os.environ
        self.store = PcapStore(data_dir, self.env)
        # "switch" = read the capture ON the switch (show monitor capture file ...): nothing is transferred and no pcap is stored here.
        # "pull" = fetch the exported file by SFTP (tests inject a fetcher; this switch refuses the SFTP subsystem).
        self.mode = self.env.get("NETCLAW_EDGE_CAPTURE_MODE") or ("pull" if fetcher is not None else "switch")
        self.data_dir = Path(data_dir)
        self.fetcher = fetcher or SftpFetcher.from_env(self.env)
        self.analyzer = analyzer or analyze
        self.sleep, self.clock = sleep, clock
        self.active: dict = {}
        self._lock = threading.Lock()

    # ---- proposal
    def validate(self, params):
        v = validate(params, self.env)
        self.store.check_room()
        return v

    # ---- apply
    def preflight(self, t, v):
        self.store.check_room()
        try:
            cpu = parse_cpu(t.run("show processes cpu | include CPU utilization"))
        except Exception:   # noqa: BLE001
            cpu = None
        if cpu is None:
            raise PolicyError("cpu_unknown", "Could not read the switch CPU; refusing to start a capture.")
        if cpu > v["caps"]["cpu_max"]:
            raise PolicyError("cpu_high", f"Switch CPU is {cpu}% (limit {v['caps']['cpu_max']}%); refusing to capture.")
        return cpu

    def run_capture(self, t, cid, v, cli):
        """Configure+start+wait+stop+export. Returns evidence. Raises on any switch error (caller rolls back)."""
        cp, flash = names(cid)
        self.last_seen = getattr(self, "last_seen", {})
        with self._lock:
            self.active[cid] = {"name": cp, "started": self.clock(), "duration": v["duration"], "interface": v["interface"]}
        for line in cli[:-2]:
            self._cmd(t, line)
        self._cmd(t, cli[-2])                    # start (limit duration/packets stop it on its own)
        deadline = self.clock() + v["duration"] + 10
        while self.clock() < deadline:
            self.sleep(2)
            if not self._running(t, cp):
                break
        self._cmd(t, f"monitor capture {cp} stop")
        seen = self.count_packets(t, cp)
        ev = {"capture_point": cp, "flash_file": flash, "packets_in_buffer": seen["count"], "buffer_said": seen["said"]}
        self.last_seen[cid] = ev                 # kept even if a later step fails and the change rolls back
        if seen["count"] == 0:
            raise NothingMatched(f"Nothing matched the filter in {v['duration']} seconds.", ev)     # a result, not a failure: no export
        self._cmd(t, cli[-1])                    # export (the capture is fully stopped first, as Cisco's guide shows)
        return ev

    def count_packets(self, t, cp):
        """Packets in the capture buffer after the stop: {"count": int|None, "said": the switch's own words, trimmed}. None = could not tell."""
        status = str(t.run(f"show monitor capture {cp}") or "")
        stats = str(t.run(f"show monitor capture {cp} capture-statistics") or "")
        brief = str(t.run(f"show monitor capture {cp} buffer brief") or "")
        status = status + "\n" + stats
        said = " ".join((status + " | " + brief).split())
        said = re.sub(r"(?i)(password|secret|token)\S*\s+\S+", "[redacted]", said)[:300]
        rows = [l for l in brief.splitlines() if re.match(r"^\s*\d+\s+[\d.]+\s", l)]
        if rows:
            return {"count": len(rows), "said": said}
        m = re.search(r"(?i)(?:number of )?packets?(?: captured| in buffer)?\s*[:=]\s*(\d+)", status)
        if m and int(m.group(1)) > 0:
            return {"count": int(m.group(1)), "said": said}
        if re.search(r"(?i)buffer (?:is )?empty|no packets|0 packets|packets? (?:captured )?[:=]\s*0\b", status + brief):
            return {"count": 0, "said": said}
        return {"count": None, "said": said}

    def _running(self, t, cp):
        out = t.run(f"show monitor capture {cp}")
        return bool(re.search(r"Status\s*:\s*Active", out, re.I))

    def _cmd(self, t, line):
        out = t.run(line)
        if re.search(r"%\s*(Invalid|Incomplete|Ambiguous)|% ?Error|failed", str(out), re.I):
            said = str(out).replace("\r", "")
            said = " | ".join(x.rstrip() for x in said.splitlines() if x.strip())      # keeps the "^" marker line, which shows which word the switch rejected
            said = re.sub(r"(?i)(password|secret|token)\S*\s+\S+", "[redacted]", said)[:400]
            raise PolicyError("switch_rejected", f"The switch rejected: {line[:60]}" + (f" (it said: {said})" if said else ""))
        return out

    def verify(self, t, cid):
        cp, flash = names(cid)
        if self._running(t, cp):
            return False, "the capture is still running"
        out = t.run(f"dir {flash}")
        if flash.split(":", 1)[1] not in out or re.search(r"No such file|%Error", out, re.I):
            return False, "the exported capture file does not exist on the switch"
        return True, None

    def pull(self, cid):
        cp, flash = names(cid)
        name = f"nc-{cid}.pcap"
        remote = flash.split(":", 1)[1]
        return self.store.ingest(name, lambda f, mx: self.fetcher.fetch(remote, f, mx))

    def cleanup_switch(self, t, cid):
        """Delete the capture point and the exported file; best effort, never raises."""
        cp, flash = names(cid)
        for line in (f"monitor capture {cp} stop", f"no monitor capture {cp}", f"delete /force {flash}"):
            try:
                t.run(line)
            except Exception:   # noqa: BLE001
                pass
        with self._lock:
            self.active.pop(cid, None)

    def cleanup_verify(self, t, cid):
        """Re-read the switch after cleanup: capture point gone, file gone. Says plainly if something is left."""
        cp, flash = names(cid)
        try:
            pts = str(t.run("show monitor capture") or "")
            point_gone = cp not in pts
            d = str(t.run(f"dir {flash}") or "")
            file_gone = flash.split(":", 1)[1] not in d or bool(re.search(r"No such file|%Error|does not exist", d, re.I))
        except Exception as exc:   # noqa: BLE001
            return {"capture_point_gone": None, "file_gone": None, "cleanup": f"could not re-read the switch after cleanup ({type(exc).__name__})"}
        left = [x for x, g in (("capture point " + cp, point_gone), ("file " + flash, file_gone)) if not g]
        return {"capture_point_gone": point_gone, "file_gone": file_gone,
                "cleanup": "Checked after cleanup: the capture point and the file are gone from the switch." if not left else "LEFT ON THE SWITCH: " + ", ".join(left)}

    # ---- option A: the evidence never leaves the switch
    def read_on_switch(self, t, cid):
        cp, flash = names(cid)
        brief = str(t.run(f"show monitor capture file {flash} brief") or "")
        rows = parse_decoded(brief)
        detailed = ""
        if rows and not any(r["info"] for r in rows):      # the brief decode shows no packet contents: look at the first 3 packets in detail
            full = str(t.run(f"show monitor capture file {flash} detailed") or "")
            parts = re.split(r"(?m)^(?=Frame \d+|Packet \d+)", full)
            detailed = "".join(parts[:4])[:3500]
        lines = [l.rstrip() for l in brief.splitlines() if l.strip()][:200]
        out = {"read_on_switch": True, "packets": len(rows), "summary": summarize_decoded(rows),
               "decoded_by_switch": "\n".join(lines)[:9000], "decoded_detail": detailed,
               "note": "This is a summary read on the switch. No capture file is stored on the Border."}
        return out

    def save_result(self, cid, out):
        import json
        f = self.data_dir / "capture-results.json"
        try:
            rows = json.loads(f.read_text())
        except (OSError, ValueError):
            rows = []
        rows = [r for r in rows if r.get("id") != cid] + [{"id": cid, "at": self.clock(), **out}]
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_suffix(".tmp")
            tmp.touch(mode=0o600)
            tmp.write_text(json.dumps(rows[-5:]))
            tmp.replace(f)
        except OSError:
            pass

    def results(self):
        import json
        try:
            return json.loads((self.data_dir / "capture-results.json").read_text())
        except (OSError, ValueError):
            return []

    def cleanup_local(self, cid):
        for n in (f"nc-{cid}.pcap", f"nc-{cid}.pcap.part"):
            try:
                (self.store.dir / n).unlink()
            except FileNotFoundError:
                pass

    # ---- reads
    def status(self, t=None) -> dict:
        out = {"results": self.results(), "pcaps": self.store.list(), "usage": self.store.usage(), "caps": caps(self.env),
               "active": [{**a, "age_s": int(self.clock() - a["started"])} for a in self.active.values()]}
        return out

    def analyze_file(self, name) -> dict:
        p = self.store.path(name)
        if not p.is_file():
            raise PolicyError("not_found", "No such capture.")
        res = self.analyzer(p)
        res["file"] = name
        return res

    def delete(self, name) -> dict:
        return {"deleted": self.store.delete(name), "name": name}

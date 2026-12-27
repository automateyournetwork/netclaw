"""Network diagnostics for the Edge Border (spec 9000): ping, traceroute, route/CEF/ARP/MAC lookup, optics (DOM) and port error counters,
plus the pure helpers for the approval-gated TDR cable test (the TDR itself runs from change_engine, never from here).

Safety rules (tests pin every one):
  * targets are a literal IPv4/IPv6 address or a plain hostname; never anything that could chain, redirect or open a prompt;
  * ping/traceroute are bounded one-line commands (no extended/interactive ping), built here and re-checked by policy.check_diag;
  * probes are rate limited (1 per 3 s, 20 per minute, across every caller) and every run is audited;
  * read-only lookups only ever use plain `show` commands (policy.check_show), and are cached so the dashboard cannot hammer the switch;
  * a parse failure returns `parsed: None` plus the trimmed raw text, never an exception;
  * output is length capped, control characters stripped and secret-looking tokens redacted.

UNVERIFIED on a real Catalyst (fixtures only): see the IOS XE syntax assumptions listed in the spec 9000 notes.
"""
from __future__ import annotations
import ipaddress, re, threading, time
from collections import deque
from device import DeviceError
from policy import PolicyError, check_show, check_diag, is_forbidden, is_protected

# ---- bounds ----
REPEAT_MIN, REPEAT_MAX, REPEAT_DEFAULT = 1, 20, 5
SIZE_MIN, SIZE_MAX, SIZE_DEFAULT = 36, 1500, 100
TIMEOUT_MIN, TIMEOUT_MAX = 1, 3
PING_TIMEOUT = 2
TTL_MIN, TTL_MAX, TTL_DEFAULT = 1, 30, 15
TRACE_TIMEOUT = 1
TRACE_PROBES = 2                 # IOS default is 3; two keeps the worst case (all stars) short enough for one request
RAW_MAX = 4000
HISTORY_MAX = 20
WAIT_CAP_S = 50                  # one request never waits longer than this for the switch
RX_LOW_DBM = -14.0               # fallback low-light threshold when the device does not report its own
CARD_CACHE_S = 60

_CHARS = re.compile(r"^[A-Za-z0-9.:-]{1,253}$")
_HOST = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(\.[A-Za-z0-9-]{1,63})*\.?$")
_VRF = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_IFNAME = re.compile(r"^[A-Za-z][A-Za-z\-]{0,30}\d+(/\d+){0,3}$")
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
_LONG_TOKEN = re.compile(r"[A-Za-z0-9+/_=-]{40,}")
_MAC = re.compile(r"\b[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\.[0-9a-fA-F]{4}\b")


# ------------------------------------------------------------------ validators
def valid_target(target) -> str:
    t = str(target if target is not None else "").strip()
    if not _CHARS.match(t) or t.startswith("-") or ".." in t:
        raise PolicyError("bad_target", "Give one IPv4/IPv6 address or a plain hostname (letters, digits, dots and hyphens).")
    if is_forbidden(t) or is_protected(t):
        raise PolicyError("protected_target", "That target is not permitted.")
    if ":" in t:
        try:
            ip = ipaddress.IPv6Address(t)
        except ValueError:
            raise PolicyError("bad_target", "That is not a valid IPv6 address.")
    elif re.fullmatch(r"[0-9.]+", t):
        try:
            ip = ipaddress.IPv4Address(t)
        except ValueError:
            raise PolicyError("bad_target", "That is not a valid IPv4 address.")
    else:
        if not _HOST.match(t):
            raise PolicyError("bad_target", "That is not a valid hostname.")
        return t
    if ip.is_unspecified or ip.is_multicast or ip.is_reserved or ip.is_loopback:
        raise PolicyError("bad_target", "Unspecified, loopback, multicast and reserved addresses are not valid diagnostics targets.")
    return str(ip)


def valid_literal_ip(target) -> str:
    t = valid_target(target)
    try:
        ipaddress.ip_address(t)
    except ValueError:
        raise PolicyError("bad_target", "This lookup needs a literal IP address, not a hostname.")
    return t


def valid_vrf(vrf):
    if vrf in (None, ""):
        return None
    v = str(vrf).strip()
    if not _VRF.match(v):
        raise PolicyError("bad_vrf", "A VRF name is letters, digits, underscore or hyphen, at most 32 characters.")
    if is_protected(v) or is_forbidden(v):
        raise PolicyError("protected_vrf", "The management VRF is not available for diagnostics.")
    return v


def bounded(value, lo, hi, default, what):
    if value in (None, ""):
        return default
    if isinstance(value, bool) or not re.fullmatch(r"\d{1,6}", str(value).strip()):
        raise PolicyError("bad_param", f"{what} must be a whole number from {lo} to {hi}.")
    n = int(str(value).strip())
    if not lo <= n <= hi:
        raise PolicyError("bad_param", f"{what} must be from {lo} to {hi}.")
    return n


def valid_ifname(name) -> str:
    n = str(name if name is not None else "").strip()
    if not _IFNAME.match(n):
        raise PolicyError("bad_interface", "Give one interface such as GigabitEthernet1/0/5.")
    return n


# ------------------------------------------------------------------ command builders (what policy.check_diag admits)
def build_ping(target, vrf=None, repeat=None, size=None):
    t, v = valid_target(target), valid_vrf(vrf)
    r = bounded(repeat, REPEAT_MIN, REPEAT_MAX, REPEAT_DEFAULT, "repeat")
    s = bounded(size, SIZE_MIN, SIZE_MAX, SIZE_DEFAULT, "size")
    cmd = "ping " + (f"vrf {v} " if v else "") + ("ipv6 " if ":" in t else "") + f"{t} repeat {r} size {s} timeout {PING_TIMEOUT}"
    return check_diag(cmd), {"target": t, "vrf": v, "repeat": r, "size": s, "wait": min(WAIT_CAP_S, r * PING_TIMEOUT + 5)}


def build_trace(target, vrf=None, max_ttl=None):
    t, v = valid_target(target), valid_vrf(vrf)
    m = bounded(max_ttl, TTL_MIN, TTL_MAX, TTL_DEFAULT, "max_ttl")
    cmd = "traceroute " + (f"vrf {v} " if v else "") + ("ipv6 " if ":" in t else "") + f"{t} numeric timeout {TRACE_TIMEOUT} ttl 1 {m}"
    return check_diag(cmd), {"target": t, "vrf": v, "max_ttl": m, "wait": min(WAIT_CAP_S, m * TRACE_PROBES * TRACE_TIMEOUT + 6)}


_PHYS = {"gigabitethernet": "GigabitEthernet", "gi": "GigabitEthernet", "tengigabitethernet": "TenGigabitEthernet", "te": "TenGigabitEthernet",
         "twogigabitethernet": "TwoGigabitEthernet", "twofivegigabitethernet": "TwoFiveGigabitEthernet",
         "fivegigabitethernet": "FiveGigabitEthernet", "fi": "FiveGigabitEthernet"}
_NEVER = re.compile(r"^(appgig|vlan|vl\d|loopback|lo\d|port-channel|po\d|tunnel|tu\d|mgmt|management|nve|null)", re.I)


def tdr_interface(name):
    """Validate a TDR target. Returns (long_name, flags). Only physical Gi/Te/Tw/Fi front-panel or uplink ports; never AppGig, SVI,
    loopback, port-channel or the management port. Raises PolicyError otherwise."""
    n = str(name if name is not None else "").strip()
    if not _IFNAME.match(n):
        raise PolicyError("bad_interface", "Give one physical port such as GigabitEthernet1/0/5.")
    if _NEVER.match(n) or re.match(r"^(gi|gigabitethernet)0/0$", n, re.I):
        raise PolicyError("own_interface", "TDR is refused on AppGigabitEthernet, Vlan, Loopback, Port-channel and the management port.")
    m = re.match(r"^([A-Za-z]+)(\d+(?:/\d+){2,3})$", n)
    long = _PHYS.get(m.group(1).lower()) if m else None
    if not long:
        raise PolicyError("bad_interface", "TDR works on physical copper ports such as GigabitEthernet1/0/5.")
    iface = long + m.group(2)
    parts = m.group(2).split("/")
    flags = []
    if len(parts) >= 3 and parts[1] == "1":
        flags.append("uplink_module")      # Catalyst 9300: x/1/n are network-module (uplink) ports, usually fibre, often a trunk
    if long in ("TenGigabitEthernet",):
        flags.append("often_fibre")
    return iface, flags


def build_tdr_cli(iface):
    return [f"test cable-diagnostics tdr interface {iface}", f"show cable-diagnostics tdr interface {iface}"]


# ------------------------------------------------------------------ output hygiene
def clean(text, command=None, cap=RAW_MAX) -> str:
    """Strip the echoed command, the trailing prompt and control characters; redact long opaque tokens; cap the length."""
    t = _CTRL.sub("", str(text or "").replace("\r", ""))
    lines = t.split("\n")
    if command:
        for i, l in enumerate(lines):
            if l.strip().endswith(command.strip()):
                lines = lines[i + 1:]
                break
    while lines and (not lines[-1].strip() or re.fullmatch(r"\S+#\s*", lines[-1])):
        lines.pop()
    t = "\n".join(lines).strip("\n")
    t = _LONG_TOKEN.sub("[redacted]", t)
    return t if len(t) <= cap else t[:cap] + "\n[truncated]"


def _note(raw):
    m = re.search(r"^\s*%\s*(.+)$", raw or "", re.M)
    return m.group(1).strip()[:160] if m else None


# ------------------------------------------------------------------ parsers (all tolerant; None when unrecognisable)
def parse_ping(text):
    t = str(text or "")
    m = re.search(r"Success rate is (\d+) percent \((\d+)/(\d+)\)(?:,\s*round-trip min/avg/max\s*=\s*(\d+)/(\d+)/(\d+)\s*ms)?", t)
    if not m:
        return None
    ok, sent = int(m.group(2)), int(m.group(3))
    pat = "".join(l.strip() for l in t.splitlines() if re.fullmatch(r"[!.UQM?&]{1,50}", l.strip()))
    return {"sent": sent, "received": ok, "success_pct": int(m.group(1)),
            "loss_pct": round(100.0 * (sent - ok) / sent, 1) if sent else None,
            "min_ms": int(m.group(4)) if m.group(4) else None, "avg_ms": int(m.group(5)) if m.group(5) else None,
            "max_ms": int(m.group(6)) if m.group(6) else None,
            "pattern": pat[:60], "unreachable": pat.count("U"), "timeouts": pat.count(".")}


def _is_ip(tok):
    try:
        ipaddress.ip_address(tok)
        return True
    except ValueError:
        return False


def parse_trace(text):
    t = str(text or "")
    head = re.search(r"Tracing the route to (\S+)(?:\s+\(([^)]+)\))?", t)
    hops, cur = [], None

    def eat(tokens, hop):
        i = 0
        while i < len(tokens):
            k = tokens[i]
            if k == "*":
                hop["stars"] += 1
            elif re.fullmatch(r"![A-Z]", k):
                hop["flags"].append(k)
            elif k.isdigit() and i + 1 < len(tokens) and tokens[i + 1].lower().startswith("msec"):
                hop["rtt_ms"].append(int(k)); i += 1
            elif _is_ip(k) and k not in hop["addrs"]:
                hop["addrs"].append(k)
            i += 1
    for line in t.splitlines():
        m = re.match(r"^\s*(\d{1,2})\s+(.*\S)\s*$", line)
        if m:
            cur = {"hop": int(m.group(1)), "addrs": [], "rtt_ms": [], "stars": 0, "flags": []}
            hops.append(cur)
            eat(m.group(2).split(), cur)
        elif cur is not None and re.match(r"^\s{2,}\S", line) and (_is_ip(line.split()[0]) or line.split()[0] in ("*",)):
            eat(line.split(), cur)      # ECMP continuation line: another address answering the same hop
    if not hops:
        return None
    target = None
    if head:
        target = head.group(2) or head.group(1)
    tail = hops[-1]
    reached = bool(target and target in tail["addrs"])
    silent_from = None
    run = [h for h in hops[::-1]]
    n = 0
    for h in run:
        if not h["addrs"]:
            n += 1
        else:
            break
    if n >= 1 and not reached:
        silent_from = hops[len(hops) - n]["hop"]
    return {"target": target, "hops": hops, "reached": reached, "silent_from": silent_from,
            "unreachable_flag": sorted({f for h in hops for f in h["flags"]})}


_TDR_ROW = re.compile(
    r"^\s*(?:(?P<if>[A-Za-z][\w/.\-]*\d)\s+(?P<speed>\S+)\s+)?Pair\s+(?P<lp>[A-D])\s+"
    r"(?P<len>N/A|\d+(?:\s*\+/-\s*\d+)?\s*(?:meters?|m)?)\s+(?:Pair\s+(?P<rp>[A-D])|N/A)\s+(?P<st>\S.*?)\s*$", re.I)


def parse_tdr(text):
    t = str(text or "")
    pairs, iface, speed = [], None, None
    for line in t.splitlines():
        m = _TDR_ROW.match(line)
        if not m:
            continue
        iface = iface or m.group("if")
        speed = speed or m.group("speed")
        nums = re.findall(r"\d+", m.group("len") if m.group("len").upper() != "N/A" else "")
        st = m.group("st").strip()
        pairs.append({"pair": m.group("lp").upper(), "length_m": int(nums[0]) if nums else None,
                      "tolerance_m": int(nums[1]) if len(nums) > 1 else None,
                      "remote_pair": (m.group("rp") or "").upper() or None, "status": st,
                      "status_norm": re.sub(r"[^a-z]+", "_", st.lower()).strip("_")})
    last = re.search(r"TDR test last run on:\s*(.+)", t)
    low = t.lower()
    if pairs:
        norm = {p["status_norm"] for p in pairs}
        if "not_completed" in norm:
            state = "in_progress"
        else:
            state = "completed"
        bad = norm & {"open", "short"}
        mis = norm & {"impedance_mismatch"}
        verdict = "fault" if bad else ("mismatch" if mis else ("ok" if norm == {"normal"} else "unknown"))
        return {"state": state, "interface": iface, "speed": speed, "last_run": last.group(1).strip() if last else None,
                "pairs": pairs, "verdict": verdict}
    if re.search(r"not supported|unsupported|not support|invalid input", low):
        return {"state": "unsupported", "interface": None, "speed": None, "last_run": None, "pairs": [], "verdict": "unknown"}
    if re.search(r"in progress|still running", low):
        return {"state": "in_progress", "interface": None, "speed": None, "last_run": None, "pairs": [], "verdict": "unknown"}
    if re.search(r"was not run|never (been )?(run|issued)|not been run|no tdr", low):
        return {"state": "not_run", "interface": None, "speed": None, "last_run": None, "pairs": [], "verdict": "unknown"}
    return None


_NUM = re.compile(r"^(-?\d+(?:\.\d+)?)(\+\+|\+|--|-)?$")


def _vals(tokens):
    """['-3.4', '--', '(-3.5)', 'N/A'] -> [(-3.4,'--'), None]: numbers with their alarm flags, A2D readouts in parentheses ignored."""
    out = []
    for tok in tokens:
        if re.fullmatch(r"\(.*\)", tok):
            continue
        if tok in ("++", "+", "--", "-") and out and out[-1] is not None:
            out[-1] = (out[-1][0], tok)
            continue
        m = _NUM.match(tok)
        if m:
            out.append((float(m.group(1)), m.group(2) or ""))
        elif tok.upper() in ("N/A", "NA"):
            out.append(None)
    return out


def parse_transceiver(text):
    """`show interfaces [x] transceiver detail` -> {"ports": {port: {temp_c, voltage_v, current_ma, tx_dbm, rx_dbm, thresholds, flags}}}."""
    lines = str(text or "").splitlines()
    ports: dict[str, dict] = {}
    absent = []
    for i, l in enumerate(lines):
        m = re.match(r"^\s*(\S+)\s*$", l)
        if m and i + 1 < len(lines) and re.search(r"transceiver (is )?(not present|not applicable)", lines[i + 1], re.I):
            absent.append(m.group(1))
    for i, l in enumerate(lines):
        if not re.match(r"^\s*-{3,}(\s+-{3,})*\s*$", l):
            continue
        head = " ".join(x.strip() for x in lines[max(0, i - 4):i]).lower()
        if "tx power" in head and "rx power" in head:
            kind = "summary"
        elif "receive" in head or "rx power" in head:
            kind = "rx"
        elif "transmit" in head or "tx power" in head:
            kind = "tx"
        elif "temperature" in head:
            kind = "temp"
        elif "voltage" in head:
            kind = "voltage"
        elif "current" in head:
            kind = "current"
        else:
            continue
        for row in lines[i + 1:]:
            if not row.strip():
                break
            tok = row.split()
            if len(tok) < 2 or not re.match(r"^[A-Za-z]", tok[0]):
                break
            v = _vals(tok[1:])
            if not v:
                continue
            p = ports.setdefault(tok[0], {"port": tok[0], "thresholds": {}, "flags": {}})
            if kind == "summary":
                names = ("temp_c", "voltage_v", "current_ma", "tx_dbm", "rx_dbm")
                for k, x in zip(names, v):
                    p[k] = x[0] if x else None
                    if x and x[1]:
                        p["flags"][k] = x[1]
                continue
            key = {"temp": "temp_c", "voltage": "voltage_v", "current": "current_ma", "tx": "tx_dbm", "rx": "rx_dbm"}[kind]
            first = v[0]
            p[key] = first[0] if first else None
            if first and first[1]:
                p["flags"][key] = first[1]
            th = v[1:5]
            if len(th) == 4:
                p["thresholds"][key] = dict(zip(("high_alarm", "high_warn", "low_warn", "low_alarm"), [x[0] if x else None for x in th]))
    if not ports and not absent:
        return None
    return {"ports": ports, "absent": absent}


def optics_warnings(port):
    """Low-light verdict for one parsed port: the device's own low warn/alarm when it reports it, else RX_LOW_DBM."""
    rx = port.get("rx_dbm")
    out = []
    if rx is None:
        return out
    th = (port.get("thresholds") or {}).get("rx_dbm") or {}
    low_alarm, low_warn = th.get("low_alarm"), th.get("low_warn")
    flag = (port.get("flags") or {}).get("rx_dbm", "")
    if flag == "--" or (low_alarm is not None and rx <= low_alarm):
        out.append(f"Rx {rx} dBm is below the device's low alarm")
    elif flag == "-" or (low_warn is not None and rx <= low_warn):
        out.append(f"Rx {rx} dBm is below the device's low warning")
    elif low_warn is None and low_alarm is None and rx < RX_LOW_DBM:
        out.append(f"Rx {rx} dBm is below {RX_LOW_DBM} dBm (low light)")
    return out


_ERR_KEYS = {"align-err": "align_err", "fcs-err": "fcs_err", "xmit-err": "xmit_err", "rcv-err": "rcv_err", "undersize": "undersize",
             "outdiscards": "out_discards", "single-col": "single_col", "multi-col": "multi_col", "late-col": "late_col",
             "excess-col": "excess_col", "carri-sen": "carrier_sense", "runts": "runts"}
_INPUT_KEYS = ("fcs_err", "align_err", "rcv_err", "runts", "undersize")
_SCORE_KEYS = _INPUT_KEYS + ("xmit_err", "late_col", "excess_col")


def parse_counters_errors(text):
    ports: dict[str, dict] = {}
    cols = None
    for line in str(text or "").splitlines():
        tok = line.split()
        if not tok:
            cols = None
            continue
        if tok[0].lower() == "port" and len(tok) > 1:
            cols = [_ERR_KEYS.get(x.lower()) for x in tok[1:]]
            continue
        if cols and len(tok) == len(cols) + 1 and all(x.isdigit() for x in tok[1:]):
            p = ports.setdefault(tok[0], {"port": tok[0]})
            for k, v in zip(cols, tok[1:]):
                if k:
                    p[k] = int(v)
    if not ports:
        return None
    for p in ports.values():
        p["input_errors"] = sum(p.get(k, 0) for k in _INPUT_KEYS)
        p["score"] = sum(p.get(k, 0) for k in _SCORE_KEYS)
    return {"ports": ports}


_LONGIF = (("TwentyFiveGigE", "Twe"), ("FortyGigabitEthernet", "Fo"), ("HundredGigE", "Hu"), ("TwoGigabitEthernet", "Tw"),
           ("TwoFiveGigabitEthernet", "Tw"), ("FiveGigabitEthernet", "Fi"), ("TenGigabitEthernet", "Te"), ("GigabitEthernet", "Gi"))


def long_ifname(short):
    m = re.match(r"^([A-Za-z]+)(\d.*)$", short or "")
    if not m:
        return short
    for long, s in _LONGIF:
        if m.group(1) == s:
            return long + m.group(2)
    return short


_STATUS = re.compile(r"^(?P<port>\S+)\s+(?P<desc>.*?)\s*(?P<status>connected|notconnec\w*|disabled|err-disabled|inactive|suspended|monitoring|routed|"
                     r"sfp-config-mismatch|faulty)\s+(?P<vlan>\S+)\s+(?P<duplex>\S+)\s+(?P<speed>\S+)\s*(?P<type>.*)$")


def parse_interfaces_status(text):
    out = []
    for line in str(text or "").splitlines():
        m = _STATUS.match(line.rstrip())
        if not m or m.group("port").lower() == "port":
            continue
        typ = m.group("type").strip()
        port = m.group("port")
        long = long_ifname(port)
        parts = re.search(r"(\d+)/(\d+)/(\d+)$", port)
        mid = parts.group(2) if parts else None
        copper = "baset" in typ.lower() or (typ.lower() in ("", "unknown") and mid == "0")
        out.append({"port": port, "interface": long, "status": m.group("status"), "speed": m.group("speed"), "type": typ,
                    "copper": bool(copper), "uplink": mid == "1"})
    return out or None


def parse_route(text):
    t = str(text or "")
    if re.search(r"not in (table|the table)|% (Network|Subnet) not", t, re.I):
        return {"found": False}
    m = re.search(r"Routing entry for (\S+)", t)
    if not m:
        return None
    via = re.search(r'Known via "([^"]+)", distance (\d+), metric (\d+)', t)
    hops = [{"next_hop": a, "interface": i or None} for a, i in
            re.findall(r"^\s*\*\s+((?:\d{1,3}\.){3}\d{1,3}|[0-9A-Fa-f:]{3,39})(?:,.*?via\s+(\S+))?\s*$", t, re.M)]
    attached = re.findall(r"directly connected, via ([\w/.\-]+)", t)
    return {"found": True, "prefix": m.group(1).rstrip(","), "protocol": via.group(1) if via else None,
            "distance": int(via.group(2)) if via else None, "metric": int(via.group(3)) if via else None,
            "next_hops": hops[:8], "connected_via": attached[:4]}


def parse_cef(text):
    t = str(text or "")
    if not t.strip():
        return None
    out = {"drop": bool(re.search(r"\bdrop\b", t)), "receive": bool(re.search(r"\breceive\b", t)),
           "nexthops": [{"next_hop": a, "interface": i} for a, i in re.findall(r"nexthop (\S+) (\S+)", t)][:8],
           "attached": re.findall(r"attached to (\S+)", t)[:4]}
    pre = re.search(r"^(\S+/\d+)", t, re.M)
    out["prefix"] = pre.group(1) if pre else None
    if not (out["prefix"] or out["nexthops"] or out["attached"] or out["drop"] or out["receive"]):
        return None
    return out


def parse_arp(text):
    t = str(text or "")
    m = re.search(r"^Internet\s+(\S+)\s+(\S+)\s+(\S+)\s+\S+\s+(\S+)", t, re.M)
    if m:
        return {"found": True, "ip": m.group(1), "age": m.group(2), "mac": m.group(3).lower(), "interface": m.group(4)}
    n = re.search(r"^(\S+)\s+\d+\s+(" + _MAC.pattern + r")\s+(\S+)\s+(\S+)", t, re.M)   # IPv6 neighbour table
    if n:
        return {"found": True, "ip": n.group(1), "mac": n.group(2).lower(), "interface": n.group(4)}
    return {"found": False} if t.strip() else None


def parse_mac_table(text):
    rows = [{"vlan": a, "mac": b.lower(), "type": c, "port": d}
            for a, b, c, d in re.findall(r"^\s*(\d+|All)\s+(" + _MAC.pattern + r")\s+(\S+)\s+(\S+)", str(text or ""), re.M)]
    return {"found": bool(rows), "entries": rows[:8]} if str(text or "").strip() else None


# ------------------------------------------------------------------ limits
class RateLimiter:
    """At most one probe per `min_gap` seconds and `per_minute` per minute, across every caller (chat, peers, dashboard)."""
    def __init__(self, min_gap=3.0, per_minute=20, clock=time.time):
        self.min_gap, self.per_minute, self.clock = min_gap, per_minute, clock
        self._t: deque = deque()
        self._lock = threading.Lock()

    def take(self):
        with self._lock:
            now = self.clock()
            while self._t and now - self._t[0] >= 60:
                self._t.popleft()
            if self._t and now - self._t[-1] < self.min_gap:
                raise PolicyError("rate_limited", f"Diagnostics are rate limited; retry in {self.min_gap - (now - self._t[-1]):.0f}+ s.")
            if len(self._t) >= self.per_minute:
                raise PolicyError("rate_limited", f"At most {self.per_minute} diagnostics per minute; retry shortly.")
            self._t.append(now)


# ------------------------------------------------------------------ service
class DiagService:
    def __init__(self, run_diag, run_show, audit=None, clock=time.time, limiter=None, light=None):
        self.run_diag, self.run_show, self.audit, self.clock = run_diag, run_show, audit, clock
        self.limiter = limiter or RateLimiter(clock=clock)
        self.light = light or RateLimiter(min_gap=0.5, per_minute=60, clock=clock)   # read-only shows: cheap but still bounded
        self.history: deque = deque(maxlen=HISTORY_MAX)
        self._cache: dict[str, tuple] = {}
        self._prev_err: tuple | None = None
        self._lock = threading.Lock()

    # -- audit ---------------------------------------------------------
    def _audit(self, session, action, outcome, target, **extra):
        if self.audit is not None:
            s = session or {}
            self.audit.record(action, outcome, actor=s.get("user", "system"), target=target, session=s.get("id"), **extra)

    def _gate(self, limiter, session, action, target):
        try:
            limiter.take()
        except PolicyError as exc:
            self._audit(session, action, "refused", target, reason=exc.code)
            raise

    def _refuse(self, session, action, target, exc):
        self._audit(session, action, "refused", str(target)[:80], reason=exc.code)
        raise exc

    # -- probes --------------------------------------------------------
    def ping(self, session, target, vrf=None, repeat=None, size=None):
        try:
            cmd, v = build_ping(target, vrf, repeat, size)
        except PolicyError as exc:
            self._refuse(session, "diag.ping", target, exc)
        self._gate(self.limiter, session, "diag.ping", v["target"])
        try:
            raw = self.run_diag(cmd, v["wait"])
        except DeviceError as exc:
            self._audit(session, "diag.ping", "failed", v["target"], reason=exc.code)
            raise
        text = clean(raw, cmd)
        parsed = parse_ping(text)
        self._remember({"kind": "ping", "target": v["target"], "vrf": v["vrf"], "ok": bool(parsed and parsed["received"]),
                        "loss_pct": parsed and parsed["loss_pct"], "min_ms": parsed and parsed["min_ms"],
                        "avg_ms": parsed and parsed["avg_ms"], "max_ms": parsed and parsed["max_ms"]}, session)
        self._audit(session, "diag.ping", "ok", v["target"], vrf=v["vrf"], repeat=v["repeat"], size=v["size"],
                    loss_pct=parsed and parsed["loss_pct"])
        return {"kind": "ping", "command": cmd, "target": v["target"], "vrf": v["vrf"], "parsed": parsed, "raw": text, "note": None if parsed else _note(text)}

    def trace(self, session, target, vrf=None, max_ttl=None):
        try:
            cmd, v = build_trace(target, vrf, max_ttl)
        except PolicyError as exc:
            self._refuse(session, "diag.trace", target, exc)
        self._gate(self.limiter, session, "diag.trace", v["target"])
        try:
            raw = self.run_diag(cmd, v["wait"])
        except DeviceError as exc:
            self._audit(session, "diag.trace", "failed", v["target"], reason=exc.code)
            raise
        complete = bool(re.search(r"\n\S+#\s*$", str(raw or "").replace("\r", "")))
        text = clean(raw, cmd)
        parsed = parse_trace(text)
        self._remember({"kind": "trace", "target": v["target"], "vrf": v["vrf"], "ok": bool(parsed and parsed["reached"]),
                        "hops": [{"hop": h["hop"], "addr": (h["addrs"] or ["*"])[0], "ms": (round(sum(h["rtt_ms"]) / len(h["rtt_ms"])) if h["rtt_ms"] else None)}
                                 for h in (parsed["hops"] if parsed else [])][:TTL_MAX],
                        "silent_from": parsed and parsed["silent_from"]}, session)
        self._audit(session, "diag.trace", "ok", v["target"], vrf=v["vrf"], max_ttl=v["max_ttl"], reached=bool(parsed and parsed["reached"]))
        return {"kind": "trace", "command": cmd, "target": v["target"], "vrf": v["vrf"], "parsed": parsed, "raw": text,
                "complete": complete, "note": None if parsed else _note(text)}

    def _remember(self, entry, session):
        entry.update(at=self.clock(), by=(session or {}).get("user", "system"))
        with self._lock:
            self.history.append(entry)

    def history_list(self):
        with self._lock:
            return list(self.history)[::-1]

    # -- read-only lookups ---------------------------------------------
    def _show(self, cmd, session, action):
        try:
            return clean(self.run_show(check_show(cmd)), cmd)
        except DeviceError as exc:
            self._audit(session, action, "failed", cmd[:80], reason=exc.code)
            raise

    def show_cached(self, cmd, max_age=CARD_CACHE_S):
        """(text, fresh): a plain show command, reused for max_age seconds so a dashboard cannot hammer the switch."""
        now = self.clock()
        hit = self._cache.get(cmd)
        if hit and now - hit[0] < max_age:
            return hit[1], False
        text = clean(self.run_show(check_show(cmd)), cmd, cap=60000)
        self._cache[cmd] = (now, text)
        return text, True

    def lookup(self, session, target, vrf=None):
        try:
            t, v = valid_literal_ip(target), valid_vrf(vrf)
        except PolicyError as exc:
            self._refuse(session, "diag.lookup", target, exc)
        self._gate(self.light, session, "diag.lookup", t)
        six = ":" in t
        vr = f"vrf {v} " if v else ""
        c_route = f"show ipv6 route {vr}{t}" if six else f"show ip route {vr}{t}"
        c_cef = f"show ipv6 cef {vr}{t}" if six else f"show ip cef {vr}{t}"
        c_nb = f"show ipv6 neighbors {vr}{t}" if six else f"show ip arp {vr}{t}"
        out = {"kind": "lookup", "target": t, "vrf": v}
        for key, cmd, parser in (("route", c_route, parse_route), ("cef", c_cef, parse_cef), ("neighbor", c_nb, parse_arp)):
            raw = self._show(cmd, session, "diag.lookup")
            out[key] = {"command": cmd, "parsed": parser(raw), "raw": raw[:1500]}
        mac = ((out["neighbor"]["parsed"] or {}).get("mac"))
        if mac and _MAC.fullmatch(mac):
            cmd = f"show mac address-table address {mac}"
            raw = self._show(cmd, session, "diag.lookup")
            out["mac"] = {"command": cmd, "parsed": parse_mac_table(raw), "raw": raw[:1500]}
        self._audit(session, "diag.lookup", "ok", t, vrf=v)
        return out

    def optics(self, session, interface=None, max_age=20):
        i = valid_ifname(interface) if interface not in (None, "") else None
        self._gate(self.light, session, "diag.optics", i or "all")
        cmd = f"show interfaces {i} transceiver detail" if i else "show interfaces transceiver detail"
        raw, _ = self._cached_or_show(cmd, session, "diag.optics", max_age)
        parsed = parse_transceiver(raw)
        ports = []
        for p in (parsed or {"ports": {}})["ports"].values():
            w = optics_warnings(p)
            ports.append({**p, "warnings": w, "low_light": bool(w)})
        self._audit(session, "diag.optics", "ok", i or "all")
        return {"kind": "optics", "command": cmd, "parsed": parsed and {"ports": ports, "absent": parsed["absent"]}, "raw": raw[:3000]}

    def errors(self, session, interface=None, max_age=20):
        i = valid_ifname(interface) if interface not in (None, "") else None
        self._gate(self.light, session, "diag.errors", i or "all")
        cmd = f"show interfaces {i} counters errors" if i else "show interfaces counters errors"
        raw, _ = self._cached_or_show(cmd, session, "diag.errors", max_age)
        parsed = parse_counters_errors(raw)
        ranked = sorted(parsed["ports"].values(), key=lambda p: -p["score"])[:20] if parsed else []
        self._audit(session, "diag.errors", "ok", i or "all")
        return {"kind": "errors", "command": cmd, "parsed": parsed and {"ranked": ranked}, "raw": raw[:3000]}

    def _cached_or_show(self, cmd, session, action, max_age):
        try:
            return self.show_cached(cmd, max_age)
        except DeviceError as exc:
            self._audit(session, action, "failed", cmd[:80], reason=exc.code)
            raise

    # -- dashboard-side snapshot of error counters (rising detection) ----
    def errors_with_delta(self, parsed, fresh):
        """Annotate each port with the change since the previous FRESH read; the baseline only moves on a fresh read."""
        prev = self._prev_err
        ports = []
        for p in sorted(parsed["ports"].values(), key=lambda p: -p["score"]):
            q = dict(p)
            old = (prev[1].get(p["port"]) if prev else None)
            q["delta_input"] = (p["input_errors"] - old["input_errors"]) if old else None
            q["rising"] = bool(old and q["delta_input"] > 0)
            ports.append(q)
        if fresh:
            self._prev_err = (self.clock(), {p["port"]: {"input_errors": p["input_errors"]} for p in parsed["ports"].values()})
        return ports


def service(rt) -> DiagService:
    s = getattr(rt, "_diag", None)
    if s is None:
        s = DiagService(lambda c, w: rt.device().diag(c, w), lambda c: rt.device().show(c), audit=getattr(rt, "audit", None))
        rt._diag = s
    return s

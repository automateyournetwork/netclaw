"""LLM usage store for the Edge Border (spec 9000, T097). Bounded, append-only, no prompt text ever.

Layout under <data>/usage (dir 0700, files 0600):
  raw.jsonl      one event per line, last 24 h:  {ts, role, provider, model, in, out, cached, ms, ok, src, known}
  hourly.jsonl   rolled-up hourly buckets, last 7 d: {h, role, provider, model, n, err, in, out, cached, unknown, ms_sum, src}
  offsets.json   incremental read positions for OpenClaw session files
Events older than 24 h are folded into hourly buckets on write (compaction); buckets older than 7 d are dropped.

Sources (`src`): "gateway" = the `usage` field of the Border gateway's chat completion; "session" = OpenClaw session
files. A chat turn is ALSO an agent turn in the Border's session, so once any session-sourced events exist, gateway events
contribute turns/latency/errors but NOT tokens (no double counting). Unknown usage is `known=False` and is shown as unknown.

UNCONFIRMED: the OpenClaw session file format was not observable from this repo. The parser accepts the fields below on
any JSON line (anywhere in the object): a `usage` dict with input/output/cacheRead (or input_tokens/output_tokens/
cache_read_input_tokens, prompt_tokens/completion_tokens), plus `model`/`provider` and a `timestamp`. Confirm on a real box.
"""
from __future__ import annotations
import glob
import json
import os
import threading
import time
from pathlib import Path

RAW_S, HOURLY_S = 24 * 3600, 7 * 24 * 3600
MAX_RAW_LINES = 20000
_lock = threading.Lock()
_last_compact = {}


def data_dir(env=None) -> Path:
    e = env if env is not None else os.environ
    return Path(e.get("NETCLAW_EDGE_DATA") or e.get("NETCLAW_DATA") or "/var/lib/netclaw")


def _dir(env=None) -> Path:
    d = data_dir(env) / "usage"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def _write_private(p: Path, text: str, mode="w"):
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | (os.O_APPEND if mode == "a" else os.O_TRUNC), 0o600)
    with os.fdopen(fd, mode) as f:
        f.write(text)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def _int(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else None


def parse_usage(u) -> dict | None:
    """A provider/OpenClaw usage dict -> {in,out,cached} or None when nothing recognisable (=> unknown, never zero)."""
    if not isinstance(u, dict):
        return None
    pick = lambda *ks: next((x for x in (_int(u.get(k)) for k in ks) if x is not None), None)
    i, o = pick("input", "input_tokens", "prompt_tokens", "inputTokens"), pick("output", "output_tokens", "completion_tokens", "outputTokens")
    c = pick("cacheRead", "cache_read", "cache_read_input_tokens", "cached_tokens", "cacheReadTokens")
    if c is None and isinstance(u.get("prompt_tokens_details"), dict):
        c = _int(u["prompt_tokens_details"].get("cached_tokens"))
    if i is None and o is None:
        return None
    return {"in": i or 0, "out": o or 0, "cached": c or 0}


def record(role: str, model: str = "", provider: str = "", usage=None, ms: int | None = None, ok: bool = True,
           src: str = "gateway", ts: float | None = None, env=None) -> bool:
    """Append one event. Never raises; returns False if the store is unwritable (the card's ISSUES reports that)."""
    try:
        u = parse_usage(usage) if not (isinstance(usage, dict) and "in" in usage and "out" in usage) else usage
        ev = {"ts": round(ts or time.time(), 3), "role": str(role)[:64], "provider": str(provider or "")[:48], "model": str(model or "")[:96],
              "in": (u or {}).get("in", 0), "out": (u or {}).get("out", 0), "cached": (u or {}).get("cached", 0),
              "ms": int(ms) if ms is not None else None, "ok": bool(ok), "src": src, "known": u is not None}
        with _lock:
            d = _dir(env)
            _write_private(d / "raw.jsonl", json.dumps(ev, separators=(",", ":")) + "\n", "a")
            _maybe_compact(d)
        return True
    except Exception:   # noqa: BLE001  accounting must never break a chat turn
        return False


def _read(p: Path) -> list:
    out = []
    try:
        with p.open("rb") as lines:
            for ln in lines:
                try:
                    x = json.loads(ln)
                    if isinstance(x, dict):
                        out.append(x)
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def _hour(ts) -> int:
    return int(ts // 3600) * 3600


def _fold(buckets: dict, ev: dict):
    k = (_hour(ev["ts"]), ev["role"], ev["provider"], ev["model"], ev.get("src", "gateway"))
    b = buckets.setdefault(k, {"h": k[0], "role": k[1], "provider": k[2], "model": k[3], "src": k[4], "n": 0, "err": 0, "in": 0, "out": 0,
                               "cached": 0, "unknown": 0, "ms_sum": 0, "ms_n": 0})
    b["n"] += 1
    b["err"] += 0 if ev.get("ok", True) else 1
    if ev.get("known", True):
        b["in"] += ev.get("in", 0); b["out"] += ev.get("out", 0); b["cached"] += ev.get("cached", 0)
    else:
        b["unknown"] += 1
    if ev.get("ms") is not None:
        b["ms_sum"] += ev["ms"]; b["ms_n"] += 1


def _maybe_compact(d: Path, force=False):
    now = time.time()
    if not force and now - _last_compact.get(str(d), 0) < 300:
        return
    _last_compact[str(d)] = now
    raw = _read(d / "raw.jsonl")
    keep = [e for e in raw if e.get("ts", 0) >= now - RAW_S]
    old = [e for e in raw if e.get("ts", 0) < now - RAW_S]
    if len(keep) > MAX_RAW_LINES:   # bound: fold the oldest overflow too
        old += keep[:-MAX_RAW_LINES]; keep = keep[-MAX_RAW_LINES:]
    if not old and len(raw) == len(keep):
        return
    buckets = {}
    for b in _read(d / "hourly.jsonl"):
        if b.get("h", 0) >= now - HOURLY_S:
            buckets[(b["h"], b["role"], b["provider"], b["model"], b.get("src", "gateway"))] = b
    for e in old:
        _fold(buckets, e)
    _write_private(d / "hourly.jsonl", "".join(json.dumps(b, separators=(",", ":")) + "\n" for b in buckets.values()))
    _write_private(d / "raw.jsonl", "".join(json.dumps(e, separators=(",", ":")) + "\n" for e in keep))


def compact(env=None):
    with _lock:
        _maybe_compact(_dir(env), force=True)


# ---- OpenClaw session ingest (format UNCONFIRMED, see module docstring) ----
def _find_usage(o, depth=0):
    if depth > 6:
        return None
    if isinstance(o, dict):
        if isinstance(o.get("usage"), dict) and parse_usage(o["usage"]):
            return o
        for v in o.values():
            r = _find_usage(v, depth + 1)
            if r is not None:
                return r
    elif isinstance(o, list):
        for v in o[:50]:
            r = _find_usage(v, depth + 1)
            if r is not None:
                return r
    return None


def _ts(o) -> float:
    v = o.get("timestamp") or o.get("ts") or o.get("time") or (o.get("message") or {}).get("timestamp") if isinstance(o, dict) else None
    if isinstance(v, (int, float)):
        return v / 1000 if v > 1e11 else float(v)
    if isinstance(v, str):
        try:
            import calendar
            return calendar.timegm(time.strptime(v[:19], "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            pass
    return time.time()


def parse_session_line(line: str):
    """One session-file line -> event dict (without role) or None. Pure."""
    try:
        o = json.loads(line)
    except ValueError:
        return None
    n = _find_usage(o)
    if n is None:
        return None
    u = parse_usage(n["usage"])
    err = str(n.get("stopReason") or n.get("stop_reason") or "").lower() == "error" or bool(n.get("errorMessage"))
    return {"ts": _ts(o), "model": str(n.get("model") or (o.get("message") or {}).get("model") or ""), "provider": str(n.get("provider") or ""),
            "usage": u, "ok": not err}


def session_files(home: Path) -> list:
    pats = [str(home / "agents" / "*" / "sessions" / "*.jsonl"), str(home / "sessions" / "*.jsonl"), str(home / "*" / "sessions" / "*.jsonl")]
    return sorted({f for p in pats for f in glob.glob(p)})


def ingest_sessions(homes: dict, env=None, max_bytes=2_000_000) -> dict:
    """homes: {role: Path}. Reads only bytes appended since the last call. Returns {"events": n, "files": n}. Never raises."""
    n_ev = n_files = 0
    try:
        with _lock:
            d = _dir(env)
        offp = d / "offsets.json"
        try:
            offs = json.loads(offp.read_text())
        except (OSError, ValueError):
            offs = {}
        for role, home in homes.items():
            for f in session_files(Path(home)):
                try:
                    size = os.path.getsize(f)
                except OSError:
                    continue
                start = offs.get(f, 0)
                if size < start:
                    start = 0   # truncated/rotated
                if size == start:
                    continue
                with open(f, "rb") as fh:
                    fh.seek(start)
                    chunk = fh.read(max_bytes)
                cut = chunk.rfind(b"\n")
                if cut < 0:
                    continue   # incomplete last line: wait
                for ln in chunk[:cut].decode("utf-8", "replace").splitlines():
                    ev = parse_session_line(ln)
                    if ev:
                        record(role, ev["model"], ev["provider"], ev["usage"], None, ev["ok"], "session", ev["ts"], env)
                        n_ev += 1
                offs[f] = start + cut + 1
                n_files += 1
        _write_private(offp, json.dumps(offs))
    except Exception:   # noqa: BLE001
        pass
    return {"events": n_ev, "files": n_files}


def homes_for(env=None) -> dict:
    base = data_dir(env)
    h = {"border": base / "border"}
    md = base / "members"
    if md.is_dir():
        for m in sorted(md.iterdir())[:32]:
            if m.is_dir():
                h[f"member:{m.name}"] = m
    return h


# ---- prices & summary ----
def load_prices(path=None) -> dict:
    cands = [Path(path)] if path else [Path(__file__).resolve().parents[2] / "config" / "model-prices.json", Path("/var/lib/netclaw/src/config/model-prices.json")]
    for p in cands:
        try:
            return json.loads(p.read_text()).get("models", {})
        except (OSError, ValueError):
            continue
    return {}


def _configured_models(env) -> dict:
    """role -> the model that role is configured to use (<data>/model-settings.json, else the env defaults). Used ONLY to label turns whose own
    log line carried no model name; never to price them."""
    out = {}
    try:
        import model_config
        raw = json.loads((data_dir(env) / model_config.SETTINGS_FILE).read_text())
    except Exception:
        raw = {}
    border = raw.get("border") or (env or {}).get("NETCLAW_EDGE_MODEL")
    member_default = raw.get("member_default") or (env or {}).get("NETCLAW_MEMBER_MODEL")
    if border:
        out["border"] = out["chat"] = str(border)
    if member_default:
        for m in ("cve", "psirt", "netbox", "pyats", "jev"):
            out[f"member:{m}"] = str(member_default)
    for m, v in (raw.get("members") or {}).items():
        if isinstance(v, str):
            out[f"member:{m}"] = v
    return out


def cost_of(prices: dict, provider: str, model: str, i: int, o: int, cached: int):
    """Estimated USD, or None (= unknown) if the model has no price entry."""
    p = prices.get(f"{provider}/{model}") or prices.get(model)
    if not p and "/" in model:
        p = prices.get(model)
    if not p:
        return None
    cached = min(cached, i)
    return ((i - cached) * p["input"] + cached * p.get("cache_read", p["input"]) + o * p["output"]) / 1e6


def _pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def summary(env=None, now=None, prices=None) -> dict:
    now = now or time.time()
    prices = load_prices() if prices is None else prices
    d = data_dir(env) / "usage"
    raw, hourly = _read(d / "raw.jsonl"), _read(d / "hourly.jsonl")
    have_session = any(e.get("src") == "session" for e in raw) or any(b.get("src") == "session" for b in hourly)
    rows = []   # normalised: h, role, provider, model, n, err, in, out, cached, unknown, ms[], src
    for e in raw:
        rows.append({"h": _hour(e["ts"]), "role": e["role"], "provider": e.get("provider", ""), "model": e.get("model", ""), "n": 1,
                     "err": 0 if e.get("ok", True) else 1, "in": e["in"] if e.get("known", True) else 0, "out": e["out"] if e.get("known", True) else 0,
                     "cached": e.get("cached", 0) if e.get("known", True) else 0, "unknown": 0 if e.get("known", True) else 1,
                     "ms": [e["ms"]] if e.get("ms") is not None else [], "ms_sum": 0, "src": e.get("src", "gateway"), "ts": e["ts"]})
    for b in hourly:
        rows.append({**b, "ms": [], "ts": b["h"]})
    day0, week0 = now - 86400, now - 7 * 86400
    inferred = _configured_models(env)

    def agg(since):
        t = {"turns": 0, "err": 0, "in": 0, "out": 0, "cached": 0, "unknown": 0, "cost": 0.0, "cost_unknown_tokens": 0}
        by_role, by_model, lat = {}, {}, []
        for r in rows:
            if r["ts"] < since and r["h"] + 3600 <= since:
                continue
            tok = not (have_session and r["src"] == "gateway")   # tokens from session files only, when available
            ri, ro, rc = (r["in"], r["out"], r["cached"]) if tok else (0, 0, 0)
            t["turns"] += r["n"]; t["err"] += r["err"]; t["in"] += ri; t["out"] += ro; t["cached"] += rc
            t["unknown"] += r["unknown"] if tok else 0
            lat += r["ms"]
            c = cost_of(prices, r["provider"], r["model"], ri, ro, rc) if (ri or ro) else 0.0
            if c is None:
                t["cost_unknown_tokens"] += ri + ro
            else:
                t["cost"] += c
            mk = f"{r['provider']}/{r['model']}".strip("/")
            if not mk:   # a turn whose log line names no model: show the model the role is CONFIGURED to use, labelled inferred; the price stays unknown (c above)
                inf = inferred.get(r["role"])
                mk = f"{inf} (inferred)" if inf else "unknown"
            for k, m in ((r["role"], by_role), (mk, by_model)):
                x = m.setdefault(k, {"name": k, "turns": 0, "in": 0, "out": 0, "cached": 0, "cost": 0.0, "cost_known": True})
                x["turns"] += r["n"]; x["in"] += ri; x["out"] += ro; x["cached"] += rc
                if c is None:
                    x["cost_known"] = False
                else:
                    x["cost"] += c
        t["cost"] = round(t["cost"], 4) if not t["cost_unknown_tokens"] else (round(t["cost"], 4) if t["cost"] else None)
        t["cost_partial"] = bool(t["cost_unknown_tokens"]) and t["cost"] is not None
        t["error_rate"] = round(t["err"] / t["turns"], 3) if t["turns"] else None
        t["p50_ms"], t["p95_ms"] = _pct(lat, .5), _pct(lat, .95)
        srt = lambda m: sorted(({**v, "cost": round(v["cost"], 4) if v["cost_known"] else None} for v in m.values()), key=lambda v: -(v["in"] + v["out"]))
        return t, srt(by_role), srt(by_model)

    today, roles, models = agg(day0)
    week, wroles, wmodels = agg(week0)
    hours = []
    h0 = _hour(now) - 23 * 3600
    for i in range(24):
        h = h0 + i * 3600
        hi = ho = hn = he = 0
        for r in rows:
            if r["h"] == h and not (have_session and r["src"] == "gateway"):
                hi += r["in"]; ho += r["out"]; hn += r["n"]; he += r["err"]
        hours.append({"h": h, "in": hi, "out": ho, "n": hn, "err": he})
    return {"available": True, "now": now, "today": today, "week": week, "roles": roles, "models": models, "week_roles": wroles,
            "week_models": wmodels, "hours": hours, "token_source": "session" if have_session else "gateway",
            "prices_status": "ESTIMATE - owner to confirm", "session_format": "unconfirmed" if have_session else "no session data yet",
            "events": len(raw), "empty": not raw and not hourly}


def writable(env=None) -> bool:
    try:
        d = _dir(env)
        t = d / ".w"
        _write_private(t, "x")
        t.unlink()
        return True
    except OSError:
        return False

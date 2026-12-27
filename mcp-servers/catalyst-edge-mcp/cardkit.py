"""Shared plumbing for the spec 9000 read-only cards (not a card itself: no ext_ prefix, so card_ext never loads it as one).

* run / run_many   read-only `show` commands through the Edge's own device path. EVERY command passes policy.check_show first, so a card can never
                   issue anything but a plain (optionally filtered) show. A command that failed to run returns None (unknown); one that ran and printed
                   nothing returns "" (a real, empty answer): the cards treat those two differently and never show 'healthy' for 'unknown'.
* clean            strips the echoed command line and the trailing prompt that the interactive transport leaves in the text.
* ttl              a tiny per-key cache with single-flight, so the dashboard poll, the findings registry and the history sampler share one device read.
* js               wraps a card's body renderer with the common top: unavailable state, the one-sentence explanation first, then the findings.
"""
from __future__ import annotations
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import policy

RETRY_PAUSE_S = 2.0
_PROMPT = re.compile(r"^\S+#\s*$")
_PROMPT_TAIL = re.compile(r"\n?\S+#\s*$")
_CLI_ERR = re.compile(r"^\s*(%\s*(Invalid|Incomplete|Ambiguous|Unrecognized|Authorization failed|Command authorization)|\^$)", re.M | re.I)
_LONG = {"Gi": "GigabitEthernet", "Te": "TenGigabitEthernet", "Ap": "AppGigabitEthernet", "Twe": "TwentyFiveGigE", "Tw": "TwoGigabitEthernet",
         "Fi": "FiveGigabitEthernet", "Fo": "FortyGigabitEthernet", "Hu": "HundredGigE", "Fa": "FastEthernet", "Po": "Port-channel"}


def clean(text, cmd=None) -> str:
    """Drop the echoed command (first line) and the trailing prompt; keep everything else untouched."""
    t = str(text or "").replace("\r", "")
    lines = t.split("\n")
    if lines and cmd and re.sub(r"\s+", " ", lines[0]).strip().endswith(re.sub(r"\s+", " ", cmd).strip()):
        lines = lines[1:]
    elif lines and re.match(r"^\S*#?show\s", lines[0]):
        lines = lines[1:]
    while lines and (not lines[-1].strip() or _PROMPT.match(lines[-1].strip())):
        lines.pop()
    if lines and _PROMPT_TAIL.search("\n" + lines[-1]) and re.match(r"^\S+#\s*$", lines[-1].strip()):
        lines.pop()
    return "\n".join(lines)


def is_error(text) -> bool:
    return bool(_CLI_ERR.search(str(text or "")))


def run(rt, cmd):
    """-> cleaned text ("" = ran, printed nothing), or None when the command could not be run or the device refused it."""
    try:
        policy.check_show(cmd)
    except Exception:   # noqa: BLE001  refused: never sent
        return None
    out = None
    for attempt in range(2):          # the switch sometimes drops a session mid-command: one retry, then 'unknown'
        try:
            out = clean(rt.device().t.run(cmd), cmd)
            break
        except Exception:   # noqa: BLE001  unreachable device: unknown, never a guess
            if attempt:
                return None
            time.sleep(RETRY_PAUSE_S)
    return None if is_error(out) else out


def run_many(rt, cmds, workers=3) -> dict:
    """Run several commands, a few at a time (the switch closes the session after each, so each is its own connection)."""
    cmds = list(cmds)
    if not cmds:
        return {}
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(cmds)))) as ex:
        return dict(zip(cmds, ex.map(lambda c: run(rt, c), cmds)))


def long_name(short) -> str:
    m = re.match(r"^([A-Za-z]+)(\d[\d/\.]*)$", str(short))
    return _LONG.get(m[1], m[1]) + m[2] if m else str(short)


_C: dict = {}
_LOCKS: dict = {}
_GUARD = threading.Lock()


def ttl(key, seconds, fn, now=time.time):
    """Cached fn() for `seconds`; concurrent callers share one run. Only a successful (non-None) result is cached."""
    with _GUARD:
        lock = _LOCKS.setdefault(key, threading.Lock())
    with lock:
        hit = _C.get(key)
        if hit and now() - hit[0] < seconds:
            return hit[1]
        val = fn()
        if val is not None:
            _C[key] = (now(), val)
        return val


def reset_cache() -> None:
    _C.clear()


def pct(n, d) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def js(cid: str, body: str) -> str:
    """Card renderer. `body` is JS source defining `const html = ...;` from `d` using chip()/esc(); everything shown from the device goes through esc().

    Top of every card: unavailable state, the one-sentence explanation, then the findings (worst first). Then the card's own detail."""
    return ("d => {const el=document.getElementById('" + cid + "_body');"
            "if(!d||d.available===false){el.innerHTML='<span class=mut>Unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}"
            "const chip=(t,c)=>'<span class=\"chip '+esc(c)+'\">'+esc(t)+'</span>';"
            "const sevc={critical:'bad',warning:'warn',ok:'ok',info:''};"
            "const hb=n=>n==null?'?':n>=1e9?(n/1e9).toFixed(2)+' GB':n>=1e6?(n/1e6).toFixed(1)+' MB':n>=1e3?(n/1e3).toFixed(1)+' kB':n+' B';"
            "const cell=c=>(c&&c.chip)?chip(c.chip[0],c.chip[1]):esc(c);"
            "const tab=(h,r)=>r.length?'<table><tr>'+h.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr>'+r.map(row=>'<tr>'+row.map(c=>'<td>'+cell(c)+'</td>').join('')+'</tr>').join('')+'</table>':'';"
            "const h3=t=>'<h3>'+esc(t)+'</h3>';"
            "let html='';" + body +
            ";const ex=d.explain?'<p>'+esc(d.explain)+'</p>':'';"
            "const fl=(d.findings||[]).map(f=>'<div class=row>'+chip(f.severity,sevc[f.severity]||'')+' '+esc(f.text)+(f.evidence?' <span class=mut>('+esc(f.evidence)+')</span>':'')+'</div>').join('');"
            "el.innerHTML=ex+fl+html}")


_PREV: dict = {}


def delta(key, value, now=time.time):
    """Counter growth since the previous read of `key` in this process: (growth, seconds) or (None, None) the first time / after a reset."""
    t = now()
    prev = _PREV.get(key)
    _PREV[key] = (t, value)
    if prev is None or value is None or prev[1] is None or value < prev[1]:
        return None, None
    return value - prev[1], t - prev[0]


def human_bytes(n) -> str:
    n = float(n or 0)
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if n >= div:
            return f"{n / div:.1f} {unit}"
    return f"{int(n)} B"


def key(rt, name) -> str:
    """Cache / delta key scoped to one runtime, so two Edges (or a test and a background thread) never share state."""
    return f"{id(rt)}:{name}"

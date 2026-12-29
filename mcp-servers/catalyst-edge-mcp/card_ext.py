"""Card extension point for /edge (spec 9000): a feature drops in ONE module and appears as a card, with no edits to hud_page/edge_app.

A feature module `ext_<name>.py` defines:
    ID      str   short id, [a-z0-9_]+                      (route: GET /edge/api/ext/<ID>, session-guarded, read-only)
    TITLE   str   card heading
    WIDTH   int   grid columns 3..12 (default 6)
    HTML    str   inner HTML of the card body (ids must be prefixed with the ID, e.g. id="stp_body")
    JS      str   a JS function EXPRESSION that takes the collector's dict and renders it, e.g.  `d => { ... }`
    collect(rt)   -> dict   read-only; may call rt.device().t.run("show ...") ; must catch its own errors and return
                            {"available": False, "error": "..."} rather than raise.  Runs in a worker thread.
    EVERY       int   refresh seconds (default 30)
Optional:  CAP  capability key (string) to hide the card when the device lacks it.

`registry()` imports every ext_*.py once. `page_html()` / `page_js()` feed hud_page; `collect(rt, id)` feeds the route.
Every card gets a Why? button here (explain_cards.why_button); GET /edge/api/explain?card=<ID> answers for it.
A broken module is skipped and reported by `problems()`; it never breaks the page.
"""
from __future__ import annotations
import importlib, pkgutil, re, time
import explain_cards
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path

_ID = re.compile(r"^[a-z0-9_]{1,32}$")
_REG: dict | None = None
_PROBLEMS: list = []
_CACHE: dict = {}      # card id -> (timestamp, last collected dict); lets posture reuse what the dashboard already read


def registry() -> dict:
    global _REG
    if _REG is not None:
        return _REG
    reg, _PROBLEMS[:] = {}, []
    here = Path(__file__).parent
    for m in sorted(pkgutil.iter_modules([str(here)]), key=lambda x: x.name):
        if not m.name.startswith("ext_"):
            continue
        try:
            mod = importlib.import_module(m.name)
            cid = str(mod.ID)
            if not _ID.match(cid) or not callable(getattr(mod, "collect", None)) or not str(getattr(mod, "JS", "")).strip():
                raise ValueError("needs ID, collect(rt), JS")
            reg[cid] = mod
        except Exception as exc:   # noqa: BLE001  one bad card must never break the dashboard
            _PROBLEMS.append(f"{m.name}: {type(exc).__name__}: {str(exc)[:100]}")
    _REG = reg
    return reg


def reset() -> None:
    global _REG
    _REG = None


def problems() -> list:
    registry()
    return list(_PROBLEMS)


# Which side-menu section an extension card lives in. A module may set SECTION itself; an unknown card lands in Overview, so a
# new card is never hidden by the menu.
SECTIONS = ("overview", "routing", "security", "interfaces", "telemetry", "members", "change", "model")
DEFAULT_SECTION = {"protocols": "routing", "fhrp": "routing", "vrf": "routing", "stp": "interfaces", "cdp": "interfaces", "qos": "interfaces",
                   "hardware": "interfaces", "monitors": "telemetry", "netflow": "telemetry", "pcap": "telemetry",
                   "diag": "telemetry", "jev": "members", "tokens": "model"}


def section_of(cid, mod) -> str:
    sec = str(getattr(mod, "SECTION", "") or DEFAULT_SECTION.get(cid, "overview"))
    return sec if sec in SECTIONS else "overview"


def page_html() -> str:
    out = []
    for cid, mod in registry().items():
        if getattr(mod, "DASHBOARD", True) is False:      # data-only card (the /edge/viz view reads it): no duplicate card on /edge
            continue
        w = max(3, min(12, int(getattr(mod, "WIDTH", 6))))
        cap = f" data-cap={mod.CAP}" if getattr(mod, "CAP", None) else ""
        title = str(mod.TITLE).replace("<", "&lt;")
        why = explain_cards.why_button(cid, title)      # structural: every extension card gets its Why? button from this wrapper
        out.append(f'<div class="card c{w}" id="ext_{cid}"{cap} data-sec="{section_of(cid, mod)}"><h2>{title} <span class=mut id="ext_{cid}_note"></span> {why}</h2>{getattr(mod, "HTML", "")}</div>')
    return "\n".join(out)


# A card redraw must never touch a form somebody is using: values, ticks, focus, cursor, open fold-outs and scroll positions are kept.
FORM_KEEP_JS = (
    "function _fsBusy(r){const a=document.activeElement;return !!(a&&r.contains(a)&&/^(INPUT|SELECT|TEXTAREA)$/.test(a.tagName))}\n"
    "function _fsSnap(r){const s={f:{},d:[],sc:[],a:null};"
    "r.querySelectorAll('input,select,textarea').forEach(e=>{if(e.id)s.f[e.id]=(e.type==='checkbox'||e.type==='radio')?{c:e.checked}:{v:e.value}});"
    "r.querySelectorAll('details').forEach(e=>s.d.push(e.open));"
    "r.querySelectorAll('*').forEach(e=>{if(e.scrollTop>0||e.scrollLeft>0)s.sc.push([e.id||null,e.scrollTop,e.scrollLeft])});"
    "const a=document.activeElement;if(a&&r.contains(a)&&a.id)s.a={id:a.id,s:a.selectionStart,e:a.selectionEnd};return s}\n"
    "function _fsRestore(r,s){for(const id in s.f){const e=document.getElementById(id);if(!e)continue;const v=s.f[id];if('c' in v)e.checked=v.c;else e.value=v.v}"
    "r.querySelectorAll('details').forEach((e,i)=>{if(s.d[i]!=null)e.open=s.d[i]});"
    "s.sc.forEach(x=>{const e=x[0]&&document.getElementById(x[0]);if(e){e.scrollTop=x[1];e.scrollLeft=x[2]}});"
    "if(s.a){const e=document.getElementById(s.a.id);if(e){e.focus();try{if(s.a.s!=null)e.setSelectionRange(s.a.s,s.a.e)}catch(_){}}}}\n"
)


def page_js() -> str:
    items = []
    for cid, mod in registry().items():
        if getattr(mod, "DASHBOARD", True) is False:
            continue
        items.append(f'"{cid}":{{every:{int(getattr(mod, "EVERY", 30))},render:({mod.JS})}}')
    return "const EXTC={" + ",".join(items) + "};\n" + FORM_KEEP_JS + (
        "const _extAt={};async function loadExt(force){for(const k in EXTC){const c=EXTC[k];if(!force&&Date.now()-(_extAt[k]||0)<c.every*1000)continue;_extAt[k]=Date.now();"
        "let d;try{d=await J('/edge/api/ext/'+k)}catch(e){d={available:false,error:'request failed'}}"
        "const n=document.getElementById('ext_'+k+'_note');const warm=!!(window.NC_WARM&&window.NC_WARM());"
        "const root=(n&&n.closest&&n.closest('.card'))||document.body;"
        # somebody is typing in this card: do not redraw under their hands, look again in ~5 s
        "if(_fsBusy(root)){_extAt[k]=Date.now()-Math.max(0,c.every*1000-5000);continue}"
        # While the app is still settling a failed or unavailable read is 'loading', not 'unavailable': keep what the card shows and ask again in ~15 s.
        "if(d&&d.available===false&&warm){if(n)n.textContent='loading\u2026';_extAt[k]=Date.now()-Math.max(0,c.every*1000-15000);continue}"
        "if(n)n.textContent=d&&d.available===false?'unavailable':'';"
        "const snap=_fsSnap(root);try{c.render(d||{})}catch(e){if(n)n.textContent='render error'}try{_fsRestore(root,snap)}catch(e){}}}\nloadExt(true);setInterval(()=>loadExt(false),5000);\n")


def collect(rt, cid: str, params: dict | None = None) -> dict | None:
    """`params` (optional, already validated by the caller) is only passed to a module that defines collect_with(rt, params); others ignore it.
    A parameterised read is not stored in the shared per-card cache (posture/findings must keep the default read)."""
    mod = registry().get(cid)
    if mod is None:
        return None
    if params and callable(getattr(mod, "collect_with", None)):
        try:
            out = mod.collect_with(rt, dict(params))
            return out if isinstance(out, dict) else {"available": False, "error": "collector returned no data"}
        except Exception as exc:   # noqa: BLE001
            return {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    try:
        out = mod.collect(rt)
        out = out if isinstance(out, dict) else {"available": False, "error": "collector returned no data"}
    except Exception as exc:   # noqa: BLE001
        out = {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    _CACHE[cid] = (time.time(), out)
    return out


def gather_issues(rt, max_age: float = 300.0, budget_s: float = 6.0) -> dict:
    """Issues from every card that defines ISSUES(data), for the posture builder.

    Uses data the dashboard collected within `max_age` seconds; otherwise collects now, in parallel, within `budget_s` seconds in total.
    A card that could not be read in time or is unavailable is reported in `unread` (never silently treated as healthy)."""
    reg = registry()
    now = time.time()
    need = [cid for cid, m in reg.items() if callable(getattr(m, "ISSUES", None)) and not ((_CACHE.get(cid) or (0, 0))[0] and now - _CACHE[cid][0] <= max_age)]
    if need:
        ex = ThreadPoolExecutor(max_workers=4)
        try:
            wait([ex.submit(collect, rt, cid) for cid in need], timeout=budget_s)
        finally:
            ex.shutdown(wait=False, cancel_futures=True)
    issues, unread, hints = [], [], []
    for cid, m in reg.items():
        h = getattr(m, "CHAT_HINT", None)
        if h:
            hints.append(str(h)[:600])
        if not callable(getattr(m, "ISSUES", None)):
            continue
        c = _CACHE.get(cid)
        if not c or time.time() - c[0] > max_age * 4:
            unread.append({"card": cid, "title": str(m.TITLE), "why": "not read in time"})
            continue
        data = c[1]
        if data.get("available") is False:
            unread.append({"card": cid, "title": str(m.TITLE), "why": str(data.get("error") or "unavailable")[:120]})
            continue
        try:
            for i in m.ISSUES(data) or []:
                issues.append({"card": cid, "area": cid, "severity": str(i.get("severity", "attention")), "title": str(i.get("title", ""))[:120],
                               "detail": str(i.get("detail", ""))[:240]})
        except Exception as exc:   # noqa: BLE001
            unread.append({"card": cid, "title": str(m.TITLE), "why": f"issue check failed: {type(exc).__name__}"})
    return {"issues": issues, "unread": unread, "hints": hints}

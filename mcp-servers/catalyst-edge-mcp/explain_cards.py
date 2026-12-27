"""Why? on EVERY card of /edge (spec 9000).

Two jobs, both structural so a new card cannot miss them:

1. `ensure_why(html)` adds a labelled `Why?` button to the header of every `.card` in a page fragment that has none (script bodies are never
   touched).  `card_key()` is the ONE place that decides a card's explain id.  card_ext.page_html() calls `why_button()` for extension cards and
   hud_page ships a small client-side guard (whyEnsure) for cards drawn later by JavaScript.
2. `explain(rt, card)` / `explain_from_ctx(...)` answer GET /edge/api/explain?card=<id> for every card that timeline.explain does not know:
   core cards from the CORE catalogue (a title, what the card shows, which reads feed it, real values) and every card_ext card generically from
   its own collect() data, its human sentence field and its findings.  Unknown ids still return unknown_card (404).

Everything returned is plain data (strings, numbers, lists); the page renders it with textContent only.  Standard library only.
"""
from __future__ import annotations

import html as _html
import inspect
import re
import time

import catclaw_health as ch

_CARD_OPEN = re.compile(r'(<div class="card[^"]*"(?P<attrs>[^>]*)>)(?P<ws>\s*)<h2(?P<h2a>[^>]*)>(?P<h2>.*?)</h2>', re.S)
_SCRIPT = re.compile(r"(<script\b.*?</script>)", re.S | re.I)
_TAG = re.compile(r"<[^>]+>")
SENTENCE_KEYS = ("summary", "sentence", "headline", "message", "note", "reason", "text", "detail", "status_text", "verdict_text")
EXT_FRESH_S = 600


def _attr(attrs: str, name: str) -> str:
    m = re.search(r'(?:^|\s)' + re.escape(name) + r'=(?:"([^"]*)"|(\S+))', attrs)
    return (m.group(1) if m and m.group(1) is not None else (m.group(2) if m else "")) or ""


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:40] or "card"


def card_key(attrs: str, title: str = "") -> str:
    """The explain id of a card: ext_<id> -> <id>; any other id -> that id; else its data-cap (dots to underscores); else a slug of its title."""
    cid = _attr(attrs, "id")
    if cid.startswith("ext_"):
        return cid[4:]
    if cid:
        return cid
    cap = _attr(attrs, "data-cap")
    if cap:
        return cap.replace(".", "_")
    return _slug(title)


def plain(s: str) -> str:
    return " ".join(_html.unescape(_TAG.sub(" ", s or "")).split())


def why_button(key: str, title: str) -> str:
    t = _html.escape(plain(title)[:60], quote=True)
    return (f'<button type=button class=whybtn data-why="{_html.escape(key, quote=True)}" '
            f'aria-label="Why? Explain the {t} card and ask NetClaw about it">Why?</button>')


def ensure_why(fragment: str) -> str:
    """Add a Why? button to the header of every card in `fragment` that has none. Idempotent; <script> bodies are left alone."""
    def fix(seg: str) -> str:
        def sub(m):
            h2 = m.group("h2")
            if "data-why" in h2:
                return m.group(0)
            title = plain(re.sub(r"<button.*?</button>", "", h2, flags=re.S))
            key = card_key(m.group("attrs"), title)
            return f'{m.group(1)}{m.group("ws")}<h2{m.group("h2a")}>{h2} {why_button(key, title)}</h2>'
        return _CARD_OPEN.sub(sub, seg)
    return "".join(p if p.lower().startswith("<script") else fix(p) for p in _SCRIPT.split(fragment))


def page_cards(fragment: str) -> list:
    """[{key, title, why}] for every card in the non-script part of a page (used by the coverage test)."""
    out = []
    for seg in _SCRIPT.split(fragment):
        if seg.lower().startswith("<script"):
            continue
        for m in _CARD_OPEN.finditer(seg):
            h2 = m.group("h2")
            title = plain(re.sub(r"<button.*?</button>", "", h2, flags=re.S))
            mk = re.search(r'data-why="?([^"\s>]+)', h2)
            out.append({"key": card_key(m.group("attrs"), title), "title": title, "why": mk.group(1) if mk else None})
    return out


# ---- core cards -----------------------------------------------------------------------------------------------------------------------
# key -> what the card shows and which reads feed it.  `delegate` = an id timeline.explain_from already answers; `ids` = CatClaw check ids that
# colour it; `values` = name of a getter below.  Every core card in hud_page must have an entry (tests/catalyst_edge/test_why_everywhere.py).
CORE = {
    "rhcard": {"title": "Routing health", "what": "One line per running routing protocol: its verdict and the reason.", "delegate": "routing"},
    "psirtcard": {"title": "PSIRT advisories", "what": "Cisco security advisories that match this switch's software, from the scheduled PSIRT check.", "delegate": "psirt",
                  "reads": ["scheduled PSIRT check by the psirt member"]},
    "cvecard": {"title": "CVE check", "what": "Known vulnerabilities that match this switch's software, from the scheduled CVE check.", "delegate": "cve",
                "reads": ["scheduled CVE check by the cve member"]},
    "nbcard": {"title": "NetBox", "what": "Whether the switch state in NetBox matches the switch, and the planned push or pull.", "delegate": "netbox",
               "reads": ["the netbox member's last snapshot", "NetBox sync plan"]},
    "testcard": {"title": "On-demand tests", "what": "Runs the pyATS checks on request.", "delegate": "pyats", "reads": ["pyATS AEtest run by the pyats member"]},
    "testlast": {"title": "Last test results", "what": "The outcome of the last on-demand test run.", "delegate": "pyats", "reads": ["pyATS AEtest results file"]},
    "events": {"title": "Events", "what": "Syslog, SNMP trap and poll events the switch sent in the last 24 hours, newest first.", "values": "events",
               "reads": ["syslog feed", "SNMP trap feed", "RESTCONF poll events"]},
    "interfaces": {"title": "Interfaces", "what": "Every interface and whether it is up.", "ids": ["interfaces"], "values": "interfaces",
                   "reads": ["RESTCONF read Cisco-IOS-XE-interfaces-oper:interfaces/interface"]},
    "l3card": {"title": "L3 interfaces", "what": "Interfaces that have an IP address.", "ids": ["interfaces"], "values": "interfaces", "reads": ["show ip interface brief"]},
    "ctrcard": {"title": "Interface counters", "what": "Octets, errors and discards per interface, sampled over time.", "values": "interfaces",
                "reads": ["RESTCONF read Cisco-IOS-XE-interfaces-oper:interfaces/interface/statistics"]},
    "memcard": {"title": "Members on this box", "what": "The helper members (CVE, PSIRT, NetBox, pyATS) and how each last reported.", "idprefix": ["member:", "hb:"], "values": "members",
                "reads": ["member result files written by each member"]},
    "mobilecard": {"title": "Phone: NetClaw Mobile", "what": "A shortcut to the Mobile page, where a signed-in operator (switch privilege 15) mints a one-time 5-minute code and QR to enroll the NetClaw Mobile app. It shows nothing live: there is no reading behind this card.", "reads": []},
    "enrollcard": {"title": "Add a member", "what": "Makes a one-time enrollment command for a new member. It shows nothing live: there is no reading behind this card.", "reads": []},
    "rmemcard": {"title": "Enrolled with the Border", "what": "Members that enrolled with this Border and their last contact.", "reads": ["the Border's member registry"]},
    "fedmemcard": {"title": "Remote members via NCFED", "what": "Members reached over NetClaw federation rather than this box.", "reads": ["the NCFED federation registry"]},
    "gnmicard": {"title": "gNMI telemetry", "what": "Whether gNMI streaming subscriptions are delivering data.", "feed": "gnmi", "reads": ["the gNMI feed registry"]},
    "fedcard": {"title": "Federation", "what": "Whether federation (NCFED) peers are connected.", "feed": "fed", "reads": ["the federation status read"]},
    "change_workflow": {"title": "Change workflow", "what": "Proposals for configuration changes, their approval and rollback state. Nothing changes without an approver.", "reads": ["the change engine's proposal list"]},
    "modelcard": {"title": "Model", "what": "The LLM behind the Border and each member, and whether its last test passed.", "values": "model", "reads": ["model configuration files (no keys are read)"]},
    "tlcard": {"title": "Timeline", "what": "What changed on this switch, newest first, from the verdict recorder.", "delegate": "catclaw", "reads": ["the verdict recorder's history"]},
}

def core_keys() -> set:
    return set(CORE)


# ---- helpers ---------------------------------------------------------------------------------------------------------------------------
def _v(label, value, n=120):
    return {"label": ch._txt(label, 40), "value": ch._txt(value, n)}


def _vals_events(rt, ctx, now):
    try:
        evs = rt.events.search(since=now - 86400, limit=5000)
        by = {}
        for e in evs:
            by[e.get("severity_name") or str(e.get("severity"))] = by.get(e.get("severity_name") or str(e.get("severity")), 0) + 1
        out = [_v("events in the last 24 h", len(evs))] + [_v(k, n) for k, n in sorted(by.items(), key=lambda kv: -kv[1])[:6]]
        return out, (evs[-1].get("received_at") if evs else None)
    except Exception:   # noqa: BLE001
        return [], None


def _vals_interfaces(rt, ctx, now):
    rc = (ctx.get("src") or {}).get("restconf") or {}
    ifs = rc.get("interfaces") or {}
    if not isinstance(ifs, dict) or not ifs:
        return [], rc.get("at")
    up = sum(1 for v in ifs.values() if isinstance(v, dict) and ("ready" in str(v.get("oper", "")).lower() or str(v.get("oper", "")).lower() == "up"))
    adown = sum(1 for v in ifs.values() if isinstance(v, dict) and "down" in str(v.get("admin", "")).lower())
    c = next((c for c in (ctx.get("verdict") or {}).get("checks") or [] if c["id"] == "interfaces"), None)
    out = [_v("interfaces read", len(ifs)), _v("up", up), _v("administratively down", adown)]
    if c:
        out.append(_v("down check", f"{c['headline']} ({c.get('evidence') or 'no detail'})", 200))
    return out, rc.get("at")


def _vals_members(rt, ctx, now):
    out = []
    for c in (ctx.get("verdict") or {}).get("checks") or []:
        if c["id"].startswith(("member:", "hb:")):
            out.append(_v(c["id"].split(":", 1)[1], f"{c['status']}: {c['headline']}"))
    return out, None


def _vals_model(rt, ctx, now):
    try:
        import model_config
        f = model_config.facts(rt.env) or {}
        out = []
        for r in ([f.get("border")] if f.get("border") else []) + list(f.get("members") or []):
            out.append(_v(r.get("name") or r.get("role"), f"{r.get('model')} ({r.get('provider_label') or r.get('provider')}; {r.get('state')})"))
        return out, None
    except Exception:   # noqa: BLE001
        return [], None


VALUES = {"events": _vals_events, "interfaces": _vals_interfaces, "members": _vals_members, "model": _vals_model}


def model_name(rt) -> str:
    """The Border agent's configured model name for the answer footer ('' when this box has no model card)."""
    try:
        import model_config
        b = (model_config.facts(rt.env) or {}).get("border") or {}
        return ch._txt(b.get("model") or "", 80)
    except Exception:   # noqa: BLE001
        return ""


def _reply(card, title, verdict, reason, values, commands, at, change, findings, kind, now, checks=None):
    ago = None if at is None else max(0, int(now - at))
    return {"ok": True, "card": card, "title": title, "verdict": verdict, "tone": _tone(verdict), "reason": ch._txt(reason, 400), "checks": checks or [],
            "values": values, "commands": list(dict.fromkeys(commands)), "measured_at": at, "measured_ago_s": ago,
            "measured": ("measured " + ch._human_ago(ago)) if ago is not None else "when this was last measured is not recorded",
            "would_change": change, "findings": findings, "kind": kind, "ask": True}


def _tone(v):
    import timeline
    return timeline._tone(v)


def _findings_for(rt, cid, data=None):
    try:
        import findings as fnd
        if data is not None and data.get("available") is not False:
            return [{**fnd.make(f.get("severity"), f.get("text"), f.get("evidence"))} for f in (data.get("findings") or []) if isinstance(f, dict)][:12]
    except Exception:   # noqa: BLE001
        pass
    return []


def _scalar(x):
    return isinstance(x, (str, int, float, bool))


def _flatten(data: dict, limit=14):
    out = []
    for k, v in data.items():
        if k in ("findings", "error", "available") or len(out) >= limit:
            continue
        if _scalar(v) and str(v) != "":
            out.append(_v(k, v))
        elif isinstance(v, list):
            sample = ", ".join(ch._txt(x if _scalar(x) else (x.get("name") or x.get("id") or x.get("device") or "…") if isinstance(x, dict) else x, 30) for x in v[:3])
            out.append(_v(k, f"{len(v)} item(s)" + (f": {sample}" if sample and len(v) else ""), 140))
        elif isinstance(v, dict):
            for k2, v2 in list(v.items())[:4]:
                if _scalar(v2) and len(out) < limit:
                    out.append(_v(f"{k}.{k2}", v2))
    return out


def _commands_of(mod) -> list:
    try:
        src = inspect.getsource(mod)
    except (OSError, TypeError):
        return []
    cmds = re.findall(r'["\'](show [a-z0-9][^"\'\n{]{2,70}?)\s*["\']', src)
    cmds += re.findall(r"(Cisco-IOS-XE-[\w-]+:[\w/\-]+)", src)
    cmds += [f"gNMI/RESTCONF read ({m})" for m in re.findall(r"\b(gnmi|netconf)\b", src)[:1]]
    return list(dict.fromkeys(c.strip() for c in cmds))[:12]


def _ext_data(rt, cid, now):
    import card_ext
    c = card_ext._CACHE.get(cid)
    if c and now - c[0] <= EXT_FRESH_S:
        return c[1], c[0]
    out = card_ext.collect(rt, cid)
    return out, (card_ext._CACHE.get(cid) or (now, None))[0]


def _explain_ext(rt, cid, now):
    import card_ext
    mod = card_ext.registry().get(cid)
    if mod is None:
        return None
    title = str(getattr(mod, "TITLE", cid))
    data, at = _ext_data(rt, cid, now)
    cmds = _commands_of(mod) or ["no switch command: this card reads the Border's own records"]
    if data.get("available") is False:
        err = ch._txt(data.get("error") or "unavailable", 160)
        return _reply(cid, title, "unknown", f"{title} could not be read: {err}.", [], cmds, at,
                      [f"It fills in after the next successful read (about every {int(getattr(mod, 'EVERY', 30))} s); the reason above says what failed."], [], "extension", now)
    fs = _findings_for(rt, cid, data)
    try:
        for i in (mod.ISSUES(data) if callable(getattr(mod, "ISSUES", None)) else []) or []:
            import findings as fnd
            fs.append(fnd.make(i.get("severity"), i.get("title"), i.get("detail")))
    except Exception:   # noqa: BLE001
        pass
    import findings as fnd
    worst = fnd.worst(fs)
    verdict = {"critical": "critical", "warning": "warn"}.get(worst, "ok")
    sentence = next((ch._txt(data[k], 240) for k in SENTENCE_KEYS if isinstance(data.get(k), str) and data[k].strip()), "")
    bad = [f for f in fs if f["severity"] in ("critical", "warning")]
    if bad:
        reason = f"{len(bad)} finding(s) need attention: " + "; ".join(f["text"] for f in bad[:3]) + "."
    elif sentence:
        reason = sentence
    else:
        reason = f"{title} was read and nothing it checks is flagged."
    values = _flatten(data)
    change = [f"Resolve: {f['text']}" + (f" ({f['evidence']})" if f.get("evidence") else "") for f in bad[:8]]
    change.append(f"The card re-reads about every {int(getattr(mod, 'EVERY', 30))} s; the verdict follows the latest read."
                  if bad else f"It turns to a warning if a later read flags a problem (re-read about every {int(getattr(mod, 'EVERY', 30))} s).")
    return _reply(cid, title, verdict, reason, values, cmds, at, change, fs, "extension", now)


def _explain_core(rt, key, entry, ctx, now):
    import timeline
    title, what = entry["title"], entry["what"]
    delegate = entry.get("delegate")
    if delegate:
        d = timeline.explain_from(delegate, ctx, now)
        if d.get("ok"):
            d = dict(d)
            d.update(card=key, title=title, kind="core", ask=True, values=d.get("values") or [], findings=d.get("findings") or [])
            d["reason"] = ch._txt(f"{what} {d.get('reason') or ''}", 400)
            return d
    checks = (ctx.get("verdict") or {}).get("checks") or []
    ids, pre = entry.get("ids") or [], entry.get("idprefix") or []
    mine = [c for c in checks if c["id"] in ids or any(c["id"].startswith(p) for p in pre)]
    if entry.get("feed"):
        for n, f in sorted((ctx.get("feeds") or {}).items()):
            if entry["feed"] in n.lower():
                st = "ok" if (f.get("status") if isinstance(f, dict) else f) in ("ok", "healthy", "streaming") else "warn"
                mine.append(ch._check(f"feed:{n}", st, f"The {n} feed is {(f.get('status') if isinstance(f, dict) else f)}"))
    values, at = [], None
    getter = VALUES.get(entry.get("values"))
    if getter:
        values, at = getter(rt, ctx, now)
    worst = sorted(mine, key=lambda c: ch.SEV[c["status"]])[0] if mine else None
    verdict = worst["status"] if worst else "info"
    if worst:
        reason = f"{what} Right now: {worst['headline']}" + (f" ({worst['evidence']})." if worst.get("evidence") else ".")
    else:
        reason = what + ("" if values else " No live reading is attached to this card, so there is no status colour to explain.")
    cks = [timeline._chk(c, timeline._how_for_check(c["id"])) for c in sorted(mine, key=lambda c: ch.SEV[c["status"]])]
    change = ["The status follows the readings listed under the evidence; it changes when the next read changes them."] if mine or values else \
        ["Nothing on this card is coloured by a measurement; it changes only when you use it."]
    for c in mine:
        if c["status"] in ("warn", "critical"):
            change.append(f"Resolve \u201c{c['headline']}\u201d" + (f" ({c['evidence']})" if c.get("evidence") else "") + ".")
    return _reply(key, title, verdict if verdict != "info" else "info", reason, values, list(entry.get("reads") or []) + [x for c in cks for x in c["how"]],
                  at or (((ctx.get("src") or {}).get("restconf") or {}).get("at") if mine else None), change[:8], [], "core", now, cks)


def explain_from_ctx(rt, card, ctx, now=None):
    """Fallback for timeline.explain: core card -> CORE entry; extension card id -> its own data; anything else -> unknown_card."""
    now = time.time() if now is None else now
    card = str(card or "").strip()
    entry = CORE.get(card)
    if entry is not None:
        return _explain_core(rt, card, entry, ctx, now)
    out = _explain_ext(rt, card.lower(), now) if re.fullmatch(r"[a-z0-9_]{1,32}", card.lower()) else None
    if out is not None:
        return out
    return {"ok": False, "code": "unknown_card", "message": "No explanation is available for that card."}

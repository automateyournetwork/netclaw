"""Edge posture (spec 9000): ONE compact, ranked picture of everything the Border knows, for the chat and for peers.

Why: the chat agent used to see only its own conversation plus whatever tools it called one at a time, so "what are my top 3 issues?"
meant many slow `device_show` calls and still missed the tests, the CVE/PSIRT verdicts, NetBox drift and member health that the
dashboard already holds. `build()` turns the data the Edge app already has into:

  {"generated_at", "device", "summary": {"high": n, "attention": n, "info": n},
   "issues": [{"rank", "severity", "area", "title", "detail"}...]   (ranked, most severe first),
   "sections": {tests, security, vulnerabilities, netbox, routing, protocols, feeds, changes, members, events, models, egress},
   "header": "<short text injected at the start of a new chat>"}

Read-only and side-effect free: it only reshapes what it is handed. A missing or broken source becomes an `info` issue naming the
source ("could not read X"), never a silent "all good". Pure Python, standard library only.
"""
from __future__ import annotations
import time

SEV_ORDER = {"critical": 0, "high": 1, "attention": 2, "info": 3}
STATUS_SEV = {"fail": "high", "critical": "critical", "warn": "attention", "warning": "attention", "attention": "attention",
              "unknown": "attention"}
AREA_ORDER = ("egress", "routing", "protocols", "security", "vulnerabilities", "tests", "netbox", "feeds", "members", "changes", "events", "models")
HEADER_ISSUES = 5
_MAX = 200


def _s(v, n=_MAX):
    return " ".join(str(v if v is not None else "").split())[:n]


def _sev(status):
    return STATUS_SEV.get(str(status or "").lower())


def build(src: dict, now: float | None = None) -> dict:
    now = now if now is not None else time.time()
    issues, sections = [], {}

    def issue(severity, area, title, detail=""):
        issues.append({"severity": severity, "area": area, "title": _s(title, 120), "detail": _s(detail, 240)})

    # ---- egress / model access ------------------------------------------------------------------------------------------
    if src.get("tunnel_up") is False:
        issue("critical", "egress", "Model egress tunnel is down", "No model calls can leave the box until the workstation tunnel reconnects. Still working: the dashboard, alerts, feeds and changes. Waiting for the link: chat, member checks, CVE and PSIRT.")
    sections["egress"] = {"tunnel_up": src.get("tunnel_up"), "mode": src.get("mode")}

    # ---- tests -----------------------------------------------------------------------------------------------------------
    tests = src.get("tests") or []
    counts = {"pass": 0, "warn": 0, "fail": 0, "unknown": 0, "not_run": 0}
    attention = []
    for t in tests:
        last = t.get("last")
        if not last:
            counts["not_run"] += 1
            continue
        st = str(last.get("status", "unknown")).lower()
        counts[st if st in counts else "unknown"] += 1
        if st != "pass":
            attention.append({"id": t.get("id"), "title": t.get("title"), "status": st, "detail": _s(last.get("detail"), 160)})
            issue(_sev(st) or "attention", "tests", f"Test '{t.get('title') or t.get('id')}' is {st}", last.get("detail"))
    if tests and counts["not_run"] == len(tests):
        issue("info", "tests", "No tests have run yet", "The first full run starts about 30 seconds after the app starts.")
    sections["tests"] = {"total": len(tests), **counts, "needing_attention": attention}

    # ---- security posture (switch baseline) -----------------------------------------------------------------------------
    sec = src.get("security") or {}
    sec_checks = []
    for c in sec.get("checks") or []:
        st = str(c.get("status") or c.get("verdict") or "").lower()
        if st and st not in ("pass", "ok", "healthy"):
            sec_checks.append({"id": c.get("id"), "status": st, "summary": _s(c.get("summary") or c.get("detail") or c.get("title"), 160)})
            issue(_sev(st) or "attention", "security", f"Security check '{c.get('id') or c.get('title')}' is {st}",
                  c.get("summary") or c.get("detail"))
    sections["security"] = {"overall": sec.get("overall"), "last_run": sec.get("last_run"), "needing_attention": sec_checks,
                            "note": sec.get("note")}

    # ---- member-reported checks (CVE, PSIRT, NetBox drift, pyATS) ------------------------------------------------------
    hb = src.get("heartbeat") or {}
    vul = {}
    for cid, label in (("cve", "CVE check"), ("psirt", "PSIRT advisories")):
        r = hb.get(cid)
        if not r:
            vul[cid] = {"status": "not_run"}
            continue
        vul[cid] = {"status": r.get("status"), "detail": _s(r.get("detail"), 200), "ran_at": r.get("ran_at")}
        if str(r.get("status")).lower() != "pass":
            issue(_sev(r.get("status")) or "attention", "vulnerabilities", f"{label}: {r.get('status')}", r.get("detail"))
    sections["vulnerabilities"] = vul

    nb = hb.get("netbox-drift")
    sections["netbox"] = ({"status": nb.get("status"), "detail": _s(nb.get("detail"), 240), "ran_at": nb.get("ran_at")} if nb else {"status": "not_run"})
    if nb and str(nb.get("status")).lower() != "pass":
        issue(_sev(nb.get("status")) or "attention", "netbox", f"NetBox vs switch: {nb.get('status')}", nb.get("detail"))

    members = {}
    for cid in ("pyats-security", "pyats-health", "pyats-aetest"):
        r = hb.get(cid)
        if r:
            members[cid] = {"status": r.get("status"), "detail": _s(r.get("detail"), 160)}
            if str(r.get("status")).lower() not in ("pass",):
                issue(_sev(r.get("status")) or "attention", "members", f"pyATS member check '{cid}': {r.get('status')}", r.get("detail"))
    sections["members"] = {"checks": members, "list": src.get("members_status")}

    # ---- routing and protocols -------------------------------------------------------------------------------------------
    routing = src.get("routing") or {}
    rsec = {}
    for proto, v in routing.items():
        verdict = str(v.get("verdict", "unknown")).lower()
        rsec[proto] = {"verdict": verdict, "reason": _s(v.get("reason"), 160), "findings": [
            {"severity": f.get("severity"), "summary": _s(f.get("summary"), 160)} for f in (v.get("findings") or [])[:5]]}
        if verdict != "healthy":
            issue({"critical": "high", "warning": "attention"}.get(verdict, "attention"), "routing",
                  f"{proto.upper()} routing is {verdict}", v.get("reason"))
    sections["routing"] = rsec
    prot = src.get("protocols") or {}
    psec = {}
    for proto, v in prot.items():
        if proto.startswith("_") or not isinstance(v, dict):
            continue
        psec[proto] = {"up": v.get("up"), "total": v.get("total")}
        if v.get("total") and v.get("up") != v.get("total"):
            issue("high", "protocols", f"{proto.upper()}: {v.get('up')} of {v.get('total')} neighbours up", "One or more adjacencies are down.")
    if prot.get("_error"):
        issue("info", "protocols", "Could not read routing protocol state", prot["_error"])
    sections["protocols"] = psec

    # ---- feeds -----------------------------------------------------------------------------------------------------------
    feeds = src.get("feeds") or {}
    fsec = {}
    for name, f in feeds.items():
        st = str((f.get("status") if isinstance(f, dict) else f) or "unknown").lower()
        fsec[name] = st
        if st not in ("ok", "healthy", "streaming"):
            issue("attention", "feeds", f"Event feed '{name}' is {st}", (f.get("note") or f.get("detail")) if isinstance(f, dict) else "")
    sections["feeds"] = fsec

    # ---- changes ---------------------------------------------------------------------------------------------------------
    ch = src.get("changes") or []
    pending = [c for c in ch if c.get("state") in ("proposed", "approved")]
    bad = [c for c in ch if c.get("state") in ("rolled_back", "failed")]
    for c in bad:
        issue("attention", "changes", f"Change {c.get('id')} {c.get('state')}", c.get("target") or c.get("diff"))
    if pending:
        issue("info", "changes", f"{len(pending)} change(s) waiting for a human", ", ".join(str(c.get("target")) for c in pending[:3]))
    sections["changes"] = {"pending": len(pending), "failed_or_rolled_back": len(bad), "recent": [
        {"id": c.get("id"), "state": c.get("state"), "target": _s(c.get("target"), 80)} for c in ch[-5:]]}

    # ---- events ----------------------------------------------------------------------------------------------------------
    ev = src.get("events") or {}
    sections["events"] = {"stats": ev.get("stats"), "recent_severe": ev.get("recent_severe") or []}
    if (ev.get("stats") or {}).get("shed_count"):
        issue("attention", "events", "The event store is shedding events", f"{ev['stats']['shed_count']} shed; raise capacity or lower noise.")

    sections["models"] = src.get("models") or {}

    # ---- feature cards (hardware, spanning tree, CDP, protocols, VRF, monitors, tokens, ...) via card_ext ----------------------
    sev_ok = ("critical", "high", "attention", "info")
    for e in src.get("ext_issues") or []:
        issue(e.get("severity") if e.get("severity") in sev_ok else "attention", e.get("area") or e.get("card") or "cards", e.get("title"), e.get("detail"))
    for u in src.get("ext_unread") or []:
        issue("info", u.get("card") or "cards", f"Could not read: {u.get('title')}", u.get("why"))
    sections["cards"] = {"issues": len(src.get("ext_issues") or []), "unread": [u.get("card") for u in src.get("ext_unread") or []]}

    # ---- rank ------------------------------------------------------------------------------------------------------------
    area_rank = {a: n for n, a in enumerate(AREA_ORDER)}
    issues.sort(key=lambda i: (SEV_ORDER.get(i["severity"], 9), area_rank.get(i["area"], 99), i["title"]))
    for n, i in enumerate(issues, 1):
        i["rank"] = n
    summary = {k: sum(1 for i in issues if i["severity"] == k) for k in ("critical", "high", "attention", "info")}
    device = {"hostname": src.get("hostname"), "release": src.get("release")}
    out = {"generated_at": now, "device": device, "summary": summary, "issues": issues, "sections": sections}
    out["hints"] = [str(h)[:600] for h in (src.get("hints") or [])][:4]
    out["header"] = header(out, now)
    return out


def header(p: dict, now: float | None = None) -> str:
    """The short text block put at the start of a new chat. Facts only; the agent is told to call edge_posture for a fresh read."""
    when = time.strftime("%H:%M UTC", time.gmtime(p.get("generated_at") or now or time.time()))
    d, s, sec = p.get("device") or {}, p.get("summary") or {}, p.get("sections") or {}
    t = sec.get("tests") or {}
    v = sec.get("vulnerabilities") or {}
    lines = [f"[Edge posture snapshot, read-only, {when}] Switch {d.get('hostname') or 'unknown'}"
             + (f", IOS XE {d['release']}" if d.get("release") else "") + ".",
             f"Issues: {s.get('critical', 0)} critical, {s.get('high', 0)} high, {s.get('attention', 0)} attention, {s.get('info', 0)} info."]
    top = [i for i in p.get("issues") or [] if i["severity"] != "info"][:HEADER_ISSUES]
    if top:
        lines.append("Top issues: " + " | ".join(f"{i['rank']}) {i['title']}" + (f" ({i['detail']})" if i.get("detail") else "") for i in top))
    else:
        lines.append("No critical, high or attention issues are known right now.")
    lines.append(f"Tests: {t.get('pass', 0)} pass, {t.get('warn', 0)} warn, {t.get('fail', 0)} fail, {t.get('not_run', 0)} not run of {t.get('total', 0)}. "
                 f"CVE: {(v.get('cve') or {}).get('status', 'n/a')}; PSIRT: {(v.get('psirt') or {}).get('status', 'n/a')}; "
                 f"NetBox: {(sec.get('netbox') or {}).get('status', 'n/a')}.")
    hints = " ".join(p.get("hints") or [])[:700]
    if hints:
        lines.append("Data and tools: " + hints)
    lines.append("For a fresh or fuller read call the edge_posture tool. Say plainly when a source could not be read.")
    return "\n".join(lines)[:2400]

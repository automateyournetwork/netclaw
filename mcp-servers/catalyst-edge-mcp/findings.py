"""Findings: the one shape every new card (spec 9000) exposes so the timeline / explain panel can read them without knowing the cards.

    {"severity": "critical" | "warning" | "ok" | "info", "text": "<human words>", "evidence": "<the real value or line>"}

`make()` normalises (control characters stripped, lengths bounded, unknown severity -> "info"). `all_findings(rt)` collects every finding card
(through card_ext, so the dashboard cache is filled as a side effect) and tags each finding with its card id and title. Import-safe: nothing
here touches a device at import time and card_ext is imported lazily.
"""
from __future__ import annotations
import re
import time

SEVERITIES = ("critical", "warning", "ok", "info")
RANK = {"critical": 0, "warning": 1, "info": 2, "ok": 3}
CARDS = ("ioxapp", "l2stability", "controlplane", "physical", "identity", "time", "trends", "qosq")   # cards that publish a "findings" list
_CTRL = re.compile(r"[\x00-\x1f\x7f]")


def _clip(v, n):
    return " ".join(_CTRL.sub(" ", str(v if v is not None else "")).split())[:n]


def make(severity, text, evidence="") -> dict:
    sev = str(severity or "").lower()
    sev = {"high": "critical", "warn": "warning", "attention": "warning"}.get(sev, sev)
    return {"severity": sev if sev in SEVERITIES else "info", "text": _clip(text, 240), "evidence": _clip(evidence, 240)}


def worst(findings) -> str:
    """Worst severity in a list ('ok' when the list is empty or all ok/info)."""
    sevs = [f.get("severity") for f in findings or []]
    for s in ("critical", "warning"):
        if s in sevs:
            return s
    return "ok"


def _read(card_ext, mod, rt, cid) -> dict:
    """Same semantics as card_ext.collect (never raises, fills its cache so the dashboard reuses it) but bound to THIS module's card."""
    try:
        out = mod.collect(rt)
        out = out if isinstance(out, dict) else {"available": False, "error": "collector returned no data"}
    except Exception as exc:   # noqa: BLE001
        out = {"available": False, "error": f"{type(exc).__name__}: {str(exc)[:120]}"}
    try:
        card_ext._CACHE[cid] = (time.time(), out)
    except Exception:   # noqa: BLE001
        pass
    return out


def all_findings(rt, ids=None) -> list:
    """Concatenate the findings of every finding card. A card that cannot be read contributes one info finding saying so (never silence)."""
    try:
        import card_ext
        reg = card_ext.registry()
    except Exception:   # noqa: BLE001  import-safe: no card system means no findings, not an error
        return []
    out = []
    for cid in ids or CARDS:
        mod = reg.get(cid)
        if mod is None:
            continue
        data = _read(card_ext, mod, rt, cid)
        title = str(getattr(mod, "TITLE", cid))
        if data.get("available") is False:
            items = [make("info", f"{title} could not be read", data.get("error") or "unavailable")]
        else:
            items = data.get("findings") or []
        for f in items:
            g = make(f.get("severity"), f.get("text"), f.get("evidence"))
            g.update(card=cid, card_title=title)
            out.append(g)
    out.sort(key=lambda f: RANK.get(f["severity"], 9))
    return out

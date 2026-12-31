"""Opt-in native Edge reads. Browser change control never accepts an owner token."""

import asyncio
from starlette.routing import Route

from .answer import card, facts, summary
from .fabric import CARDS

FEATURES = [
    "connect",
    "sign-in",
    "status",
    "findings",
    "timeline",
    "why",
    "cards",
    "members",
    "neighbours",
    "chat",
]


def status(s):
    levels = {row["severity"] for row in s["findings"]}
    if s["state"] in ("unavailable", "stale"):
        color = "unknown"
    elif "critical" in levels:
        color = "red"
    elif s["state"] != "current" or "warning" in levels:
        color = "yellow"
    else:
        color = "green"
    return dict(
        platform="nxos",
        catclaw=dict(status=color, reason=summary(s)[:240], updated_at=s.get("finished")),
        feeds=s["feeds"],
        facts=facts(s),
    )


def read_routes(rt, authed, j):
    async def read(request, session):
        if not session.get("_native"):
            return j({"code": "auth"}, 401)
        path = request.url.path.split("/")[4]
        if path == "timeline":
            rows = await asyncio.to_thread(rt.events.search, limit=200)
            entries = []
            for row in rows:
                level = row.get("severity")
                severity = (
                    ("critical" if level <= 2 else "warning" if level <= 4 else "info")
                    if isinstance(level, int)
                    else "info"
                )
                entries.append(
                    dict(
                        type="item",
                        severity=severity,
                        item=dict(
                            t=row.get("received_at"),
                            title=str(row.get("component") or row.get("source_feed") or "Event")[:80],
                            detail=str(row.get("message") or row.get("trap_oid") or "")[:240],
                            card="telemetry",
                        ),
                    )
                )
            if request.query_params.get("sort") == "severity":
                entries.sort(key=lambda r: ("critical", "warning", "info").index(r["severity"]))
            return j(dict(entries=entries))
        s = await asyncio.to_thread(rt.nexus_snapshot)
        if path == "status":
            return j(status(s))
        if path == "findings":
            return j(
                dict(
                    findings=[
                        dict(
                            severity=f["severity"],
                            text=f["title"],
                            evidence=f["detail"],
                            card=f["card"],
                            card_title=CARDS.get(f["card"], ("Switch",))[0],
                        )
                        for f in s["findings"][:500]
                    ]
                )
            )
        if path == "members":
            return j(
                dict(
                    members=[
                        dict(
                            name=r["name"],
                            state=r["state"],
                            where="on_box",
                            live=bool(r["live"] and r["scoped"] and r["state"] == "active"),
                            profile="NX-OS specialist",
                        )
                        for r in s.get("federation", {}).get("members", {}).get("rows", [])
                    ]
                )
            )
        if path == "neighbours":
            evidence = facts(s)
            routing = {}
            for protocol in ("ospf", "isis", "bgp", "evpn", "nve"):
                data = evidence.get(protocol)
                verdict, detail = "unknown", "No current adjacency evidence"
                if data and data["total"]:
                    verdict = "ok" if data["up"] == data["total"] else "warning"
                    detail = f"{data['up']} of {data['total']} observed peers up"
                routing[protocol] = dict(verdict=verdict, detail=detail)
            return j(dict(routing=routing))
        if path == "cards" and not request.path_params:
            return j(dict(cards=[dict(c, kind="core", section="nxos") for c in s["cards"]]))
        cid = request.path_params.get("cid") if path == "cards" else request.query_params.get("card")
        if cid not in CARDS:
            return j({"code": "bad_card"}, 404)
        detail = card(s, cid)
        if path == "cards":
            return j(detail)
        return j(
            dict(
                title=detail["title"],
                verdict=detail["state"],
                reason=detail["why"],
                measured=detail["freshness"],
                checks=[
                    dict(status=f["severity"], headline=f["title"], value=f["detail"])
                    for f in detail["findings"]
                ],
            )
        )

    return [
        Route("/api/hud/edge/" + name, authed(read))
        for name in (
            "status",
            "cards",
            "cards/{cid}",
            "findings",
            "members",
            "neighbours",
            "timeline",
            "explain",
        )
    ]

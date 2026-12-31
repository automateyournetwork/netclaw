"""NX-OS uses the standard Edge sessions, event store, audit and Canvas.

The profile exposes its own typed, reviewed NX-API operations. No generic CLI,
raw configuration, console, shell, telemetry selector or enrollment routes.
"""

import asyncio
import json
import re
import time
from contextlib import asynccontextmanager
from pathlib import Path

import chat_app
import mcp_bridge
from policy import PolicyError
from starlette.applications import Starlette
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route

from .answer import WHY, answer, card, context, facts, local_turn, summary
from .assessment import edge_payload, local_results, write_edge
from .changes import Changes, exact
from .delegation import Delegations
from .directory import TARGETS, TICKET
from .fabric import CARDS, PLATFORM
from .federation import ROLES, Federation
from .hud import device_path
from .ingress import EventIngress
from .management import Management
from .operations import container_usage, visualization
from .traffic import Traffic, flow_feeds, project

STATIC = Path(__file__).parent / "static"
HEADERS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
}


OS_NAME = "EOS" if PLATFORM == "eos" else "NX-OS"


def static(name):
    if PLATFORM != "eos" or not name.endswith((".html", ".js")):
        return FileResponse(STATIC / name, headers=HEADERS)
    from eos import localize

    kind = "text/html" if name.endswith(".html") else "text/javascript"
    return Response(localize((STATIC / name).read_text()), media_type=kind, headers=HEADERS)


def build_nexus(rt, sess, login, logout, token):
    management = Management(rt)
    federation = Federation(rt.env)
    traffic = Traffic(rt.nexus.path.parent / "traffic", rt.nexus.identity)
    remote = Delegations(federation, rt.audit)
    rt.nexus_ingress = EventIngress(rt)
    rt.nexus_changes = Changes(rt)
    if PLATFORM == "eos":
        from eos import localize

        rt.nexus_wording = localize   # chat_app.py must not import device code

    def snapshot(operator=False, visual=False):
        s = rt.nexus.view()
        if s["state"] in ("current", "partial") and s["tables"].get("host") == rt.nexus.identity:
            s["traffic"] = project(traffic.view(), operator=operator, visual=visual)
        else:
            s["traffic"] = {"state": "unavailable"}
        s["feeds"] = management.status()
        if s["state"] in ("current", "partial"):
            s["feeds"].update(flow_feeds(s["traffic"]))
        if "local_log" in s["tables"]:
            s["feeds"]["NX-OS log"] = dict(
                state="current" if s["state"] in ("current", "partial") else "stale",
                last=s.get("finished"),
                detail="Local read · operational metadata from the last 64 messages",
            )
        s["runtime"] = dict(container_usage(), uptime_s=max(0, int(time.time() - rt.started)), mode=rt.mode)
        s["chat"] = rt.nexus_chat
        s["federation"] = federation.view()
        if PLATFORM == "nxos":
            s["specialists"] = local_results(s, rt.nexus.identity, time.time())
        s["cards"] = [
            dict(c, state=management.verdict(s["feeds"])) if c["id"] == "telemetry" else c
            for c in s["cards"]
        ]
        s["findings"] = s["findings"] + [
            dict(card="telemetry", severity="warning", title=k + " · " + v["state"], detail=v["detail"])
            for k, v in s["feeds"].items()
            if v["state"] in ("error", "stale")
        ]
        return s

    rt.nexus_snapshot = snapshot
    rt.nexus_turn = local_turn
    rt.nexus_context = context
    rt.nexus_delegations = remote

    handoff = Path(rt.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "nexus-hud"

    def share_readings(window):
        # A provisioned, group-isolated directory is the opt-in. Never put
        # events, endpoint rows or raw member responses on this mount.
        if PLATFORM != "nxos" or not federation.enabled or not handoff.is_dir():
            return
        sample = rt.nexus.view()
        if (
            sample["state"] not in ("current", "partial")
            or sample["tables"].get("host") != rt.nexus.identity
            or sample["tables"]["version"]["name"] != rt.nexus.identity
        ):
            return
        feeds = management.status()
        feeds.update(flow_feeds(window))
        if "local_log" in sample["tables"]:
            feeds["NX-OS log"] = dict(state="current", last=sample["finished"])
        version = sample["tables"]["version"]["version"]
        payload = edge_payload(rt.nexus.identity, version, feeds, federation.view(), time.time())
        write_edge(handoff, payload)

    async def collect_flows():
        # Read atomically replaced windows even with the dashboard closed.
        while True:
            window = await asyncio.to_thread(traffic.view)
            try:
                await asyncio.to_thread(share_readings, window)
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RuntimeError):
                # A failed publication expires independently. Keep sampling.
                pass
            await asyncio.sleep(10)

    @asynccontextmanager
    async def lifespan(app):
        await rt.start_listeners()
        await management.start()
        flows = asyncio.create_task(collect_flows())
        try:
            yield
        finally:
            flows.cancel()
            await asyncio.gather(flows, return_exceptions=True)
            await remote.stop()
            await management.stop()
            for transport in rt._udp:
                transport.close()

    def j(data, status=200):
        return JSONResponse(data, status_code=status, headers=HEADERS)

    async def sign_in(req):
        origin = req.headers.get("origin")
        if (
            req.url.scheme != "https"
            or (origin and origin != "https://" + req.headers.get("host", ""))
            or req.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none")
        ):
            return j({"ok": False, "error": "Use HTTPS from the switch sign-in page."}, 403)
        response = await login(req)
        if req.query_params.get("view") == "viz" and response.status_code == 303:
            destination = response.headers.get("location")
            if destination == "/edge":
                response.headers["location"] = "/viz"
            elif destination in ("/?e=1", "/?e=2"):
                response.headers["location"] = destination + "&view=viz"
        return response

    async def home(req):
        if sess(req):
            return RedirectResponse("/viz" if req.query_params.get("view") == "viz" else "/edge", 303)
        return static("login.html")

    viz_root = Path(rt.env.get("NETCLAW_EDGE_VIZ_DIST") or "/opt/netclaw/catalyst-edge-viz")
    bundled = STATIC.parent / "viz-dist"
    if bundled.is_dir() and not bundled.is_symlink():
        # A versioned application overlay carries its matching hashed assets.
        viz_root = bundled
    elif not rt.env.get("NETCLAW_EDGE_VIZ_DIST") and not viz_root.is_dir():
        viz_root = STATIC.parents[3] / "deploy/catalyst-edge/viz-dist"

    async def viz(req):
        if not sess(req):
            return RedirectResponse("/?view=viz", 303)
        name = req.path_params.get("name")
        if name is None:
            html = viz_root / "nexus-viz.html"
            if not html.is_file():
                return RedirectResponse("/edge#map", 303)
            return FileResponse(html, headers=HEADERS)
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,120}\.(js|css)", name):
            return j({"ok": False}, 404)
        asset = viz_root / "assets" / name
        if not asset.is_file() or asset.is_symlink():
            return j({"ok": False}, 404)
        return FileResponse(asset, headers=HEADERS)

    async def page(req):
        if not sess(req):
            return RedirectResponse("/", 303)
        return static("index.html")

    async def asset(req):
        name = req.path_params["name"]
        if PLATFORM == "nxos" and "/edge/nexus/" + name == device_path(rt.nexus.identity):
            # Only the configured switch alias can redirect, and its destination
            # is the same local dashboard with the usual switch sign-in.
            return RedirectResponse("/edge", 303, headers=HEADERS)
        if name not in (
            "fabric.css",
            "fabric.js",
            "layout.js",
            "observations.js",
            "delegation.js",
            "chat.js",
            "chat.css",
            "login.js",
            "icon.svg",
        ):
            return j({"ok": False}, 404)
        return static(name)

    async def health(req):
        s = await asyncio.to_thread(snapshot)
        return j(
            dict(
                ok=True,
                version="2.2.8",
                platform=PLATFORM,
                phase="ready",
                mode=rt.mode,
                fabric=s["state"],
                management=management.verdict(s["feeds"]),
                uptime_s=int(time.time() - rt.started),
            )
        )

    async def ready(req):
        s = await asyncio.to_thread(snapshot)
        # This endpoint is public. Do not disclose any device facts or errors.
        checks = [
            ("app", "Application", True),
            ("switch", f"Current {OS_NAME} sample", s["state"] in ("current", "partial")),
            ("reads", "Complete enabled reads", s["state"] == "current"),
            ("management", "Configured management feeds", management.verdict(s["feeds"]) == "current"),
        ]
        steps = [
            dict(
                id=k,
                label=label,
                state="ok" if ok else "slow",
                detail="verified" if ok else "evidence missing",
            )
            for k, label, ok in checks
        ]
        n = sum(bool(ok) for _, _, ok in checks)
        return j(
            dict(
                phase="ready" if n == len(steps) else "degraded",
                steps=steps,
                checks_ok=n,
                checks_total=len(steps),
                elapsed_s=int(time.time() - rt.started),
                fabric=s["state"],
                chat=rt.nexus_chat,
            )
        )

    def public_events(events):
        return [
            {
                k: e.get(k)
                for k in (
                    "received_at",
                    "source_feed",
                    "severity",
                    "severity_name",
                    "component",
                    "message",
                    "trap_oid",
                )
            }
            for e in reversed(events)
        ]

    async def api(req):
        who = sess(req)
        if not who:
            return j({"ok": False, "error": "Sign in required"}, 401)
        path = req.url.path
        # This count lives on the browser session only. No prompts, task IDs,
        # installation-wide totals or inferred provider costs cross this boundary.
        chat_usage = dict(answers=who.get("_nexus_answers", 0), last=who.get("_nexus_answered"))
        s = await asyncio.to_thread(snapshot, who["role"] == "approver", path == "/edge/viz/api/snapshot")
        if path == "/edge/viz/api/snapshot":
            members = s["federation"].get("members") or {}
            return j(
                dict(
                    name=s["tables"].get("host"),
                    state=s["state"],
                    age=s["age"],
                    finished=s["finished"],
                    facts=facts(s),
                    layers=visualization(
                        s, rt.events.search(since=time.time() - 3600, limit=500), time.time()
                    ),
                    history=s["history"],
                    feeds=s["feeds"],
                    traffic=s["traffic"],
                    chat_mode=rt.nexus_chat,
                    chat_usage=chat_usage,
                    specialists=s.get("specialists", []),
                    risk_status=[
                        dict(
                            {k: r.get(k) for k in ("name", "state", "live", "scoped")},
                            heartbeat_age_s=r.get("heartbeat_age_s")
                            if r.get("scoped") and r.get("live") and r.get("state") == "active"
                            else None,
                        )
                        for r in members.get("rows", [])
                    ]
                    if members.get("enabled")
                    else None,
                    federation={
                        k: v
                        for k, v in s["federation"].items()
                        if k in ("available", "peers", "identity", "heartbeat_s")
                    },
                    measurement=management.ports.view(s["tables"], time.time()),
                )
            )
        if "cid" in req.path_params:
            cid = req.path_params["cid"]
            return j(card(s, cid), 200 if cid in CARDS else 404)
        if path.endswith("/incidents"):
            return j(s["federation"].get("incidents", {"enabled": False}))
        if path.endswith("/federation"):
            return j(s["federation"])
        if path.endswith("/members/remote"):
            return j(s["federation"].get("members", dict(enabled=False, rows=[])))
        if path.endswith("/members/federated"):
            return j(dict(available=s["federation"]["available"], peers=s["federation"]["peers"]))
        if path.endswith("/posture"):
            return j(dict(header=summary(s), issues=s["findings"], facts=facts(s)))
        if path.endswith("/feeds"):
            return j(s["feeds"])
        if path.endswith("/timeline"):
            try:
                level = int(req.query_params.get("severity", "7"))
                window = int(req.query_params.get("seconds", "86400"))
                text = req.query_params.get("q", "")
                if not 0 <= level <= 7 or not 60 <= window <= 86400 or len(text) > 120:
                    raise ValueError
            except ValueError:
                return j({"error": "Invalid event filter"}, 400)
            selected = rt.events.search(
                text=text, min_severity=level, since=time.time() - window, limit=200
            )
            return j(
                {
                    "changes": s["changes"],
                    "history": s["history"],
                    "events": public_events(selected),
                    "stats": rt.events.stats(),
                }
            )
        if path.endswith("/explain"):
            cid = req.query_params.get("card", "")
            return j(card(s, cid), 200 if cid in CARDS else 404)
        s["events"] = public_events(rt.events.search(limit=60))
        s["event_stats"] = rt.events.stats()
        s["scope"] = rt.nexus_account(who)
        s["user"] = who["user"]
        s["role"] = who["role"]
        s["native_clients"] = rt.env.get("NETCLAW_NXOS_CLIENTS") == "1"
        s["chat_usage"] = chat_usage
        # Render an evidence dialog against the sample the operator clicked,
        # without a second round trip or a race with a newer collection.
        s["cards"] = [
            dict(
                c,
                why=WHY[c["id"]],
                freshness=s["state"],
                findings=[i for i in s["findings"] if i["card"] == c["id"]][:10],
            )
            for c in s["cards"]
        ]
        s["control"] = await asyncio.to_thread(rt.nexus_changes.view, who)
        return j(s)

    async def delegation(req):
        who = sess(req)
        if not who:
            return j({"ok": False}, 401)
        name = req.path_params.get("name")
        digest = req.path_params.get("digest")
        if req.method == "POST":
            if (
                req.url.scheme != "https"
                or req.headers.get("origin") != "https://" + req.headers.get("host", "")
                or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
                or req.headers.get("x-edge-action") != "delegate-" + (name or "refresh")
                or req.headers.get("content-length", "0") != "0"
                or req.headers.get("transfer-encoding")
                or req.url.query
            ):
                return j({"ok": False}, 403)
            async for part in req.stream():
                if part:
                    return j({"ok": False}, 400)
            if name and (name not in TARGETS or not re.fullmatch(TICKET, digest or "")):
                return j({"ok": False}, 404)
        try:
            if name:
                return j(remote.start(who, name, digest), 202)
            return j(await remote.directory(who, req.method == "POST"))
        except PermissionError:
            return j({"ok": False}, 403)
        except Exception:
            return j({"ok": False, "error": "Check the current peer, inventory and pending work."}, 503)

    async def agent(req):
        who = sess(req)
        if not who:
            return j({"ok": False}, 401)
        action = req.path_params.get("name", "compare")
        if action not in (*ROLES, "compare"):
            return j({"ok": False}, 404)
        if (
            req.url.scheme != "https"
            or req.headers.get("x-edge-action") != "check-" + action
            or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or req.headers.get("origin") != "https://" + req.headers.get("host", "")
            or req.headers.get("content-length", "0") != "0"
            or req.headers.get("transfer-encoding")
        ):
            return j({"ok": False, "error": "Use the signed-in switch dashboard."}, 403)
        async for part in req.stream():
            if part:
                return j({"ok": False}, 400)
        actor = dict(actor=who["user"], session=who["id"], target=action)
        try:
            res = await asyncio.to_thread(federation.run, action, rt.nexus)
        except Exception:
            rt.audit.record("nxos.evidence", "unavailable", **actor)
            return j(
                {
                    "ok": False,
                    "error": "No verified result. Check the peer connection, grant, latest sample and member status.",
                },
                503,
            )
        rt.audit.record(
            "nxos.evidence", "cached" if res.get("cached") else "verified", **actor, reason=res["task"]
        )
        return j(dict(ok=True, receipt=res))

    async def change(req):
        who = sess(req)
        if not who:
            return j({"ok": False, "error": "Sign in required."}, 401)
        action = req.path_params["action"]
        if (
            who["role"] != "approver"
            or req.url.scheme != "https"
            or req.headers.get("x-edge-action") != action
            or req.headers.get("content-type", "").split(";")[0] != "application/json"
            or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
            or req.headers.get("origin") != "https://" + req.headers.get("host", "")
        ):
            return j(
                {"ok": False, "error": "An authenticated same-origin operator request is required."}, 403
            )
        raw = bytearray()
        async for chunk in req.stream():
            if len(raw) + len(chunk) > 4096:
                return j({"ok": False, "error": "Request too large."}, 413)
            raw.extend(chunk)
        try:
            body = json.loads(raw)
        except (ValueError, RecursionError):
            return j({"ok": False, "error": "Invalid JSON."}, 400)
        if not isinstance(body, dict) or any(
            v is not None and not isinstance(v, str) for v in body.values()
        ):
            return j({"ok": False, "error": "Submit a single structured change."}, 400)
        try:
            if management.interactive(action):
                exact(body, "password")
                sw = await asyncio.to_thread(rt.nexus_changes._connect, who, body["password"])
                result = await asyncio.to_thread(management.operator_check, sw, action)
                rt.audit.record(
                    "nxos." + action, "ok", actor=who["user"], session=who["id"], target="hostname"
                )
            else:
                result = await asyncio.to_thread(rt.nexus_changes.handle, action, who, body)
            return j({"ok": True, "change": result})
        except PolicyError as exc:
            rt.audit.record("nxos.change", "refused", actor=who["user"], session=who["id"], reason=exc.code)
            return j(
                {"ok": False, "code": exc.code, "error": exc.message},
                403 if exc.code in ("privilege", "mode", "approval") else 409,
            )
        except Exception:
            if management.interactive(action):
                rt.audit.record(
                    "nxos." + action, "failed", actor=who["user"], session=who["id"], target="hostname"
                )
                return j(
                    {
                        "ok": False,
                        "error": f"Unable to verify the hostname with {action.upper()}. Check the device role and service.",
                    },
                    503,
                )
            return j(
                {
                    "ok": False,
                    "error": "Cannot confirm the switch result. Refresh the change record before taking any further action.",
                },
                503,
            )

    async def mcp(req):
        if not mcp_bridge.authorised(req, token):
            return j({"ok": False}, 401)
        action = req.path_params["action"]
        if action not in ("status", "facts", "cards", "card", "posture", "lookup", "feeds"):
            return j({"ok": False, "code": "read_only"}, 403)
        if mcp_bridge.slack_strict_active() and action not in ("status", "facts"):
            return j({"ok": False, "code": "private_fabric"}, 403)
        s = await asyncio.to_thread(snapshot)
        rt.audit.record("nxos." + action, "read", actor="federation-tool")
        if action in ("status", "facts"):
            return j(facts(s))
        if action == "cards":
            return j({"cards": s["cards"]})
        if action == "posture":
            return j({"header": summary(s), "issues": s["findings"], "facts": facts(s)})
        if action == "feeds":
            return j(s["feeds"])
        try:
            b = await req.json()
        except ValueError:
            b = None
        if not isinstance(b, dict):
            return j({"ok": False}, 400)
        if action == "lookup":
            return j({"answer": answer(s, str(b.get("question", ""))), "state": s["state"]})
        cid = str(b.get("id", ""))
        return j(card(s, cid, 24), 200 if cid in CARDS else 404)

    routes = [
        Route("/", home),
        Route("/auth/login", sign_in, methods=["POST"]),
        Route("/auth/logout", logout),
        Route("/healthz", health),
        Route("/edge/api/ready", ready),
        Route("/edge/nexus/{name}", asset),
        Route("/edge", page),
        Route("/edge/viz", viz),
        Route("/viz", viz),
        Route("/edge/viz/assets/{name}", viz),
        Route("/edge/mcp/{action}", mcp, methods=["POST"]),
        Route("/edge/api/compare", agent, methods=["POST"]),
        Route("/edge/api/remote", delegation, methods=["GET", "POST"]),
        Route("/edge/api/remote/{name}/{digest}", delegation, methods=["POST"]),
        Route("/edge/api/member/{name}/check", agent, methods=["POST"]),
        Route("/edge/api/change/{action}", change, methods=["POST"]),
    ]
    routes += [
        Route("/edge/api/" + k, api)
        for k in (
            "incidents",
            "nexus",
            "state",
            "feeds",
            "posture",
            "timeline",
            "explain",
            "ext/{cid}",
            "federation",
            "members/remote",
            "members/federated",
        )
    ]
    routes += [Route("/edge/viz/api/snapshot", api)]
    if rt.nexus_ingress.key:
        routes.append(Route("/edge/private/events/{kind}", rt.nexus_ingress.receive, methods=["POST"]))
    routes += chat_app.build_routes(rt, sess)
    app = Starlette(routes=routes, lifespan=lifespan)
    app.state.runtime = rt
    return app


def register_mcp(mcp, call):
    @mcp.tool
    def edge_status() -> dict:
        """Nexus platform, snapshot freshness and read-only fabric totals."""
        return call("status")

    @mcp.tool
    def edge_posture() -> dict:
        """Current NX-OS evidence, ranked findings and missing signals."""
        return call("posture")

    @mcp.tool
    def edge_facts() -> dict:
        """Nexus aggregate counts without addressing or hostnames."""
        return call("facts")

    @mcp.tool
    def edge_cards() -> dict:
        """List all Nexus cards, data availability and the source commands."""
        return call("cards")

    @mcp.tool
    def edge_card(id: str) -> dict:
        """Read a bounded Nexus card by ID. Check freshness and errors first."""
        return call("card", {"id": id})

    @mcp.tool
    def nexus_lookup(question: str) -> dict:
        """Locate an IP, MAC, VLAN, VNI or next hop in the local snapshot. No active probes."""
        return call("lookup", {"question": question[:2048]})

    @mcp.tool
    def feeds_status() -> dict:
        """Per-source management state, freshness and last successful read."""
        return call("feeds")

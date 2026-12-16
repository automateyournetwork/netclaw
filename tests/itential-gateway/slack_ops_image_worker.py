"""In-memory Itential and Slack HTTP responses for the disconnected Gateway image test."""

import json
import os
import sys
import time
from pathlib import Path

import httpx
from connections import VIEW, Binding, Platform, Slack
from reports import DEFAULT, Reports
from server import server

os.umask(0o077)
owner, ts, question = sys.argv[1:]
settings = json.loads(owner)
A, C, D, S, ITEM = [f"00000000-0000-4000-8000-{i:012d}" for i in range(1, 6)]
starts = 0
polls = 0
messages = []


def handler(req):
    global starts, polls

    def reply(**kwargs):
        return httpx.Response(200, json=kwargs)

    url = req.url.path
    if url == "/api/auth.test":
        return reply(ok=True, team_id=settings["team"], user_id=settings["bot"])
    if url == "/api/conversations.history":
        assert req.url.params["oldest"] == ts
        return reply(
            ok=True,
            messages=[
                {
                    "type": "message",
                    "user": settings["owner"],
                    "team": settings["team"],
                    "ts": ts,
                    "text": "<@" + settings["bot"] + "> " + question,
                }
            ],
        )
    if url == "/api/conversations.replies":
        assert req.url.params["ts"] == ts
        return reply(
            ok=True,
            messages=[
                {
                    "type": "message",
                    "user": settings["owner"],
                    "thread_ts": ts,
                    "ts": req.url.params["oldest"],
                    "text": "<@" + settings["bot"] + "> NetClaw Network Ops status",
                }
            ],
        )
    if url == "/api/chat.postMessage":
        o = json.loads(req.content)
        assert o["thread_ts"] == ts and o["channel"] == settings["channel"] and not o["unfurl_links"]
        messages.append(o["text"])
        Path("/tmp/receipts.json").write_text(json.dumps({"starts": starts, "messages": messages}))
        return reply(ok=True, ts=ts, channel=settings["channel"])
    if url == "/oauth/token":
        return reply(access_token="fixture")
    if url.startswith("/agent-project-service/agents/"):
        key = url.split("/")[-1]
        assert key in (A, C, D)
        tools = (
            [VIEW, "agent:" + C, "agent:" + D] if key == A else ["gatewayService:demo:netclaw-border_delegate"]
        )
        return reply(
            data={
                "_id": key,
                "name": "NetClaw Network Ops",
                "authorized": True,
                "inputSchema": {"properties": {"request": {"type": "string"}}, "required": ["request"]},
                "instructions": "read-only",
                "tools": [{"referenceId": t} for t in tools],
            }
        )
    if url == "/agent-session-manager/sessions":
        assert req.method == "POST"
        obj = json.loads(req.content)
        assert obj["agentDefinitionId"] == A and DEFAULT in obj["inputs"]["request"]
        starts += 1
        assert starts == 1
        return reply(sessionId=S)
    assert req.method == "GET"
    if url == "/agent-session-manager/sessions/" + S:
        polls += 1
        return reply(sessionId=S, agentDefinitionId=A, status="RUNNING" if polls < 3 else "COMPLETE")
    item = {
        "id": ITEM,
        "status": "pending",
        "rootExecution": {"id": S},
        "execution": {"id": S},
        "canView": True,
    }
    if url == "/work-center-service/work-items":
        assert req.url.params["rootExecutionId"] == S
        return reply(items=[item])
    if url == "/work-center-service/work-items/" + ITEM:
        return reply(**item)
    raise AssertionError


http = httpx.Client(transport=httpx.MockTransport(handler))
plat = Platform(
    http,
    {
        "ITENTIAL_MCP_PLATFORM_HOST": "fixture.example.org",
        "ITENTIAL_MCP_PLATFORM_CLIENT_ID": "fixture",
        "ITENTIAL_MCP_PLATFORM_CLIENT_SECRET": "fixture",
    },
)
b = Binding(**settings, agent=A, review=plat.review(A), inventory_default=True)
start = time.time()


def now():
    return start + polls * 15


server(Reports(Path("/tmp/ledger/receipts.sqlite3"), b, Slack(http, "fake", b), plat, now)).run(
    transport="stdio", show_banner=False
)

#!/usr/bin/env python3
"""Draft the owed Slack answers as a GUEST would get them (strict guard, edge_facts and general knowledge). Runs on the box, once, when the box is quiet:
    python3 owed_draft.py            # reads/writes /var/lib/netclaw/run/slack-owed.json (private; who/where/what are only there, never in git)
It writes `draft` into each queued entry. Nothing is posted: the owner reviews the drafts with `owed preview` in a direct message."""
import asyncio
import json
import os
import sys

sys.path.insert(0, os.environ.get("NETCLAW_EDGE_APP_DIR", "/opt/netclaw/catalyst-edge-mcp"))
import chat_gateway as gw   # noqa: E402
import gateway_sleep        # noqa: E402
import mcp_bridge           # noqa: E402
import slack_relay as sr    # noqa: E402

PATH = os.environ.get("NETCLAW_EDGE_SLACK_OWED_FILE", "/var/lib/netclaw/run/slack-owed.json")


def load_env():
    env = {}
    for line in open("/var/lib/netclaw/edge.env"):
        if "=" in line and not line.startswith("#"):
            k, v = line.rstrip("\n").split("=", 1)
            env[k] = v.strip().strip('"')
    env.setdefault("NETCLAW_EDGE_DATA", "/var/lib/netclaw")
    return env


async def draft(env, e):
    cfg = gw.GatewayConfig(env)
    woke = gateway_sleep.call(env, {"op": "gw_wake", "timeout": 120, "begin": True}, 135)
    if not (woke and woke.get("ok")):
        raise RuntimeError("could not wake the gateway")
    mcp_bridge.slack_enter(strict=True, members=0, qid=f"owed-{e['id']}")
    try:
        text = (f"{sr.prefix_for(False)}A person asked this in a public thread earlier and was never answered. Answer it now, briefly (at most 6 short lines or "
                f"a short list), using only what edge_facts gives you plus general networking knowledge. Do NOT add an apology or a greeting: the sender adds it. "
                f"Never show configuration lines. The question: {e['question']}")
        out = await gw.complete(cfg, [{"role": "user", "content": text}], f"slack-owed-{e['id']}", None, timeout_s=300)
    finally:
        mcp_bridge.slack_leave(strict=True)
        gateway_sleep.call(env, {"op": "gw_end", "hold": 20}, 5)
    cleaned, _n = sr.clean_answer(str(out), ())
    return cleaned.strip()


async def main():
    env = load_env()
    d = json.load(open(PATH))
    for e in d["entries"]:
        if e.get("state") == "queued" and not e.get("draft"):
            e["draft"] = await draft(env, e)
            print("drafted", e["id"], len(e["draft"]), flush=True)
            json.dump(d, open(PATH + ".tmp", "w"))
            os.replace(PATH + ".tmp", PATH)
    print("DONE", flush=True)

asyncio.run(main())

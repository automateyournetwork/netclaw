"""Slack card (spec 9000): is local Slack connected, who may ask, how many questions. Read-only; never shows a token or a message text."""
from __future__ import annotations

ID, TITLE, WIDTH, EVERY = "slack", "Slack (direct to CatClaw)", 6, 15
SECTION = "members"

HTML = '<div id="slack_body" class=mut>Loading...</div>'

JS = r"""d => {
const el=document.getElementById('slack_body');
if(!d||d.available===false){el.innerHTML='<span class=mut>unavailable'+(d&&d.error?': '+esc(d.error):'')+'</span>';return}
if(!d.configured){el.innerHTML='<p>Not set up. Direct Slack needs a Slack app in Socket Mode: put <b>SLACK_APP_TOKEN</b> and <b>SLACK_BOT_TOKEN</b> in the app\'s private settings and the allowed Slack user ids in <b>NETCLAW_EDGE_SLACK_USERS</b> (see docs/EDGE-SLACK.md).</p>';return}
const ok=d.state=='connected';
let h='<p><b class="'+(ok?'ok':'warn')+'">'+(ok?'Connected to Slack':esc(d.state))+'</b>'+(d.connected_since?' <span class=mut>since '+new Date(d.connected_since*1000).toLocaleTimeString()+'</span>':'')+'</p>';
h+='<p class=mut>Who may ask: '+esc(d.allowed_users)+' Slack user(s)'+(d.allowed_channels?', @mentions only in '+esc(d.allowed_channels)+' channel(s)':'')+'. Questions answered or tried: '+esc(d.questions)+'; refused: '+esc(d.refused)+'.'+(d.last_event?' Last Slack event '+new Date(d.last_event*1000).toLocaleTimeString()+'.':'')+'</p>';
h+='<p class=mut>Same limits as the dashboard chat: it can read and propose, a human still approves and applies changes here. No answer while the model link is down (it says so).</p>';
if(d.last_error)h+='<p class=warn>Last problem: '+esc(d.last_error)+'</p>';
el.innerHTML=h}"""

CHAT_HINT = "Slack: direct messages and @mentions from allowed people reach the Border agent through a local Socket Mode relay (read-only card: /edge/api/ext/slack)."


def collect(rt):
    try:
        r = getattr(rt, "_slack", None)
        if r is None:
            return {"available": True, "configured": False}
        return {"available": True, **r.status()}
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"{type(exc).__name__}"}


def ISSUES(data):
    if isinstance(data, dict) and data.get("configured") and data.get("state") not in ("connected", "connecting"):
        return [{"severity": "info", "title": "Slack is not connected", "detail": (data.get("last_error") or "the relay is reconnecting")[:160]}]
    return []

"""Private gateway clients. No user-controlled hosts, verbs or OAuth scopes."""
from __future__ import annotations

import hashlib
import html
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import httpx

AGENT = "NetClaw Network Ops"
VIEW = "view:WorkCenter:InteractiveHTML"
DELEGATION = {"netclaw-border_" + name for name in
              ("delegate", "job_result", "risk_members", "member_capabilities")}
SECRETS = Path("/run/netclaw-secrets")
CONFIG = SECRETS / "network-ops.json"
DATA = Path("/var/lib/netclaw/slack-network-ops")


class Unavailable(Exception):
    """Service unavailable or response cannot be trusted. Never show service text."""


class RateLimited(Unavailable):
    """The service explicitly refused the call before accepting it."""


class Denied(Exception):
    """Confirmed refusal, before any agent started."""


def valid_id(value):
    return isinstance(value, str) and bool(re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", value
    )) and UUID(value).int != 0


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Binding:
    team: str
    channel: str
    owner: str
    bot: str
    agent: str
    review: str
    inventory_default: bool = False

    def __post_init__(self):
        for value, pattern in ((self.team, "T"), (self.channel, "[CG]"),
                               (self.owner, "[UW]"), (self.bot, "[UW]")):
            if not isinstance(value, str) or not re.fullmatch(pattern + "[A-Z0-9]{7,20}", value):
                raise ValueError("Invalid Slack binding")
        if self.owner == self.bot or not valid_id(self.agent) or type(self.inventory_default) is not bool:
            raise ValueError("Invalid operator or report definition")
        if not re.fullmatch("[0-9a-f]{64}", self.review):
            raise ValueError("Missing definition review")

    @property
    def key(self):
        return digest([self.team, self.channel, self.owner, self.bot, self.agent, self.review])


def request(client, method, url, **kwargs):
    # Limit upstream response size. In particular never relay Python tracebacks or
    # response bodies (session snapshots may contain entire private reports).
    with client.stream(method, url, **kwargs) as response:
        if response.status_code == 429:
            raise RateLimited()
        if response.status_code in (400, 401, 403, 404, 422):
            raise Denied(response.status_code)
        if not 200 <= response.status_code < 300:
            raise Unavailable()
        data = bytearray()
        for block in response.iter_bytes(chunk_size=65536):
            if len(data) + len(block) > 4 * 1024 * 1024:
                raise Unavailable()
            data.extend(block)
    result = json.loads(data)
    if not isinstance(result, dict):
        raise Unavailable()
    return result


class Slack:
    def __init__(self, client, token, binding):
        self.client = client
        self.token = token
        self.binding = binding
        self.identity_verified = False

    def _api(self, name, **params):
        headers = {"Authorization": "Bearer " + self.token}
        url = "https://slack.com/api/" + name
        if name == "chat.postMessage":
            payload = request(self.client, "POST", url, headers=headers, json=params)
        else:
            payload = request(self.client, "GET", url, headers=headers, params=params)
        if payload.get("ok") is not True:
            if payload.get("error") in ("ratelimited", "rate_limited"):
                raise RateLimited()
            raise Unavailable()
        return payload

    def verify_identity(self):
        self.identity_verified = False
        actual = self._api("auth.test")
        if (actual.get("team_id"), actual.get("user_id")) != (self.binding.team, self.binding.bot):
            raise Denied()
        self.identity_verified = True

    def ensure_identity(self):
        # Recovery may resume an existing report after a credential rotation.
        if not self.identity_verified:
            self.verify_identity()

    def original(self, ts, thread):
        """Authenticate the exact event against Slack, never an assistant transcript."""
        self.verify_identity()
        b = self.binding
        bounds = dict(channel=b.channel, oldest=ts, latest=ts, inclusive="true", limit=2)
        # An app mention can arrive just before it appears in history.
        for attempt in range(2):
            if thread == ts:
                data = self._api("conversations.history", **bounds)
            else:
                data = self._api("conversations.replies", ts=thread, **bounds)
            found = [m for m in data["messages"] if m.get("ts") == ts]
            if found:
                break
            if not attempt:
                time.sleep(0.6)
        if not found:
            raise Unavailable()
        if len(found) != 1:
            raise Denied()
        m = found[0]
        if (m.get("user") != b.owner or m.get("team", b.team) != b.team
                or m.get("type") != "message" or (m.get("thread_ts") or ts) != thread
                or any(m.get(k) for k in ("edited", "subtype", "bot_id", "app_id", "files", "attachments"))):
            raise Denied()
        text = m.get("text", "").strip()
        prefix = "<@" + b.bot + ">"
        if not text.startswith(prefix) or text.count("<@") != 1 or len(text) > 1024:
            raise Denied()
        return html.unescape(text[len(prefix):].strip(" ,:\t"))

    def notify(self, thread, text):
        self.ensure_identity()
        result = self._api("chat.postMessage", channel=self.binding.channel, thread_ts=thread,
                           text=text, reply_broadcast=False, unfurl_links=False, unfurl_media=False)
        if result.get("channel") != self.binding.channel or not result.get("ts"):
            raise Unavailable()


class Platform:
    """Only the installed, TLS-verified Itential origin can receive this client."""
    def __init__(self, client, settings):
        self.client = client
        host = settings["ITENTIAL_MCP_PLATFORM_HOST"].lower()
        port = int(settings.get("ITENTIAL_MCP_PLATFORM_PORT") or 443)
        if (not re.fullmatch(r"[a-z0-9][a-z0-9.-]*[a-z0-9]", host) or not 1 <= port <= 65535
                or any(str(settings.get(k, "")).lower() not in ("", "false", "0", "no") for k in
                       ("ITENTIAL_MCP_PLATFORM_DISABLE_TLS", "ITENTIAL_MCP_PLATFORM_DISABLE_VERIFY"))):
            raise Denied()
        self.origin = "https://" + host + (f":{port}" if port != 443 else "")
        self._credentials = {
            "grant_type": "client_credentials",
            "client_id": settings["ITENTIAL_MCP_PLATFORM_CLIENT_ID"],
            "client_secret": settings["ITENTIAL_MCP_PLATFORM_CLIENT_SECRET"],
        }
        self._token = None

    def _headers(self):
        if not self._token:
            r = request(self.client, "POST", self.origin + "/oauth/token", data=self._credentials)
            self._token = r["access_token"]
            if not isinstance(self._token, str) or not self._token:
                raise Denied()
        return {"Authorization": "Bearer " + self._token}

    def _get(self, path, **params):
        try:
            return request(self.client, "GET", self.origin + path, headers=self._headers(), params=params)
        except Denied as error:
            if error.args == (401,):
                self._token = None
                # Refresh once for reads only. Never replay a session start.
                return request(self.client, "GET", self.origin + path, headers=self._headers(), params=params)
            raise

    def definition(self, agent):
        if not valid_id(agent):
            raise Denied()
        obj = self._get("/agent-project-service/agents/" + agent)["data"]
        if obj.get("_id") != agent or obj.get("authorized") is not True:
            raise Denied()
        return obj

    def review(self, agent):
        """Include child capabilities and instructions in the operator's approval."""
        parent = self.definition(agent)
        schema = parent["inputSchema"]
        if (parent["name"] != AGENT or set(schema["properties"]) != {"request"}
                or schema["properties"]["request"]["type"] != "string" or schema["required"] != ["request"]):
            raise Denied()
        tools = [t["referenceId"] for t in parent["tools"]]
        child_ids = sorted(t.split(":", 1)[1] for t in tools if t.startswith("agent:"))
        if len(tools) != 3 or VIEW not in tools or len(set(child_ids)) != 2:
            raise Denied()
        children = [self.definition(key) for key in child_ids]
        for child in children:
            refs = [t["referenceId"] for t in child["tools"]]
            if not refs or any(not ref.startswith("gatewayService:") or
                               ref.rsplit(":", 1)[-1] not in DELEGATION for ref in refs):
                raise Denied()
        keys = ("_id", "name", "instructions", "inputSchema", "provider", "tools", "skills")
        return digest([self.origin, [{k: row.get(k) for k in keys} for row in [parent, *children]]])

    def start(self, agent, subject):
        # Single POST. Never re-authenticate and retry a possibly successful start.
        payload = {"agentDefinitionId": agent, "inputs": {"request": subject}}
        result = request(self.client, "POST", self.origin + "/agent-session-manager/sessions",
                         headers=self._headers(), json=payload)
        session = result.get("sessionId")
        if not valid_id(session):
            raise Unavailable()
        return session

    def session(self, session, agent):
        if not valid_id(session):
            raise Denied()
        row = self._get("/agent-session-manager/sessions/" + session)
        if row.get("sessionId") != session or row.get("agentDefinitionId") != agent:
            raise Unavailable()
        return row["status"]

    def pending(self, session):
        if not valid_id(session):
            raise Denied()
        path = "/work-center-service/work-items"
        try:
            rows = self._get(path, rootExecutionId=session)["items"]
        except Denied as error:
            # Work Center creates history only when the first manual task exists.
            if error.args == (404,):
                return []
            raise
        if not isinstance(rows, list):
            raise Unavailable()
        items = []
        for row in rows:
            if row.get("status") != "pending" or row.get("canView") is not True:
                continue
            item = row.get("id")
            if not valid_id(item):
                raise Unavailable()
            detail = self._get(path + "/" + item)
            if (detail.get("id") != item or detail.get("status") != "pending"
                    or detail.get("canView") is False
                    or (detail.get("rootExecution") or {}).get("id") != session):
                continue
            if ((row.get("rootExecution") or {}).get("id", session) != session or
                    (row.get("execution") or {}).get("id") != (detail.get("execution") or {}).get("id")):
                continue
            items.append(item)
        return items


def connections(binding):
    # Isolated stdio child. The OpenClaw model never gets these credentials.
    from dotenv import dotenv_values
    platform = SECRETS / "network-ops.env"
    settings = dotenv_values(platform if platform.exists() else SECRETS / "itential.env", interpolate=False)
    bot = dotenv_values(SECRETS / "slack.env", interpolate=False)["SLACK_BOT_TOKEN"]
    client = httpx.Client(timeout=httpx.Timeout(12, connect=5), follow_redirects=False, trust_env=False)
    return Slack(client, bot, binding), Platform(client, settings)

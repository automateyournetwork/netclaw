"""The chat's one upstream: the Border's OpenClaw gateway (spec 9000). The protocol is the NetClaw HUD server's, unchanged
(ui/netclaw-visual/server.js `/api/chat`, `getGatewayConfig`, src/hud-server/{gateway-auth,gateway-agent,chat-transport}.js):

  POST http://127.0.0.1:<gateway.port|18789>/v1/chat/completions       needs gateway.http.endpoints.chatCompletions.enabled
    Authorization: Bearer <OPENCLAW_GATEWAY_TOKEN>                     here: <data>/tokens.env `openclaw` (written by risk_init)
    x-openclaw-agent-id: <agent id>     x-openclaw-session-key: agent:<agent>:hud:<task id>
    {"model": "openclaw", "messages": [...], "stream": false}
  GET  /v1/models with the same bearer = the HUD's /api/gateway/status reachability probe (2 s).

Nothing here does member work: it forwards the operator's words to the Border agent, which decides what to delegate to the CVE /
PSIRT / NetBox / pyATS members.
"""
from __future__ import annotations
import json
import re
import time
from pathlib import Path

DEFAULT_PORT = 18789
CONTEXT_LIMIT = 40                                   # HUD CHAT_CONTEXT_LIMIT
SAFE_AGENT = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


class GatewayError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def _read_env_file(path: Path) -> dict:
    out = {}
    try:
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
                    v = v[1:-1]
                out[k.strip()] = v
    except OSError:
        pass
    return out


class GatewayConfig:
    def __init__(self, env):
        self.env = env
        self.data = Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw")
        self.home = self.data / "border"
        try:
            cfg = json.loads((self.home / "openclaw.json").read_text())
        except (OSError, ValueError):
            cfg = {}
        gw = cfg.get("gateway") or {}
        self.port = int(gw.get("port") or DEFAULT_PORT)
        self.completions = (((gw.get("http") or {}).get("endpoints") or {}).get("chatCompletions") or {}).get("enabled") is True
        self.configured = bool(cfg)
        self.agent = self._agent_id(cfg, env.get("HUD_AGENT_ID"))
        self.url = env.get("NETCLAW_EDGE_GATEWAY_URL") or f"http://127.0.0.1:{self.port}"

    @staticmethod
    def _agent_id(cfg, override):
        agents = cfg.get("agents") or {}
        entries, legacy = agents.get("entries"), agents.get("list")
        legacy = legacy if isinstance(legacy, list) else []
        ids = list(entries) if isinstance(entries, dict) and entries else [a.get("id") for a in legacy if isinstance(a, dict)]
        aid = override or next((a.get("id") for a in legacy if isinstance(a, dict) and a.get("default")), None) \
            or (ids[0] if len(ids) == 1 else ("main" if "main" in ids or not ids else None))
        return aid if aid and SAFE_AGENT.match(str(aid)) else "main"

    def token(self) -> str:
        """Read on every call so a rotated token is picked up. Never logged, never stored."""
        t = self.env.get("OPENCLAW_GATEWAY_TOKEN") or _read_env_file(self.data / "tokens.env").get("openclaw") \
            or _read_env_file(self.home / ".env").get("OPENCLAW_GATEWAY_TOKEN") or ""
        return t if t and not re.search(r"[\r\n\0]", t) else ""


async def status(cfg: GatewayConfig, client=None) -> dict:
    """The HUD's /api/gateway/status answer."""
    import httpx
    tok = cfg.token()
    own = client is None
    client = client or httpx.AsyncClient()
    reachable = False
    try:
        r = await client.get(f"{cfg.url}/v1/models", headers={"Authorization": f"Bearer {tok}"} if tok else {}, timeout=2.0)
        reachable = r.is_success
    except httpx.HTTPError:
        reachable = False
    finally:
        if own:
            await client.aclose()
    online = reachable and cfg.completions
    return {"online": online, "reachable": reachable, "chatCompletionsEnabled": cfg.completions, "port": cfg.port,
            "reason": "gateway-unreachable" if not reachable else (None if cfg.completions else "chat-completions-disabled")}


async def complete(cfg: GatewayConfig, messages: list, session_key: str, client=None, timeout_s=900) -> str:
    """One non-streaming turn (what the HUD does). Raises GatewayError(code, readable message)."""
    import httpx
    if not cfg.completions:
        raise GatewayError("chat-completions-disabled", "OpenClaw is reachable, but its chat compatibility endpoint is disabled. "
                           "Enable gateway.http.endpoints.chatCompletions on the Border and restart the gateway.")
    tok = cfg.token()
    if not tok:
        raise GatewayError("no-token", "The Border agent's access token is not available.")
    headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/json", "x-openclaw-agent-id": cfg.agent,
               "x-openclaw-session-key": session_key}
    own = client is None
    client = client or httpx.AsyncClient()
    t0 = time.monotonic()
    try:
        r = await client.post(f"{cfg.url}/v1/chat/completions", headers=headers, timeout=httpx.Timeout(timeout_s, connect=5),
                              content=json.dumps({"model": "openclaw", "messages": messages, "stream": False}))
    except httpx.TimeoutException:
        _usage(cfg, t0, None, "", False)
        raise GatewayError("timeout", f"The gateway did not finish within {timeout_s // 60} minutes. The HTTP request was cancelled; "
                           "check the gateway for any tool actions before retrying.")
    except httpx.HTTPError:
        _usage(cfg, t0, None, "", False)
        raise GatewayError("gateway-unreachable", "OpenClaw gateway could not complete the chat request. Check the gateway terminal for details.")
    finally:
        if own:
            await client.aclose()
    if not r.is_success:
        _usage(cfg, t0, None, "", False)
        raise GatewayError("rejected", f"OpenClaw rejected the chat request (HTTP {r.status_code}). Check the gateway terminal for details.")
    try:
        _body = r.json()
        _usage(cfg, t0, _body.get("usage"), _body.get("model") or "", True)
    except (ValueError, AttributeError):
        pass
    try:
        ch = (r.json().get("choices") or [{}])[0]
        text = (ch.get("message") or {}).get("content") or ch.get("text") or ""
    except (ValueError, AttributeError):
        text = ""
    if not isinstance(text, str) or not text.strip():
        raise GatewayError("empty", "OpenClaw returned an empty chat response. Check the gateway before retrying.")
    return text.strip()


def _usage(cfg, t0, usage_field, model, ok):
    """Token accounting hook (T097): never raises, never stores prompt text."""
    try:
        import usage
        usage.record("chat", model, "", usage_field, int((time.monotonic() - t0) * 1000), ok, "gateway", env={"NETCLAW_EDGE_DATA": str(cfg.data)})
    except Exception:   # noqa: BLE001
        pass

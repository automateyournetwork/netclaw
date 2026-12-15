"""Policy core for the NetClaw Border MCP service (spec 222).

The Itential gateway co-located with the Border is the only caller. It reaches
the Border, never a member: member work goes through the Border's own routing
and delegation (daemon API /n2n/route), under the Border's rules. Every call,
allowed or not, appends one Platform call record to the Border audit.

Pure logic (no MCP import) so it is contract-tested offline with a fake daemon.
"""
import asyncio
import json
import os
import re
import stat
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

CALLER = "itential-gateway:" + os.environ.get("NETCLAW_ITENTIAL_CLUSTER_ID", "unknown")
DAEMON = os.environ.get("BGP_DAEMON_API", "http://127.0.0.1:8179")
MAX_PROMPT = 8000
MAX_REF = 128
MAX_RUNNING = 4
AGENT_TIMEOUT_S = int(os.environ.get("NETCLAW_BORDER_MCP_AGENT_TIMEOUT_S", "600"))
SESSION_KEY = "itential-gateway"
# Until the 2.1 approvals spec bridges Work Center approvals, anything that looks like a
# change is refused here even if a member's scope contains it (FR-014).
WRITE_HINT = re.compile(r"(config|change|deploy|push|remediat|provision|delete|lifecycle|write|apply)", re.IGNORECASE)
# Capabilities whose purpose includes changing a system, even though their names do not say so
# (owner decision 2026-12-14: a "read" capability must not be able to create a Platform group).
WRITE_CAPABILITIES = frozenset({
    "admin-config", "admin-platform", "builder-agent", "flowagent", "flowagent-skill-builder",
    "iag", "itential-devices", "itential-golden-config", "itential-inventory", "itential-json-forms",
    "itential-lcm", "itential-mop", "operator", "qa-agent"})


def is_write(capability: str) -> bool:
    return capability in WRITE_CAPABILITIES or bool(WRITE_HINT.search(capability))
_SECRET = re.compile(r"(password|passwd|secret|token|api[_-]?key|community)\s*[:=]\s*\S+", re.IGNORECASE)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@+=~-]{0,199}")

JOBS: dict = {}
_TASKS: set = set()


class AuditError(RuntimeError):
    pass


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def home() -> Path:
    return Path(os.environ.get("OPENCLAW_STATE_DIR", str(Path.home() / ".openclaw")))


def audit_path() -> Path:
    return Path(os.environ.get("NETCLAW_BORDER_MCP_AUDIT", home() / "netclaw-federation" / "itential-calls.jsonl"))


def redact(text) -> str:
    return _SECRET.sub(lambda m: m.group(1) + "=[redacted]", str(text))


def audit(record: dict) -> None:
    """Append-only; a failure refuses the call (no unaudited work)."""
    try:
        p = audit_path()
        p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, sort_keys=True) + "\n")
    except OSError as e:
        raise AuditError("audit unavailable") from e


def envelope(tool, ok, rid, data=None, code=None, message=None):
    out = {"ok": ok, "tool": tool, "request_id": rid, "observed_at": now()}
    if ok:
        out["data"] = data
    else:
        out["error"] = {"code": code, "message": message or code}
    return out


def clean_ref(platform_ref):
    if platform_ref is None or platform_ref == "":
        return None
    text = str(platform_ref)
    return text[:MAX_REF] if re.fullmatch(r"[\x20-\x7e]{1,512}", text) else None


def record(tool, rid, platform_ref, decision, outcome, started, member=None, extra=None):
    rec = {"request_id": rid, "at": now(), "caller": CALLER, "platform_ref": clean_ref(platform_ref),
           "tool": tool, "member": member, "decision": decision, "outcome": outcome,
           "duration_ms": int((time.monotonic() - started) * 1000)}
    if extra:
        rec.update(extra)
    audit(rec)


# ── daemon API client (key from the Border home; never argv/env) ─────────────
def daemon_headers() -> dict:
    path = os.environ.get("NETCLAW_DAEMON_API_KEY_FILE") or str(home() / "netclaw-federation" / "daemon-api.env")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > 256:
            raise PermissionError("daemon_key_unsafe")
        m = re.fullmatch(rb"NETCLAW_DAEMON_API_KEY=([A-Za-z0-9_-]{43,128})\n?", os.read(fd, 257))
    finally:
        os.close(fd)
    if not m:
        raise PermissionError("daemon_key_unsafe")
    return {"X-NetClaw-Daemon-Key": m.group(1).decode()}


class Daemon:
    """Minimal async client; replaced by a fake in tests."""

    async def call(self, method, path, body=None, timeout=20.0):
        import httpx
        async with httpx.AsyncClient(base_url=DAEMON, timeout=timeout, trust_env=False,
                                     headers=daemon_headers()) as client:
            r = await client.request(method, path, json=body)
            try:
                return r.status_code, r.json()
            except ValueError:
                return r.status_code, {"error": "non-json response"}


DAEMON_CLIENT = Daemon()


def member_view(raw) -> list:
    """Normalize /n2n/members into [{id, name, state, capabilities}] (no keys, endpoints or addresses)."""
    rows = raw.get("members", raw) if isinstance(raw, dict) else raw
    out = []
    for m in rows or []:
        if not isinstance(m, dict):
            continue
        member_id = str(m.get("member_id") or m.get("id") or "")
        caps = m.get("specialty") or m.get("capabilities") or m.get("skills") or []
        caps = [c.get("name") if isinstance(c, dict) else str(c) for c in caps]
        out.append({"id": member_id, "name": member_id.rsplit("/", 1)[-1], "state": m.get("state"),
                    "capabilities": sorted(c for c in caps if c)})
    return out


async def _members():
    status, body = await DAEMON_CLIENT.call("GET", "/n2n/members")
    if status != 200:
        raise RuntimeError("members unavailable")
    return member_view(body)


# ── tools ─────────────────────────────────────────────────────────────────────
async def run_tool(tool, platform_ref, fn, member=None):
    rid = uuid.uuid4().hex
    started = time.monotonic()
    try:
        ok, data, code = await fn(rid)
    except AuditError:
        raise
    except Exception:
        ok, data, code = False, None, "internal"
    decision = "denied" if code in ("denied", "invalid_argument") else "allowed"
    try:
        record(tool, rid, platform_ref, decision, "ok" if ok else f"error:{code}", started, member=member)
    except AuditError:
        return envelope(tool, False, rid, code="internal", message="audit unavailable; call refused")
    return envelope(tool, True, rid, data) if ok else envelope(tool, False, rid, code=code)


async def border_status(platform_ref=None):
    async def fn(rid):
        status, body = await DAEMON_CLIENT.call("GET", "/n2n/status")
        if status != 200:
            return False, None, "internal"
        members = await _members()
        data = {"risk_name": os.environ.get("N2N_RISK_NAME") or body.get("risk_name"),
                "role": "border",
                "identity": body.get("identity"),
                "gateway_cluster": CALLER.split(":", 1)[1],
                "peers": len(body.get("peers") or []),
                "members": [{"id": m["id"], "state": m["state"], "capabilities": len(m["capabilities"])} for m in members]}
        return True, data, None
    return await run_tool("border_status", platform_ref, fn)


async def risk_members(platform_ref=None):
    async def fn(rid):
        return True, {"members": await _members()}, None
    return await run_tool("risk_members", platform_ref, fn)


async def member_capabilities(member, platform_ref=None):
    async def fn(rid):
        if not isinstance(member, str) or not _ID.fullmatch(member):
            return False, None, "invalid_argument"
        for m in await _members():
            if member in (m["id"], m["name"]):
                caps = [{"name": c, "access": "write" if is_write(c) else "read"} for c in m["capabilities"]]
                return True, {"member": m["name"], "state": m["state"], "capabilities": caps}, None
        return False, None, "denied"
    return await run_tool("member_capabilities", platform_ref, fn, member=member)


async def audit_lookup(request_id=None, platform_ref=None, limit=20):
    async def fn(rid):
        n = max(1, min(int(limit or 20), 50))
        rows = []
        p = audit_path()
        if p.is_file():
            for line in reversed(p.read_text().splitlines()):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if request_id and r.get("request_id") != request_id:
                    continue
                if platform_ref and r.get("platform_ref") != clean_ref(platform_ref):
                    continue
                rows.append(r)
                if len(rows) >= n:
                    break
        return True, {"records": rows}, None
    return await run_tool("audit_lookup", platform_ref, fn)


def _running():
    return sum(1 for j in JOBS.values() if j["status"] == "running")


async def delegate(member, capability, request_text, platform_ref=None):
    async def fn(rid):
        if not all(isinstance(v, str) and _ID.fullmatch(v) for v in (member, capability)):
            return False, None, "invalid_argument"
        if not isinstance(request_text, str) or not request_text.strip() or len(request_text) > MAX_PROMPT:
            return False, None, "invalid_argument"
        match = next((m for m in await _members() if member in (m["id"], m["name"])), None)
        if match is None or capability not in match["capabilities"]:
            return False, None, "denied"
        if match["state"] not in ("enrolled", "active"):
            return False, None, "member_unavailable"
        if is_write(capability):
            return False, None, "denied"
        status, body = await DAEMON_CLIENT.call("POST", "/n2n/route",
                                                {"capability": capability, "request_text": request_text}, timeout=60)
        task_id = (body or {}).get("task_id") if isinstance(body, dict) else None
        if status != 200 or not task_id:
            return False, None, "member_unavailable"
        JOBS[rid] = {"kind": "delegate", "task_id": task_id, "status": "running", "submitted": now()}
        return True, {"job_id": rid, "status": "running", "member": match["name"], "capability": capability}, None
    return await run_tool("delegate", platform_ref, fn, member=member)


async def _agent_worker(job_id, prompt, runner):
    job = JOBS[job_id]
    try:
        reply, _t = await runner(prompt, session_key=SESSION_KEY, timeout_s=AGENT_TIMEOUT_S)
        job.update(status="done", result=reply[:12000])
    except TimeoutError:
        job.update(status="error", code="timeout")
    except Exception:
        job.update(status="error", code="internal")
    job["finished"] = now()


async def ask(prompt, platform_ref=None, runner=None):
    async def fn(rid):
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > MAX_PROMPT:
            return False, None, "invalid_argument"
        if _running() >= MAX_RUNNING:
            return False, None, "denied"
        run = runner
        if run is None:
            sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "protocol-mcp"))
            from bgp.federation.gateway import run_agent_turn as run
        JOBS[rid] = {"kind": "ask", "status": "running", "submitted": now()}
        task = asyncio.get_running_loop().create_task(_agent_worker(rid, prompt, run))
        _TASKS.add(task)
        task.add_done_callback(_TASKS.discard)
        return True, {"job_id": rid, "status": "running"}, None
    return await run_tool("ask", platform_ref, fn)


async def job_result(job_id, platform_ref=None, wait_s=20):
    async def fn(rid):
        if not isinstance(job_id, str) or not re.fullmatch(r"[0-9a-f]{32}", job_id) or job_id not in JOBS:
            return False, None, "invalid_argument"
        job = JOBS[job_id]
        deadline = time.monotonic() + max(0, min(int(wait_s), 20))
        while True:
            if job["kind"] == "delegate":
                _status, body = await DAEMON_CLIENT.call("GET", f"/n2n/tasks/{job['task_id']}")
                state = (body or {}).get("state") if isinstance(body, dict) else None
                if state in ("completed", "succeeded", "done"):
                    job.update(status="done", result=(body.get("output_text") or body.get("result") or "")[:12000])
                elif state in ("failed", "cancelled", "error", "expired"):
                    job.update(status="error", code=state if state != "error" else "member_unavailable")
            if job["status"] != "running" or time.monotonic() >= deadline:
                break
            await asyncio.sleep(1)
        data = {"job_id": job_id, "status": job["status"]}
        if job["status"] == "done":
            data["result"] = job.get("result")
        if job["status"] == "error":
            data["code"] = job.get("code")
        return True, data, None
    return await run_tool("job_result", platform_ref, fn)


# ── per-member tools (the Platform sees each member as a Border tool) ──────────
def _members_root() -> Path:
    return Path(os.environ.get("NETCLAW_DATA") or home().parent) / "members"


def capability_summary(member: str, capability: str, limit: int = 140) -> str:
    """One line from the member skill's SKILL.md description (frontmatter), or ''."""
    if not (_ID.fullmatch(member) and _ID.fullmatch(capability)):
        return ""
    p = _members_root() / member / "workspace/skills" / capability / "SKILL.md"
    try:
        text = p.read_text(errors="replace")[:8192]
    except OSError:
        return ""
    m = re.search(r"^description:\s*(?:[>|][-+]?\s*\n((?:[ \t]+.*\n?)+)|(.+))", text, re.MULTILINE)
    if not m:
        return ""
    desc = " ".join((m.group(1) or m.group(2) or "").split()).strip("\"'")
    first = re.split(r"(?<=[.!?])\s", desc, maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit - 1].rstrip() + "…"


async def member_tool_specs() -> list:
    """[{member, capabilities:[{name, summary}]}] for active members' read capabilities."""
    specs = []
    for m in await _members():
        if m["state"] not in ("enrolled", "active") or not _ID.fullmatch(m["name"]):
            continue
        caps = [c for c in m["capabilities"] if _ID.fullmatch(c) and not is_write(c)]
        if caps:
            specs.append({"member": m["name"],
                          "capabilities": [{"name": c, "summary": capability_summary(m["name"], c)} for c in caps]})
    return specs


# ── HUD snapshot for the Platform (headless HUD, spec 222) ─────────────────────
def _esc(v) -> str:
    import html
    return html.escape("" if v is None else str(v), quote=True)


def render_hud(status: dict, members: list, live: dict, audit_rows: list) -> str:
    """Self-contained HTML snapshot: identity, peers, members and capabilities, recent Platform calls."""
    css = ("<style>.nc{font-family:system-ui,sans-serif;font-size:13px;color:#1b1f24}.nc h2{margin:4px 0 8px}"
           ".nc h3{margin:14px 0 6px}.nc table{border-collapse:collapse;width:100%}"
           ".nc td,.nc th{border:1px solid #d0d7de;padding:4px 6px;text-align:left;vertical-align:top}"
           ".nc th{background:#f3f5f7}.ok{color:#1a7f37;font-weight:600}.bad{color:#cf222e;font-weight:600}"
           ".nc .caps{color:#57606a}</style>")
    peers = status.get("peers") or []
    out = [css, '<div class="nc">',
           f"<h2>NetClaw Border {_esc(os.environ.get('N2N_RISK_NAME') or '')}</h2>",
           f"<p>Identity <b>{_esc(status.get('identity'))}</b> &middot; gateway cluster <b>{_esc(CALLER.split(':', 1)[1])}</b>"
           f" &middot; snapshot {_esc(now())}</p>",
           f"<h3>Federated peers ({len(peers)})</h3><table><tr><th>Peer</th><th>Name</th><th>State</th></tr>"]
    for p in peers:
        cls = "ok" if p.get("state") == "federated" else "bad"
        out.append(f"<tr><td>{_esc(p.get('identity'))}</td><td>{_esc(p.get('display_name'))}</td>"
                   f"<td class=\"{cls}\">{_esc(p.get('state'))}</td></tr>")
    out.append(f"</table><h3>Members ({len(members)})</h3><table><tr><th>Member</th><th>State</th><th>Capabilities</th></tr>")
    for m in members:
        up = live.get(m["id"])
        cls = "ok" if m["state"] in ("active", "enrolled") and up is not False else "bad"
        state = m["state"] + ("" if up is None else (" (live)" if up else " (down)"))
        out.append(f"<tr><td><b>{_esc(m['name'])}</b></td><td class=\"{cls}\">{_esc(state)}</td>"
                   f"<td class=\"caps\">{_esc(', '.join(m['capabilities']))}</td></tr>")
    out.append("</table><h3>Recent Platform calls</h3><table><tr><th>Time</th><th>Tool</th><th>Member</th>"
               "<th>Decision</th><th>Outcome</th><th>Platform ref</th></tr>")
    for r in audit_rows:
        out.append("<tr>" + "".join(f"<td>{_esc(r.get(k))}</td>" for k in
                                     ("at", "tool", "member", "decision", "outcome", "platform_ref")) + "</tr>")
    out.append("</table></div>")
    return "".join(out)


async def hud_page(platform_ref=None, audit_limit=15):
    async def fn(rid):
        status_code, status = await DAEMON_CLIENT.call("GET", "/n2n/status")
        m_code, raw = await DAEMON_CLIENT.call("GET", "/n2n/members")
        if status_code != 200 or m_code != 200:
            return False, None, "internal"
        rows = raw.get("members", raw) if isinstance(raw, dict) else raw
        live = {str(m.get("member_id")): m.get("live") for m in rows or [] if isinstance(m, dict)}
        recent = []
        p = audit_path()
        if p.is_file():
            for line in reversed(p.read_text().splitlines()[-500:]):
                try:
                    recent.append(json.loads(line))
                except ValueError:
                    continue
                if len(recent) >= max(1, min(int(audit_limit or 15), 50)):
                    break
        members = member_view(raw)
        html_doc = render_hud(status, members, live, recent)
        return True, {"html": html_doc, "identity": status.get("identity"), "members": len(members),
                      "peers": len(status.get("peers") or [])}, None
    return await run_tool("hud_page", platform_ref, fn)



# ── Itential sign-in for the live HUD (the 2.1 identity spec early slice) ─────────────────
# The Platform signs the person in. A Platform job ("NetClaw HUD") calls hud_signin
# with its own job id; the Border reads that job back from the Platform with its
# own service account, takes the person who started it from the job, checks the
# account is active and in an allowed group, and mints a one-time HUD link that
# carries that identity. Nothing the caller supplies names the person.
HUD_LABEL = "netclaw-hud-itential-v1"
HUD_TTL_S = 120
SIGNIN_MAX_AGE_S = 600
_JOB_ID = re.compile(r"[a-f0-9]{24}")


def platform_env() -> dict:
    root = Path(os.environ.get("NETCLAW_SECRETS", "/run/netclaw-secrets"))
    out = {}
    try:
        for line in (root / "itential.env").read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                out[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return out


class Platform:
    """Minimal read-only Platform client using the gateway's OAuth service account."""

    def __init__(self, env=None):
        self.env = env if env is not None else platform_env()
        host = self.env.get("ITENTIAL_MCP_PLATFORM_HOST", "")
        self.base = f"https://{host}:{self.env.get('ITENTIAL_MCP_PLATFORM_PORT') or '443'}" if host else ""
        self.token = None

    def _ctx(self):
        import ssl
        ctx = ssl.create_default_context()
        if self.env.get("ITENTIAL_MCP_PLATFORM_DISABLE_VERIFY", "").lower() in ("1", "true", "yes"):
            ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
        return ctx

    def get(self, path: str) -> dict:
        import urllib.parse
        import urllib.request
        if not self.base:
            raise RuntimeError("platform not configured")
        if not self.token:
            body = urllib.parse.urlencode({"grant_type": "client_credentials",
                                           "client_id": self.env.get("ITENTIAL_MCP_PLATFORM_CLIENT_ID", ""),
                                           "client_secret": self.env.get("ITENTIAL_MCP_PLATFORM_CLIENT_SECRET", "")}).encode()
            req = urllib.request.Request(self.base + "/oauth/token", data=body,
                                         headers={"Content-Type": "application/x-www-form-urlencoded"})
            with urllib.request.urlopen(req, context=self._ctx(), timeout=20) as r:
                self.token = json.load(r)["access_token"]
        req = urllib.request.Request(self.base + path, headers={"Authorization": f"Bearer {self.token}"})
        with urllib.request.urlopen(req, context=self._ctx(), timeout=20) as r:
            return json.load(r)


PLATFORM_FACTORY = Platform


def hud_access() -> dict:
    path = Path(os.environ.get("NETCLAW_HUD_ACCESS_FILE") or home() / "netclaw-hud" / "local-access.json")
    data = json.loads(path.read_text())
    if not re.fullmatch(r"[a-f0-9]{64}", data.get("key", "")) or not data.get("installationId"):
        raise RuntimeError("hud access key unavailable")
    return data


def mint_hud_link(identity: dict, access: dict, origin: str, now_s=None) -> str:
    import base64
    import hashlib
    import hmac
    nonce = uuid.uuid4().hex
    exp = int(now_s if now_s is not None else time.time()) + HUD_TTL_S
    payload = base64.urlsafe_b64encode(json.dumps(identity, separators=(",", ":"), sort_keys=True).encode()).decode().rstrip("=")
    msg = f"{HUD_LABEL}|{access['installationId']}|{nonce}|{exp}|{payload}".encode()
    mac = hmac.new(bytes.fromhex(access["key"]), msg, hashlib.sha256).hexdigest()
    return f"{origin.rstrip('/')}/api/hud/local/open?c={nonce}.{exp}.{payload}.{mac}"


def resolve_signin(platform, job_id: str, now_ms=None) -> dict:
    """The verified person behind a running NetClaw HUD job, or ValueError(reason)."""
    if not _JOB_ID.fullmatch(job_id or ""):
        raise ValueError("platform_ref must be the NetClaw HUD job id")
    job = platform.get(f"/operations-manager/jobs/{job_id}").get("data") or {}
    workflow = os.environ.get("NETCLAW_HUD_SIGNIN_WORKFLOW", "NetClaw HUD")
    if job.get("name") != workflow or job.get("status") != "running":
        raise ValueError("not a running NetClaw HUD job")
    metrics = job.get("metrics") or {}
    started = int(metrics.get("start_time") or 0)
    if (now_ms if now_ms is not None else time.time() * 1000) - started > SIGNIN_MAX_AGE_S * 1000:
        raise ValueError("job too old; run NetClaw HUD again")
    account_id = str(metrics.get("user") or "")
    if not _JOB_ID.fullmatch(account_id):
        raise ValueError("job has no starting account")
    account = platform.get(f"/authorization/accounts/{account_id}")
    if account.get("inactive") or account.get("provenance") == "Service Account":
        raise ValueError("account cannot sign in to the HUD")
    groups = []
    for m in account.get("memberOf") or []:
        gid = str((m or {}).get("groupId") or "")
        if _JOB_ID.fullmatch(gid):
            name = platform.get(f"/authorization/groups/{gid}").get("name")
            if name:
                groups.append(str(name))
    allowed = {g.strip() for g in os.environ.get("NETCLAW_HUD_ALLOWED_GROUPS", "admins").split(",") if g.strip()}
    if not allowed & set(groups):
        raise PermissionError("not in a group allowed to open the HUD")
    return {"u": str(account.get("username") or account_id)[:200], "g": sorted(groups)[:20],
            "r": "admin" if "admins" in groups else "operator", "p": platform.base.split("//", 1)[-1].split(":")[0],
            "j": job_id}


async def hud_signin(platform_ref=None):
    rid = uuid.uuid4().hex
    started = time.monotonic()
    who, ok, code, data, reason = None, False, None, None, "the HUD sign-in is unavailable right now"
    try:
        platform = PLATFORM_FACTORY()
        identity = await asyncio.to_thread(resolve_signin, platform, str(platform_ref or ""))
        who = identity["u"]
        origin = os.environ.get("NETCLAW_HUD_PUBLIC_URL") or \
            f"http://localhost:{os.environ.get('NETCLAW_HUD_PUBLISHED_PORT', '3000')}"
        url = mint_hud_link(identity, await asyncio.to_thread(hud_access), origin)
        html_doc = (f'<div class="nc" style="font-family:system-ui,sans-serif">'
                    f'<p>Signed in to Itential as <b>{_esc(who)}</b> ({_esc(", ".join(identity["g"]))}).</p>'
                    f'<p><a href="{_esc(url)}" target="_blank" rel="noopener noreferrer" '
                    f'style="display:inline-block;padding:8px 14px;background:#1393d3;color:#fff;border-radius:6px;text-decoration:none">'
                    f'Open the live NetClaw HUD</a></p>'
                    f'<p><b>Open it in a new tab:</b> right-click the button and choose '
                    f'<i>Open link in new tab</i> (or Cmd/Ctrl-click). The Platform does not allow '
                    f'the HUD to open inside this task. You can also copy this address into a new tab:</p>'
                    f'<pre style="white-space:pre-wrap;word-break:break-all;user-select:all;'
                    f'background:#f4f4f4;padding:8px;border-radius:4px;font-size:12px">{_esc(url)}</pre>'
                    f'<p style="color:#666">The link works once, for {HUD_TTL_S // 60} minutes, and only for you. '
                    f'Your HUD session lasts 8 hours.</p></div>')
        ok, data = True, {"url": url, "html": html_doc, "username": who, "groups": identity["g"], "expires_in_s": HUD_TTL_S}
    except PermissionError as e:
        code, reason = "denied", str(e)
    except ValueError as e:
        code, reason = "invalid_argument", str(e)
    except Exception:
        code = "internal"
    try:
        record("hud_signin", rid, platform_ref, "allowed" if ok else ("denied" if code in ("denied", "invalid_argument") else "allowed"),
               "ok" if ok else f"error:{code}", started, extra={"platform_user": who})
    except AuditError:
        return envelope("hud_signin", False, rid, code="internal", message="audit unavailable; call refused")
    if ok:
        return envelope("hud_signin", True, rid, data)
    out = envelope("hud_signin", False, rid, code=code, message=reason)
    # The Platform page shows data.html either way, so a refused person sees why.
    out["data"] = {"html": f'<div style="font-family:system-ui,sans-serif"><p><b>No HUD link:</b> {_esc(reason)}.</p>'
                           f'<p>Open NetClaw HUD again from your own Platform sign-in. Request {_esc(rid)}.</p></div>'}
    return out

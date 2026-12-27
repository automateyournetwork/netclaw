"""Which tools and members answered a chat turn, and what they returned (spec 9000). Read-only; a failure here never breaks a chat.

The gateway's chat reply is plain text. OpenClaw's own session trajectory (`openclaw sessions export-trajectory --session-key K --json`)
holds every tool call and result, so the Border reads it before and after the turn and keeps what is new. The export format is not
fixed, so the parser is tolerant: any object that looks like a tool call (a name plus arguments) is a call, and any object that carries
the same call id plus a result or output is its result. Secrets are redacted before anything is stored or shown.
"""
from __future__ import annotations
import asyncio
import html
import json
import re
import secrets
import time
from collections import OrderedDict

from chat_store import redact

MEMBER_HINT = re.compile(r"member|delegate|n2n|ncfed|route_task|risk_", re.I)
MEMBER_NAME = re.compile(r"""["']?(?:member|target|peer)["']?\s*[:=]\s*["']?([A-Za-z0-9_.:-]{2,40})""", re.I)
CALL_TYPES = {"tool_call", "toolcall", "tool_use", "tooluse", "function_call", "functioncall", "tool-call"}
RESULT_TYPES = {"tool_result", "toolresult", "function_call_output", "tool-result", "tool_output"}
MAX_ARG, MAX_RES = 1200, 8000


def _walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from _walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v)


def _s(v, cap):
    if v is None:
        return ""
    if not isinstance(v, str):
        try:
            v = json.dumps(v, default=str, ensure_ascii=False)
        except (TypeError, ValueError):
            v = str(v)
    return v if len(v) <= cap else v[:cap] + f" ... [{len(v) - cap} more characters]"


def _cid(n):
    return n.get("id") or n.get("toolCallId") or n.get("tool_call_id") or n.get("callId") or n.get("call_id") or n.get("tool_use_id")


def _name(n):
    f = n.get("function") if isinstance(n.get("function"), dict) else {}
    return n.get("name") or n.get("tool") or n.get("toolName") or n.get("tool_name") or f.get("name")


def _args(n):
    f = n.get("function") if isinstance(n.get("function"), dict) else {}
    for k in ("arguments", "args", "input", "params", "parameters"):
        if k in n:
            return n[k]
        if k in f:
            return f[k]
    return None


def extract_calls(raw) -> list:
    """Parsed trajectory JSON -> [{id, name, args, result, status}] in order of appearance. Never raises."""
    calls, by_id, order = [], {}, 0
    try:
        for n in _walk(raw):
            t = str(n.get("type") or n.get("kind") or n.get("event") or "").lower().replace(" ", "_")
            nm, cid = _name(n), _cid(n)
            is_result = t in RESULT_TYPES or (str(n.get("role", "")).lower() == "tool") or ("result" in n and cid and not nm) or ("output" in n and cid and t != "message" and not nm)
            if is_result and cid is not None:
                val = n.get("result", n.get("output", n.get("content")))
                c = by_id.get(str(cid))
                if c is not None:
                    c["result"] = _s(val, MAX_RES)
                    c["status"] = "error" if (n.get("is_error") or n.get("isError") or n.get("error")) else "ok"
                continue
            if nm and (t in CALL_TYPES or _args(n) is not None) and t not in RESULT_TYPES:
                key = str(cid) if cid is not None else f"_{order}"
                if key in by_id:
                    continue
                c = {"id": key, "name": str(nm), "args": _s(_args(n), MAX_ARG), "result": "", "status": "no result recorded"}
                by_id[key] = c
                calls.append(c)
                order += 1
    except Exception:
        return calls
    return calls


def classify(c: dict) -> dict:
    blob = f"{c['name']} {c['args']}"
    is_member = bool(MEMBER_HINT.search(c["name"]))
    m = MEMBER_NAME.search(c["args"]) if is_member else None
    return {**c, "kind": "member" if is_member else "tool", "member": (m.group(1) if m else "")}


def summarise(calls: list) -> dict:
    cc = [classify(c) for c in calls]
    tools = [c for c in cc if c["kind"] == "tool"]
    members = [c for c in cc if c["kind"] == "member"]
    uniq = lambda xs: list(dict.fromkeys(xs))
    return {"tools": len(tools), "members": len(members), "tool_names": uniq(c["name"] for c in tools),
            "member_names": uniq((c["member"] or c["name"]) for c in members), "errors": sum(1 for c in cc if c["status"] == "error")}


def footer(trace_id: str, s: dict) -> str:
    """One quiet line under the answer, plus the link that opens the output. Empty when nothing was called."""
    if not (s["tools"] or s["members"]):
        return ""
    parts = []
    if s["tools"]:
        names = ", ".join(s["tool_names"][:4]) + (" ..." if len(s["tool_names"]) > 4 else "")
        parts.append(f"{s['tools']} tool call{'s' if s['tools'] != 1 else ''} ({names})")
    if s["members"]:
        parts.append(f"{s['members']} member call{'s' if s['members'] != 1 else ''} ({', '.join(s['member_names'][:4])})")
    err = f", {s['errors']} with errors" if s["errors"] else ""
    return f"\n\n---\n*Used {' and '.join(parts)}{err}. [Show tool output](/api/chat/trace/{trace_id})*"


async def export(env, session_key, timeout_s=10):
    """Run the OpenClaw trajectory export for one session. Returns parsed JSON, or None if unavailable (never raises)."""
    binary = (env or {}).get("NETCLAW_OPENCLAW_BIN") or "openclaw"
    try:
        p = await asyncio.create_subprocess_exec(binary, "sessions", "export-trajectory", "--session-key", session_key, "--json",
                                                 stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(p.communicate(), timeout=timeout_s)
        if p.returncode != 0:
            return None
        return json.loads(out.decode(errors="replace"))
    except Exception:
        return None


class TraceStore:
    """In-memory, per-user, bounded. A trace is only readable by the user whose chat produced it."""

    def __init__(self, max_items=200, ttl_s=86400, clock=time.time):
        self.max, self.ttl, self.clock = max_items, ttl_s, clock
        self._d = OrderedDict()

    def put(self, user, calls, question="") -> str:
        tid = secrets.token_urlsafe(9)
        self._d[tid] = {"user": user, "at": self.clock(), "calls": calls, "question": question[:200]}
        while len(self._d) > self.max:
            self._d.popitem(last=False)
        return tid

    def get(self, tid, user):
        v = self._d.get(tid)
        if not v or v["user"] != user or self.clock() - v["at"] > self.ttl:
            return None
        return v


def page(trace: dict, secrets_=()) -> str:
    rows = []
    for c in (classify(x) for x in trace["calls"]):
        badge = "member" if c["kind"] == "member" else "tool"
        who = f" &middot; {html.escape(c['member'])}" if c["member"] else ""
        rows.append(f"<details open><summary><b>{html.escape(c['name'])}</b> <span class=tag>{badge}{who}</span> <span class=st>{html.escape(c['status'])}</span></summary>"
                    f"<h4>Arguments</h4><pre>{html.escape(redact(c['args'], secrets_))}</pre>"
                    f"<h4>Output</h4><pre>{html.escape(redact(c['result'], secrets_)) or '(none recorded)'}</pre></details>")
    when = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(trace["at"]))
    return ("<!doctype html><meta charset=utf-8><title>Tool output</title><style>body{background:#0d1117;color:#e6edf3;font:14px system-ui;margin:1.2rem}"
            "pre{background:#161b22;padding:.6rem;border-radius:6px;overflow:auto;max-height:420px;white-space:pre-wrap}details{border:1px solid #2a3139;border-radius:8px;padding:.5rem .8rem;margin:.6rem 0}"
            ".tag{font-size:.75rem;background:#21262d;border-radius:4px;padding:0 .4rem}.st{color:#8b949e;font-size:.8rem}h4{margin:.6rem 0 .2rem;color:#8b949e;font-size:.8rem}a{color:#58a6ff}</style>"
            f"<h2>Tool and member calls</h2><p>Question: {html.escape(trace['question'])}<br><small>{when} &middot; secrets are removed from this view</small></p>"
            + ("".join(rows) or "<p>No calls were recorded for this answer.</p>") + "<p><a href=javascript:history.back()>Back to the chat</a></p>")

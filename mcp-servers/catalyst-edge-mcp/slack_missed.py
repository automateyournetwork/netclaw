"""Questions CatClaw could not answer, and the ones it missed while it was away (2.2.2).

Private file on the box (never in git), 7 days. Two jobs:
  * remember: a question that ended in a failure is kept (who, where, thread, time, reason, the text) until it is answered or expires;
  * catch up: after a reconnect or restart, read the channel and DM history since the last message seen (conversations.history, form parameters)
    and answer what is at most one hour old once; older ones are kept in the list above.
Owner commands (direct message only): `unanswered list`, `answer unanswered` (preview, nothing is posted), `send unanswered` (after the preview)."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

EXPIRY_S = 7 * 86400
CATCHUP_MAX_AGE_S = 3600
SCOPE_FOR = {"C": "channels:history", "G": "groups:history", "D": "im:history"}


class Missed:
    def __init__(self, relay, path=None, clock=time.time):
        self.r, self.clock = relay, clock
        base = Path(relay.pending_file).parent
        self.path = Path(path or os.environ.get("NETCLAW_EDGE_SLACK_MISSED_FILE") or (base / "slack-missed.json"))
        self.scope_told = set()

    # ---- storage ----
    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text())
            if not isinstance(d, dict):
                raise ValueError
        except (OSError, ValueError):
            d = {}
        d.setdefault("entries", [])
        d.setdefault("seen", {})
        now = self.clock()
        d["entries"] = [e for e in d["entries"] if now - float(e.get("at", now)) < EXPIRY_S and e.get("state") in ("queued", "requeued")]
        return d

    def save(self, d):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(d, fh)
        os.replace(tmp, self.path)

    # ---- remembering ----
    def add(self, q, reason):
        ts = (q or {}).get("ts") or (q or {}).get("thread_ts")
        if not q or not ts or q.get("late"):
            return
        d = self.load()
        if any(e["channel"] == q["channel"] and e["ts"] == ts for e in d["entries"]):
            return
        d["entries"].append({"id": hashlib.sha1(f"{q['channel']}{ts}".encode()).hexdigest()[:8], "user": q.get("user"), "channel": q["channel"], "ts": ts,
                             "thread_ts": q.get("thread_ts") or ts, "kind": q.get("kind", "mention"), "text": q.get("text") or "", "reason": str(reason or "")[:60],
                             "at": self.clock(), "state": "queued"})
        self.save(d)

    def answered(self, q):
        ts = (q or {}).get("ts") or (q or {}).get("thread_ts")
        if not q or not ts:
            return
        d = self.load()
        n = len(d["entries"])
        d["entries"] = [e for e in d["entries"] if not (e["channel"] == q["channel"] and e["ts"] == ts)]
        if len(d["entries"]) != n:
            self.save(d)

    def seen(self, channel, ts):
        """The newest message of a channel the app has been told about (kept so a restart knows where to read from)."""
        try:
            d = self.load()
            if float(ts) > float(d["seen"].get(channel, 0)):
                d["seen"][channel] = str(ts)
                self.save(d)
        except (TypeError, ValueError):
            pass

    # ---- catching up ----
    async def catch_up(self):
        """Read what arrived while we were not connected. Returns (answered_now, kept_for_later). Never raises."""
        done = kept = 0
        d = self.load()
        _, bot = self.r.tokens()
        for ch, last in sorted(d["seen"].items()):
            r = await self.r.api("conversations.history", bot, {"channel": ch, "oldest": last, "limit": 100})
            if not r.get("ok"):
                await self._scope_note(ch, str(r.get("error") or "unknown"))
                continue
            newest = float(last)
            for m in sorted(r.get("messages") or [], key=lambda x: float(x.get("ts") or 0)):
                ts = float(m.get("ts") or 0)
                if ts <= float(last):
                    continue
                newest = max(newest, ts)
                ev = dict(m, channel=ch)
                if ch.startswith("D"):
                    ev.update(type="message", channel_type="im")
                else:
                    ev.update(type="app_mention" if self.r.bot_id and f"<@{self.r.bot_id}>" in str(m.get("text") or "") else "message", channel_type="channel")
                import slack_relay
                q = slack_relay.parse_event("events_api", {"event_id": m.get("client_msg_id"), "event": ev}, self.r.bot_id)
                if not q or not self.r._fresh(q["key"]):
                    continue
                if self.clock() - ts <= CATCHUP_MAX_AGE_S:
                    done += 1
                    q["late"] = True
                    import asyncio
                    asyncio.ensure_future(self.r.handle(q))
                else:
                    kept += 1
                    self.add(q, "missed_while_offline")
            self.seen(ch, f"{newest:.6f}")
        if done or kept:
            self.r._audit_plain("catch_up", f"answered={done} kept={kept}")
        return done, kept

    async def _scope_note(self, ch, error):
        key = (ch[:1], error)
        if key in self.scope_told:
            return
        self.scope_told.add(key)
        need = SCOPE_FOR.get(ch[:1], "channels:history")
        owner = next(iter(sorted(self.r.users)), "")
        if owner:
            await self.r.post(owner, None, f"I could not read missed messages (Slack says `{error}`). The app needs the `{need}` right and must be reinstalled after adding it. I have not tried to work around it.")

    # ---- owner commands ----
    def wants(self, text):
        t = " ".join((text or "").lower().split())
        return {"unanswered list": "list", "answer unanswered": "preview", "answer all unanswered questions": "preview", "send unanswered": "send"}.get(t)

    async def command(self, q, which):
        d = self.load()
        items = [e for e in d["entries"] if e["state"] == "queued"]
        if which in ("list", "preview"):
            if not items:
                await self.r.post(q["channel"], None, "No unanswered questions are waiting.")
                return
            lines = [f"{len(items)} unanswered question(s):"]
            for n, e in enumerate(items, 1):
                age = int((self.clock() - e["at"]) // 3600)
                lines.append(f"{n}. @{e['user']} in <#{e['channel']}>, {age} h ago, reason: {e['reason']}" + ("" if e["text"] else " (no text kept, cannot be answered)"))
            if which == "preview":
                d["preview"] = _digest(items)
                self.save(d)
                lines.append("Nothing has been posted. Reply `send unanswered` and I answer each in its own thread, once, with an @mention.")
            await self.r.post(q["channel"], None, "\n".join(lines))
            return
        if d.get("preview") != _digest(items) or not items:
            await self.r.post(q["channel"], None, "Say `answer unanswered` first so you can see the list; it changed or is empty.")
            return
        d.pop("preview", None)
        n = 0
        for e in items:
            if not e["text"]:
                continue
            e["state"] = "requeued"                                  # marked BEFORE it is asked again: never answered twice
            self.save(d)
            late = {"user": e["user"], "channel": e["channel"], "text": e["text"], "ts": e["ts"], "thread_ts": e["thread_ts"], "kind": e["kind"],
                    "key": f"late:{e['channel']}:{e['ts']}", "late": True}
            import asyncio
            asyncio.ensure_future(self.r.handle(late))
            n += 1
        self.save(d)
        await self.r.post(q["channel"], None, f"Answering {n} question(s) now, each in its own thread.")


def _digest(items):
    return hashlib.sha256(json.dumps([(e["channel"], e["ts"]) for e in items]).encode()).hexdigest()

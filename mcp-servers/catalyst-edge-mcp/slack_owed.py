"""Owed answers: questions people asked in a public thread that CatClaw never answered. The owner reviews drafts in a direct message and says `send`.

The data (who, where, what) lives in a private file on the box, never in git or in the audit log. Commands (owner, direct message only):
  owed preview   post the drafts here (no pings, nothing in any channel)
  send           after a preview: post each answer in its own thread, once, with an @mention of the person
A failed send stays queued and posts nothing in the channel. A thread the bot already answered is skipped."""
from __future__ import annotations
import json
import os
import re
from pathlib import Path


class OwedAnswers:
    def __init__(self, relay, path=None):
        self.r = relay
        self.path = Path(path or os.environ.get("NETCLAW_EDGE_SLACK_OWED_FILE") or (Path(relay.pending_file).parent / "slack-owed.json"))

    # ---- storage (private, atomic) ----
    def load(self) -> dict:
        try:
            d = json.loads(self.path.read_text())
            return d if isinstance(d, dict) and isinstance(d.get("entries"), list) else {"entries": []}
        except (OSError, ValueError):
            return {"entries": []}

    def save(self, d: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump(d, fh)
        os.replace(tmp, self.path)

    def queued(self, d=None):
        return [e for e in (d or self.load())["entries"] if e.get("state") == "queued" and e.get("draft")]

    def wants(self, text: str) -> str | None:
        t = " ".join((text or "").lower().split())
        if t == "owed preview":
            return "preview"
        if t == "send" and self.load().get("preview_posted") and self.queued():
            return "send"
        return None

    # ---- the two commands ----
    async def command(self, q, which: str):
        if which == "preview":
            return await self._preview(q)
        return await self._send(q)

    async def _preview(self, q):
        d = self.load()
        items = self.queued(d)
        if not items:
            await self.r.post(q["channel"], q["thread_ts"], "Nothing is waiting to be sent.")
            return
        lines = ["*Late answers, preview.* Nothing has been posted anywhere. Reply `send` here to post them, each in its own thread:", ""]
        for n, e in enumerate(items, 1):
            who = e.get("name") or "someone"
            ping = "with an @mention" if e.get("user") else "without an @mention (person not confirmed)"
            lines += [f"*{n}. {who}* in <#{e['channel']}>, {ping}", f"> {str(e.get('question') or '')[:200]}", re.sub(r"<@(\w+)>", r"@\1", self._text(e))[:3000], ""]   # shown as plain text: the preview never pings anyone
        for part in _chunks("\n".join(lines)):
            await self.r.post(q["channel"], q["thread_ts"], part)
        d["preview_posted"] = True
        d["preview_digest"] = _digest(items)
        self.save(d)
        self.r._audit("owed_preview", q, reason=f"{len(items)}")

    @staticmethod
    def _text(e) -> str:
        """The exact text that is posted: the entry's own opening line (it holds the @mention) when it has one, else a plain late-answer line."""
        head = e.get("head") or ((f"<@{e['user']}> " if e.get("user") else (f"{e['name']}, " if e.get("name") else "")) + "sorry this answer came late. Here is what you asked:")
        return head + "\n" + str(e["draft"])

    async def _already_answered(self, e) -> bool | None:
        """True only when EXACTLY this late answer is already in the thread (older greetings or partial answers by the bot do not count).
        All pages are read. None when a page could not be read (then nothing is sent for this entry)."""
        _, bot = self.r.tokens()
        want = _norm(self._text(e))
        cursor = None
        for _page in range(30):
            body = {"channel": e["channel"], "ts": e["thread_ts"], "limit": 200}
            cursor_used = bool(cursor)
            if cursor:
                body["cursor"] = cursor
            try:
                r = await self.r.api("conversations.replies", bot, body)
            except Exception as exc:   # noqa: BLE001
                self.read_error = type(exc).__name__
                return None
            if not r.get("ok"):
                self.read_error = str(r.get("error") or "unknown")      # the error NAME only, never content
                return None
            for k, m in enumerate(r.get("messages") or []):
                if k == 0 and not cursor_used:     # the thread's own first message is the question, not an answer
                    continue
                if (m.get("user") == self.r.bot_id or m.get("bot_id")) and _norm(m.get("text")) == want:
                    return True
            cursor = ((r.get("response_metadata") or {}).get("next_cursor")) or ""
            if not cursor:
                return False
        return None

    async def _send(self, q):
        d = self.load()
        items = self.queued(d)
        if d.get("preview_digest") != _digest(items):
            await self.r.post(q["channel"], q["thread_ts"], "The list changed since the preview. Say `owed preview` again first.")
            return
        sent = failed = skipped = 0
        self.read_error = None
        errors = []
        for e in items:
            done = await self._already_answered(e)
            if done is None:
                failed += 1
                errors.append(f"could not read the thread ({self.read_error or 'unknown'})")
                continue
            if done:
                e["state"] = "already_answered"
                skipped += 1
                continue
            r = await self.r.post(e["channel"], e["thread_ts"], self._text(e)[:3500])
            if r.get("ok"):
                e["state"] = "sent"
                sent += 1
                self.save(d)                                   # after EACH post: a stop in the middle never makes a later `send` repeat one
            else:
                failed += 1                                     # stays queued, nothing else is posted in the channel
                errors.append(f"could not post ({r.get('error') or 'unknown'})")
        d["preview_posted"] = False
        self.save(d)
        self.r._audit("owed_sent", q, reason=f"sent={sent} skipped={skipped} failed={failed}")
        await self.r.post(q["channel"], q["thread_ts"], f"Done: {sent} posted, {skipped} skipped because I had already answered, {failed} could not be posted and stay queued." + (" Reasons: " + "; ".join(sorted(set(errors))) + "." if errors else ""))


def _norm(text) -> str:
    import html
    return " ".join(html.unescape(str(text or "")).split())


def _digest(items) -> str:
    import hashlib
    return hashlib.sha256(json.dumps([(e.get("channel"), e.get("thread_ts"), e.get("head"), e.get("draft")) for e in items]).encode()).hexdigest()


def _chunks(text, n=3500):
    out, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) + 1 > n and cur:
            out.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        out.append(cur)
    return out

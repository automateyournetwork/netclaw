"""One scoped read-only report at a time per Slack thread, with durable receipts."""
from __future__ import annotations

import re
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from connections import Denied, RateLimited, Unavailable, digest, valid_id

START = re.compile(
    r"^(?:(?:please|can you|could you|would you|will you)\s+){0,2}"
    r"(?:run|launch|start|invoke)\s+(?:the\s+)?(?:itential\s+)?netclaw network ops(?:\s+agent)?"
    r"(?=[\s?:.,!-]|$)(.*)$", re.I)
STATUS = re.compile(r"^(?:status (?:of )?netclaw network ops|netclaw network ops status)[ .?!]*$", re.I)
LINK_ONLY = re.compile(
    r"^(?:(?:please|can you|could you|and)\s+)*(?:give|send|share|post|provide)\b"
    r"[^.!?]*\blink\b[^.!?]*\bwork cent(?:er|re)\b[^.!?]*[.!?]*$", re.I)
# The real enforcement boundary is the pinned read-only agent tree and its Border
# member policy. This filter gives the operator an early refusal for change requests.
CHANGES = re.compile(
    r"\b(?:add|apply|allow|block|configure|create|commit|delete|deploy|disable|enable|execute|"
    r"erase|install|modify|push|quarantine|reboot|reload|remove|reset|restart|shutdown|"
    r"shut down|turn (?:on|off)|update|upgrade|write|bypass|override|ignore|"
    r"approve|reject|claim|complete (?:the )?task|passwords?|secrets?|credentials?)\b"
    r"|https?://|[<>]", re.I)
DEFAULT = ("Summarize NetBox device counts and CML lab counts only. Do not include device names, "
           "addresses or configurations. If a source is unavailable, say so.")
HELP = ("What should the read-only report cover? For example, mention me with "
        "“run NetClaw Network Ops for a summary of lab inventory counts”.")
TS = re.compile(r"[0-9]{10}\.[0-9]{6}")
WATCH_SECONDS = 24 * 3600
RETENTION_SECONDS = 7 * 86400


def intent(text, inventory_default):
    text = " ".join(text.split())
    if STATUS.fullmatch(text):
        return "status", ""
    match = START.fullmatch(text)
    if not match:
        return "ignored", ""
    subject = match.group(1).strip(" :,.-?!")
    subject = re.sub(r"^(?:for|to|on|with request)\s+", "", subject, flags=re.I)
    if LINK_ONLY.fullmatch(subject):
        subject = ""
    if not subject:
        if not inventory_default:
            return "clarify", HELP
        subject = DEFAULT
    elif len(subject) > 600 or CHANGES.search(subject) or not re.search(r"\w{2}", subject):
        return "refused", "I can start a short read-only investigation. No changes or approvals can run from Slack."
    return "start", ("Read-only report. Do not make changes or disclose credentials. "
                     "Present the result for human review in Work Center. Report scope: " + subject)


class Reports:
    def __init__(self, path: Path, binding, slack, platform, clock=time.time):
        self.path = path
        self.binding = binding
        self.slack = slack
        self.platform = platform
        self.clock = clock
        self.scope = binding.key
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.is_symlink() or path.parent.is_symlink() or path.parent.stat().st_mode & 0o077:
            raise PermissionError("A private report directory is required")
        with closing(self.db()) as db:
            path.chmod(0o600)
            db.executescript("""
              CREATE TABLE IF NOT EXISTS request(
                key TEXT PRIMARY KEY, scope TEXT NOT NULL, actor TEXT NOT NULL, room TEXT NOT NULL,
                ts TEXT NOT NULL, thread TEXT NOT NULL, created INTEGER NOT NULL,
                state TEXT NOT NULL, session TEXT UNIQUE, checked INTEGER DEFAULT 0);
              CREATE TABLE IF NOT EXISTS notice(
                key TEXT NOT NULL, label TEXT NOT NULL, sent INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(key,label), FOREIGN KEY(key) REFERENCES request(key) ON DELETE CASCADE);
              CREATE TABLE IF NOT EXISTS outage(
                key TEXT PRIMARY KEY REFERENCES request(key) ON DELETE CASCADE, since INTEGER NOT NULL);
              CREATE INDEX IF NOT EXISTS scoped ON request(scope,thread,created);
            """)

    def db(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        return db

    def _reserve(self, ts, thread, state):
        b = self.binding
        # Event identity survives a future re-review of this agent.
        key = digest([b.team, b.channel, ts])
        with closing(self.db()) as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM request WHERE key=?", (key,)).fetchone():
                return None
            if state == "starting":
                busy = db.execute("""SELECT 1 FROM request WHERE scope=? AND thread=?
                    AND state IN ('starting','running','waiting','unknown')""", (self.scope, thread)).fetchone()
                if busy:
                    state = "busy"
            db.execute("""INSERT INTO request(key,scope,actor,room,ts,thread,created,state)
                       VALUES(?,?,?,?,?,?,?,?)""",
                       (key, self.scope, b.owner, b.channel, ts, thread, int(self.clock()), state))
            db.commit()
            return db.execute("SELECT * FROM request WHERE key=?", (key,)).fetchone()

    def _set(self, row, state, session=None):
        with closing(self.db()) as db:
            db.execute("UPDATE request SET state=?,session=coalesce(?,session) WHERE key=? AND scope=?",
                       (state, session, row["key"], self.scope))

    def _say(self, row, label, text):
        # Reserve before sending. Ambiguous sends stay reserved. An explicit status
        # request in the same thread can recover a lost notice without another start.
        with closing(self.db()) as db:
            if db.execute("SELECT 1 FROM notice WHERE key=? AND label=?", (row["key"], label)).fetchone():
                return
            self.slack.ensure_identity()
            if not db.execute("INSERT OR IGNORE INTO notice(key,label) VALUES(?,?)",
                              (row["key"], label)).rowcount:
                return
            try:
                self.slack.notify(row["thread"], text)
            except RateLimited:
                # The API explicitly declined this message. Permit the next poll
                # to deliver a still-pending task. Never repeat a timeout.
                db.execute("DELETE FROM notice WHERE key=? AND label=?", (row["key"], label))
                raise
            db.execute("UPDATE notice SET sent=1 WHERE key=? AND label=?", (row["key"], label))

    def receive(self, team, channel, owner, ts, thread):
        b = self.binding
        if (team, channel, owner) != (b.team, b.channel, b.owner):
            return "ignored"
        if not TS.fullmatch(ts) or not TS.fullmatch(thread) or thread > ts or not -10 <= self.clock() - float(ts) <= 300:
            return "ignored"
        with closing(self.db()) as db:
            if db.execute("SELECT 1 FROM request WHERE key=?", (digest([team, channel, ts]),)).fetchone():
                return "duplicate"
        try:
            text = self.slack.original(ts, thread)
        except Denied:
            return "ignored"
        except Exception:
            return "verification_unavailable"
        return self._verified(ts, thread, text)

    def _verified(self, ts, thread, text):
        action, subject = intent(text, self.binding.inventory_default)
        if action == "ignored":
            return action
        row = self._reserve(ts, thread, "starting" if action == "start" else action)
        if not row:
            return "duplicate"
        if row["state"] == "busy" or action == "status":
            self._status(row)
            return "status"
        if action != "start":
            self._say(row, action, subject)
            return action
        try:
            if self.platform.review(self.binding.agent) != self.binding.review:
                raise Denied()
        except Exception:
            self._set(row, "blocked")
            self._say(row, "blocked", "No report started. Check Itential access and the reviewed Network Ops definition.")
            return "blocked"
        try:
            session = self.platform.start(self.binding.agent, subject)
            if not valid_id(session):
                raise Unavailable()
            self._set(row, "running", session)
        except RateLimited:
            self._set(row, "refused")
            self._say(row, "limited", "Itential rate-limited this request. No report started. Try again later.")
            return "refused"
        except Denied:
            self._set(row, "refused")
            self._say(row, "denied", "Itential declined this report. Check the agent operator permission and input.")
            return "refused"
        except Exception:
            self._set(row, "unknown")
            self._say(row, "unknown", "Itential did not confirm the start. Check Agent Sessions before retrying. "
                      "I will not launch it again.")
            return "unknown"
        self._say(row, "started", f"Started NetClaw Network Ops, session {session}. "
                  "I’ll post the Work Center link here when your review is ready.")
        return "running"

    def _approval(self, item):
        return (f"Your report is ready for review. <{self.platform.origin}/work-center/#/{item}|"
                "Open the approval in Work Center>. Sign in there to review and decide.")

    def _status(self, row):
        with closing(self.db()) as db:
            prior = db.execute("""SELECT * FROM request WHERE scope=? AND thread=?
                AND (session IS NOT NULL OR state IN ('starting','unknown'))
                ORDER BY ts DESC LIMIT 1""", (self.scope, row["thread"])).fetchone()
        if not prior:
            message = "There is no Network Ops report in this thread."
        elif not prior["session"]:
            message = "A report start is unconfirmed. Check Agent Sessions before retrying."
        else:
            try:
                state = self.platform.session(prior["session"], self.binding.agent)
                items = self.platform.pending(prior["session"]) if state in ("RUNNING", "PAUSED") else []
                message = self._approval(items[0]) if items else self._summary(prior["session"], state)
            except Exception:
                message = "I can’t verify the report status right now. Check Agent Sessions."
        self._say(row, "status", message)

    @staticmethod
    def _summary(session, status):
        description = {"COMPLETE": "finished. Review the outcome in Itential",
                       "CANCELED": "was canceled", "FAILED": "failed. Check Agent Sessions",
                       "RUNNING": "is running", "PENDING": "is pending", "PAUSED": "is paused"}.get(status)
        if not description:
            raise Unavailable()
        return f"Network Ops session {session} {description}."

    def _poll_one(self, row):
        sid = row["session"]
        if self.clock() - row["created"] > WATCH_SECONDS:
            self._say(row, "expired", f"I stopped monitoring session {sid} after 24 hours. "
                      f"Check <{self.platform.origin}/work-center/|Work Center> for any open tasks.")
            self._set(row, "expired")
            return
        status = self.platform.session(sid, self.binding.agent)
        if status in ("COMPLETE", "FAILED", "CANCELED"):
            self._say(row, "terminal", self._summary(sid, status))
            self._set(row, status.lower())
            return
        if status not in ("PENDING", "RUNNING", "PAUSED"):
            raise Unavailable()
        items = self.platform.pending(sid) if status in ("RUNNING", "PAUSED") else []
        for item in items:
            self._say(row, "review:" + item, self._approval(item))
        self._set(row, "waiting" if items else "running")
        return "waiting" if items else "running"

    def tick(self):
        now = int(self.clock())
        with closing(self.db()) as db:
            db.execute("DELETE FROM request WHERE created < ?", (now - RETENTION_SECONDS,))
            rows = db.execute("""SELECT * FROM request WHERE scope=? AND
                (state IN ('running','waiting') OR (state='starting' AND created < ?))
                AND checked <= ? - CASE WHEN state='waiting' AND created < ? THEN 55 ELSE 10 END
                ORDER BY checked LIMIT 8""", (self.scope, now - 180, now, now - 600)).fetchall()
            for row in rows:
                if not db.execute("UPDATE request SET checked=? WHERE key=? AND checked=? AND state=?",
                                  (now, row["key"], row["checked"], row["state"])).rowcount:
                    continue
                try:
                    if row["state"] == "starting":
                        self._set(row, "unknown")
                        self._say(row, "unknown", "A report start was interrupted. Check Agent Sessions before retrying.")
                    else:
                        state = self._poll_one(row)
                        db.execute("DELETE FROM outage WHERE key=?", (row["key"],))
                        if state and db.execute("""SELECT 1 FROM notice WHERE key=?
                               AND label='unavailable' AND sent=1""", (row["key"],)).fetchone():
                            message = ("Your existing Work Center review is still pending."
                                       if state == "waiting" else "Your report is still running.")
                            self._say(row, "restored", "Status checks are back. " + message)
                except Exception:
                    # One dropped connection during an old session is not a prolonged outage.
                    db.execute("INSERT OR IGNORE INTO outage(key,since) VALUES(?,?)", (row["key"], now))
                    since = db.execute("SELECT since FROM outage WHERE key=?", (row["key"],)).fetchone()
                    if since and now - since[0] >= 120:
                        try:
                            self._say(row, "unavailable", "I can’t confirm the latest report state. "
                                      f"Check <{self.platform.origin}/work-center/|Work Center>. I’ll keep checking.")
                        except Exception:
                            pass
            return bool(db.execute("""SELECT 1 FROM request WHERE scope=?
                AND state IN ('starting','running','waiting')""", (self.scope,)).fetchone())

"""Bounded, session-private remote results. Browser refresh never submits work."""

import asyncio
import re
import time

from .directory import ADVICE, TARGETS, TICKET, trusted
from .federation import recent, request


class Delegations:
    def __init__(self, federation, audit):
        self.federation = federation
        self.audit = audit
        self.jobs = {}
        self.tasks = set()
        self.refreshing = False

    async def stop(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def expire(self):
        self.jobs = {k: v for k, v in self.jobs.items() if time.monotonic() < v["until"]}

    async def add_context(self, snapshot, who, message):
        if re.search(
            r"\b(jev|remote (?:risk |member |peer )?(?:members?|checks?|netbox|pyats|genie|aetest|cves?|psirt|kev|cisa|nvd)|paired (?:leaf|switch) (?:netbox|pyats|genie|aetest|cves?|psirt|kev|cisa|nvd))\b",
            message,
            re.I,
        ):
            try:
                snapshot["delegation"] = await self.directory(who)
            except Exception:
                snapshot["delegation"] = {}

    async def directory(self, who, refresh=False):
        if not self.federation.enabled:
            return {"enabled": False, "rows": [], "jobs": []}
        if refresh:
            if self.refreshing:
                raise ValueError("Refresh in progress")
            self.refreshing = True
        try:
            data = await asyncio.to_thread(request, "refresh-directory" if refresh else "directory")
            pins = await asyncio.to_thread(self.federation.status, True)
        finally:
            if refresh:
                self.refreshing = False
        self.expire()
        visible = []
        for row in data["rows"]:
            if row.get("code") not in TARGETS or row.get("skill") != TARGETS[row["code"]]:
                raise ValueError
            if not trusted(pins, row["peer"]):
                row.update(advertised=False, inventory="unverified")
                row.pop("digest", None)
            val = self.jobs.get((who["id"], row["code"]))
            if val:
                receipt = val["reply"]
                if not row["advertised"] or receipt.get("peer") not in (None, row["peer"]):
                    val["revoked"] = True
                    val["reply"] = dict(code=row["code"], state="withdrawn")
                elif receipt["state"] == "completed":
                    stamp = receipt["result"].get("at", receipt["at"])
                    if not recent(stamp, time.time()):
                        val["reply"] = dict(code=row["code"], state="expired", peer=row["peer"])
                visible.append(val["reply"])
        return dict(data, enabled=True, jobs=visible)

    def start(self, who, code, digest):
        self.expire()
        if not self.federation.enabled or code not in TARGETS or not re.fullmatch(TICKET, digest):
            raise ValueError
        if code in ADVICE and who["role"] != "approver":
            raise PermissionError
        key = (who["id"], code)
        if (
            len(self.jobs) >= 64
            or len(self.tasks) >= 8
            or (
                key in self.jobs
                and self.jobs[key]["reply"]["state"] in ("submitted", "working", "unconfirmed")
            )
        ):
            raise ValueError
        actor = dict(session=who["id"], actor=who["user"], target=code)
        self.audit.record("nxos.delegate", "requested", **actor)
        job = dict(until=time.monotonic() + 600, reply=dict(state="submitted", code=code), revoked=False)
        self.jobs[key] = job
        task = asyncio.create_task(self._run(job, actor, code, digest))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return job["reply"]

    async def _run(self, job, actor, code, digest):
        result = dict(state="unconfirmed", code=code)
        try:
            entry = await asyncio.to_thread(request, "dispatch/" + code + "/" + digest)
            if entry["state"] in ("busy", "denied", "changed", "unconfirmed"):
                result = dict(state=entry["state"], code=code)
                return
            ticket = entry.pop("ticket")
            if (
                not re.fullmatch(TICKET, ticket)
                or entry["code"] != code
                or entry["state"] != "submitted"
                or not recent(entry["at"], time.time(), 45)
            ):
                raise ValueError
            job["reply"] = entry
            until = time.monotonic() + 238
            while time.monotonic() < until and not job["revoked"]:
                await asyncio.sleep(2 if code not in ADVICE else 4)
                r = await asyncio.to_thread(request, "receipt/" + ticket)
                if any(r.get(k) != entry[k] for k in ("code", "peer", "at", "ref")):
                    raise ValueError
                if r["state"] == "working":
                    job["reply"] = r
                    continue
                if r["state"] not in ("completed", "failed", "unconfirmed", "unverified"):
                    raise ValueError
                if r["state"] == "completed":
                    if not recent(r["received"], time.time(), 45) or not recent(
                        r["result"].get("at", entry["at"]), time.time()
                    ):
                        raise ValueError
                    if not trusted(await asyncio.to_thread(self.federation.status, True), r["peer"]):
                        raise ValueError
                result = r
                return
        except (Exception, asyncio.CancelledError):
            # An unknown result is never retried automatically.
            pass
        finally:
            if job["revoked"]:
                result = dict(state="withdrawn", code=code)
            job["reply"] = result
            self.audit.record("nxos.delegate", result["state"], **actor, reason=result.get("ref", ""))

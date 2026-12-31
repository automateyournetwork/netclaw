"""Fixed, evidence-only delegation from Nexus Edge to its paired leaf and parent.

Discovery and authorization are different. Only an invocation can establish a
permission. The UI never supplies a peer ID, a task ID, a prompt or a command.
"""

import hashlib
import json
import re
import secrets
import threading
import time

from .assessment import kev_summary

NEXUS_SKILLS = {
    "netbox": "nexus-netbox-inventory",
    "pyats": "nexus-pyats-verify",
    "cve": "nexus-cve-enrichment",
    "psirt": "nexus-psirt-advisories",
}
ADVICE = {
    "jev-evidence-review": "Does the available evidence establish synchronized switch time?",
    "jev-change-review": "Should a routing change be deferred pending independent evidence of a routing fault?",
    "jev-incident-triage": "Should the operator investigate clock or control-plane protection before changing forwarding?",
    "jev-specialist-advice": "Would an independent parser check be useful before relying on these overlay observations?",
    "jev-diagnostic-advice": "Should the operator verify missing measurements before diagnosing queue congestion?",
    "jev-answer-review": "Does the evidence support the statement that every network service is healthy?",
}
STATUS = "jev-status"
TARGETS = {**NEXUS_SKILLS, **{k: k for k in ADVICE}, STATUS: "jev-change-review"}
FIXED = "verify-current-switch"
JEV_STATUS = 'Use jev-change-review in status-only mode. Call jev_status only. Do not evaluate or approve anything. Return just JEV_STATUS_JSON: followed on one line by JSON with boolean enabled, ready and advisory_only fields exactly from the result. Do not include the endpoint, credentials, data, identifiers, or an explanation. If status is unavailable, return JEV_STATUS_JSON: {"available":false}.'
PENDING = {"submitted", "pending", "working", "running"}
TASK = r"[A-Za-z0-9_-]{8,72}"
TICKET = r"[a-f0-9]{32}"
MAX_JOBS = 32


def evidence(snapshot):
    """Enumerated observations only. No user text, topology or packet data."""
    if snapshot.get("state") not in ("current", "partial"):
        return None
    t = snapshot["tables"]

    def observed(key, predicate):
        if key not in t or key in snapshot.get("errors", {}):
            return "unknown"
        return "yes" if predicate(t[key]) else "no"

    def healthy(key):
        return observed(
            key,
            lambda rows: (
                rows and all(str(r.get("state")).lower() in ("up", "established", "full") for r in rows)
            ),
        )

    return {
        "current_complete_sample": snapshot["state"] == "current",
        "selected_time_peer": observed("ntp", lambda rows: any(r.get("selected") is True for r in rows)),
        "control_plane_policy_attached": observed("copp", lambda obj: obj.get("policy")),
        "queue_counters_present": observed("queue_counts", bool),
        "all_observed_overlay_sessions_up": healthy("evpn"),
        "all_observed_tunnels_up": healthy("nve"),
    }


def request_for(code, signals):
    if code in NEXUS_SKILLS:
        return FIXED
    if code == STATUS:
        return JEV_STATUS
    if code not in ADVICE or not signals:
        raise ValueError("No current evidence")
    purpose = code.removeprefix("jev-").replace("-", "_")
    payload = dict(
        purpose=purpose,
        state=signals,
        questions={"review": dict(type="noul", instructions=ADVICE[code])},
        evidence_metadata=[{"source": "local switch observations", "classification": "sanitized"}],
        data_classification="sanitized",
    )
    return (
        "Use the " + code + " skill. This is advisory only. Never approve or execute a change. "
        "Call jev_status first. If ready, call jev_evaluate exactly once using the JSON arguments below. "
        "Respect disclosure and budget limits. If unavailable return JEV_DECISION_JSON: "
        '{"available":false,"reason":"unavailable"} with the actual status as reason. '
        "On success return only JEV_DECISION_JSON: followed by a single JSON object with "
        "available true, assessment_id, purpose and the numeric probability from the review noul judgment "
        "in a field called probability. Never infer the probability. Do not include any other information.\n"
        + json.dumps(payload, separators=(",", ":"), sort_keys=True)
    )


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()[:32]


def decision(code, text):
    """Project only validated typed judgments. Never render prose, links or instructions from a peer."""
    prefix = "JEV_STATUS_JSON:" if code == STATUS else "JEV_DECISION_JSON:"
    if text.count(prefix) != 1:
        raise ValueError
    obj = json.JSONDecoder().raw_decode(text.split(prefix, 1)[1].lstrip())[0]
    if not isinstance(obj, dict):
        raise ValueError
    if obj.get("available") is False:
        reason = obj.get("reason")
        return dict(
            state=reason
            if reason in ("disabled", "approval_required", "budget_exceeded", "not_ready", "unavailable")
            else "unavailable",
            advisory_only=True,
        )
    if code == STATUS:
        if obj.get("advisory_only") is not True or any(
            type(obj.get(k)) != bool for k in ("enabled", "ready")
        ):
            raise ValueError
        return dict(
            state="ready" if obj["enabled"] and obj["ready"] else "not_ready",
            enabled=obj["enabled"],
            ready=obj["ready"],
            advisory_only=True,
        )
    score = obj.get("probability")
    if (
        obj.get("available") is not True
        or type(score) not in (float, int)
        or not 0 <= score <= 1
        or obj.get("purpose") != code.removeprefix("jev-").replace("-", "_")
        or not re.fullmatch(r"[0-9a-f]{32}", obj.get("assessment_id", ""))
    ):
        raise ValueError
    return dict(state="assessed", probability=score, assessment=obj["assessment_id"], advisory_only=True)


def specialist(code, device, text, now):
    obj = json.loads(text)
    if (
        not isinstance(obj, dict)
        or obj.get("member") != code
        or obj.get("device") != device
        or not re.fullmatch(r"[a-zA-Z0-9()._-]{1,48}", obj.get("version", ""))
        or type(obj.get("at")) not in (int, float)
        or not -5 <= now - obj["at"] <= 150
    ):
        raise ValueError
    valid = {
        "netbox": {"absent", "ambiguous", "matched", "incomplete", "drift"},
        "pyats": {"agrees", "review"},
        "cve": {"partial", "verified", "no references"},
        "psirt": {"none_published", "advisories_found"},
    }
    if obj.get("state") not in valid[code]:
        raise ValueError
    result = {k: obj[k] for k in ("member", "device", "version", "state", "at")}

    def count(v):
        if type(v) != int or not 0 <= v <= 10**7:
            raise ValueError
        return v

    if code == "pyats":
        keys = {"ospf", "isis", "evpn", "nve", "vni", "l2", "interface", "links", "resources"}
        checks = []
        for row in obj["checks"]:
            if row["key"] not in keys or row["state"] not in ("agrees", "unknown", "review"):
                raise ValueError
            keys.remove(row["key"])
            parsed = {k: row.get(k) for k in ("edge", "genie", "variant_count")}
            if any(
                x is not None and (type(x) not in (float, int) or not 0 <= x <= 10**7)
                for x in parsed.values()
            ):
                raise ValueError
            checks.append(dict(key=row["key"], state=row["state"], **parsed))
        if not checks:
            raise ValueError
        result.update(checks=checks, count=len(checks))
    else:
        if code == "cve" and obj["state"] == "no references":
            if obj.get("records") != [] or obj.get("missing") != [] or count(obj.get("count", 0)) != 0:
                raise ValueError
            result["count"] = 0
        else:
            result["count"] = count(obj["count"])
        if code in ("cve", "psirt"):
            if "observed" in obj:
                at = obj["observed"]
                if type(at) not in (int, float) or not -5 <= now - at <= 86400:
                    raise ValueError
                result["provider_at"] = at
            items = obj["records" if code == "cve" else "advisories"]
            pattern = r"CVE-\d{4}-\d{4,12}" if code == "cve" else r"cisco-sa-[A-Za-z0-9_-]{2,92}"
            if len(items) > min(result["count"], 100):
                raise ValueError
            ids = [r["id"] for r in items]
            if any(not isinstance(x, str) or not re.fullmatch(pattern, x) for x in ids) or len(ids) != len(
                set(ids)
            ):
                raise ValueError
            result["ids"] = ids[:36]
            if code == "psirt" and (obj.get("truncated") or len(ids) != result["count"]):
                if not result["count"]:
                    raise ValueError
                result["truncated"] = True
            if code == "cve":
                result["missing"] = count(len(obj["missing"]))
                if len(ids) != result["count"] or not isinstance(obj["missing"], list):
                    raise ValueError
                result["kev"] = kev_summary(obj)
        elif obj["state"] in ("matched", "drift"):
            for k in ("observed", "documented"):
                if k in obj:
                    result[k] = count(obj[k])
    return result


def trusted(status, peer):
    rows = [r for r in status.get("peers", []) if r.get("identity") == peer]
    return bool(
        status.get("available")
        and peer
        and len(rows) == 1
        and rows[0].get("pinned") is True
        and rows[0].get("state") == "federated"
        and rows[0].get("channel_state") == "up"
    )


class Directory:
    """Runs in the on-box Border. Revalidate trust on both sides of each call."""

    def __init__(self, broker, parent, fabric):
        self.broker = broker
        self.parent = parent
        self.fabric = fabric
        self.lock = threading.Lock()
        self.jobs = {}
        self.cooldown = {}
        self.last_refresh = {}

    def advertised(self, peer, status, refresh=False):
        if not trusted(status, peer):
            return set(), "unverified"
        path = "peers/" + peer
        try:
            if refresh:
                with self.lock:
                    if self.last_refresh.get(peer, 0) <= time.monotonic():
                        self.last_refresh[peer] = time.monotonic() + 30
                        if self.broker.call(path + "/refresh", dict(refresh=True)).get("pulled") is not True:
                            return set(), "unavailable"
            data = self.broker.call(path + "/inventory")
            if data.get("stale") is not False:
                return set(), "stale"
            return {r["name"] for r in data["inventory"]["skills"] if r.get("invocable") is True}, "current"
        except Exception:
            return set(), "unavailable"

    def signals(self):
        s = self.fabric.view()
        if s["tables"].get("host") != self.broker.local:
            return None
        return evidence(s)

    def target(self, code):
        return self.broker.target if code in NEXUS_SKILLS else self.parent

    def directory(self, refresh=False):
        status = self.broker.status()
        signals = self.signals()
        rows = []
        for peer in (self.broker.target, self.parent):
            if not peer:
                continue
            names, source = self.advertised(peer, status, refresh)
            for code, skill in TARGETS.items():
                if peer != self.target(code):
                    continue
                listed = skill in names
                row = dict(code=code, peer=peer, skill=skill, inventory=source, advertised=listed)
                if code in ADVICE:
                    row.update(question=ADVICE[code])
                if listed and (signals or code not in ADVICE):
                    row["digest"] = fingerprint(request_for(code, signals))
                rows.append(row)
        return dict(rows=rows, signals=signals, device=self.broker.device, parent=self.parent)

    def checked(self, code, peer):
        names, _ = self.advertised(peer, self.broker.status())
        if self.target(code) != peer or TARGETS[code] not in names:
            raise ValueError("Peer unavailable")

    def start(self, code, digest):
        peer = self.target(code)
        self.checked(code, peer)
        signals = self.signals()
        prompt = request_for(code, signals)
        if digest != fingerprint(prompt):
            return dict(state="changed")
        with self.lock:
            now = time.monotonic()
            self.jobs = {k: v for k, v in self.jobs.items() if v["deadline"] > now}
            if len(self.jobs) >= MAX_JOBS or self.cooldown.get(code, 0) > now:
                return dict(state="busy")
            self.cooldown[code] = now + 30
        reply = self.broker.call(
            "invoke", dict(peer=peer, target_type="skill", target_name=TARGETS[code], input_text=prompt)
        )
        if "error" in reply:
            err = reply["error"]
            reason = str(err.get("message", "")).lower() if isinstance(err, dict) else ""
            return dict(
                state="denied"
                if any(s in reason for s in ("allowlist", "denied", "permission", "approval", "grant"))
                else "unconfirmed"
            )
        task = reply.get("task_id")
        if (
            reply.get("source") != peer
            or reply.get("trust") != "remote-untrusted"
            or not re.fullmatch(TASK, task or "")
            or reply.get("state") not in PENDING | {"completed"}
        ):
            raise ValueError
        key = secrets.token_hex(16)
        item = dict(peer=peer, code=code, task=task, deadline=time.monotonic() + 300, at=time.time())
        with self.lock:
            self.jobs[key] = item
        return dict(
            state="submitted", ticket=key, peer=peer, code=code, ref=fingerprint(task)[:12], at=item["at"]
        )

    def poll(self, key):
        with self.lock:
            item = self.jobs.get(key)
        if not item or item["deadline"] <= time.monotonic():
            raise ValueError
        code, peer = item["code"], item["peer"]
        self.checked(code, peer)
        out = self.broker.call("tasks/" + item["task"])
        if (
            out["task_id"] != item["task"]
            or out.get("source") != peer
            or out.get("trust") != "remote-untrusted"
        ):
            raise ValueError
        self.checked(code, peer)
        state = out["state"]
        reply = dict(code=code, peer=peer, ref=fingerprint(item["task"])[:12], at=item["at"])
        if state in PENDING:
            return dict(reply, state="working")
        if state != "completed":
            return dict(reply, state="failed" if state == "failed" else "unconfirmed")
        text = out.get("output_text")
        if not isinstance(text, str) or len(text) > 24576:
            raise ValueError
        try:
            result = (
                specialist(code, self.broker.device, text, time.time())
                if code in NEXUS_SKILLS
                else decision(code, text)
            )
        except (TypeError, ValueError, AttributeError, KeyError, OverflowError, RecursionError):
            return dict(reply, state="unverified")
        return dict(reply, state="completed", result=result, received=time.time())

"""Session-independent peer status, with no peer credentials or generic RPC."""

import http.client
import json
import math
import re
import threading
import time

from .assessment import aetest_cases, aetest_detail, kev_detail, kev_summary, observed_at
from .directory import TARGETS, TICKET
from .guidance import GUIDE
from .insights import compare
from .peer import observation
from .topics import rank

ROLES = ("netbox", "pyats", "cve", "psirt")


def request(endpoint="status"):
    observe = endpoint not in ("status", "members", "incidents", "directory")
    start = re.fullmatch(r"dispatch/([a-z-]+)/" + TICKET, endpoint)
    if (
        observe
        and endpoint not in ("observe", "refresh-directory") + tuple("check/" + k for k in ROLES)
        and not (start and start[1] in TARGETS)
        and not re.fullmatch("receipt/" + TICKET, endpoint)
    ):
        raise ValueError
    conn = http.client.HTTPConnection("127.0.0.1", 8182, timeout=36 if observe else 3)
    try:
        if observe:
            conn.request("POST", "/" + endpoint, b"", {"X-Edge-Read": "paired"})
        else:
            conn.request("GET", "/" + endpoint)
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError
        limit = 256000 if endpoint == "incidents" else 65536
        raw = r.read(limit + 1)
        if len(raw) > limit:
            raise ValueError
        return json.loads(raw)
    finally:
        conn.close()


def current_member(status, name):
    rows = [r for r in status.get("members", {}).get("rows", []) if r.get("name") == name]
    if not status.get("available") or len(rows) != 1:
        return None
    row = rows[0]
    if row.get("state") == "active" and row.get("live") is True and row.get("scoped") is True:
        return row.get("member")
    return None


def current_peer(status):
    if not status.get("available"):
        return None
    for row in status.get("peers", []):
        if (
            row.get("identity") == status.get("target")
            and row.get("target") is True
            and row.get("pinned") is True
            and row.get("channel_state") == "up"
            and row.get("state") == "federated"
        ):
            return row["identity"]
    return None


def recent(at, now, limit=150):
    return type(at) in (float, int) and math.isfinite(at) and -5 <= now - at <= limit


def result_recent(receipt, now):
    # A task can finish now while returning a cached provider observation.
    result = receipt["result"]
    return all(recent(at, now) for at in (receipt["at"], result["at"], observed_at(result)))


class Federation:
    def __init__(self, env):
        self.enabled = env.get("NETCLAW_NXOS_FEDERATION") == "1"
        self.local = env.get("NETCLAW_NXOS_DEVICE")
        self.lock = threading.Lock()
        self.until = 0
        self.empty = dict(available=False, peers=[], enabled=self.enabled)
        self.last = self.empty
        self.reports = {}
        self.pending = set()
        self.comparison = None
        self.error_at = {}

    def status(self, force=False):
        if not self.enabled:
            return self.empty
        if not force and self.until > time.monotonic():
            return self.last
        with self.lock:
            if not force and self.until > time.monotonic():
                return self.last
            try:
                self.last = dict(request(), enabled=True)
                try:
                    journal = request("incidents")
                    if journal.get("enabled") and (
                        journal["device"] != self.local or journal["peer"] != self.last["target"]
                    ):
                        raise ValueError
                    self.last["incidents"] = journal
                except Exception:
                    self.last["incidents"] = dict(enabled=False, available=False)
                try:
                    self.last["members"] = request("members")
                except Exception:
                    self.last["members"] = dict(enabled=False, rows=[], reason="Member status unavailable")
            except Exception:
                self.last = self.empty
            # A grant or identity that returns later requires a new observation.
            for name, receipt in list(self.reports.items()):
                if current_member(self.last, name) != receipt["member"]:
                    del self.reports[name]
            if self.comparison and current_peer(self.last) != self.comparison["peer"]:
                self.comparison = None
            self.until = time.monotonic() + 10
            return self.last

    def view(self):
        status = self.status()
        now = time.time()
        with self.lock:
            checks = {}
            for name, receipt in self.reports.items():
                if current_member(status, name) != receipt["member"]:
                    continue
                stale = not result_recent(receipt, now) or name in self.error_at
                checks[name] = dict(receipt, stale=stale, failed=self.error_at.get(name))
            item = self.comparison
            visible = (
                dict(
                    item,
                    stale=not recent(item["at"], now) or now > item["expires"] or "compare" in self.error_at,
                    failed=self.error_at.get("compare"),
                )
                if item and current_peer(status) == item["peer"]
                else None
            )
            return dict(
                status,
                reports=checks,
                pending=sorted(self.pending),
                comparison=visible,
                failed=dict(self.error_at),
            )

    def run(self, action, fabric):
        if not self.enabled or action not in (*ROLES, "compare"):
            raise ValueError
        status = self.status(force=True)
        with self.lock:
            if action in self.pending:
                raise ValueError
            self.pending.add(action)
        try:
            authority = current_peer(status) if action == "compare" else current_member(status, action)
            if not authority:
                raise ValueError
            snap = fabric.view()
            local = observation(snap)
            if (
                local.get("state") not in ("current", "partial")
                or local.get("device") != self.local
                or not recent(local.get("at"), time.time())
            ):
                raise ValueError
            version = snap["tables"].get("version", {}).get("version")
            with self.lock:
                cached = self.reports.get(action)
                now = time.time()
                if (
                    cached
                    and cached["member"] == authority
                    and recent(cached["at"], now, 30)
                    and recent(cached["result"]["at"], now)
                    and cached["result"]["device"] == self.local
                    and cached["result"]["version"] == version
                    and action not in self.error_at
                ):
                    return dict(cached, cached=True, stale=not result_recent(cached, now))
            if action == "compare":
                response = request("observe")
                if response["peer"] != status["target"] or not re.fullmatch(
                    r"[0-9a-f-]{36}", response["request_id"]
                ):
                    raise ValueError
                result = compare(local, response["observation"], (local["device"], status["device"]))
                result.update(task=response["request_id"], peer=response["peer"], cached=response["cached"])
            else:
                result = request("check/" + action)
                data = result["result"]
                if (
                    data["device"] != self.local
                    or data["member"] != action
                    or result["member"] != authority
                    or not version
                    or data["version"] != version
                    or not re.fullmatch(r"[A-Za-z0-9_-]{8,72}", result["task"])
                    or not recent(data["at"], time.time())
                    or not recent(result["at"], time.time())
                ):
                    raise ValueError
                if action == "cve" and data.get("kev") is not None and not kev_summary(data):
                    result = dict(result, result=dict(data, kev=None))
                if action == "pyats" and "aetest" in data:
                    result = dict(result, result=dict(data, aetest=aetest_cases(data)))
            again = self.status(force=True)
            with self.lock:
                if action == "compare":
                    if current_peer(again) != authority or again["device"] != status["device"]:
                        raise ValueError
                    self.comparison = result
                else:
                    if current_member(again, action) != authority:
                        raise ValueError
                    self.reports[action] = result
                self.error_at.pop(action, None)
            if action != "compare":
                return dict(result, stale=not result_recent(result, time.time()))
            return result
        except Exception:
            with self.lock:
                self.error_at[action] = time.time()
            raise
        finally:
            with self.lock:
                self.pending.discard(action)


def peer_incident_summary(journal):
    """The peer shares incident counts. The parent receives a separate assessment."""
    remote = journal.get("remote")
    now = time.time()
    if (
        not journal.get("enabled")
        or not journal.get("available")
        or not remote
        or not recent(remote.get("at"), now)
        or type(remote.get("expires")) not in (int, float)
        or not now <= remote["expires"] <= remote["at"] + 150
    ):
        return "No current peer incident report. Peer security is unverified."
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(remote["at"]))
    parts = ["Peer incident report", stamp, f"{remote['open']} open", f"{remote['uncertain']} uncertain"]
    if remote["status"] == "red":
        parts.append("critical")
    if not remote["current"]:
        parts.append("incomplete")
    parts.extend(r["topic"] + " " + r["phase"] for r in remote["conditions"])
    return " · ".join(parts) + ". This report excludes specialist findings. Check Risk members on the peer."


def member_answer(s, q):
    f = s.get("federation", {})
    if re.search(
        r"\b(incidents?|self[ -]?(?:healing|securing|troubleshooting)|recovery|watch|resolved|triage|what went wrong|who knows|notifications?|did the gateway|parent|receipts?|alert(?:s|ed)?|peer incident)\b",
        q,
    ):
        j = f.get("incidents", {})
        if not j.get("enabled") or not j.get("available"):
            return "The local incident journal is unavailable. Check the on-switch agent and collection time."
        active = j["active"]
        pair = j.get("pair")
        out = [j["device"] + f" · {len(active)} open · {len(j['history'])} recently resolved"]
        for role, receipt in j.get("delivery", {}).items():
            suffix = f" · inventory {receipt['version']}" if receipt["state"] == "acknowledged" else ""
            out.append(f"{role.title()} delivery · {receipt['state']}" + suffix)
        out.append(peer_incident_summary(j))
        if pair:
            out.append(
                ("Historical" if pair["stale"] else "Recent")
                + f" comparison · {pair['counts']['aligned']} aligned · {pair['skew_s']}s apart"
            )
        for row in (j["history"][:5] if "resolved" in q else active[:5]) or j["history"][:2]:
            stale = " · older evidence" if row.get("stale") else ""
            out.extend(
                [
                    f"- {row['title']} · {row['phase']}{stale} · {row['detail']}",
                    row["why"],
                    "Next check — " + row["next"],
                ]
            )
        out.append(
            "The on-box Border retries eligible reads and reconnects. A receipt confirms inventory delivery only. Switch repair and quarantine require separate human action."
        )
        return "\n".join(out)
    if re.search(
        r"\b(compare|comparison|both leaves|both switches|both sides|both vteps|both agents|peer health|symmetry|cross.check|do the leaves agree|across the fabric)\b",
        q,
    ):
        r = f.get("comparison")
        if not r or r.get("stale") or r.get("failed"):
            return (
                "I need two recent switch observations. Open Agents and run Compare switches, then ask again."
            )
        counts = r["counts"]
        lines = [
            " ↔ ".join(r["devices"]) + f" · {r['skew_s']}s apart",
            " · ".join(f"{n} {k}" for k, n in counts.items()),
            r["next"],
        ]
        important = [c for c in r["checks"] if c["state"] != "aligned"]
        requested = rank(r["checks"], q)
        if not requested and any(
            re.search(r"\b" + re.escape(item) + r"\b", q) for item in r.get("skipped", [])
        ):
            return "\n".join(
                lines[:2]
                + [
                    "That optional protocol has no current paired evidence. Check whether it is enabled on both switches."
                ]
            )
        # Always show the requested relationship, plus a warning for other issues.
        chosen = (requested or important or r["checks"])[:4]
        for row in chosen:
            lines.append(f"- {row['title']} · {row['state']} · {row['left']} ↔ {row['right']}")
            lines.append("  " + GUIDE[row["id"]][1])
            if row["state"] != "aligned" or row is chosen[0]:
                lines.append("  Next check · " + row["next"])
        unseen = [c["title"] for c in important if c not in chosen]
        if unseen:
            lines.append("Also needs review · " + ", ".join(unseen[:4]))
        return "\n".join(lines)[:4200]
    match = re.search(
        r"\b(netbox|pyats|genie|aetest|psirt|cves?|advisories|nvd|cisa|kev|known[ -]exploited)\b", q
    )
    if match:
        name = {"genie": "pyats", "aetest": "pyats", "advisories": "psirt"}.get(match[1], match[1])
        if name not in ROLES:
            name = "cve"
        saved = f.get("reports", {}).get(name)
        row = next((r for r in s.get("specialists", []) if r["role"] == name), None)
        if not saved or saved.get("stale") or saved.get("failed") or (row and not row["observed_at"]):
            prior = row["detail"] + " " if row and row["observed_at"] else ""
            return prior + f"Run the {name} member check in Members for a current, authenticated result."
        r = saved["result"]
        state = "NVD records retrieved" if name == "cve" and r["state"] == "verified" else r["state"]
        lines = [saved["member"] + " · " + state + " · " + r["version"]]
        if name == "netbox":
            if r["state"] == "absent":
                lines.append(
                    "No exact device record was returned by NetBox. Review the proposed inventory before onboarding."
                )
            elif r["state"] in ("ambiguous", "incomplete"):
                lines.append(
                    f"{r['count']} matches. Inventory evidence is {r['state']}. Interface agreement is unverified."
                )
            else:
                lines.append(
                    f"{r['count']} matches. Missing interfaces include "
                    + (", ".join(r.get("missing", [])) or "none reported")
                    + "."
                )
        if name == "pyats":
            lines.append(aetest_detail(r))
            lines.extend(
                f"- {c['key']} · Edge {c['edge']} · Genie {c['genie']} · {c['state']}" for c in r["checks"]
            )
            lines.extend(
                f"- {c['variant']} · adjusted count {c['variant_count']} in a second parse."
                for c in r["checks"]
                if c.get("variant") and c.get("variant_count") is not None
            )
            lines.append(
                "These checks use the same sample. Only the original Genie parse determines agreement."
            )
        if name == "psirt":
            lines.append(
                f"{r['count']} Cisco release matches. Check model and enabled features before assessing exposure."
            )
            if r.get("truncated"):
                lines.append("The advisory or CVE list is incomplete.")
            lines.extend(f"- {c['severity']} · {c['id']}" for c in r["advisories"][:10])
        if name == "cve":
            lines.append(
                f"{len(r['records'])} NVD records for Cisco references. {len(r['missing'])} missing. Applicability requires review."
            )
            coverage = kev_summary(r)
            lines.append(kev_detail(coverage, time.time()))
            if coverage and coverage["listed"]:
                lines.append("Listed references · " + ", ".join(r["kev"]["ids"]))
            lines.extend(
                f"- {c['id']} · {c['severity']} · {c['score']}" for c in r["records"] if c["id"].lower() in q
            )
        return "\n".join(lines)
    if re.search(r"\b(federat\w*|itential|risk members?|agent network|ncfed|heartbeats?)\b", q):
        if not f.get("available"):
            return "No current federation status is available."
        return "\n".join(
            [f"{f['identity']} · outbound heartbeat every {f['heartbeat_s']}s"]
            + [
                f"- {r['display_name']} · {r['channel_state']} · "
                + ("pinned" if r["pinned"] else "unverified")
                for r in f["peers"]
            ]
            + [f"- {r['member']} · {r['state']}" for r in f.get("members", {}).get("rows", [])]
        )
    return None

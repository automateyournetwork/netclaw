"""Session-independent peer status, with no peer credentials or generic RPC."""

import http.client
import json
import threading
import time
import re

from .insights import compare
from .peer import observation
from .guidance import GUIDE
from .topics import rank

ROLES = ("netbox", "pyats", "cve", "psirt")


def request(endpoint="status"):
    observe = endpoint not in ("status", "members", "incidents")
    if observe and endpoint not in ("observe",) + tuple("check/" + k for k in ROLES):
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
            self.until = time.monotonic() + 10
            return self.last

    def view(self):
        status = self.status()
        now = time.time()
        with self.lock:
            checks = {}
            for name, receipt in self.reports.items():
                stale = now - receipt["result"]["at"] > 150
                checks[name] = dict(receipt, stale=stale, failed=self.error_at.get(name))
            item = self.comparison
            visible = (
                dict(item, stale=now > item["expires"], failed=self.error_at.get("compare"))
                if item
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
        if not status["available"]:
            raise ValueError
        with self.lock:
            if action in self.pending:
                raise ValueError
            if (
                action in ROLES
                and action in self.reports
                and time.time() - self.reports[action]["at"] < 30
                and not self.error_at.get(action)
            ):
                return dict(self.reports[action], cached=True)
            self.pending.add(action)
        try:
            local = observation(fabric.view())
            if local.get("state") not in ("current", "partial"):
                raise ValueError
            if action == "compare":
                if not any(
                    p["target"] and p["pinned"] and p["channel_state"] == "up" and p["state"] == "federated"
                    for p in status["peers"]
                ):
                    raise ValueError
                response = request("observe")
                if response["peer"] != status["target"] or not re.fullmatch(
                    r"[0-9a-f-]{36}", response["request_id"]
                ):
                    raise ValueError
                result = compare(local, response["observation"], (local["device"], status["device"]))
                result.update(task=response["request_id"], peer=response["peer"], cached=response["cached"])
                with self.lock:
                    self.comparison = result
            else:
                row = next(r for r in status["members"]["rows"] if r["name"] == action)
                if not all((row["state"] == "active", row["live"], row["scoped"])):
                    raise ValueError
                result = request("check/" + action)
                data = result["result"]
                if (
                    data["device"] != local["device"]
                    or data["member"] != action
                    or result["member"] != row["member"]
                    or not re.fullmatch(r"[A-Za-z0-9_-]{8,72}", result["task"])
                    or not -5 <= time.time() - data["at"] <= 150
                ):
                    raise ValueError
                with self.lock:
                    self.reports[action] = result
            with self.lock:
                self.error_at.pop(action, None)
            return result
        except Exception:
            with self.lock:
                self.error_at[action] = time.time()
            raise
        finally:
            with self.lock:
                self.pending.discard(action)


def member_answer(s, q):
    f = s.get("federation", {})
    if re.search(
        r"\b(incidents?|self[ -]?(?:healing|securing|troubleshooting)|recovery|watch|resolved|triage|what went wrong|who knows)\b",
        q,
    ):
        j = f.get("incidents", {})
        if not j.get("enabled") or not j.get("available"):
            return (
                "The local incident journal is unavailable. Check the on-switch agent and collection time."
            )
        active = j["active"]
        pair = j.get("pair")
        out = [j["device"] + f" · {len(active)} open · {len(j['history'])} recently resolved"]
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
            "The on-box Border checks the paired switch. The Gateway can retrieve a summary on request. No automatic configuration, quarantine or external messages."
        )
        return "\n".join(out)
    if re.search(r"\b(compare|comparison|both leaves|both switches|both sides|both vteps|both agents|peer health|symmetry|cross.check|do the leaves agree|across the fabric)\b", q):
        r = f.get("comparison")
        if not r or r.get("stale") or r.get("failed"):
            return "I need two recent switch observations. Open Agents and run Compare switches, then ask again."
        counts = r["counts"]
        lines = [
            " ↔ ".join(r["devices"]) + f" · {r['skew_s']}s apart",
            " · ".join(f"{n} {k}" for k, n in counts.items()),
            r["next"],
        ]
        important = [c for c in r["checks"] if c["state"] != "aligned"]
        requested = rank(r["checks"],q)
        if not requested and any(re.search(r"\b"+re.escape(item)+r"\b",q) for item in r.get("skipped",[])):
            return "\n".join(lines[:2]+["That optional protocol has no current paired evidence. Check whether it is enabled on both switches."])
        # Always show the requested relationship, plus a warning for other issues.
        chosen=(requested or important or r["checks"])[:4]
        for row in chosen:
            lines.append(f"- {row['title']} · {row['state']} · {row['left']} ↔ {row['right']}")
            lines.append("  "+GUIDE[row["id"]][1])
            if row["state"]!="aligned" or row is chosen[0]:
                lines.append("  Next check · "+row["next"])
        unseen=[c["title"] for c in important if c not in chosen]
        if unseen: lines.append("Also needs review · "+", ".join(unseen[:4]))
        return "\n".join(lines)[:4200]
    match = re.search(r"\b(netbox|pyats|genie|psirt|cves?|advisories|nvd)\b", q)
    if match:
        name = {"genie": "pyats", "advisories": "psirt", "nvd": "cve", "cves": "cve"}.get(
            match[1], match[1]
        )
        saved = f.get("reports", {}).get(name)
        if not saved or saved.get("stale") or saved.get("failed"):
            return f"Run the {name} member check in Members for a current, authenticated result."
        r = saved["result"]
        lines = [saved["member"] + " · " + r["state"] + " · " + r["version"]]
        if name == "netbox":
            lines.append(
                "No exact device record was returned by NetBox."
                if r["state"] == "absent"
                else f"{r['count']} matches. Missing interfaces: {', '.join(r.get('missing', [])) or 'none reported'}."
            )
        if name == "pyats":
            lines.extend(
                f"- {c['key']} · Edge {c['edge']} · Genie {c['genie']} · {c['state']}" for c in r["checks"]
            )
            lines.append("These checks compare the same sample. A difference can indicate parser coverage.")
        if name == "psirt":
            lines.append(
                f"{r['count']} Cisco release matches. Check model and enabled features before assessing exposure."
            )
            lines.extend(f"- {c['severity']} · {c['id']}" for c in r["advisories"][:10])
        if name == "cve":
            lines.append(
                f"{len(r['records'])} NVD records for Cisco references. {len(r['missing'])} missing. Applicability requires review."
            )
            lines.extend(
                f"- {c['id']} · {c['severity']} · {c['score']}"
                for c in r["records"]
                if c["id"].lower() in q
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

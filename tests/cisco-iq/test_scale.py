"""Deterministic enterprise-sized read through the existing planner, HTTP mock and assessment harness."""
import copy
import json
import re
import time
import unittest
from unittest.mock import patch

from common import cisco_iq as iq
import mock_server
from reference_assessment import assess
from reference_planner import Ledger, join_population
from test_bounded_reads import ACCOUNT_ROW, ROOT, description, plan, result
from test_query_workflows import json_examples
from test_runtime_security import enabled

VIRTUAL = "entity:asset.virtualAsset"
FINDING = "entity:assessment.finding"
PROCEDURE = "entity:system.procedureDef"
ADVISORY = "entity:product.securityAdvisory"
NAMES = [root[7:] for root in (ROOT, VIRTUAL, FINDING, PROCEDURE, ADVISORY)]
COUNT = 360
PROCEDURE_ID = "procedure-1"
TIER = {"id": "standard", "ordinal": 2}
GRANT = {"id": "line-1", "type": "SUPPORT", "status": "ACTIVE", "startDate": "2026-01-01",
         "endDate": "2027-01-01", "entitlementTier": TIER, "source": {
             "status": "ACTIVE", "sourceType": "CONTRACT", "coverageLineStatus": "ACTIVE",
             "startDate": "2026-01-01", "endDate": "2027-01-01", "coverageTemplate": {"serviceBrand": "CISCO_BRANDED"}}}
LIFECYCLE = {"bulletinNumber": "synthetic", "milestones": {"lastDateOfSupport": "2029-03-01",
                                                         "endOfSecuritySupportDate": "2028-10-01"}}


def device(i):
    identity = ({"vendor": "Cisco", "serial": f"S{i}", "model": "synthetic"} if i < 300 else
                {"deviceIdentifier": f"vm-{i}", "serial": None})
    return {"name": f"device-{i}", **identity}


def asset(i):
    record = device(i)
    record["hostname"] = record.pop("name")
    return {**record, "id": f"a{i}", "productId": "product-1", "softwareType": "synthetic",
            "softwareVersion": "1", "status": "ACTIVE"}


def discovery():
    entries = [description(f"asset.synthetic{i}") for i in range(400)]
    for index, name in enumerate(NAMES):
        entries[300 + index] = description(name)
    return {"entities": entries}


def approved():
    examples = [req for name, req in json_examples() if name == "query-workflows.md"]
    queries = {req["from"]: req for req in examples if req.get("max") == 100}
    calls = [{"name": "discover", "arguments": {"intent": "resolve inventory and evaluation entities"},
              "focus": NAMES}]
    calls += [{"name": "describe", "arguments": {"name": name}} for name in NAMES]

    def add(args, **options):
        calls.append({"name": "query", "arguments": args, **options})

    # All populations are approved before the first dispatch. No response can add a device.
    for root, start, end in ((ROOT, 0, 300), (VIRTUAL, 300, COUNT), (FINDING, 0, COUNT)):
        for offset in range(start, end, 50):
            ids = [f"'a{i}'" for i in range(offset, min(offset + 50, end))]
            predicate = "id in [" + ", ".join(ids) + "]"
            if root == FINDING:
                predicate = "(" + " || ".join("asset.id == " + key for key in ids) + (
                    ") && tags.`cisco.assessment.securityAdvisories` == 'true'")
            add({**queries[root], "filter": predicate, "max": 20, "count": True})
    add({**queries[PROCEDURE], "filter": "id == 'procedure-1'"})
    add({**queries[ADVISORY], "filter": "id == 'advisory-1'"})
    add({"from": FINDING, "groupby": {"severity": "severity"}, "filter": "asset.id == 'a2' || asset.id == 'a3'",
         "apply": {"_n": {"fn": "COUNT"}}, "max": 1, "count": True})
    detail = copy.deepcopy(next(req for req in examples if req["from"] == ROOT and req["max"] == 1))
    detail["filter"] = "id == 'a2'"
    detail["expand"]["coverages"].update(max=1, count=True)
    add(detail, followRelationship="coverages")
    return calls


class Campaign:
    """A test-only service and the operator's immutable request. No provider or tenant is needed."""

    def __init__(self, fault="normal", home=None):
        self.fault, self.raw, self.throttled = fault, [], False
        self.server, url, self.seen = mock_server.make(
            tools=mock_server.DOCUMENTED, protocol="2025-06-18", tool_results={
                "query": self.query, "discover": result(discovery()),
                "describe": lambda args: result(description(args["name"]))})
        work = plan(*approved(), limit={"budget": 5, "one": 1}.get(fault, 96))
        if fault == "recover":
            work.update(stopOnError=False, retryAfterSeconds=1)
        self.owner = iq.ReadRun(home or enabled(), work, endpoint_override=url, retain=self.raw.append)

    def close(self):
        self.server.shutdown()

    def query(self, req):
        if req["from"] == iq.ACCOUNT_PROBE["from"]:
            return result(dict(ACCOUNT_ROW, items=[{"id": "other"}]) if self.fault == "account" else ACCOUNT_ROW)
        if self.fault in ("throttle", "recover") and not self.throttled:
            self.throttled = True
            return {"isError": True, "structuredContent": {"code": "RATE_LIMITED"}}
        if req["from"] == ROOT and req["max"] == 1:
            return self.detail(req)
        if "groupby" in req:
            rows = [{"severity": "HIGH", "_n": 1}, {"severity": None, "_n": 1}]
        elif req["from"] == PROCEDURE:
            rows = [{"id": PROCEDURE_ID, "detail": [{"_type": "system.securityAdvisoryProcedureDetails",
                                                      "securityAdvisory": "/product/v1/securityAdvisories/advisory-1"}]}]
        elif req["from"] == ADVISORY:
            rows = [{"id": "advisory-1", "advisoryId": "SYNTHETIC", "severity": None,
                     "vulnerabilities": [{"cve": "CVE-SYNTHETIC"}, {"cve": None}]}]
        else:
            ids = [int(i) for i in re.findall(r"'a([0-9]+)'", req["filter"]) if int(i) % 10]
            if req["from"] == FINDING:
                statuses = {1: "PASS", 2: "FAIL", 3: "WARNING", 4: "NOT_APPLICABLE", 5: "ERROR", 7: None, 9: "PASS"}
                rows = [{"id": f"f{i}", "asset": {"id": f"a{i}"}, "procedure": PROCEDURE_ID,
                         "result": statuses[i % 10], "severity": "HIGH" if i % 10 == 2 else None,
                         "identifiedAt": "2026-12-16T00:00:00Z"} for i in ids if i % 10 in statuses]
            else:
                rows = [asset(i) for i in ids]
        start = int(req.get("after", "0"))
        page = rows[start:start + req["max"]]
        after = str(start + len(page)) if start + len(page) < len(rows) else None
        if self.fault == "cycle" and start:
            after = req["after"]
        if self.fault == "duplicate" and start:
            page[0] = rows[0]
        payload = {"items": page, "after": after}
        if req.get("count"):
            payload["count"] = len(rows)
        if self.fault == "truncated":
            del payload["after"]
        return result(payload)

    @staticmethod
    def detail(req):
        child = req["expand"]["coverages"]
        coverage = ({"items": [{**GRANT, "id": "line-2"}], "next": None} if child.get("after") == "inner"
                    else {"items": [GRANT], "count": 2, "next": "inner"})
        row = {"id": "a2", "account": {"kind": "CUSTOMER"}, "effectiveEntitlementTier": TIER,
               "softwareLifecycleResolution": "MATCHED", "softwareEndOfLifeBulletin": LIFECYCLE,
               "product": {"productId": "product-1", "hardwareEndOfLifeBulletin": LIFECYCLE},
               "coverages": coverage}
        return result({"items": [row], "after": None})

    def summary(self):
        report = self.owner.report()
        seen = self.seen["calls"]
        assert report["backendCalls"] == len(seen) <= report["maxCalls"]
        assert seen[0]["arguments"] == iq.ACCOUNT_PROBE
        assert all(c["name"] in iq.READ_TOOLS for c in seen)
        out = {k: report[k] for k in ("status", "backendCalls", "retries", "completedReads")}
        out.update(requested=COUNT, unresolved=COUNT,
                   rawBytes=sum(len(json.dumps(r["payload"]).encode()) for r in self.raw))
        if report["status"] != "COMPLETE":
            out["reason"] = "incomplete run"
            return out
        assets, findings, grants, detail, groups, procedures, advisories = [], [], [], {}, [], [], []
        ledger = Ledger(requested=[device(i)["name"] for i in range(COUNT)])
        for record in self.raw:
            if record["name"] != "query":
                continue
            items, req = record["payload"]["items"], record["arguments"]
            if "groupby" in req:
                groups.extend(items)
            elif req["from"] == FINDING:
                findings += [{**f, "asset": f["asset"]["id"]} for f in items]
            elif req["from"] == PROCEDURE:
                procedures += items
            elif req["from"] == ADVISORY:
                advisories += items
            elif "coverages" in req["select"]:
                detail = items[0]
                grants += detail["coverages"]["items"]
            else:
                assets += items
                for item in items:
                    ledger.sources[item["hostname"]] = [req["from"], item["id"], record["retrievedAt"]]
        assert len(assets) == len({a["id"] for a in assets}) == 324
        resolution = join_population([device(i) for i in range(COUNT)], assets)
        states, totals = assess(ledger.requested, resolution, findings, {a["id"]: True for a in assets},
                                PROCEDURE_ID)
        for name, (state, reason) in states.items():
            if state == "A":
                ledger.facts[name] = reason
            else:
                ledger.unresolved[name] = reason
        assert len(ledger.covered) + len(ledger.unresolved) == COUNT
        assert all(ledger.sources[name] for name in ledger.covered)
        assert len(groups) == 2 and len(grants) == 2
        evidence = iq.coverage_assessment({**detail, "coverages": grants}, "2026-12-16")
        assert evidence["expected_effective_tier"] == TIER
        assert detail["softwareEndOfLifeBulletin"]["milestones"]["endOfSecuritySupportDate"]
        assert detail["product"]["hardwareEndOfLifeBulletin"]["milestones"]["lastDateOfSupport"]
        assert procedures[0]["detail"][0]["securityAdvisory"].endswith("/" + advisories[0]["id"])
        assert advisories[0]["vulnerabilities"][0]["cve"] == "CVE-SYNTHETIC"
        out.update(totals, unresolved=len(ledger.unresolved), visible=len(assets), uniqueIds=len(assets),
                   findings=len(findings), groups=len(groups), coverageRows=len(grants),
                   freshness=ledger.freshness, sourcePages=len(self.raw))
        return out


def measure(fault):
    c = Campaign(fault)
    try:
        start = time.perf_counter()
        c.owner.execute()
        summary = c.summary()
        summary["durationMs"] = round(1000 * (time.perf_counter() - start), 1)
        summary["summaryBytes"] = len(json.dumps(summary).encode())
        return summary
    finally:
        c.close()


class Scale(unittest.TestCase):
    def test_full_population_and_approved_recovery(self):
        normal = measure("normal")
        self.assertEqual([normal[k] for k in ("requested", "A", "B", "C", "unresolved")], [360, 180, 36, 144, 180])
        self.assertGreater(normal["rawBytes"], 100 * normal["summaryBytes"])
        with patch.object(iq.time, "sleep"):
            retry = measure("recover")
        self.assertEqual(retry["backendCalls"], normal["backendCalls"] + 1)
        self.assertEqual((retry["retries"], retry["A"]), (1, normal["A"]))

    def test_stops(self):
        for case, status, limit in (("budget", "BUDGET_EXHAUSTED", 5), ("throttle", "TOOL_ERROR", 8),
                                    ("cycle", "INCOMPLETE_PAGE", 9), ("duplicate", "INCOMPLETE_PAGE", 9),
                                    ("truncated", "INCOMPLETE_PAGE", 8), ("account", "ACCOUNT_MISMATCH", 1)):
            with self.subTest(case=case):
                row = measure(case)
                self.assertEqual([row["status"], row["backendCalls"], row["unresolved"]], [status, limit, COUNT])


if __name__ == "__main__":
    print(json.dumps({case: measure(case) for case in (
        "normal", "recover", "budget", "throttle", "cycle", "duplicate", "truncated", "account")}, indent=2))

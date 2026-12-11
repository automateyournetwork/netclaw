"""Offline tests for mcp-servers/qualys-mcp/qualys_assess.py (spec 216). Stdlib only.

Mock tool envelopes are built from tests/qualys/fixtures (Qualys API XML as
qualys-cli prints it). Mock-tested, not live-validated.
"""
import json
import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(REPO / "mcp-servers" / "qualys-mcp"))
import qualys_assess as qa  # noqa: E402

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def fx(name):
    return json.loads((HERE / "fixtures" / f"{name}.json").read_text())


def ok(name):
    return {"ok": True, "data": fx(name), "exit_code": 0, "error": None, "command": name}


DENIED = {"ok": False, "data": None, "exit_code": 3, "error": "HTTP 403: user does not have permission to access this API",
          "error_type": "auth_error", "command": "pc posture list --policy-id 1001"}
OUTAGE = {"ok": False, "data": None, "exit_code": 7, "error": "HTTP 503 Service Unavailable", "error_type": "server_error",
          "command": "vm host detection"}


def normal(**over):
    r = {"host_list": [ok("host_list")], "scan_coverage": [ok("scan_coverage")], "detections": [ok("detections")],
         "kb": [ok("kb")], "posture": {"1001": [ok("posture_1001")]}}
    r.update(over)
    return r


def report(responses, policy_ids=("1001",)):
    return qa.build_report(qa.normalize_inventory(fx("inventory")), responses, now=NOW, policy_ids=list(policy_ids))


def dev(rep, name):
    return next(d for d in rep["devices"] if d["name"] == name)


class VulnerabilityWorkflow(unittest.TestCase):
    def test_known_finding_matched_to_correct_device_with_cve(self):
        rep = report(normal())
        rtr = dev(rep, "rtr-core-01")
        self.assertEqual(rtr["vm"]["state"], "assessed")
        self.assertEqual(rtr["identity"]["match"], "verified")
        top = rtr["vm"]["findings"][0]
        self.assertEqual((top["qid"], top["severity"], top["status"]), ("316160", 4, "Active"))
        self.assertEqual(top["cves"], ["CVE-2023-20198", "CVE-2023-20273"])
        self.assertEqual(top["observed"], "2026-12-09T03:10:00Z")
        # A finding without a CVE is still reported, with an empty CVE list.
        self.assertEqual(rtr["vm"]["findings"][1]["cves"], [])
        self.assertNotIn("316160", [f["qid"] for f in dev(rep, "sw-dist-01")["vm"]["findings"]])

    def test_assessed_no_findings_requires_recent_scan(self):
        sw = dev(report(normal()), "sw-dist-01")
        self.assertEqual(sw["vm"]["state"], "assessed")
        self.assertEqual(sw["vm"]["result"], "assessed, no matching vulnerability findings")

    def test_stale_assessment(self):
        fw = dev(report(normal()), "fw-edge-01")
        self.assertEqual(fw["vm"]["state"], "stale")
        self.assertEqual(fw["vm"]["last_assessed"], "2026-10-10T03:10:00Z")
        self.assertEqual(fw["vm"]["findings"][0]["qid"], "316287")
        self.assertEqual(fw["vm"]["findings"][0]["cves"], ["CVE-2024-20353"])

    def test_inventory_presence_is_not_assessment(self):
        acc = dev(report(normal()), "sw-acc-07")
        self.assertEqual(acc["vm"]["state"], "not_assessed")

    def test_unmatched_device(self):
        rep = report(normal())
        self.assertEqual(dev(rep, "rtr-branch-09")["vm"]["state"], "unmatched")
        self.assertEqual(dev(rep, "rtr-branch-09")["pc"]["state"], "unmatched")
        self.assertEqual(rep["qualys_hosts_not_in_inventory"], 1)

    def test_hostname_conflict_is_unmatched(self):
        lab = dev(report(normal()), "rtr-lab-04")
        self.assertEqual(lab["identity"]["match"], "conflict")
        self.assertEqual(lab["vm"]["state"], "unmatched")
        self.assertEqual(lab["vm"]["findings"], [])

    def test_routers_switches_firewalls_first(self):
        rep = report(normal())
        self.assertEqual(rep["devices"][-1]["name"], "wlc-01")
        self.assertTrue(all(d["priority"] for d in rep["devices"][:-1]))


class ComplianceWorkflow(unittest.TestCase):
    def test_failed_control_matched_to_correct_device(self):
        rep = report(normal())
        pol = dev(rep, "rtr-core-01")["pc"]["policies"][0]
        self.assertEqual(pol["state"], "assessed")
        self.assertEqual(pol["policy"], "Network device baseline (mock CIS-style policy)")
        self.assertEqual([c["control_id"] for c in pol["failed_controls"]], ["1071"])
        self.assertIn("password-encryption", pol["failed_controls"][0]["statement"])
        self.assertEqual(pol["last_assessed"], "2026-12-09T04:00:00Z")
        self.assertEqual(pol["passed"], 1)

    def test_control_passed_distinct_from_not_assessed(self):
        rep = report(normal())
        sw = dev(rep, "sw-dist-01")["pc"]["policies"][0]
        self.assertEqual((sw["state"], sw["failed_controls"], sw["passed"]), ("assessed", [], 2))
        fw = dev(rep, "fw-edge-01")["pc"]["policies"][0]
        self.assertEqual(fw["state"], "not_assessed")

    def test_stale_compliance_and_error_rows(self):
        wlc = dev(report(normal()), "wlc-01")["pc"]["policies"][0]
        self.assertEqual(wlc["state"], "stale")
        self.assertEqual(wlc["errors"], 1)

    def test_no_approved_policy_is_not_configured(self):
        rep = report(normal(posture={}), policy_ids=())
        self.assertTrue(all(d["pc"]["state"] == "not_configured" for d in rep["devices"]))


class FailureHandling(unittest.TestCase):
    def test_permission_denial_reported_once_and_not_visible(self):
        rep = report(normal(posture={"1001": [DENIED]}))
        pc_fail = [f for f in rep["failures"] if f["service"] == "pc:1001"]
        self.assertEqual(len(pc_fail), 1)
        self.assertEqual(pc_fail[0]["status"], "permission_denied")
        self.assertEqual(pc_fail[0]["affected_devices"], 7)
        self.assertTrue(all(d["pc"]["state"] == "not_visible" for d in rep["devices"]))
        self.assertEqual(dev(rep, "rtr-core-01")["vm"]["state"], "assessed")  # VM unaffected
        text = qa.render_text(rep)
        self.assertEqual(text.count("FAILURE"), 1)

    def test_service_failure_once_never_a_pass(self):
        rep = report(normal(scan_coverage=[OUTAGE, OUTAGE], detections=[OUTAGE]))
        vm_fail = [f for f in rep["failures"] if f["service"] == "vm"]
        self.assertEqual(len(vm_fail), 1)
        self.assertEqual(vm_fail[0]["kind"], "server_error")
        for d in rep["devices"]:
            self.assertEqual(d["vm"]["state"], "unknown")
            self.assertNotEqual(d["vm"].get("result"), "assessed, no matching vulnerability findings")
        self.assertEqual(qa.render_text(rep).count("FAILURE"), 1)

    def test_empty_response_is_never_a_pass(self):
        empty = {"ok": True, "data": {}, "exit_code": 0, "error": None, "command": "x"}
        rep = report({"host_list": [empty], "scan_coverage": [empty], "detections": [empty], "kb": [], "posture": {"1001": [empty]}})
        for d in rep["devices"]:
            self.assertNotIn(d["vm"]["state"], ("assessed",))
            self.assertNotIn(d["pc"]["state"], ("assessed",))
            self.assertNotEqual(d["vm"].get("result"), "assessed, no matching vulnerability findings")

    def test_classify(self):
        self.assertEqual(qa.classify(DENIED)["status"], "permission_denied")
        self.assertEqual(qa.classify(OUTAGE)["status"], "service_failure")
        self.assertEqual(qa.classify({"ok": False, "exit_code": -1, "error": "Command timed out after 120s."})["kind"], "timeout")
        blocked = {"ok": False, "exit_code": 1, "error": "Write operations are denied for this deployment (read-only)."}
        self.assertEqual(qa.classify(blocked)["status"], "blocked_by_policy")
        self.assertEqual(qa.classify("garbage")["status"], "service_failure")


class Pagination(unittest.TestCase):
    def test_warning_id_min_marks_incomplete(self):
        cls = qa.classify(ok("scan_coverage_paged"))
        self.assertTrue(cls["incomplete"])
        self.assertEqual(cls["next_page"]["id_min"], "1003")

    def test_device_on_later_page_is_unknown_not_unmatched(self):
        rep = report(normal(scan_coverage=[ok("scan_coverage_paged")], host_list=[]))
        self.assertEqual(dev(rep, "fw-edge-01")["vm"]["state"], "unknown")
        self.assertEqual(dev(rep, "rtr-core-01")["vm"]["state"], "assessed")
        self.assertEqual(rep["incomplete"]["vm_scan_coverage"][0]["id_min"], "1003")
        self.assertIn("INCOMPLETE", qa.render_text(rep))

    def test_mcp_truncation_marker(self):
        env = ok("detections")
        env["_truncated"] = {"original_size": 900000, "message": "Response too large"}
        self.assertTrue(qa.classify(env)["incomplete"])
        rep = report(normal(detections=[env]))
        self.assertEqual(dev(rep, "sw-dist-01")["vm"]["state"], "unknown")  # absent from a truncated page: not clean
        self.assertTrue(rep["incomplete"]["vm_detections"])


class Inventory(unittest.TestCase):
    def test_netbox_export(self):
        raw = {"results": [{"name": "rtr-core-01", "primary_ip": {"address": "10.0.0.1/32"}, "serial": "S1",
                            "role": {"slug": "router"}, "platform": {"slug": "cisco-iosxe"}}]}
        d = qa.normalize_inventory(raw)[0]
        self.assertEqual((d["ip"], d["role"], d["platform"], d["serial"]), ("10.0.0.1", "router", "cisco-iosxe", "S1"))

    def test_nautobot_export(self):
        raw = {"results": [{"name": "sw1", "primary_ip4": {"address": "10.0.0.2/24"}, "role": {"name": "switch"}, "platform": {"name": "nxos"}}]}
        self.assertEqual(qa.normalize_inventory(raw)[0]["ip"], "10.0.0.2")

    def test_pyats_testbed(self):
        raw = {"devices": {"fw1": {"os": "asa", "type": "firewall", "connections": {"cli": {"protocol": "ssh", "ip": "10.0.0.3"}}}}}
        d = qa.normalize_inventory(raw)[0]
        self.assertEqual((d["name"], d["ip"], d["role"], d["source"]), ("fw1", "10.0.0.3", "firewall", "pyats-testbed"))

    def test_device_without_ip_is_unmatched(self):
        rep = qa.build_report([{"name": "x", "ip": "", "role": "router"}], normal(), now=NOW, policy_ids=[])
        self.assertEqual(rep["devices"][0]["vm"]["state"], "unmatched")


if __name__ == "__main__":
    unittest.main()

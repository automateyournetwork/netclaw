"""The same verified data renders identically regardless of provider or step order."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mcp-servers/protocol-mcp")]
from workflow_studio import graph, registry, reporting, studio
from workflow_studio.bgp import Refused

USAGE = dict(calls=2, total=50, cached=0, uncached=40, output=10, reasoning=3, turnMs=345)
COMMIT = "e" * 40
RUN = "12345678-1234-4123-8123-000000000000"


def fleet(ready=True):
    nodes = [dict(id="status", op=registry.STATUS, after=[]),
             dict(id="load", op=registry.RESOURCES, after=["status"], when="ready"),
             dict(id="bgp", op=registry.FLEET, after=["status"], when="ready"),
             dict(id="r", op=graph.REPORT, after=["status", "bgp", "load"])]
    spec = dict(graph=dict(steps=nodes), scope=dict(routers=["private-router"]))
    values = dict(status=dict(kind="status", state="STARTED" if ready else "STOPPED", routers=1,
                              booted=int(ready)))
    if ready:
        values["bgp"] = dict(kind="fleetbgp", devices=1, established=0, down=1, zero=0, unknown=0, empty=0)
        values["load"] = dict(kind="resources", devices=1, cpu_max=82, memory_max=26)
    skipped = [] if ready else ["bgp", "load"]
    result = registry.summarize(values, skipped)
    trace = [dict(step=label, state="skipped") if label in skipped else
             dict(step=label, state="succeeded", ms=1) for label in ("status", "bgp", "load", "r")]
    markers = [dict(provider="cml-mcp", tool="get_cml_labs", calls=1, ms=1.1)]
    if ready:
        for command in ("show processes memory", "show ip bgp summary", "show processes cpu"):
            markers.extend([dict(provider="pyats-mcp", tool="pyats_list_devices", calls=1, ms=0.1),
                            dict(provider="pyats-mcp", tool="pyats_run_show_command_multi", calls=1,
                                 command=command, ms=0.3)])
    return spec, dict(name="branch", version=3, schema="composition-v3", status=result["status"],
                      at="2026-06-01T00:00:00+00:00", scenario="ops", run=RUN, engine="native",
                      definition=studio.digest(spec), result=result, steps=trace, providers=markers,
                      elapsed_ms=15.3, baseline=None, swamp_run=None, observed={"private-router": {}})


def project(spec, report, counters=None):
    return reporting.project("branch", 3, spec, report, COMMIT, counters)


class ReportingTests(unittest.TestCase):
    def test_private_report_keeps_versioned_required_fields(self):
        schema = json.loads((ROOT / "docs/workflow-report-v1.schema.json").read_text())
        for ready in (True, False):
            view = project(*fleet(ready), USAGE if ready else None)
            self.assertEqual(schema["properties"]["schema"]["const"], view["schema"])
            self.assertEqual(set(schema["required"]), set(view))
            for name in ("usage", "chat", "step", "provider"):
                rows = view[name + "s"] if name in ("step", "provider") else [view[name]]
                for row in rows:
                    self.assertEqual(set(schema["$defs"][name]["required"]), set(row))
            kinds = schema["$defs"]["measurement"]["properties"]["kind"]["enum"]
            self.assertEqual(set(kinds), set(reporting.FIELDS))

    def test_saved_order_and_original_receipt_survive_different_schedules(self):
        spec, report = fleet()
        before = deepcopy((spec, report))
        view = project(spec, report)
        self.assertEqual((spec, report), before)
        self.assertEqual(view["result_digest"], studio.digest(report["result"]))
        self.assertEqual(view["alerts"], ["load", "bgp"])
        self.assertEqual([s["id"] for s in view["steps"]], ["status", "load", "bgp", "r"])
        self.assertEqual(view["steps"][1]["value"]["cpu_max"], 82)
        self.assertEqual(view["providers"][1], dict(provider="pyats-mcp", tool="pyats_list_devices",
                                                   command=None, calls=3, ms=0.3))
        report["providers"].reverse()
        report["steps"][1:3] = reversed(report["steps"][1:3])
        report["result"]["values"] = dict(reversed(list(report["result"]["values"].items())))
        other = project(spec, json.loads(json.dumps(report, sort_keys=True)))
        for render in (json.dumps, reporting.chat, reporting.markdown):
            self.assertEqual(render(view), render(other))
        self.assertEqual(reporting.markdown(view), reporting.markdown(json.loads(json.dumps(view, sort_keys=True))))

    def test_same_layout_for_swamp_skips_and_unknown_usage(self):
        native = project(*fleet(), USAGE)
        spec, report = fleet(ready=False)
        report.update(engine="swamp", swamp_run="swamp-id")
        swamp = project(spec, report)
        self.assertEqual(list(native), list(swamp))
        self.assertEqual(list(native["steps"][1]), list(swamp["steps"][1]))
        self.assertEqual(swamp["gaps"], ["load", "bgp"])
        self.assertTrue(all(v is None for v in swamp["usage"].values()))
        for skipped in swamp["steps"][1:3]:
            self.assertIsNone(skipped["value"])
            self.assertIsNone(skipped["ms"])
            self.assertEqual(skipped["skip_reason"], "Lab readiness check failed")
        self.assertIn('"load": null', reporting.chat(swamp))
        self.assertIn("Swamp run swamp-id", reporting.chat(swamp))
        self.assertIn("Swamp run —", reporting.chat(native))
        self.assertIn("| 2 | 0 | 40 | 10 | 3 | 50 | 345 |", reporting.markdown(native))
        self.assertIn("| — | — | — | — | — | — | — |", reporting.markdown(swamp))
        for view in (native, swamp):
            self.assertEqual([line for line in reporting.markdown(view).splitlines() if line.startswith("## ")],
                             ["## Findings", "## Workflow steps", "## Measurements", "## Provider calls",
                              "## Chat usage", "## Evidence"])
            full, compact = reporting.chat(view), reporting.chat(view, compact=True)
            self.assertEqual(len(full.splitlines()), 13)
            self.assertEqual(full.splitlines()[:5], compact.splitlines()[:5])
            self.assertIn(view["result_digest"], full)
            self.assertNotIn(view["result_digest"], compact)
            self.assertIn("Full receipt · branch " + RUN, compact)
            self.assertNotIn("GAIT commit", full)

    def test_v2_fixture_maps_kinds_to_labels_and_preserves_an_unknown_metric(self):
        plan = graph.compile_plan(("x:pyats-health-check.cpu a:studio.assess:x:70 "
                                   "r:studio.report:a why:pyats-troubleshoot.explain:r").split())
        report = graph.run(plan, "native", "gap", RUN, lambda *_: None, None)
        report.update(name="branch", version=3, definition="a" * 64)
        view = project(dict(graph=plan), report)
        self.assertEqual(view["steps"][0]["id"], "x")
        self.assertEqual(view["steps"][0]["value"], dict(kind="cpu", maximum=None))
        self.assertEqual(view["steps"][-1]["skip_reason"], "No alerts to explain")
        self.assertEqual(view["threshold"], 70)
        self.assertIn("why=skipped", reporting.chat(view))
        self.assertIn("None recorded", reporting.markdown(view))

    def test_private_inputs_and_extra_provider_fields_cannot_enter_output(self):
        spec, report = fleet()
        spec["graph"]["steps"][0]["argument"] = "private-input"
        report["result"]["values"]["load"]["raw"] = "private-output"
        report["providers"][0].update(command="private-command", response="private-data")
        report["chat_request"] = "private-request"
        view = project(spec, report, dict(USAGE, turn_hash="private-hash"))
        for render in (json.dumps, reporting.chat, reporting.markdown):
            self.assertNotIn("private-", render(view))

    def test_malformed_or_incomplete_records_do_not_become_reports(self):
        for alter in (lambda r: r["steps"].pop(), lambda r: r["steps"][0].update(step="bgp"),
                      lambda r: r["steps"][0].update(state="skipped"),
                      lambda r: r["result"]["values"].pop("load"),
                      lambda r: r["result"]["values"]["load"].update(cpu_max={"raw": "payload"}),
                      lambda r: r.update(name="other"), lambda r: r["result"].update(private=False)):
            spec, report = fleet()
            alter(report)
            with self.assertRaises(Refused):
                project(spec, report)


if __name__ == "__main__":
    unittest.main()

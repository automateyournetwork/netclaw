#!/usr/bin/env python3
"""Fail the image build unless every selected tool server completed discovery (spec 314)."""
import json
import pathlib
import sys

reports = sorted(pathlib.Path(sys.argv[1]).glob("logs/install/run-*/readiness.json"))
if not reports:
    sys.exit("The installer stopped before writing readiness.json")
report = json.loads(reports[-1].read_text())
broken = []
for component in report["components"]:
    if component["installation"] != "recorded":
        broken.append(component["component"])
    for server in component["servers"]:
        discovery = server["discovery"]
        print(f"{server['server']}: {discovery['status']} {discovery.get('tool_count', discovery.get('reason', ''))}")
        if discovery["status"] != "verified":
            broken.append(server["server"])
if broken or not report["components"]:
    sys.exit("Unusable components: " + (", ".join(broken) or "none selected"))

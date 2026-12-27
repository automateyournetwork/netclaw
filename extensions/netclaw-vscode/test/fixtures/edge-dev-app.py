"""DEV/TEST ONLY: the real Edge app (edge_app_main.build_app) with the switch sign-in replaced by 'any user, password pw' and canned CatClaw data.
Never used on a box. Run: uvicorn edge_dev_app:build_app --factory --ssl-keyfile K --ssl-certfile C (see scripts/edge-editor.mjs)."""
import json
import os
import time

import edge_app
import edge_app_main
import catclaw_health
import findings
import capabilities
import members_api

orig = edge_app_main.Runtime


class RT(orig):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.auth.check = lambda u, p: 15 if p == "pw" else None


edge_app_main.Runtime = RT
findings.all_findings = lambda rt, ids=None: [
    {"severity": "critical", "text": "Interface Te1/1/1 is down", "evidence": "oper-status=down", "card": "interfaces", "card_title": "Interfaces"},
    {"severity": "warning", "text": "CPU is high", "evidence": "82 percent", "card": "rhcard", "card_title": "Routing health"}]
capabilities.read_member_status = lambda env: {"netbox": {"name": "netbox", "mode": "cold", "state": "stopped", "last_result": "in sync"},
                                              "pyats": {"name": "pyats", "mode": "hot", "state": "running", "last_result": None}}
members_api.remote_members = lambda env: {"ok": True, "members": [
    {"member_id": "risk/jev", "name": "jev", "profile": "lite", "state": "active", "where": "remote", "live": True, "last_seen_s": 3, "skills": []}]}


def build_app():
    data = os.environ["NETCLAW_EDGE_DATA"]
    os.makedirs(os.path.join(data, "run"), exist_ok=True)
    with open(os.path.join(data, "run", "catclaw-health.json"), "w") as f:
        json.dump({"status": "red", "reason": "Interface Te1/1/1 is down", "updated_at": time.time()}, f)
    return edge_app.build_app(edge_app_main.Runtime())

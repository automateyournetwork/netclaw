"""Read-only probe of Panorama through panos.py (so every call passes guard.py).

    python3 mcp-servers/panorama-mcp/probe.py

Reports the PAN-OS version found, whether each XML API type answers for this API key's admin role
(op, config, log, report), how long the reads the tools depend on take, and which tools will work.
Prints a JSON report; no names, secrets, rules or log rows. Exit code 0 when the key works for
operational commands (the main login).
"""
import argparse
import json
import sys
import time
from xml.etree.ElementTree import tostring

from . import tools
from .panos import PanError, get_client, xml_cmd

TESTED_ON = ("11.1",)   # PAN-OS releases this server has been run against
# tool -> the XML API types it needs
NEEDS = {"panorama_health": ("op",), "panorama_firewalls": ("op",), "panorama_device_groups": ("op",), "panorama_jobs": ("op",),
         "panorama_find_rules": ("op", "config"), "panorama_find_object": ("op", "config"), "panorama_policy_match": ("op",),
         "panorama_logs": ("log",), "panorama_top_report": ("report",),
         "panorama_rule_audit_comments": ("log",), "panorama_audit_check": ("log",),   # never_commented also needs op, config
         "panorama_firewall_show": ("op",)}


def _timed(fn):
    started = time.monotonic()
    try:
        return fn(), round((time.monotonic() - started) * 1000), None
    except (PanError, ValueError, LookupError) as e:
        return None, round((time.monotonic() - started) * 1000), str(e)


def _config_api(c):
    """Whether the key's role may read configuration. A Panorama with no shared tags answers 'No such node'
    (404): the config type works, there is just nothing there."""
    started = time.monotonic()
    try:
        c.config("/config/shared/tag", "show")
        err = None
    except PanError as e:
        err = None if e.status == 404 else str(e)
    return {"ok": err is None, "ms": round((time.monotonic() - started) * 1000), "error": err}


def probe():
    c = get_client()
    report = {"server": "panorama-mcp"}
    apis = {}
    info, ms, err = _timed(lambda: c.op(xml_cmd("show", "system", "info")))
    apis["op"] = {"ok": err is None, "ms": ms, "error": err}
    version = info.findtext("system/sw-version") if info is not None else None
    report["platform"] = {"product": "Palo Alto Panorama", "version": version,
                          "model": info.findtext("system/model") if info is not None else None,
                          "tested": bool(version) and any(str(version).startswith(v) for v in TESTED_ON),
                          "tested_on": list(TESTED_ON)}
    apis["config"] = _config_api(c)
    _, ms, err = _timed(lambda: c.logs("system", "", nlogs=1))
    apis["log"] = {"ok": err is None, "ms": ms, "error": err}
    # The smallest report there is: one row of the last 15 minutes.
    _, ms, err = _timed(lambda: c.report("top-applications-summary", period="last-15-minutes", topn=1))
    apis["report"] = {"ok": err is None, "ms": ms, "error": err}
    report["apis"] = apis
    report["tools"] = {tool: {"ok": all(apis[a]["ok"] for a in needs),
                              **({} if all(apis[a]["ok"] for a in needs)
                                 else {"needs": [a for a in needs if not apis[a]["ok"]]})}
                       for tool, needs in NEEDS.items()}
    report["notes"] = ["policy_match and firewall_show run on a managed firewall through Panorama, so that "
                       "firewall must be connected; this probe asks Panorama only."]
    checks = {}
    for name, cmd in (("devices_all", xml_cmd("show", "devices", "all")), ("devicegroups", xml_cmd("show", "devicegroups")),
                      ("template_stack", xml_cmd("show", "template-stack")), ("jobs_all", xml_cmd("show", "jobs", "all")),
                      ("ha_state", xml_cmd("show", "high-availability", "state"))):
        res, ms, err = _timed(lambda cmd=cmd: c.op(cmd))
        checks[name] = {"ok": err is None, "ms": ms, "error": err,
                        "bytes": len(tostring(res)) if res is not None else None}
    state, ms, err = _timed(lambda: tools._state()[0])
    checks["state"] = {"ok": err is None, "ms": ms, "error": err,
                       "firewalls": len(state["devices"]) if state else None,
                       "connected": sum(1 for d in state["devices"].values() if d["connected"]) if state else None,
                       "device_groups": len(state["groups"]) if state else None,
                       "template_stacks": len(state["stacks"]) if state else None}
    policy, ms, err = _timed(lambda: tools._policy()[0])
    checks["policy_snapshot"] = {
        "ok": err is None, "ms": ms, "error": err,
        "scopes": len(policy["scopes"]) if policy else None,
        "rules": sum(len(s["rules"]) for s in policy["scopes"].values()) if policy else None,
        "address_objects": sum(len(s["objects"]["address"]) for s in policy["scopes"].values()) if policy else None}
    report["checks"] = checks
    report["panorama_calls"] = c.calls
    return report


def main(argv=None):
    argparse.ArgumentParser(prog="probe.py", description=__doc__.splitlines()[0]).parse_args(argv)
    try:
        report = probe()
    except PanError as e:   # no host or key
        report = {"server": "panorama-mcp", "error": str(e), "apis": {"op": {"ok": False, "ms": 0, "error": str(e)}}}
    print(json.dumps(report, indent=1, default=str))
    return 0 if report["apis"]["op"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

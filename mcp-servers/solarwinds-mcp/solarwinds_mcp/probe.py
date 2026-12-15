"""Read-only probe of the configured SolarWinds through swis.py (so every query passes guard.py).

    python3 mcp-servers/solarwinds-mcp/probe.py

Reports the Orion Platform version found, whether each part of SWIS the tools read answers for this
account (login, metadata, NPM interfaces and traffic, the event log, response time history), and which
tools will work. Prints a JSON report; no names, secrets or node data. Exit code 0 when the SWIS login works.
"""
import argparse
import json
import re
import sys
import time

from . import tools
from ._compat import UpstreamError
from .swis import get_client

TESTED_ON = ("2026.2",)   # Orion Platform releases this server has been run against


def _tested(version):
    """True when the release number in the version text ("SolarWinds Platform 2026.2.3.6019") starts with a TESTED_ON entry."""
    m = re.search(r"\d+(?:\.\d+)+", str(version or ""))
    return bool(m) and any(m.group(0) == v or m.group(0).startswith(v + ".") for v in TESTED_ON)


# tool -> what it needs
NEEDS = {"solarwinds_health": ("swis",), "solarwinds_query": ("swis",), "solarwinds_list_entities": ("metadata",),
         "solarwinds_describe_entity": ("metadata",)}
# name -> a one-row query that shows the account can read it (what the solarwinds-npm-ops skill asks for)
CHECKS = {
    "metadata": "SELECT TOP 1 FullName FROM Metadata.Entity",
    "interfaces": "SELECT TOP 1 InterfaceID FROM Orion.NPM.Interfaces",
    "traffic": "SELECT TOP 1 InterfaceID FROM Orion.NPM.InterfaceTraffic",
    "events": "SELECT TOP 1 EventType FROM Orion.Events",
    "alerts": "SELECT TOP 1 AlertActiveID FROM Orion.AlertActive",
    "response_time": "SELECT TOP 1 NodeID FROM Orion.ResponseTime",
}


def _timed(fn):
    started = time.monotonic()
    try:
        return fn(), round((time.monotonic() - started) * 1000), None
    except (UpstreamError, ValueError, LookupError) as e:
        return None, round((time.monotonic() - started) * 1000), str(e)


def probe():
    c = get_client()
    report = {"server": "solarwinds-mcp", "tls_verified": c.verify is not False}
    apis = {}
    health, ms, err = _timed(tools.solarwinds_health)
    apis["swis"] = {"ok": err is None, "ms": ms, "error": err}
    version, _, _ = _timed(tools.orion_version)
    report["platform"] = {"product": "SolarWinds Orion Platform", "version": version, "tested": _tested(version),
                          "tested_on": list(TESTED_ON)}
    for name, swql in CHECKS.items():
        _, ms, err = _timed(lambda q=swql: c.query(q))
        apis[name] = {"ok": err is None, "ms": ms, "error": err}
    report["apis"] = apis
    report["tools"] = {}
    for tool, needs in NEEDS.items():
        missing = [a for a in needs if not apis[a]["ok"]]
        report["tools"][tool] = {"ok": not missing, **({"needs": missing} if missing else {})}
    report["notes"] = []
    if not report["tls_verified"]:
        report["notes"].append("TLS verification is off: set SOLARWINDS_CA_BUNDLE to the PEM of the SWIS "
                               "certificate and remove SOLARWINDS_VERIFY_TLS=false.")
    report["checks"] = {"health": {"ok": health is not None, "nodes_visible": (health or {}).get("nodes_visible")}}
    report["swis_calls"] = c.calls
    return report


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    try:
        report = probe()
    except UpstreamError as e:
        print(json.dumps({"server": "solarwinds-mcp", "error": str(e)}, indent=1))
        return 1
    print(json.dumps(report, indent=1, default=str))
    return 0 if report["apis"]["swis"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

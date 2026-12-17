"""Read-only probe of the configured Tines tenant through client.py.

    python3 mcp-servers/tines-mcp/probe.py

Reports whether the API key works, which read areas answer (teams, stories, export, runs, actions) and
whether writes and runs are switched on. Sends no write or run request. Prints JSON without story names,
payloads or secrets. Exit code 0 when the API key works.
"""
import argparse
import json
import sys
import time

from ._compat import UpstreamError
from .client import get_client
from .settings import get_settings


def _timed(fn):
    started = time.monotonic()
    try:
        return fn(), round((time.monotonic() - started) * 1000), None
    except (UpstreamError, ValueError, LookupError) as e:
        return None, round((time.monotonic() - started) * 1000), str(e)


def probe():
    c = get_client()
    s = get_settings()
    report = {"server": "tines-mcp", "tenant": c.host, "apis": {}}
    teams, ms, err = _timed(lambda: c.call("teams.list", query={"per_page": 1}))
    report["apis"]["teams"] = {"ok": err is None, "ms": ms, "error": err}
    q = {"per_page": 1, **({"team_id": s.team_id} if s.team_id else {})}
    stories, ms, err = _timed(lambda: c.call("stories.list", query=q))
    report["apis"]["stories"] = {"ok": err is None, "ms": ms, "error": err,
                                 "count": ((stories or {}).get("meta") or {}).get("count")}
    first = ((stories or {}).get("stories") or [{}])[0].get("id")
    if first:
        for name, route in (("export", "stories.export"), ("runs", "stories.runs")):
            _, ms, err = _timed(lambda r=route: c.call(r, query={"per_page": 1} if r == "stories.runs" else None,
                                                       story_id=first))
            report["apis"][name] = {"ok": err is None, "ms": ms, "error": err}
        _, ms, err = _timed(lambda: c.call("actions.list", query={"story_id": first, "per_page": 1}))
        report["apis"]["actions"] = {"ok": err is None, "ms": ms, "error": err}
    else:
        report["notes"] = ["no story visible in the default team: export, runs and actions not checked"]
    report["writes"] = "on" if s.allow_writes else "off"
    report["runs"] = "on" if s.allow_run else "off"
    report["write_teams"] = list(s.write_teams())
    if (s.allow_writes or s.allow_run) and not s.write_teams():
        report.setdefault("notes", []).append("writes or runs are on but no team is allowed: set TINES_TEAM_ID")
    report["calls"] = c.calls
    return report


def main(argv=None):
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    try:
        report = probe()
    except UpstreamError as e:
        print(json.dumps({"server": "tines-mcp", "error": str(e)}, indent=1))
        return 1
    print(json.dumps(report, indent=1, default=str))
    return 0 if report["apis"]["teams"]["ok"] and report["apis"]["stories"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())

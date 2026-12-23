"""AEtest script: read-only health checks against the Catalyst switch (spec 9000, on-box pyATS member).

Runs inside the lean pyATS venv (requirements-pyats.txt), straight at the switch through unicon over SSH. The testbed is
generated at run time by the caller (mcp-servers/catalyst-edge-mcp/pyats_engine.py) from the app's private edge.env; it holds
only %ENV{} references, and the credentials reach this process through its environment, never through a file.

  python -m pyats_tests.edge_checks --testbed-file <generated testbed>      (cwd = deploy/catalyst-edge)

Environment:
  EDGE_TESTS          comma-separated check ids to run (default: all)
  EDGE_RESULTS_FILE   where to write {check_id: {status, detail, title, command}} as JSON (default: edge_results.json in cwd)
  EDGE_CONTEXT_FILE   optional JSON {"host": ..., "feeds": {...}} supplied by the app (Border-side state, no secrets)

AEtest reports pass -> Passed, fail -> Failed, warn -> Passx (passed with a caveat); the JSON file keeps the three-way status.
"""
import json
import os
import sys

from pyats import aetest

try:
    from . import checks
except ImportError:                  # run as a plain script
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import checks

DEVICE = os.environ.get("EDGE_DEVICE", "cat9300")
SELECTED = [c for c in (os.environ.get("EDGE_TESTS") or "").split(",") if c in checks.BY_ID] or [c.id for c in checks.CHECKS]
STATE = {"dev": None, "ctx": {}, "results": {}, "connect_error": None}


def connect(testbed):
    """Open the unicon SSH session. Replaceable in tests (the fake-device harness swaps this out)."""
    dev = testbed.devices[DEVICE]
    # init_config_commands=[]: unicon must not push any configuration at login; this member is read-only.
    dev.connect(log_stdout=False, learn_hostname=True, init_config_commands=[], connection_timeout=60)
    return dev


def _context():
    path = os.environ.get("EDGE_CONTEXT_FILE")
    try:
        ctx = json.load(open(path)) if path and os.path.isfile(path) else {}
    except (OSError, ValueError):
        ctx = {}
    return ctx


class Common(aetest.CommonSetup):
    @aetest.subsection
    def open_session(self, testbed):
        STATE["ctx"] = _context()
        if not STATE["ctx"].get("host"):
            try:
                STATE["ctx"]["host"] = testbed.devices[DEVICE].connections.cli.ip.compressed
            except Exception:
                pass
        try:
            STATE["dev"] = connect(testbed)
        except Exception as exc:     # reported per check; the run still produces a full result file
            STATE["connect_error"] = f"{type(exc).__name__}: {str(exc)[:140]}"
            self.failed(f"could not open an SSH session to the switch: {STATE['connect_error']}")


class EdgeChecks(aetest.Testcase):
    """One looped test; each check id is its own AEtest section so the report reads check by check."""

    @aetest.loop(uids=SELECTED, check_id=SELECTED)
    @aetest.test
    def check(self, check_id):
        chk = checks.BY_ID[check_id]
        dev = STATE["dev"]
        res = {**checks.run_check(chk, (lambda c: dev.execute(c)) if dev else None, STATE["ctx"]), "title": chk.title}
        STATE["results"][check_id] = res
        text = f"{chk.title}: {res['detail']}"
        if res["status"] == "pass":
            self.passed(text)
        elif res["status"] == "warn":
            self.passx(text)
        else:
            self.failed(text)


class Cleanup(aetest.CommonCleanup):
    @aetest.subsection
    def cleanup(self):
        # Anything that never ran (for example, the session failed to open) still gets an honest entry.
        for cid in SELECTED:
            if cid not in STATE["results"]:
                chk = checks.BY_ID[cid]
                if STATE["connect_error"] and chk.commands:
                    res = {"status": "fail", "detail": f"not run: could not reach the switch ({STATE['connect_error']})", "title": chk.title}
                else:
                    res = {**checks.run_check(chk, None, STATE["ctx"]), "title": chk.title}
                STATE["results"][cid] = res
        path = os.environ.get("EDGE_RESULTS_FILE", "edge_results.json")
        with open(path, "w") as f:
            json.dump(STATE["results"], f)
        try:
            if STATE["dev"] is not None:
                STATE["dev"].disconnect()
        except Exception:
            pass


if __name__ == "__main__":
    import argparse
    import tempfile
    from pyats.topology import loader
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--testbed-file", required=True)
    ap.add_argument("--runinfo-dir", default=None)
    args = ap.parse_args()
    sys.exit(0 if str(aetest.main(testbed=loader.load(args.testbed_file),
                                  runinfo_dir=args.runinfo_dir or tempfile.mkdtemp(prefix="edge-aetest-run-"))) != "errored" else 1)

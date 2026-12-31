#!/usr/bin/env python3
"""Verified reports, operator commands and the optional OpenClaw model relay."""
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mcp-servers/protocol-mcp")]
from workflow_studio import delivery
from workflow_studio.bgp import Refused


def main(args):
    runtime = runpy.run_path(str(HERE / "runtime-selection.py"))["resolve"]()
    home = Path(runtime["home"]).resolve()
    if len(args) == 3 and args[0] == "receipt":
        return delivery.receipt(home, *args[1:])
    if args and args[0] in ("report", "reports", "compare"):
        from workflow_studio import reports
        return reports.execute(home, args)
    if runtime["kind"] != "openclaw":
        raise Refused("The gateway relay requires OpenClaw.")
    if args and args[0] in ("history", "usage"):
        from workflow_studio import timeline
        return timeline.execute(home, args)
    if args and args[0] == "_run":
        return delivery.command(home, args[1:])
    if len(args) == 2 and args[0] == "_claim":
        return delivery.claim(home, args[1])
    if len(args) == 5 and args[0] in ("run", "rerun"):
        text, audit = delivery.deliver(home, args)
        print(json.dumps(audit, sort_keys=True), file=sys.stderr)
        return text
    raise Refused("Use receipt|report NAME RUN_UUID, history|usage NAME [vN] [LIMIT], "
                  "reports|compare NAME vN or run|rerun NAME vN native|swamp SOURCE.")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(main(sys.argv[1:]))
    except Refused as error:
        sys.exit(str(error))
    except (OSError, ValueError, TypeError, AttributeError, KeyError, sqlite3.Error):
        sys.exit("Unable to verify the receipt. Check the local setup and history.")

#!/usr/bin/env python3
"""Chat skill entrypoint. Run without arguments for a local Studio conversation."""
import os
from pathlib import Path
import runpy
import sqlite3
import sys

SCRIPTS = Path(__file__).resolve().parent
sys.path[:0] = [str(SCRIPTS), str(SCRIPTS.parent / "mcp-servers/protocol-mcp")]
from workflow_studio.studio import HELP, bgp, execute


def main():
    os.umask(0o077)
    selection = runpy.run_path(str(SCRIPTS / "runtime-selection.py"))
    home = Path(selection["resolve"]()["home"]).resolve()
    if len(sys.argv) > 1:
        chat = sys.argv[1] == "--chat"
        print(execute(home, " ".join(sys.argv[2:] if chat else sys.argv[1:]), chat=chat))
        return
    print("NetClaw Workflow Studio · Daily BGP health\n" + HELP + "\nType quit to exit.")
    while True:
        try:
            line = input("Studio > ")
            if line.strip() in ("quit", "exit"):
                break
            print(execute(home, line))
        except bgp.Refused as exc:
            print(exc)
        except EOFError:
            break


if __name__ == "__main__":
    try:
        main()
    except bgp.Refused as exc:
        sys.exit(str(exc))
    except (sqlite3.Error, ValueError, OSError):
        sys.exit("Workflow Studio storage or runtime unavailable. Check permissions and concurrent runs.")

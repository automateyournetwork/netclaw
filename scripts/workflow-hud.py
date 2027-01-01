#!/usr/bin/env python3
"""Owner-only HUD reader. No runtime, command, query or path from the HTTP request."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mcp-servers/protocol-mcp")]


def main(args):
    from workflow_studio import delivery, hud
    home = Path.home() / ".openclaw"
    delivery._private(home)
    if (sys.platform != "linux" or os.environ.get("NETCLAW_RUNTIME") != "openclaw"
            or os.environ.get("OPENCLAW_STATE_DIR") != str(home)
            or os.environ.get("NETCLAW_OPEN_LAB_WORKSPACE_CONFIG") or os.environ.get("N2N_GAIT_DIR")):
        raise ValueError()
    return hud.execute(home, args)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(json.dumps(main(sys.argv[1:]), allow_nan=False, separators=(",", ":")))
    except Exception:
        sys.exit("Studio evidence unavailable.")

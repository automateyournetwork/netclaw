#!/usr/bin/env python3
"""Private entry point for the administrator plugin and OpenClaw command cron."""
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mcp-servers/protocol-mcp")]


if __name__ == "__main__":
    os.umask(0o077)
    try:
        from workflow_studio.scheduling import main
        print(main(sys.argv[1:]))
    except Exception:
        # Cron may retain stdout and stderr. Never return provider data, config or paths.
        sys.exit("Studio schedule unconfirmed. Check schedules, history and GAIT before retrying.")

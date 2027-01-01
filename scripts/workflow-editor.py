#!/usr/bin/env python3
"""Private JSON bridge for the local Studio editor."""
import json
import os
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "mcp-servers/protocol-mcp")]


def main():
    from workflow_studio import editor
    if len(sys.argv) != 1:
        return {"error": "invalid"}
    return editor.request(sys.stdin.buffer.read(editor.MAX_BYTES + 1))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        print(json.dumps(main(), allow_nan=False, separators=(",", ":")))
    except Exception:
        sys.exit("Studio editor unavailable.")

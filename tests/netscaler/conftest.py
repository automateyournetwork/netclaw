"""Spec 218 offline suite: import the proxy modules and the mock NITRO directly."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT / "mcp-servers/netscaler-mcp", Path(__file__).resolve().parent):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

"""Synthetic operator-owned populations for offline qualification."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
for name in ('baseline-mcp', 'reachability-mcp'):
    sys.path.insert(0, str(ROOT / 'mcp-servers' / name))

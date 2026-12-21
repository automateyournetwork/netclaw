"""Collect in a clean contract environment, independent of test order or shell paths."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'mcp-servers' / 'reachability-mcp'))
